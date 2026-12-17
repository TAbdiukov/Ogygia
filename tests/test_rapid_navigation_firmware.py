"""Rapid physical navigation on the original LG Messages screen, headlessly."""
import os
from time import monotonic

import pytest
from unicorn import UC_HOOK_CODE

from w5200.config import load_config
from w5200.input import PhysicalKeyMap, scancode_names
from w5200.machine import Machine
from w5200.trace import Trace


@pytest.mark.parametrize('burst', [False, True], ids=['paced', 'overlapping-batch'])
def test_rapid_up_down_leaves_native_menu_responsive(tmp_path, monkeypatch, burst):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')

    received = []

    class KeyTrace(Trace):
        def __call__(self, category, event, **fields):
            if event == 'gui_received_key':
                payload = bytes.fromhex(fields['message']['payload_prefix'])
                received.append((int.from_bytes(payload[:2], 'little'), payload[2]))
            super().__call__(category, event, **fields)

    config = load_config()
    config['nvram'].update(path=str(tmp_path / 'w5200.nv'), fresh=True)
    config['sim']['inserted'] = True
    config['display']['dump_frames'] = False
    config['audio'].update(playback=False, wav_dump=False)
    trace = KeyTrace(tmp_path / 'trace', 'key')
    machine = Machine(firmware, config, trace)
    keys = PhysicalKeyMap(config['input'])
    scans = scancode_names()
    home_renders = []
    requested_instructions = 0

    def home_render(_uc, _address, _width, _data):
        if machine.cpu.reg(0) == 1:
            home_renders.append(machine.display.counts['main'])

    site = machine.code_base + 0x1342C0
    machine.uc.hook_add(UC_HOOK_CODE, home_render, begin=site, end=site)

    def key(name, action):
        transition = keys.transition(scans[name], action)
        assert transition is not None
        machine.queue_key(*transition)

    def tap(name):
        for action in (1, 0):
            key(name, action)

    def advance_until(condition, *, seconds, instruction_budget=None):
        deadline = monotonic() + seconds
        work_before = requested_instructions
        while not condition():
            assert monotonic() < deadline, 'Native UI condition timed out'
            assert instruction_budget is None or requested_instructions - work_before < instruction_budget, (
                f'Key delivery exceeded the guest slice budget with {len(received)} messages received')
            machine.run(1, realtime=True)

    try:
        advance_until(lambda: home_renders
            and machine.display.counts['main'] > home_renders[-1]
            and machine.u32(0x08131F20) == 0
            and machine.read(0x081320E4, 1) == b'\x01'
            and machine.network.registered, seconds=90)
        home = machine.display.frames['main'].digest
        tap('F1')
        advance_until(lambda: machine.callbacks.completed_keys == 2
            and machine.display.frames['main'].digest != home, seconds=15)
        assert received == [(23, 1), (23, 0)]

        # Exercise elapsed timer scheduling with a repeatable host clock.
        # Charge each CPU slice its full requested budget, even on early return.
        clock_ns = machine.host_clock.high_water_ns
        run_cpu = machine.cpu.run

        def run_charged_slice(instructions):
            nonlocal requested_instructions
            run_cpu(instructions)
            requested_instructions += instructions

        monkeypatch.setattr(machine.host_clock, 'clock_ns', lambda: clock_ns + 1000 * requested_instructions)
        monkeypatch.setattr(machine.cpu, 'run', run_charged_slice)
        received.clear()
        ticks_before = machine.callbacks.ticks
        if burst:
            # Both directions overlap and the whole batch arrives before
            # another slice. Releasing Down while Up is selected makes the
            # native scanner release and press Up again.
            directions = [('ArrowDown', 1), ('ArrowUp', 1), ('ArrowDown', 0), ('ArrowUp', 0)] * 32
            expected = [(29, 1), (29, 0), (26, 1), (26, 0), (26, 1), (26, 0)] * 32
            spacing, budget = 0, 12_000_000
        else:
            directions = [('ArrowUp', 1), ('ArrowUp', 0), ('ArrowDown', 1), ('ArrowDown', 0)] * 12
            expected = [(26, 1), (26, 0), (29, 1), (29, 0)] * 12
            # Exercise the paced path with edges 25 ms apart on the host clock.
            spacing, budget = 25_000, 3_000_000
        completed_after_burst = machine.callbacks.completed_keys + len(expected)
        for index, (name, action) in enumerate(directions):
            advance_until(lambda: requested_instructions >= index * spacing, seconds=15)
            key(name, action)
        advance_until(lambda: machine.callbacks.completed_keys == completed_after_burst,
                      seconds=45, instruction_budget=budget)
        assert received == expected
        assert machine.callbacks.ticks > ticks_before
        assert machine.read(0x08141962, 1) == b'\x00'
        assert not keys.pressed and not machine.callbacks.matrix_sources

        # A fresh navigation action must return from Messages to native Home.
        renders_before = len(home_renders)
        tap('F11')
        advance_until(lambda: machine.callbacks.completed_keys == completed_after_burst + 2
            and len(home_renders) > renders_before
            and machine.display.counts['main'] > home_renders[-1]
            and machine.callbacks.ticks > ticks_before, seconds=15)
        assert received[-2:] == [(21, 1), (21, 0)]
        assert machine.read(0x08141962, 1) == b'\x00'
    finally:
        machine.audio.close()
        trace.close()


@pytest.mark.parametrize(('cursor', 'slot', 'diagnostic'), [
    (151, 151, None),
    (152, 0, 'cursor 152 reached the 152-slot limit'),
    (151, 152, 'invalid free-slot index 152'),
])
def test_native_timer_slot_read_stays_inside_original_pool(tmp_path, cursor, slot, diagnostic):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    config = load_config()
    config['nvram'].update(path=str(tmp_path / 'w5200.nv'), fresh=True)
    config['audio'].update(playback=False, wav_dump=False)
    trace = Trace(tmp_path / 'timer', 'timer')
    machine = Machine(firmware, config, trace)
    try:
        source = 0x08038DDD + cursor
        machine.write(source, bytes([slot]))
        machine.cpu.set_reg(0, cursor)
        machine.cpu.set_reg(1, 0x08038DDD)
        machine.cpu.set_reg(6, 0xFF)
        # Execute the real V309 LDRB r6,[r1,r0] or take the production trap
        # before the out-of-range byte can enter the allocator.
        machine.cpu.branch(0x010288B1)
        machine.cpu.run(1)
        if diagnostic is None:
            assert machine.pending is None
            assert machine.cpu.reg(6) == slot
            assert machine.cpu.reg(15) == 0x010288B2
        else:
            assert machine.pending[0] == 'trap'
            assert diagnostic in machine.pending[1]
            assert f'{source:#010x}, width=1, pc=0x010288b0' in machine.pending[1]
            assert machine.cpu.reg(6) == 0xFF
            assert machine.cpu.reg(15) == 0x010288B0
        assert machine.read(source, 1) == bytes([slot])
    finally:
        machine.audio.close()
        trace.close()
