"""Causal service for the original command publisher; no DSP reply fabrication."""
import pytest

from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


def configured(*, offline=True):
    irq = InterruptController()
    device = FrameTimer(irq, offline=offline)
    device.write(device.FRAME_CONFIG, 2, 0x60)
    device.write(device.CONTROL, 2, 1)
    return device, irq


def test_control_clear_requests_delayed_service_without_clock_or_read_side_effects():
    device, irq = configured()
    device.write(device.CONTROL, 2, 0)
    assert device.command_service and not device.command_pending
    before = device.snapshot()
    for _ in range(10):
        assert device.read(device.TIMER_STATUS, 2) == 0x8000
    assert device.snapshot() == before and irq.pending == 0
    device.advance(7)
    assert irq.pending == 0
    device.advance(1)
    assert irq.pending == 3 and device.command_events == 1
    assert device.read(device.FRAME_STATUS, 2) == 1 and irq.pending == 1
    assert device.read(device.TIMER_STATUS, 2) == 1 and irq.pending == 0
    assert device.read(device.TIMER_STATUS, 2) == 0x8000
    device.advance(8)
    assert device.command_events == 2 and device.frame_events == 2
    assert device.read(device.TIMER_STATUS, 2) == 1


@pytest.mark.parametrize('initial', [0, 1, 2, 3])
def test_initial_configuration_without_publication_does_not_create_service(initial):
    device = FrameTimer(offline=True)
    device.write(device.FRAME_CONFIG, 2, 0x60)
    device.write(device.CONTROL, 2, initial)
    device.advance(800)
    assert device.frame_events == 100
    assert device.command_events == 0 and not device.command_service
    assert device.read(device.TIMER_STATUS, 2) == 0x8000


def test_countdown_and_command_causes_coalesce_without_overwriting_each_other():
    device, irq = configured()
    device.write(device.COUNT_LOW, 2, 0)
    device.write(device.COUNT_HIGH, 2, 0)
    device.write(device.CONTROL, 2, 0)
    device.advance(8)
    assert device.command_pending and device.timer_pending and irq.pending == 3
    device.write(device.COUNT_LOW, 2, 0)
    device.write(device.COUNT_HIGH, 2, 0x8000)
    device.write(device.CONTROL, 2, 1)
    assert not device.command_service and device.command_pending and device.timer_pending
    assert device.read(device.TIMER_STATUS, 2) == 9
    assert irq.pending == 2 and not device.command_pending and not device.timer_pending
    device.advance(800)
    assert device.command_events == 1 and device.expirations == 1
    assert device.read(device.TIMER_STATUS, 2) == 0x8000


@pytest.mark.parametrize('control', [1, 3])
def test_native_control_set_stops_future_requests_without_erasing_unread_cause(control):
    device, irq = configured()
    device.write(device.CONTROL, 2, 0)
    device.advance(8)
    device.write(device.CONTROL, 2, control)
    device.advance(800)
    assert device.command_pending and device.command_events == 1 and irq.pending == 3
    assert device.read(device.TIMER_STATUS, 2) == 1
    device.write(device.CONTROL, 2, control & ~1)
    device.advance(8)
    assert device.read(device.TIMER_STATUS, 2) == 1 and device.command_events == 2


def test_command_service_is_quiet_without_clock_configuration_or_offline_policy():
    strict, irq = configured(offline=False)
    strict.write(strict.CONTROL, 2, 0)
    strict.advance(800)
    assert irq.pending == strict.command_events == 0
    with pytest.raises(Trap, match='offline profile'):
        strict.read(strict.TIMER_STATUS, 2)
    device = FrameTimer(offline=True)
    device.write(device.CONTROL, 2, 1)
    device.write(device.CONTROL, 2, 0)
    device.advance(800)
    assert device.command_events == 0 and not device.command_pending
    device.write(device.FRAME_CONFIG, 2, 0x60)
    device.advance(8)
    assert device.read(device.TIMER_STATUS, 2) == 1


def test_split_and_bulk_advancement_produce_identical_command_and_timer_state():
    bulk, _ = configured()
    split, _ = configured()
    for device in (bulk, split):
        device.write(device.CONTROL, 2, 0)
        device.write(device.COUNT_LOW, 2, 9)
        device.write(device.COUNT_HIGH, 2, 0)
    bulk.advance(803)
    for _ in range(803):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.command_events == 100 and bulk.expirations == 1
    assert bulk.read(bulk.TIMER_STATUS, 2) == split.read(split.TIMER_STATUS, 2) == 9


@pytest.mark.parametrize('initial', [1, 3])
def test_external_native_publication_and_completion_stores_control_service(firmware, tmp_path, initial):
    from ot715.machine import OT715Machine

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          stop_at='MILESTONE_OS_BOOTSTRAP')
    try:
        assert machine.run(1000) == 'MILESTONE_OS_BOOTSTRAP'
        raw = firmware.read_bytes()
        assert machine.read(0x5AC0, 0x18) == raw[0x50CC48:0x50CC60]
        device = machine.frame_timer
        device.write(device.FRAME_CONFIG, 2, 0x60)
        device.write(device.CONTROL, 2, initial)
        machine.write(0x0308090C, b'\x00')

        def checkpoint(uc, address, size, data):
            machine.pending = ('stop', 'native_control_store_completed')
            uc.emu_stop()

        machine._code_hook(checkpoint, 0x5AD4)
        machine._code_hook(checkpoint, 0x62EA)
        machine.cpu.branch(0x5AC1)
        assert machine.run(1, quantum=100) == 'native_control_store_completed'
        assert device.control == initial & ~1
        assert device.command_service and not device.command_pending
        assert machine.read(0x0308090C, 1) == b'\x04'
        device.advance(8)
        assert device.command_pending and device.read(device.TIMER_STATUS, 2) == 1
        machine.cpu.branch(0x62DD)
        assert machine.run(1, quantum=100) == 'native_control_store_completed'
        assert device.control == initial and not device.command_service
        device.advance(8)
        assert device.read(device.TIMER_STATUS, 2) == 0x8000
        assert_virtual_nor_views(machine)
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()
