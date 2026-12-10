"""Causal frame/countdown interrupts and the external native timer programmer."""
import pytest

from ot715.dsp import DspControl
from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


PACKED_FRAME_PERIOD = 1326 * 2048


def enable(device):
    device.write(device.FRAME_CONFIG, 2, 0x60)
    device.write(device.CONTROL, 2, 1)


def arm(device, value):
    device.write(device.COUNT_LOW, 2, value & 0xFFFF)
    device.write(device.COUNT_HIGH, 2, value >> 16)


def test_frames_require_original_configuration_and_offline_policy():
    for offline in (False, True):
        irq = InterruptController()
        device = FrameTimer(irq, offline=offline)
        device.advance(8000)
        assert irq.pending == device.frame_events == 0
        device.write(device.FRAME_CONFIG, 2, 0x60)
        device.advance(8000)
        assert irq.pending == device.frame_events == 0
        device.write(device.CONTROL, 2, 1)
        device.advance(8)
        assert device.frame_events == int(offline)
        assert irq.pending == (2 if offline else 0)
        if not offline:
            with pytest.raises(Trap, match='offline profile'):
                device.read(device.FRAME_STATUS, 2)
            with pytest.raises(Trap, match='offline profile'):
                arm(device, 9)


def test_status_reads_consume_only_their_cause_and_do_not_create_elapsed_time():
    irq = InterruptController()
    device = FrameTimer(irq, offline=True)
    enable(device)
    arm(device, 0)
    device.advance(8)
    assert irq.pending == 3 and device.expirations == 1
    assert device.read(device.FRAME_STATUS, 2) == 1
    assert irq.pending == 1
    assert device.read(device.FRAME_STATUS, 2) == 0x8000
    assert device.read(device.TIMER_STATUS, 2) == 8
    assert irq.pending == 0
    before = device.snapshot()
    for _ in range(20):
        assert device.read(device.TIMER_STATUS, 2) == 0x8000
        assert device.read(device.FRAME_STATUS, 2) == 0x8000
    assert device.snapshot() == before
    device.advance(8)
    assert device.read(device.FRAME_STATUS, 2) == 1
    assert device.read(device.TIMER_STATUS, 2) == 0x8000


def test_native_command_publication_bit_does_not_stop_the_frame_clock():
    device = FrameTimer(offline=True)
    enable(device)
    device.write(device.CONTROL, 2, 0)  # Original copied 5AC8 publishes a command.
    arm(device, 9)
    device.advance(79)
    assert device.remaining == 0 and device.expirations == 0
    device.advance(1)
    assert device.expirations == 1 and device.read(device.TIMER_STATUS, 2) == 9
    assert device.frame_events == 10


def test_countdown_is_25_bits_committed_by_high_write_and_disable_is_separate_from_ack():
    device = FrameTimer(offline=True)
    enable(device)
    device.write(device.COUNT_LOW, 2, 0x3456)
    device.advance(8)
    assert device.remaining is None and device.expirations == 0
    device.write(device.COUNT_HIGH, 2, 0x12)
    assert device.read(device.COUNT_LOW, 2) == 0x3456
    assert device.read(device.COUNT_HIGH, 2) == 0x12
    arm(device, 0)
    device.advance(8)
    arm(device, 100)
    device.write(device.COUNT_LOW, 2, 0)
    device.write(device.COUNT_HIGH, 2, 0x8000)
    assert device.remaining is None
    assert device.read(device.TIMER_STATUS, 2) == 8  # Reprogram/disable does not discard expiry.
    device.advance(8000)
    assert device.expirations == 1


def test_bulk_and_split_advancement_coalesce_status_without_losing_countdown_time():
    bulk, split = FrameTimer(offline=True), FrameTimer(offline=True)
    for device in (bulk, split):
        enable(device)
        arm(device, 9)
    bulk.advance(803)
    for _ in range(803):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.frame_events == 100 and bulk.expirations == 1
    assert bulk.read(bulk.FRAME_STATUS, 2) == 1
    assert bulk.read(bulk.FRAME_STATUS, 2) == 0x8000


def test_frame_period_uses_the_same_configured_dsp_phase_domain():
    clock = DspControl(offline=True, phase_ticks=3)
    device = FrameTimer(offline=True, clock=clock)
    enable(device)
    for ticks in (23, 1, 24, 100):
        clock.advance(ticks)
        device.advance(ticks)
        frames = clock.read(clock.FRAME_COUNTER_LOW, 2)
        assert device.frame_events == frames
    assert device.frame_ticks == 24


@pytest.mark.parametrize('address,width,value', [
    (FrameTimer.CONTROL, 2, 4), (FrameTimer.FRAME_CONFIG, 2, 1),
    (FrameTimer.COUNT_HIGH, 2, 0x200), (FrameTimer.COUNT_HIGH, 2, 0x8001),
    (FrameTimer.FRAME_STATUS, 2, 1), (FrameTimer.COUNT_LOW, 4, 0),
    (FrameTimer.COUNT_LOW + 1, 1, 0), (0x06006024, 2, 0),
])
def test_unknown_register_encodings_and_widths_remain_explicit(address, width, value):
    device = FrameTimer(offline=True)
    with pytest.raises(Trap):
        device.write(address, width, value)


def test_native_programmer_consumes_queue_dirty_flag_and_programs_real_countdown(firmware):
    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks='python')
    machine.memory.map(MemoryRegion(0, 0x10000, 'native copied timer code', 'rwx', 0))
    # The real scatter region maps this exact original code into low memory.
    machine.write(0, raw[0x507188:0x517188])
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'timer queue RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'test stack/return', 'rwx', 0))
    device = FrameTimer(offline=True)
    enable(device)
    machine.map_device(0x06006000, 0x1000, device, 'frame countdown')
    queue, head = 0x0309330C, 0x030008DC
    machine.write(queue + 2, b'\x01')
    machine.write(queue + 4, head.to_bytes(4, 'little'))
    machine.write(head + 4, (10).to_bytes(4, 'little'))

    def call():
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, 0x00100001)
        machine.cpu.branch(0xBA6F)
        machine.stop_at = 0x00100000
        assert machine.run(1, quantum=200) == 'stop_at'

    # Use an observer only to stop at return, without replacing native code.
    from unicorn import UC_HOOK_CODE
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'stop_at')
        uc.emu_stop()
    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    code_before = machine.read(0xBA6E, 0x58)
    call()
    assert machine.read(queue + 2, 1) == b'\x00'
    assert machine.u32(head + 4) == machine.u32(queue + 0x14) == device.remaining == 9
    device.advance(24)
    call()  # Clean queue takes original remaining-counter read branch.
    assert machine.u32(queue + 0x14) == device.remaining == 6
    machine.write(queue + 2, b'\x01')
    machine.write(queue + 4, bytes(4))
    call()  # Native no-head branch disables the countdown.
    assert device.remaining is None and device.read(device.COUNT_HIGH, 2) == 0x8000
    assert machine.u32(queue + 0x14) == 0x1FFFFFF
    assert machine.read(0xBA6E, 0x58) == code_before == raw[0x512BF6:0x512C4E]


@pytest.mark.parametrize('frames', [
    0, 12, 13, 25, 26, 50, 51, 1325, 1326, PACKED_FRAME_PERIOD - 1,
    PACKED_FRAME_PERIOD, PACKED_FRAME_PERIOD + 1, PACKED_FRAME_PERIOD + 1326,
    2 * PACKED_FRAME_PERIOD, 1 << 32,
])
@pytest.mark.parametrize('entry', [0x55A2, 0x56E2])
def test_native_packed_frame_reader_reconstructs_the_wrapped_count(firmware, frames, entry):
    from unicorn import UC_HOOK_CODE
    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks='python')
    machine.memory.map(MemoryRegion(0, 0x10000, 'native copied frame code', 'rwx', 0))
    machine.write(0, raw[0x507188:0x517188])
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'frame output RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'test stack/return', 'rwx', 0))
    dsp = DspControl(offline=True, context=lambda: dict(
        pc=machine.cpu.reg(15), state='Thumb' if machine.cpu.cpsr & 32 else 'ARM'))
    dsp.advance(frames * 8)
    machine.map_device(0x06006000, 0x1000, dsp, 'frame components')

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'returned')
        uc.emu_stop()
    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    output = 0x03070000
    machine.cpu.set_reg(0, output)
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(entry | 1)
    assert machine.run(1, quantum=200) == 'returned'
    result = machine.read(output, 12)
    packed_frames = frames % PACKED_FRAME_PERIOD
    if entry == 0x55A2:
        assert int.from_bytes(result[:4], 'little') == packed_frames
        assert result[4] == frames % 51 and result[5] == frames % 26
        assert int.from_bytes(result[6:8], 'little') == packed_frames // 1326
        assert result[8] == frames % 26  # Explicit same-whole-frame phase policy.
    else:
        assert int.from_bytes(result[:2], 'little') == packed_frames // 1326
        assert result[2:4] == bytes((frames % 26, frames % 51))
        assert result[4:] == bytes(8)
        assert machine.read(0x56E2, 0x3A) == raw[0x50C86A:0x50C8A4]
    assert machine.read(0x55A2, 0x8A) == raw[0x50C72A:0x50C7B4]


def test_frame_components_reject_unknown_consumers_writes_and_widths_after_rollover():
    context = dict(pc=0x6242, state='Thumb')
    dsp = DspControl(offline=True, context=lambda: context)
    dsp.advance((PACKED_FRAME_PERIOD + 1326) * 8)
    assert dsp.read(dsp.FRAME_T1, 2) == 1
    context['pc'] = 0xDEAD
    with pytest.raises(Trap, match='unverified consumer'):
        dsp.read(dsp.FRAME_T1, 2)
    context.update(pc=0x6242, state='ARM')
    with pytest.raises(Trap, match='unverified consumer'):
        dsp.read(dsp.FRAME_T1, 2)
    context['state'] = 'Thumb'
    for address in (dsp.FRAME_T1, dsp.FRAME_T2, dsp.FRAME_T3):
        with pytest.raises(Trap, match='read-only'):
            dsp.write(address, 2, 0)
        with pytest.raises(Trap, match='unsupported register/width'):
            dsp.read(address, 4)
        with pytest.raises(Trap, match='offline profile'):
            DspControl().read(address, 2)


def test_external_delayed_mailbox_timeout_wakes_native_timer_task_and_callback(firmware, tmp_path):
    from ot715.machine import OT715Machine
    machine = OT715Machine(firmware, output_dir=tmp_path)
    # Explicit delayed-device fault: the normal A1 response now cancels this
    # native timeout. Delay the actual mailbox completion beyond that timer,
    # preserving the original IRQ, task wakeup, callback and loop store.
    machine.dsp_mailbox.reply_ticks = 200
    callbacks = []

    def callback(uc, address, size, data):
        callbacks.append(address)  # Observe; the real STR sets the loop word.

    def completed(uc, address, size, data):
        machine.pending = ('stop', 'native_timer_callback_completed')
        uc.emu_stop()

    machine._code_hook(callback, 0x03C25346)
    machine._code_hook(completed, 0x03C253B8)
    try:
        assert machine.run(6000) == 'native_timer_callback_completed'
        assert callbacks == [0x03C25346]
        assert machine.u32(0x03084DEC) == 1
        assert machine.frame_timer.arms >= 1 and machine.frame_timer.expirations >= 1
        assert 'MILESTONE_FIRST_TIMER_IRQ' in machine.milestones
        assert 'MILESTONE_SCHEDULER_RUNNING' in machine.milestones
        raw = firmware.read_bytes()
        assert machine.read(0xBA6E, 0x58) == raw[0x512BF6:0x512C4E]
        assert_virtual_nor_views(machine)
    finally:
        machine.flash_bus.close()
        machine.factory_fallback.close()
