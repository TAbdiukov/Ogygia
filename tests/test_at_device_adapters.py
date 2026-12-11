"""Model-owned AT routing keeps real availability and guest UART ownership."""
from types import SimpleNamespace

import pytest

from ot715.async_serial import AsyncSerialPort
from ot715.at_interface import WiredATPort
from w5200.at_interface import NativeATPort


def wired_machine(*, cable=True, compatibility=True, guards=True):
    uart=AsyncSerialPort(offline=True,base=0x0600A000)
    uart.write(uart.DIVISOR_LOW,1,0x29)
    uart.write(uart.DIVISOR_HIGH,1,0)
    uart.write(uart.LINE_CONTROL,1,0x70)
    uart.write(uart.CONTROL,1,0x79)
    return SimpleNamespace(profile=SimpleNamespace(serial_cable=cable,
                           factory_resource_fallback=compatibility),
                           factory_fallback=SimpleNamespace(active=guards),
                           wired_serial=uart,async_serial=AsyncSerialPort(offline=True))


def test_wired_channel_only_routes_uart0_preserving_fifo_timing_and_irq():
    machine=wired_machine();port=WiredATPort(machine);uart=machine.wired_serial
    before=machine.async_serial.snapshot()
    assert port.unavailable_reason() is None
    assert port.receive(b'A')==1 and port.receive(b'T\r\n\xff')==4
    assert bytes(uart.rx_wire)==b'AT\r\n\xff' and not uart.rx
    due=uart.rx_due
    port.clear_host_input();port.reset_host_buffers()
    assert bytes(uart.rx_wire)==b'AT\r\n\xff' and uart.rx_due==due
    uart.advance(20)
    assert bytes(uart.read(uart.DATA,1) for _ in range(5))==b'AT\r\n\xff'
    uart.write(uart.DATA,1,0xff);uart.advance(20)
    assert port.drain_tx(1)==b'\xff'
    assert machine.async_serial.snapshot()==before


def test_missing_cable_has_actionable_reset_preparation_without_hotplug():
    machine=wired_machine(cable=False);port=WiredATPort(machine)
    before=machine.wired_serial.snapshot()
    assert port.unavailable_reason() == 'Virtual cable disconnected.'
    assert port.preparation_action()=='attach_at_cable_requested'
    assert port.preparation_label()=='Attach cable and reboot'
    assert port.receive(b'AT\r')==0
    assert machine.profile.serial_cable is False and machine.wired_serial.snapshot()==before


def test_wired_channel_explains_native_power_off_without_accepting_uart_bytes():
    machine = wired_machine()
    machine.dsp_mailbox = SimpleNamespace(guard=SimpleNamespace(
        shutdown=SimpleNamespace(powered_off=True)))
    port = WiredATPort(machine)
    before = machine.wired_serial.snapshot()
    assert port.unavailable_reason() == 'Phone is off. Reboot the phone to use Wired AT.'
    assert port.receive(b'AT\r') == 0
    assert machine.wired_serial.snapshot() == before
    machine.dsp_mailbox.guard.shutdown.powered_off = False
    assert port.unavailable_reason() is None


def test_wired_guard_failures_never_attach_or_accept_input():
    for compatibility,guards in ((False,True),(True,False)):
        machine=wired_machine(cable=False,compatibility=compatibility,guards=guards)
        port=WiredATPort(machine)
        assert 'requires' in port.unavailable_reason()
        assert port.preparation_action() is None
        assert port.receive(b'AT\r')==0 and not machine.wired_serial.rx_wire


@pytest.mark.parametrize('compatibility,guards', [(True, True), (False, True), (True, False)])
def test_attached_cable_can_detach_without_changing_running_uart_or_requiring_guards(
        compatibility, guards):
    machine = wired_machine(compatibility=compatibility, guards=guards)
    port = WiredATPort(machine)
    before = machine.wired_serial.snapshot()
    profile = machine.profile
    assert port.preparation_action() == 'detach_at_cable_requested'
    assert port.preparation_label() == 'Detach cable and reboot'
    assert machine.profile is profile and profile.serial_cable is True
    assert machine.wired_serial.snapshot() == before
    machine.factory_fallback = None
    assert port.preparation_action() == 'detach_at_cable_requested'


def test_native_adapter_preserves_stream_bytes_and_script_exclusivity():
    calls=[]
    transport=SimpleNamespace(script_busy=False,receive=lambda data:calls.append(data) or len(data),
                 drain_tx=lambda maximum:b'\x00\xffnative'[:maximum],
                 clear_host_input=lambda:calls.append('clear'),
                 reset_host_buffers=lambda:calls.append('reset'))
    machine=SimpleNamespace(kernel=None,at=transport);port=NativeATPort(machine)
    assert port.unavailable_reason() is None
    assert port.receive(b'AT\r\n\x00\xff')==6 and calls==[b'AT\r\n\x00\xff']
    assert port.drain_tx(2)==b'\x00\xff'
    transport.script_busy=True
    assert 'script' in port.unavailable_reason() and port.receive(b'ATI\r')==0
    transport.script_busy=False;machine.kernel=object()
    assert 'original firmware RTOS' in port.unavailable_reason() and port.receive(b'AT\r')==0
    port.clear_host_input();port.reset_host_buffers()
    assert calls[-2:]==['clear','reset']
