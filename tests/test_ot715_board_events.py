"""Causal ADC-ready event and original source3 board-status/callback path."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.board_events import BoardEvents
from ot715.interrupts import InterruptController
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.serial import BoardControlEndpoint
from phoneemu.errors import Trap
from test_ot715_adc_channel6 import call_original
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


def device():
    irq = InterruptController()
    events = BoardEvents(irq=irq, enabled=True)
    endpoint = BoardControlEndpoint(adc_samples={6: 1023}, adc_irq=events.set_adc_line)
    return endpoint, events, irq


def test_conversion_completion_latches_only_source3_after_its_delay():
    endpoint, events, irq = device()
    endpoint.exchange(b'\xcc\0')
    endpoint.exchange(b'\xce\x36')
    endpoint.advance(1)
    for _ in range(20):
        assert endpoint.exchange(b'\xea\0') == b'\0\0'
        assert events.read(events.STATUS, 2) == 0x8000
    assert irq.pending == events.events == 0
    endpoint.advance(1)
    assert events.events == 1
    assert irq.pending == 1 << 3
    assert irq.irq_pending == 0  # Controller mask is independent of the cause.
    irq.write(0x06002890, 2, 1 << 3)
    assert irq.irq_pending == 1 << 3
    assert endpoint.exchange(b'\xea\0') == b'\0\1'
    assert events.read(events.STATUS, 2) == 1
    assert irq.pending == 0
    for _ in range(3):
        endpoint.advance(100)
        assert endpoint.exchange(b'\xea\0') == b'\0\1'
        assert events.read(events.STATUS, 2) == 0x8000
    assert endpoint.adc_interrupt_pending is True
    assert endpoint.exchange(b'\xa8\0\0') == b'\0\3\xff'
    assert endpoint.adc_ready is True
    assert endpoint.adc_interrupt_pending is False
    assert events.adc_line is False
    assert events.events == events.acknowledgements == 1


@pytest.mark.parametrize('mask', [None, 1, 0xFF])
def test_unknown_or_masked_cc_suppresses_event_until_explicit_unmask(mask):
    endpoint, events, irq = device()
    if mask is not None: endpoint.exchange(bytes((0xCC, mask)))
    endpoint.exchange(b'\xce\x36')
    endpoint.advance(2)
    assert endpoint.adc_ready and endpoint.adc_interrupt_pending
    assert not irq.pending and not events.events
    endpoint.exchange(b'\xcc\0')
    assert irq.pending == 1 << 3
    assert events.events == 1
    endpoint.exchange(b'\xcc\0')
    assert events.events == 1


def test_masked_synchronous_boot_result_cannot_reappear_as_a_late_irq():
    endpoint, events, irq = device()
    endpoint.exchange(b'\xcc\xff')
    endpoint.exchange(b'\xce\x36')
    endpoint.advance(20)
    assert endpoint.exchange(b'\xea\0') == b'\0\1'
    assert endpoint.exchange(b'\xa8\0\0') == b'\0\3\xff'
    endpoint.exchange(b'\xcc\0')
    assert irq.pending == events.pending == events.events == 0
    assert endpoint.adc_ready  # Status and interrupt cause are distinct.


def test_cc_mask_does_not_discard_an_already_latched_soc_event():
    endpoint, events, irq = device()
    endpoint.exchange(b'\xcc\0')
    endpoint.exchange(b'\xce\x36')
    endpoint.advance(2)
    endpoint.exchange(b'\xcc\1')
    assert events.adc_line is False
    assert irq.pending == 1 << 3
    assert events.read(events.STATUS, 2) == 1
    assert not irq.pending
    endpoint.exchange(b'\xa8\0\0')
    endpoint.exchange(b'\xcc\0')
    assert not irq.pending


def test_each_consumed_conversion_can_create_one_new_event():
    endpoint, events, irq = device()
    endpoint.exchange(b'\xcc\0')
    for count in (1, 2):
        endpoint.exchange(b'\xce\x36')
        endpoint.advance(2)
        assert events.events == count
        assert events.read(events.STATUS, 2) == 1
        endpoint.exchange(b'\xa8\0\0')
        assert irq.pending == 0


def test_event_acknowledgement_preserves_other_interrupt_sources():
    endpoint, events, irq = device()
    irq.set_line(7, True)
    endpoint.exchange(b'\xcc\0')
    endpoint.exchange(b'\xce\x36')
    endpoint.advance(2)
    assert irq.pending == (1 << 3) | (1 << 7)
    assert events.read(events.STATUS, 2) == 1
    assert irq.pending == 1 << 7


@pytest.mark.parametrize('address,width', [(0x06004018, 1), (0x06004018, 4),
                                        (0x06004019, 1), (0x0600401A, 2)])
def test_unestablished_status_accesses_stop_without_acknowledging(address, width):
    endpoint, events, irq = device()
    events.set_adc_line(True)
    with pytest.raises(Trap, match='unsupported read'): events.read(address, width)
    with pytest.raises(Trap, match='write is not established'): events.write(address, width, 1)
    assert irq.pending == 1 << 3
    assert events.acknowledgements == 0


def test_strict_profile_has_no_board_status_or_event():
    events = BoardEvents()
    with pytest.raises(Trap, match='explicit compatibility'): events.read(events.STATUS, 2)
    with pytest.raises(Trap, match='explicit compatibility'): events.set_adc_line(True)
    assert events.events == events.pending == 0


@pytest.mark.parametrize('backend', ['python', 'native'])
def test_original_registered_source3_handler_reads_ea_and_worker_calls_native_adc_callback(
        firmware, tmp_path, backend):
    machine = OT715Machine(firmware, native_hooks=backend, output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    hooks = []
    try:
        def initialized(uc, address, size, data):
            machine.pending = ('stop', 'original board initialized')
            uc.emu_stop()
        hook = machine._code_hook(initialized, 0x03C258F8)
        try: assert machine.run(3000, quantum=1000) == 'original board initialized'
        finally: machine.uc.hook_del(hook)

        # Run the original registration, including its literal-to-table stores
        # and real mask/unmask helpers. Source7 must keep its different handler.
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
        call_original(machine, 0x6414)
        assert machine.u32(0x4192C + 4 * 3) == 0x612D
        assert machine.u32(0x4192C + 4 * 7) == 0x6107
        assert not machine.irq.mask & (1 << 3)
        assert machine.board_events.events == 0  # Boot polling stayed masked.
        call_original(machine, 0x03C1B57A, 0xFF, 1)
        assert machine.serial.endpoint.registers[0x0C] == (1, 0)

        # Request/message are fixture inputs. The original queue owns its ADC
        # descriptor; the callback owns the sample/selector/event stores.
        request, message = 0x030842E4, 0x0300B168
        machine.write(request, bytes(28))
        machine.w32(request + 4, 0xA0)
        machine.w32(request + 16, message)
        machine.write(request + 20, b'\10')
        machine.write(message, b'\xA5' * 24)
        machine.w32(message + 12, 0x1985)
        machine.write(message + 20, b'\1\0')
        machine.write(0x0307FEF4, bytes(12))
        machine.w32(0x0307FEF8, request)
        machine.write(0x0307FEFE, b'\10')
        machine.write(0x0307DFA3, b'\xce\x20')
        machine.serial.endpoint.exchange(b'\xce\x20')
        assert call_original(machine, 0x03C1B64A, 6, 0x03C08BCF) == 0
        machine.serial.advance(2)
        assert machine.irq.pending & (1 << 3)

        queued = []

        def deferred_work(uc, address, size, data):
            # Isolated fixture has no running scheduler: capture the original
            # work publication and execute that exact worker below.
            queued.append((machine.cpu.reg(0), machine.cpu.reg(1)))
            machine.cpu.return_call(0)

        hooks.append(machine._code_hook(deferred_work, 0x03C3D2C0))
        call_original(machine, machine.u32(0x4192C + 4 * 3))
        assert queued == [(0x03C1B759, 1)]
        assert machine.board_events.events == machine.board_events.acknowledgements == 1
        assert not machine.irq.pending & (1 << 3)

        def callback_send(uc, address, size, data):
            machine.pending = ('stop', 'original ADC callback event ready')
            uc.emu_stop()

        hooks.append(machine._code_hook(callback_send, 0x03C38B54))
        machine.cpu.set_reg(13, 0x03002000)
        machine.cpu.set_reg(14, 0x03001001)
        machine.cpu.set_reg(0, queued[0][1])
        machine.cpu.branch(queued[0][0])
        assert machine.run(200, quantum=64) == 'original ADC callback event ready'
        assert machine.cpu.reg(0) == message
        assert machine.u32(message + 12) == 0x1985
        assert machine.read(message + 16, 4) == b'\xff\3\10\xA5'
        assert machine.read(message + 20, 4) == b'\1\0\xA5\xA5'
        assert not machine.serial.endpoint.adc_interrupt_pending
        assert not machine.board_events.adc_line
        assert_virtual_nor_views(machine)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
        machine.factory_fallback.close()
        machine.power_idle.close()
