"""Host byte wires for the existing halfword UARTs; no AT interpreter.

The endpoint cursor is host session state. Attaching/loading never replays an
archived transmit log or deletes bytes already accepted by the emulated UART.
"""
from .uart import UARTController


MAX_QUEUED_RX = 4096


class _UARTInterface:
    index = None

    def __init__(self, machine):
        self.machine = machine
        controller = getattr(machine, 'uarts', None)
        self._cursor = len(controller.channels[self.index].tx) if type(controller) is UARTController else 0

    def unavailable_reason(self):
        if (type(getattr(self.machine, 'uarts', None)) is not UARTController
                or not getattr(getattr(self.machine, 'profile', None), 'uarts', True)):
            return 'This phone has no enabled native UART controller'
        return None

    def _port(self):
        reason = self.unavailable_reason()
        if reason:
            raise ValueError(reason)
        return self.machine.uarts.channels[self.index]

    def receive(self, data):
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise ValueError('The virtual UART wire accepts bytes only')
        data = bytes(data)
        port = self._port()
        if not data:
            return 0
        if port.ier & 1:
            raise ValueError('OT-208 UART receive interrupt delivery is unimplemented; only native polled receive is supported')
        count = min(len(data), max(0, MAX_QUEUED_RX-len(port.rx)))
        port.feed_rx(data[:count])
        return count

    def drain_tx(self, maximum=16384):
        if type(maximum) is not int or not 0 <= maximum <= 16384:
            raise ValueError('UART host drain must be an integer in 0..16384')
        port = self._port()
        if self._cursor > len(port.tx):
            raise ValueError('UART transmit history changed; rebind the host endpoint')
        end = min(len(port.tx), self._cursor+maximum)
        result = bytes(port.tx[self._cursor:end])
        self._cursor = end
        return result

    def clear_host_input(self):
        pass  # Accepted device bytes survive endpoint detach.

    def reset_host_buffers(self):
        self._cursor = 0 if self.unavailable_reason() else len(self._port().tx)


class UART0Interface(_UARTInterface):
    index = 0


class UART1Interface(_UARTInterface):
    index = 1
