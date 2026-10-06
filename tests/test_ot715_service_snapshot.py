"""A native IRQ worker cannot discard a fresh cause while draining its snapshot."""
import json
import zipfile

import pytest

from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from ot715.state import dispose
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_frame_timer import arm, enable


def device():
    irq = InterruptController()
    context = dict(pc=FrameTimer.SERVICE_READ, state='Thumb', mode=0x13)
    code = {address: expected for address, expected in FrameTimer.SERVICE_SIGNATURES}
    timer = FrameTimer(irq, offline=True, context=lambda: context,
                       code_reader=lambda address, size: code[address][:size])
    enable(timer)
    return timer, irq, context, code


@pytest.mark.parametrize('causes', [1, 2, 4, 8, 15])
def test_fresh_causes_survive_native_drain_and_dispatch_only_on_next_snapshot(causes):
    timer, irq, context, _ = device()
    timer.raise_response()
    assert timer.read(timer.TIMER_STATUS, 2) == 2
    assert timer.service_snapshot_open and irq.pending == 0
    timer.command_pending = bool(causes & 1)
    timer.response_pending = bool(causes & 2)
    timer.action_pending = bool(causes & 4)
    timer.timer_pending = bool(causes & 8)
    timer.refresh_command_ready()
    irq.mask = irq.SOURCE_MASK
    before = timer.snapshot()
    context['pc'] = timer.SERVICE_DRAIN
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert irq.pending == 1 and irq.mask == irq.SOURCE_MASK and not irq.irq_asserted
    after = timer.snapshot()
    assert {k: v for k, v in after.items() if k != 'service_snapshot_open'} == {
        k: v for k, v in before.items() if k != 'service_snapshot_open'}
    assert not timer.service_snapshot_open
    context['pc'] = timer.SERVICE_READ
    assert timer.read(timer.TIMER_STATUS, 2) == causes
    assert irq.pending == 0
    context['pc'] = timer.SERVICE_DRAIN
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000


def test_unwired_and_other_pc_reads_retain_generic_consumption():
    timer, _, context, _ = device()
    context['pc'] = 0x1234
    timer.raise_response()
    assert timer.read(timer.TIMER_STATUS, 2) == 2
    assert not timer.service_snapshot_open
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    plain = FrameTimer(offline=True)
    plain.raise_response()
    assert plain.read(plain.TIMER_STATUS, 2) == 2
    assert plain.read(plain.TIMER_STATUS, 2) == 0x8000


@pytest.mark.parametrize('site', [FrameTimer.SERVICE_READ, FrameTimer.SERVICE_DRAIN])
@pytest.mark.parametrize('changed', ['state', 'mode', 'handler', 'base', 'cache'])
def test_snapshot_requires_original_code_state_and_literals(site, changed):
    timer, _, context, code = device()
    context['pc'] = site
    timer.service_snapshot_open = site == timer.SERVICE_DRAIN
    timer.raise_response()
    if changed == 'state':
        context['state'] = 'ARM'
    elif changed == 'mode':
        context['mode'] = 0x12
    else:
        address = {'handler': 0x63F2, 'base': 0x6480, 'cache': 0x6494}[changed]
        code[address] = bytes((code[address][0] ^ 1,)) + code[address][1:]
    before = timer.snapshot()
    with pytest.raises(Trap, match='original Thumb source-zero handler'):
        timer.read(timer.TIMER_STATUS, 2)
    assert timer.snapshot() == before


def test_native_transaction_reentry_and_unpaired_drain_are_rejected():
    timer, _, context, _ = device()
    context['pc'] = timer.SERVICE_DRAIN
    with pytest.raises(Trap, match='initial native snapshot'):
        timer.read(timer.TIMER_STATUS, 2)
    context['pc'] = timer.SERVICE_READ
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    with pytest.raises(Trap, match='snapshot reentry'):
        timer.read(timer.TIMER_STATUS, 2)


@pytest.mark.parametrize('backend', ['python', 'auto'])
def test_unchanged_native_handler_keeps_expiry_for_next_native_ba4a_wakeup(firmware, backend):
    from unicorn import UC_HOOK_CODE

    image = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks=backend)
    machine.memory.map(MemoryRegion(0x6000, 0x1000, 'original copied IRQ handler', 'rx'))
    machine.write(0x6000, image[0x507188+0x6000:0x507188+0x7000])
    machine.memory.map(MemoryRegion(0xB000, 0x1000, 'original timer event wake', 'rx'))
    machine.write(0xB000, image[0x507188+0xB000:0x507188+0xC000])
    machine.memory.map(MemoryRegion(0x2E000, 0x1000, 'isolated tracing veneer', 'rx'))
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'IRQ stack and native flags', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture return', 'rx'))
    irq = InterruptController()
    def context():
        cpsr = machine.cpu.cpsr
        return dict(pc=machine.cpu.reg(15), state='Thumb' if cpsr & 32 else 'ARM',
                    mode=cpsr & 31)
    timer = FrameTimer(irq, offline=True, context=context, code_reader=machine.read)
    enable(timer)
    machine.map_device(0x06004000, 0x1000, timer)
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0)
    timer.advance(8)
    dispatched = []
    def dispatch(uc, address, size, data):
        cached = int.from_bytes(machine.read(0x03080906, 2), 'little')
        dispatched.append(cached)
        if cached == 4:
            arm(timer, 0)
            timer.advance(8)  # A genuine independent expiry during native work.
            machine.cpu.return_call(0)
        else:
            assert cached == 8
            machine.cpu.set_reg(0, 1)
            machine.cpu.set_reg(1, 0)
            machine.cpu.branch(0xBA4B)  # Execute original BA4A wake/flag/event code.
    def isolated_return(uc, address, size, data):
        machine.cpu.return_call(0)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original source-zero handler returned')
        uc.emu_stop()
    for entry in (0x2EE48, 0x6642):
        machine.uc.hook_add(UC_HOOK_CODE, isolated_return, begin=entry, end=entry)
    machine.uc.hook_add(UC_HOOK_CODE, dispatch, begin=0x61FA, end=0x61FA)
    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    def call():
        machine.cpu.set_reg(13, 0x030FFFF0)
        machine.cpu.set_reg(14, 0x00100001)
        machine.cpu.branch(0x63F3)
        assert machine.run(1, quantum=100) == 'original source-zero handler returned'
    call()
    assert dispatched == [4] and timer.timer_pending and irq.pending & 1
    assert machine.read(0x0309330C, 1) == b'\0'
    call()
    assert dispatched == [4, 8] and not timer.timer_pending and not irq.pending & 1
    assert machine.read(0x0309330C, 1) == b'\1'
    assert machine.read(0x03093320, 4) == b'\0'*4
    for start, size in ((0x63F2, 0x22), (0xBA4A, 0x24)):
        assert machine.read(start, size) == image[0x507188+start:0x507188+start+size]


def test_archive_restores_open_snapshot_and_inflight_countdown(guarded, tmp_path):
    machine, _ = guarded
    for address, expected in FrameTimer.SERVICE_SIGNATURES:
        original = machine.firmware.data[0x507188+address:0x507188+address+len(expected)]
        assert original == expected
        machine.write(address, original)
    timer = machine.frame_timer
    assert timer.code_reader.__self__ is machine
    enable(timer)
    timer.raise_response()
    machine.cpu.branch(timer.SERVICE_READ | 1)
    assert timer.read(timer.TIMER_STATUS, 2) == 2
    arm(timer, 0)
    timer.advance(4)
    machine.cpu.branch(timer.SERVICE_DRAIN | 1)
    path = tmp_path / 'native-service-inflight.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    node = next(row for row in manifest['graph']['nodes']
                if row.get('cls') == 'ot715.frame_timer.FrameTimer')
    assert node['attrs']['service_snapshot_open'] is True
    assert 'code_reader' not in node['attrs']
    clone = load_state(machine, path)
    try:
        restored = clone.frame_timer
        assert restored.code_reader.__self__ is clone and restored.service_snapshot_open
        assert restored.remaining == 0 and not restored.timer_pending
        before = (clone.time, clone.quanta, restored.ticks)
        restored.advance(4)
        assert restored.expirations == 1 and restored.timer_pending
        assert restored.read(restored.TIMER_STATUS, 2) == 0x8000
        assert restored.timer_pending and clone.irq.pending & 1
        assert (clone.time, clone.quanta, restored.ticks-4) == before
        clone.cpu.branch(restored.SERVICE_READ | 1)
        assert restored.read(restored.TIMER_STATUS, 2) == 8
        assert not restored.timer_pending
    finally:
        dispose(clone)


def test_archive_restores_unread_action_and_partial_replacement_commit(guarded, tmp_path):
    machine, _ = guarded
    timer = machine.frame_timer
    enable(timer)
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0)
    timer.advance(timer.frame_ticks)
    timer.raise_response()
    timer.write(timer.ACTION_COUNT_LOW, 2, 2)
    assert timer.action_pending and timer.action_low_latch == 2
    original_mask = machine.irq.mask
    path = tmp_path / 'partial-action-replacement.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.frame_timer
        assert restored.action_pending and restored.action_low_latch == 2
        assert restored.action_remaining is None and restored.response_pending
        restored.write(restored.ACTION_COUNT_HIGH, 2, 0)
        assert not restored.action_pending and restored.action_remaining == 2
        assert clone.irq.mask == original_mask and restored.frame_pending
        assert restored.read(restored.TIMER_STATUS, 2) == 2
        restored.advance(2 * restored.frame_ticks)
        assert restored.read(restored.TIMER_STATUS, 2) == 0x8000
        restored.advance(restored.frame_ticks)
        assert restored.read(restored.TIMER_STATUS, 2) == 4
        # Loading the replacement never acknowledged the playing source.
        assert timer.action_pending and timer.action_low_latch == 2
    finally:
        dispose(clone)
