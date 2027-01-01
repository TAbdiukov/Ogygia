"""Fresh external-firmware boot, malformed serial input and later keypad use.

This functional regression uses normal service admission and native execution.
The separate safe-point CPU tests select the exact sampling-alias phase.
"""
import json
import os
from time import monotonic

import pytest
from unicorn import UC_HOOK_CODE

from w5200.config import load_config
from w5200.input import PhysicalKeyMap, scancode_names
from w5200.machine import Machine
from w5200.trace import Trace


class _InputTrace(Trace):
    def __init__(self, directory):
        super().__init__(directory, 'key,timer,at')
        self.received_keys = []

    def __call__(self, category, event, **fields):
        if event == 'gui_received_key':
            payload = bytes.fromhex(fields['message']['payload_prefix'])
            self.received_keys.append((int.from_bytes(payload[:2], 'little'), payload[2]))
        super().__call__(category, event, **fields)


def test_invalid_raw_at_preserves_native_timer_and_later_physical_digits(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    config = load_config()
    config['nvram'].update(path=str(tmp_path / 'w5200.nv'), fresh=True)
    config['sim']['inserted'] = True
    config['input']['allow_any'] = False
    config['display']['dump_frames'] = False
    config['audio'].update(playback=False, wav_dump=False)
    trace = _InputTrace(tmp_path / 'trace')
    machine = Machine(firmware, config, trace)
    physical = PhysicalKeyMap(config['input'])
    scans = scancode_names()
    home_renders, native_held, rounds = [], [], []
    response = bytearray()

    def home_render(uc, address, size, data):
        if machine.cpu.reg(0) == 1:
            home_renders.append(machine.display.counts['main'])

    def key_processed(uc, address, size, data):
        native_held.append(machine.read(0x08141962, 1)[0])

    hooks = [machine.uc.hook_add(UC_HOOK_CODE, home_render,
        begin=machine.code_base + 0x1342C0, end=machine.code_base + 0x1342C0),
        machine.uc.hook_add(UC_HOOK_CODE, key_processed,
        begin=machine.code_base + 0x1BFDE4, end=machine.code_base + 0x1BFDE4)]

    def advance_until(predicate, label, budget=10000, seconds=60):
        # Pending key edges use 1,000-instruction real-time slices. Retain
        # enough guest work for an LCD flush while other regression workers run.
        deadline = monotonic() + seconds
        for _ in range(budget):
            machine.run(1, realtime=True)
            response.extend(machine.at.drain_tx(65536))
            if predicate():
                return
            if monotonic() >= deadline:
                break
        machine.snapshot(label)
        pytest.fail(f'{label}: pc={machine.cpu.reg(15):#x}, '
                    f'at={machine.at.snapshot()}, callbacks={machine.callbacks.snapshot()}, '
                    f'response={bytes(response)!r}')

    def at_drained():
        return not machine.at.active and not machine.at.has_pending_input

    def digit(name):
        before = machine.display.frames['main'].digest
        completed = machine.callbacks.completed_keys
        received = len(trace.received_keys)
        observed = len(native_held)
        code = physical.by_scancode[scans[name]].firmware_code
        for action in (1, 0):
            event = physical.transition(scans[name], action)
            assert event is not None
            machine.queue_key(*event)
        advance_until(lambda: machine.callbacks.completed_keys == completed + 2
            and trace.received_keys[received:] == [(code, 1), (code, 0)]
            and 1 in native_held[observed:]
            and machine.read(0x08141962, 1) == b'\x00'
            and machine.display.frames['main'].digest != before,
            'physical-digit-unresponsive')
        assert not physical.pressed
        assert not machine.callbacks.matrix_sources
        assert machine.callbacks.matrix_selected is None

    try:
        # WELCOME and an installed key map can precede Home. Its native render,
        # later LCD flush and SIM/registration state establish readiness.
        advance_until(lambda: home_renders
            and machine.display.counts['main'] > home_renders[-1]
            and machine.u32(0x08131F20) == 0
            and machine.read(0x081320E4, 1) == b'\x01'
            and machine.sim.firmware_ready and machine.network.registered,
            'fresh-native-home-unavailable', budget=15000, seconds=180)
        digit('Numpad7')

        for payload, terminal, next_digit in [
            (b'ATTHISDOESNOTEXIST\r', b'\r\nERROR\r\n', 'Numpad8'),
            (b'AT+THISDOESNOTEXIST\r', b'\r\nERROR\r\n', 'Numpad9'),
            (b'garbage\r', None, 'Numpad4'),
        ]:
            response.clear()
            ticks_before = machine.callbacks.ticks
            machine.callbacks.queue_tick()
            assert machine.at.receive(payload) == len(payload)
            if terminal:
                advance_until(lambda: terminal in response and at_drained(), 'invalid-at-no-error')
            else:
                # The native parser ignores a line without an AT prefix. It
                # need not invent a terminal response for malformed bytes.
                advance_until(lambda: at_drained()
                    and machine.callbacks.ticks >= ticks_before + 5,
                    'malformed-at-blocked-native-time')
                assert b'\r\nERROR\r\n' not in response
                assert b'\r\nOK\r\n' not in response
            invalid_response = response.decode('ascii')
            response.clear()
            assert machine.at.receive(b'AT\r') == 3
            advance_until(lambda: b'\r\nOK\r\n' in response and at_drained(), 'fresh-at-no-ok')
            digit(next_digit)
            assert machine.callbacks.ticks > ticks_before
            rounds.append(dict(input=payload.decode('ascii'), response=invalid_response,
                follow_up=response.decode('ascii'), completed_ticks=machine.callbacks.ticks - ticks_before,
                completed_keys=machine.callbacks.completed_keys, quanta=machine.quanta))
        assert machine.callbacks.completed_keys == 8
        (tmp_path / 'validation.json').write_text(json.dumps(dict(rounds=rounds,
            firmware_sha256=machine.firmware.sha256,
            callbacks=machine.callbacks.snapshot(), at=machine.at.snapshot()), indent=2), encoding='utf-8')
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
        machine.audio.close()
        trace.close()
