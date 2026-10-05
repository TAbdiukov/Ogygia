"""Real localhost transport tests with a bounded, byte-only fake UART."""
import json
import socket
import time
from collections import deque

import pytest

from ot715.host_serial import HostSerialBridge


class ByteUART:
    def __init__(self, capacity=65536):
        self.capacity = capacity
        self.received = bytearray()
        self.tx = deque()

    def receive(self, data):
        count = min(len(data), self.capacity - len(self.received))
        self.received.extend(data[:count])
        return count

    def drain_tx(self, max_bytes):
        return bytes(self.tx.popleft() for _ in range(min(max_bytes, len(self.tx))))


@pytest.fixture
def bridge():
    instance = HostSerialBridge(0)
    try:
        yield instance
    finally:
        instance.close()


def connect(bridge, uart):
    client = socket.create_connection(bridge.address, timeout=1)
    client.setblocking(False)
    spin(bridge, uart, lambda: bridge.connected)
    return client


def spin(bridge, uart, predicate, timeout=2):
    deadline = time.monotonic() + timeout
    while not predicate():
        bridge.poll(uart)
        if time.monotonic() >= deadline:
            pytest.fail(f'transport did not progress: {bridge.snapshot()}')
        time.sleep(0.001)


def read_until(client, bridge, uart, expected):
    output = bytearray()

    def complete():
        try:
            data = client.recv(65536)
        except BlockingIOError:
            return False
        assert data, 'client disconnected unexpectedly'
        output.extend(data)
        return len(output) >= len(expected)

    spin(bridge, uart, complete)
    assert output == expected


def test_exact_bidirectional_bytes_have_no_at_interpretation(bridge):
    uart = ByteUART()
    assert bridge.address[0] == '127.0.0.1'
    with connect(bridge, uart) as client:
        incoming = b'AT\r\n\x00\xff\x80not-a-command'
        client.sendall(incoming)
        spin(bridge, uart, lambda: bytes(uart.received) == incoming)
        # Nothing in the bridge answers AT. Only firmware/UART output returns.
        with pytest.raises(BlockingIOError):
            client.recv(1024)
        output = b'\x00\x01\x80\xffnative-bytes\r\n'
        uart.tx.extend(output)
        read_until(client, bridge, uart, output)
        metadata = bridge.snapshot()
        assert metadata['host_rx_bytes'] == metadata['uart_rx_bytes'] == len(incoming)
        assert metadata['host_tx_bytes'] == metadata['uart_tx_bytes'] == len(output)
        json.dumps(metadata)


def test_absent_client_does_not_remove_firmware_tx(bridge):
    uart = ByteUART()
    uart.tx.extend(b'queued in guest')
    bridge.poll(uart)
    assert bytes(uart.tx) == b'queued in guest'
    with connect(bridge, uart) as client:
        read_until(client, bridge, uart, b'queued in guest')


def test_disconnect_drops_only_unaccepted_host_bytes_and_allows_reconnect(bridge):
    uart = ByteUART(capacity=2)
    client = connect(bridge, uart)
    client.sendall(b'abcdef')
    spin(bridge, uart, lambda: bridge.snapshot()['rx_buffered'] == 4)
    assert uart.received == b'ab'
    bridge.close_client()
    client.close()
    assert uart.received == b'ab'
    assert bridge.snapshot()['discarded_rx_bytes'] == 4
    uart.capacity = 10
    with connect(bridge, uart) as replacement:
        replacement.sendall(b'new')
        spin(bridge, uart, lambda: uart.received == b'abnew')
    assert bridge.snapshot()['connections'] == 2


def test_peer_close_is_observed_and_new_client_can_connect(bridge):
    uart = ByteUART()
    client = connect(bridge, uart)
    client.close()
    spin(bridge, uart, lambda: not bridge.connected)
    with connect(bridge, uart) as replacement:
        replacement.sendall(b'next')
        spin(bridge, uart, lambda: uart.received == b'next')
    assert bridge.snapshot()['disconnects'] == 1


def test_session_reset_keeps_listener_but_discards_transport_commands(bridge):
    old_uart = ByteUART(capacity=0)
    old_client = connect(bridge, old_uart)
    old_client.sendall(b'old command')
    spin(bridge, old_uart, lambda: bridge.snapshot()['rx_buffered'] == 11)
    address = bridge.address
    bridge.close_client()
    old_client.close()
    replacement_uart = ByteUART()
    assert bridge.address == address
    assert bridge.snapshot()['listening']
    with connect(bridge, replacement_uart) as replacement_client:
        replacement_client.sendall(b'new command')
        spin(bridge, replacement_uart,
             lambda: replacement_uart.received == b'new command')
    assert not old_uart.received
    assert bridge.snapshot()['discarded_rx_bytes'] == 11


def test_unsent_transport_tx_is_discarded_but_undrained_guest_tx_remains(bridge,
                                                                     monkeypatch):
    uart = ByteUART()
    with connect(bridge, uart):
        # Deterministically hold host sends while testing the queue boundary;
        # other tests exercise actual TCP transmission in both directions.
        monkeypatch.setattr(bridge, '_send', lambda: None)
        uart.tx.extend(b'already transmitted by UART')
        bridge.poll(uart)
        assert not uart.tx
        assert bridge.snapshot()['tx_buffered'] == 27
        uart.tx.extend(b'still guest hardware state')
        bridge.close_client()
        assert bytes(uart.tx) == b'still guest hardware state'
        assert bridge.snapshot()['discarded_tx_bytes'] == 27


def test_one_client_rejects_second_without_disrupting_first(bridge):
    uart = ByteUART()
    with connect(bridge, uart) as first:
        with socket.create_connection(bridge.address, timeout=1) as second:
            spin(bridge, uart, lambda: bridge.snapshot()['rejected_connections'] == 1)
            assert second.recv(1) == b''
        first.sendall(b'first')
        spin(bridge, uart, lambda: uart.received == b'first')


def test_bounded_buffers_preserve_order_under_uart_backpressure():
    bridge = HostSerialBridge(0, max_buffer=16, io_quantum=7)
    uart = ByteUART(capacity=0)
    try:
        with connect(bridge, uart) as client:
            incoming = bytes(range(128))
            client.sendall(incoming)
            spin(bridge, uart, lambda: bridge.snapshot()['rx_buffered'] == 16)
            for _ in range(10):
                bridge.poll(uart)
                assert bridge.snapshot()['rx_buffered'] <= 16
            assert not uart.received
            uart.capacity = len(incoming)
            spin(bridge, uart, lambda: bytes(uart.received) == incoming)
            uart.tx.extend(reversed(incoming))
            read_until(client, bridge, uart, bytes(reversed(incoming)))
            assert bridge.snapshot()['tx_buffered'] <= 16
    finally:
        bridge.close()


def test_closed_bridge_is_idempotent_and_leaves_guest_queues(bridge):
    uart = ByteUART()
    uart.tx.extend(b'guest queue')
    bridge.close()
    bridge.close()
    bridge.close_client()
    bridge.poll(uart)
    assert bytes(uart.tx) == b'guest queue'
    assert not bridge.snapshot()['listening']


@pytest.mark.parametrize('port', [-1, 65536, True, '9000', None])
def test_invalid_port_is_rejected(port):
    with pytest.raises(ValueError, match='port'):
        HostSerialBridge(port)


@pytest.mark.parametrize('kwargs', [dict(max_buffer=0), dict(max_buffer=True),
                                   dict(max_buffer=1048577), dict(io_quantum=0),
                                   dict(max_buffer=4, io_quantum=5)])
def test_invalid_buffer_budgets_are_rejected(kwargs):
    with pytest.raises(ValueError, match='buffer|quantum'):
        HostSerialBridge(0, **kwargs)


def test_address_collision_is_reported_instead_of_sharing_listener(bridge):
    with pytest.raises(OSError):
        HostSerialBridge(bridge.address[1])


def test_invalid_uart_contract_is_explicit(bridge):
    uart = ByteUART()
    with connect(bridge, uart) as client:
        client.sendall(b'x')
        uart.receive = lambda data: None
        with pytest.raises(ValueError, match='accepted byte count'):
            spin(bridge, uart, lambda: False)


def test_uart_transmit_cannot_overrun_host_budget(bridge):
    uart = ByteUART()
    with connect(bridge, uart):
        uart.drain_tx = lambda budget: b'x' * (budget + 1)
        with pytest.raises(ValueError, match='byte budget'):
            bridge.poll(uart)
