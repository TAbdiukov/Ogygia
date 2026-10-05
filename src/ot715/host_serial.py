"""Opt-in localhost byte transport for the OT-715 serial controller.

This module has no AT parser and never touches guest memory. The caller polls
it on the emulation thread and supplies the UART's bounded receive/drain API.
Sockets and transport buffers belong to the host session, outside save states.
"""
from __future__ import annotations

import socket
from typing import Protocol


class SerialBytePort(Protocol):
    def receive(self, data: bytes) -> int:
        """Queue as many bytes as possible and return the accepted count."""

    def drain_tx(self, max_bytes: int) -> bytes:
        """Remove at most max_bytes of completed firmware transmissions."""


class HostSerialBridge:
    """One nonblocking TCP client, bound exclusively to IPv4 loopback.

    A disconnect drops only transport staging bytes. Bytes already accepted by
    the UART remain guest hardware state, while bytes not yet drained from it
    stay there until a client connects. Closing/replacing the bridge on reset
    or state load prevents old transport commands from being replayed.
    """

    HOST = '127.0.0.1'

    def __init__(self, port: int, *, max_buffer: int = 65536,
                 io_quantum: int = 16384):
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValueError('OT715 serial TCP port must be an integer from 0 to 65535')
        if type(max_buffer) is not int or not 1 <= max_buffer <= 1048576:
            raise ValueError('OT715 serial TCP buffer must be from 1 to 1048576 bytes')
        if type(io_quantum) is not int or not 1 <= io_quantum <= max_buffer:
            raise ValueError('OT715 serial TCP quantum must fit its buffer')
        self.max_buffer, self.io_quantum = max_buffer, io_quantum
        self._client = None
        self._rx = bytearray()
        self._tx = bytearray()
        self.connections = self.rejected_connections = self.disconnects = 0
        self.host_rx_bytes = self.uart_rx_bytes = self.uart_tx_bytes = self.host_tx_bytes = 0
        self.discarded_rx_bytes = self.discarded_tx_bytes = 0
        self.last_error = None
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            # No SO_REUSEADDR: on Windows it can permit another listener to
            # share the endpoint rather than reliably reporting a collision.
            listener.bind((self.HOST, port))
            listener.listen(1)
            listener.setblocking(False)
        except BaseException:
            listener.close()
            raise
        self._listener = listener
        self.address = listener.getsockname()

    @property
    def connected(self):
        return self._client is not None

    def _accept(self):
        try:
            client, _ = self._listener.accept()
        except BlockingIOError:
            return
        except OSError as error:
            self.last_error = str(error)
            return
        if self._client is not None:
            self.rejected_connections += 1
            client.close()
            return
        client.setblocking(False)
        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._client = client
        self.connections += 1

    def _disconnected(self, error=None):
        if error is not None:
            self.last_error = str(error)
        self.close_client()

    def _send(self):
        if not self._tx or self._client is None:
            return
        try:
            sent = self._client.send(self._tx[:self.io_quantum])
        except BlockingIOError:
            return
        except OSError as error:
            self._disconnected(error)
            return
        if not sent:
            self._disconnected()
            return
        del self._tx[:sent]
        self.host_tx_bytes += sent

    def _deliver(self, uart: SerialBytePort):
        if not self._rx:
            return
        data = bytes(self._rx[:self.io_quantum])
        accepted = uart.receive(data)
        if type(accepted) is not int or not 0 <= accepted <= len(data):
            raise ValueError('OT715 UART receive returned an invalid accepted byte count')
        del self._rx[:accepted]
        self.uart_rx_bytes += accepted

    def poll(self, uart: SerialBytePort):
        """Perform bounded host I/O without advancing guest time or blocking."""
        if self._listener is None:
            return
        self._accept()
        if self._client is None:
            return
        self._send()
        if self._client is None:
            return
        self._deliver(uart)
        capacity = min(self.io_quantum, self.max_buffer - len(self._rx))
        if capacity:
            try:
                data = self._client.recv(capacity)
            except BlockingIOError:
                data = None
            except OSError as error:
                self._disconnected(error)
                return
            if data == b'':
                self._disconnected()
                return
            if data:
                self._rx.extend(data)
                self.host_rx_bytes += len(data)
                self._deliver(uart)
        capacity = min(self.io_quantum, self.max_buffer - len(self._tx))
        if capacity:
            data = uart.drain_tx(capacity)
            if not isinstance(data, bytes) or len(data) > capacity:
                raise ValueError('OT715 UART transmit drain exceeded the transport byte budget')
            self._tx.extend(data)
            self.uart_tx_bytes += len(data)
        self._send()

    def close_client(self):
        """Drop host staging, leaving all guest UART state untouched."""
        if self._client is not None:
            self._client.close()
            self._client = None
            self.disconnects += 1
        self.discarded_rx_bytes += len(self._rx)
        self.discarded_tx_bytes += len(self._tx)
        self._rx.clear()
        self._tx.clear()

    def close(self):
        self.close_client()
        if self._listener is not None:
            self._listener.close()
            self._listener = None

    def snapshot(self):
        """Diagnostic metadata only; this object must not enter save states."""
        return dict(address=self.address, listening=self._listener is not None,
                    connected=self.connected, max_buffer=self.max_buffer,
                    io_quantum=self.io_quantum, connections=self.connections,
                    rejected_connections=self.rejected_connections,
                    disconnects=self.disconnects, rx_buffered=len(self._rx),
                    tx_buffered=len(self._tx), host_rx_bytes=self.host_rx_bytes,
                    uart_rx_bytes=self.uart_rx_bytes, uart_tx_bytes=self.uart_tx_bytes,
                    host_tx_bytes=self.host_tx_bytes,
                    discarded_rx_bytes=self.discarded_rx_bytes,
                    discarded_tx_bytes=self.discarded_tx_bytes,
                    last_error=self.last_error)
