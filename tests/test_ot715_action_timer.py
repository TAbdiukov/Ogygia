"""Original action-queue instructions through the OT-only countdown bus."""
import struct

import pytest

from ot715.machine import OT715Machine
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks
from test_ot715_factory_resources import firmware  # noqa: F401


COPY_OFFSET = 0x507188
RETURN = 0x00100000
OUTPUT = RETURN + 0x100
STACK = RETURN + 0xF00
QUEUE = 0x0308503C
RECORD = 0x03084E00 + 8 * 12
DIRTY = 0x0308504C
MODE = 0x03085044


@pytest.fixture(params=['python', 'native'])
def action_machine(request, firmware, tmp_path):
    if request.param == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    events = []

    def trace(category, event, **fields):
        if category == 'mmio' and event == 'access':
            events.append(fields)

    machine = OT715Machine(firmware, native_hooks=request.param,
                          output_dir=tmp_path, trace=trace)
    machine._remap_low_ram()
    raw = machine.firmware.data
    machine.write(0, raw[COPY_OFFSET:COPY_OFFSET + 0x60000])
    machine.memory.map(MemoryRegion(RETURN, 0x1000, 'action test caller', 'rwx', 0))
    machine.frame_timer.write(machine.frame_timer.FRAME_CONFIG, 2, 0x60)
    machine.frame_timer.write(machine.frame_timer.CONTROL, 2, 1)
    # The original programmer preserves all other bits of this register.
    # Explicit fixture state is not a fabricated timer-completion value.
    machine.devices.write(0x0600604C, 2, 0)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original action routine returned')
        uc.emu_stop()

    hook = machine._code_hook(returned, RETURN)

    def call(entry, *arguments):
        machine.pending = None
        machine.cpu.set_reg(13, STACK)
        machine.cpu.set_reg(14, RETURN | 1)
        for register, value in enumerate(arguments):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(entry | 1)
        # No device time advances during these bounded native calls. The
        # test explicitly advances only the programmed hardware countdown.
        machine.cpu.run(3000)
        assert machine.pending == ('stop', 'original action routine returned')
        assert machine.cpu.reg(13) == STACK
        assert machine.irq.gate_depth == 0
        return machine.cpu.reg(0)

    machine.action_test_call = call
    machine.action_test_events = events
    yield machine
    machine.uc.hook_del(hook)
    machine.flash_bus.close()


def seed_action(machine, delay, mode=2):
    # Same native queue layout as the pending boot action8: one active record,
    # no successor, normal (zero) per-record mode, absolute target145.
    machine.write(QUEUE, bytes(16))
    machine.write(QUEUE + 4, b'\x08\x01')
    machine.write(RECORD, struct.pack('<BBBBII', 1, 0xFF, 0, 0, 145, delay))
    machine.write(DIRTY, b'\x01\x00')
    machine.write(MODE, struct.pack('<H', mode))
    machine.action_test_events.clear()


def assert_original(machine):
    raw = machine.firmware.data
    for start, end in ((0x8622, 0x8716), (0x8716, 0x8894),
                       (0x2EC88, 0x2ECA8)):
        assert machine.read(start, end - start) == raw[COPY_OFFSET + start:COPY_OFFSET + end]
    assert bytes(machine.flash.data) == raw


@pytest.mark.parametrize('mode,programmed', [(1, 3), (2, 2)])
def test_external_original_programmer_and_stable_counter_reader(action_machine, mode, programmed):
    machine = action_machine
    device = machine.frame_timer
    seed_action(machine, 3, mode)
    machine.action_test_call(0x8716)
    stores = [(row['address'], row['width'], row['value'])
              for row in machine.action_test_events
              if row['operation'] == 'write' and row['address'] in
              (device.ACTION_COUNT_LOW, device.ACTION_COUNT_HIGH)]
    assert stores == [(device.ACTION_COUNT_LOW, 2, programmed),
                      (device.ACTION_COUNT_HIGH, 2, 0)]
    assert machine.u32(RECORD + 8) == programmed
    assert machine.read(DIRTY, 2) == b'\x00\x00'
    device.advance(device.frame_ticks)
    assert machine.action_test_call(0x87DE, OUTPUT) == 1
    assert machine.u32(OUTPUT) == programmed - 1
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    device.advance(programmed * device.frame_ticks)
    assert device.read(device.TIMER_STATUS, 2) == 4
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    assert_original(machine)


def test_external_original_reader_reconstructs_upper_two_counter_bits(action_machine):
    machine = action_machine
    device = machine.frame_timer
    seed_action(machine, 0x30002, mode=1)
    machine.action_test_call(0x8716)
    assert device.read(device.ACTION_COUNT_HIGH, 2) == 3
    device.advance(2 * device.frame_ticks)
    assert machine.action_test_call(0x87DE, OUTPUT) == 1
    assert machine.u32(OUTPUT) == 0x30000
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    assert_original(machine)


def test_external_original_expiry_collects_action8_and_disables_empty_queue(action_machine):
    machine = action_machine
    device = machine.frame_timer
    seed_action(machine, 3)
    machine.action_test_call(0x8716)
    device.advance(3 * device.frame_ticks)
    assert device.read(device.TIMER_STATUS, 2) == 4
    machine.write(OUTPUT, b'\xa5' * 16)
    # 61FA calls this exact unmodified collector after observing status.bit2.
    # It emits the due action index; no host supplies the event or callback.
    assert machine.action_test_call(0x8622, OUTPUT, OUTPUT + 8) == 0
    assert machine.read(OUTPUT, 2) == b'\x08\xff'
    assert machine.read(OUTPUT + 8, 1) == b'\x00'
    assert machine.read(QUEUE + 4, 2) == b'\xff\x00'
    assert machine.read(RECORD, 12) == b'\x00\xff\x01\x00' + bytes(8)
    assert device.read(device.ACTION_COUNT_LOW, 2) == 0
    assert device.read(device.ACTION_COUNT_HIGH, 2) == 0x8000
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    assert_original(machine)


def test_external_original_empty_queue_programmer_cancels_unread_action_expiry(action_machine):
    machine, device = action_machine, action_machine.frame_timer
    independent_pending = machine.irq.pending & ~3
    seed_action(machine, 3)
    machine.action_test_call(0x8716)
    device.advance(3 * device.frame_ticks)
    assert device.action_pending and machine.irq.pending == independent_pending | 3
    assert device.read(device.FRAME_STATUS, 2) == 1
    # Isolated native cancelled-queue fixture. No expiry, return, opcode or
    # collector result is supplied by the host. The original no-head branch
    # must write the exact disable before the deferred source-zero read.
    machine.write(QUEUE + 4, b'\xff\x00')
    machine.write(RECORD, b'\x00\xff\x01\x00' + bytes(8))
    machine.write(DIRTY, b'\x01\x00')
    machine.action_test_events.clear()
    machine.action_test_call(0x8716)
    stores = [(row['address'], row['width'], row['value'])
              for row in machine.action_test_events
              if row['operation'] == 'write' and row['address'] in
              (device.ACTION_COUNT_LOW, device.ACTION_COUNT_HIGH)]
    assert stores == [(device.ACTION_COUNT_LOW, 2, 0),
                      (device.ACTION_COUNT_HIGH, 2, 0x8000)]
    assert not device.action_pending and machine.irq.pending == independent_pending
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    assert machine.read(DIRTY, 2) == bytes(2)
    # The native error guard remains real: explicitly collecting an empty
    # queue still returns10002003. Hardware now avoids requesting that call.
    assert machine.action_test_call(0x8622, OUTPUT, OUTPUT + 8) == 0x10002003
    assert_original(machine)


def test_external_original_cancel_and_rearm_does_not_collect_new_action_early(action_machine):
    machine, device = action_machine, action_machine.frame_timer
    raw = machine.firmware.data
    # The original enqueue's critical-section veneers enter ARM low344/360.
    # Bootstrap copies this low segment from file200000, separately from the
    # action code's507188 scatter region. Supply its real bytes and an explicit
    # isolated caller's scheduling-deferral word, without initializing an RTOS.
    machine.write(0x344, raw[0x200344:0x2003B8])
    machine.write(0x25D8, bytes((1, 0, 0, 0)))
    # Exact inactive record layout from original879A. Remaining test state is
    # the same explicit queue fixture as the existing action8 programmer test.
    machine.write(0x03084E00, (bytes((0, 255, 1, 0)) + bytes(8)) * 48)
    seed_action(machine, 3)
    machine.write(QUEUE + 12, (142).to_bytes(4, 'little'))
    machine.action_test_call(0x8716)
    assert device.action_remaining == 2
    device.advance(3 * device.frame_ticks)
    assert device.action_pending and device.action_remaining is None
    # The current native frame is explicit fixture data; device reads do not
    # produce it or advance time. No source-zero status has been consumed.
    machine.write(QUEUE + 12, (145).to_bytes(4, 'little'))
    assert machine.action_test_call(0x8596) == 0  # Original cancel-all.
    assert machine.read(QUEUE + 4, 2) == bytes((255, 0))
    assert device.action_pending  # Cancellation alone has not programmed HW.
    assert machine.action_test_call(0x81FC, 0, 148, 0) == 0
    assert machine.read(QUEUE + 4, 2) == bytes((0, 1))
    assert machine.u32(0x03084E08) == 3
    machine.action_test_call(0x8716)  # Original dirty-queue hardware commit.
    assert device.action_remaining == 2 and not device.action_pending
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    # An old bit2 here makes original8622 force the replacement head's delay
    # to zero and remove it prematurely. Retain it until its own third frame.
    device.advance(2 * device.frame_ticks)
    assert device.action_remaining == 0
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    assert machine.read(QUEUE + 4, 2) == bytes((0, 1))
    assert machine.u32(0x03084E08) == 2
    device.advance(device.frame_ticks)
    assert device.read(device.TIMER_STATUS, 2) == 4
    assert machine.action_test_call(0x8622, OUTPUT, OUTPUT + 8) == 0
    assert machine.read(OUTPUT, 2) == bytes((0, 255))
    assert machine.read(QUEUE + 4, 2) == bytes((255, 0))
    assert device.action_remaining is None and not device.action_pending
    assert device.action_arms == device.action_expirations == 2
    for start, end in ((0x81FC, 0x8396), (0x8596, 0x85FC)):
        assert machine.read(start, end - start) == raw[COPY_OFFSET + start:COPY_OFFSET + end]
    assert machine.read(0x344, 0x74) == raw[0x200344:0x2003B8]
    assert_original(machine)
