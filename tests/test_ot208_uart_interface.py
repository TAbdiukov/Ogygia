"""Explicit wires preserve native register widths, byte ownership and errors."""
from types import SimpleNamespace
import socket
from array import array

import pytest

from ot208.uart import UART_BASES, UARTController
from ot208.uart_interface import UART0Interface, UART1Interface, MAX_QUEUED_RX
from phoneemu.errors import Trap


def test_wire_never_interprets_at_and_both_channels_remain_separate():
    m = SimpleNamespace(uarts=UARTController())
    a, b = UART0Interface(m), UART1Interface(m)
    assert a.receive(b'AT\r') == 3
    assert b.receive(b'\0\xff') == 2
    assert bytes(m.uarts.read(UART_BASES[0], 2) for _ in range(3)) == b'AT\r'
    assert a.drain_tx() == b'' and b.drain_tx() == b''
    assert bytes(m.uarts.read(UART_BASES[1], 2) for _ in range(2)) == b'\0\xff'
    for n, payload in enumerate((b'real bytes\r\n', b'\x00\xff')):
        for value in payload:
            m.uarts.write(UART_BASES[n], 2, value)
    assert a.drain_tx(4) == b'real' and a.drain_tx() == b' bytes\r\n'
    assert b.drain_tx() == b'\x00\xff' and a.drain_tx() == b''


def test_rebind_skips_old_output_without_changing_guest_input_or_log():
    m = SimpleNamespace(uarts=UARTController())
    p = m.uarts.channels[0]
    p.tx.extend(b'archived')
    wire = UART0Interface(m)
    assert wire.drain_tx() == b''
    wire.receive(b'accepted')
    before = m.uarts.snapshot()
    wire.clear_host_input(); wire.reset_host_buffers()
    assert m.uarts.snapshot() == before
    p.tx.extend(b'new')
    assert wire.drain_tx() == b'new'


def test_bounded_backpressure_and_unknown_irq_leave_device_unchanged():
    m = SimpleNamespace(uarts=UARTController())
    a = UART0Interface(m)
    assert a.receive(b'x'*(MAX_QUEUED_RX+1)) == MAX_QUEUED_RX
    assert a.receive(b'waiting') == 0
    m.uarts.read(UART_BASES[0], 2)
    assert a.receive(b'xy') == 1
    m.uarts.write(UART_BASES[0]+4, 2, 1)
    before = m.uarts.snapshot()
    with pytest.raises(ValueError, match='interrupt'):
        a.receive(b'unsupported')
    assert m.uarts.snapshot() == before
    with pytest.raises(Trap, match='interrupt cause'):
        m.uarts.read(UART_BASES[0]+8, 2)


def test_nonbyte_memoryview_counts_wire_bytes_and_respects_remaining_capacity():
    m = SimpleNamespace(uarts=UARTController())
    wire = UART0Interface(m)
    source = memoryview(array('H', [0x1234, 0x5678]))
    assert wire.receive(source) == source.nbytes
    assert bytes(m.uarts.channels[0].rx) == bytes(source)
    m.uarts.channels[0].rx.extend(b'x'*(MAX_QUEUED_RX-source.nbytes-1))
    assert wire.receive(source) == 1
    assert len(m.uarts.channels[0].rx) == MAX_QUEUED_RX


@pytest.mark.parametrize('maximum', [True, -1, 16385, 1.5, '10'])
def test_bad_drain_bound_does_not_consume(maximum):
    m = SimpleNamespace(uarts=UARTController())
    a = UART0Interface(m)
    m.uarts.channels[0].tx.extend(b'new')
    with pytest.raises(ValueError):
        a.drain_tx(maximum)
    assert a.drain_tx() == b'new'


def test_absent_controller_is_unavailable():
    a = UART0Interface(SimpleNamespace(uarts=None))
    assert a.unavailable_reason()
    a.reset_host_buffers()
    with pytest.raises(ValueError):
        a.receive(b'x')
    disabled = UART0Interface(SimpleNamespace(uarts=UARTController(), profile=SimpleNamespace(uarts=False)))
    assert disabled.unavailable_reason()


def test_shared_loopback_endpoint_transports_bytes_and_disconnect_keeps_device_input():
    from phoneemu.at_interfaces import ATInterfaceManager
    m = SimpleNamespace(model_id='alcatel-ot208', uarts=UARTController())
    manager = ATInterfaceManager(m)
    try:
        manager.start_requests([('uart0', 'socket', '127.0.0.1', 0)])
        address = manager.state('uart0')['address']
        with socket.create_connection(address, timeout=2) as host:
            manager.poll()
            host.sendall(b'wire bytes')
            for _ in range(100):
                manager.poll()
                if m.uarts.channels[0].rx:
                    break
            assert bytes(m.uarts.channels[0].rx) == b'wire bytes'
            for value in b'native output':
                m.uarts.write(UART_BASES[0], 2, value)
            manager.poll()
            assert host.recv(128) == b'native output'
        manager.poll()
        manager.disable('uart0')
        assert bytes(m.uarts.channels[0].rx) == b'wire bytes'
    finally:
        manager.close()
