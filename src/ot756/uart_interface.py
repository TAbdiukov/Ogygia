"""Host transport adapters for original OT756 UARTs; no AT interpretation."""
from .uart import UartChannels


class _UartInterface:
    index = None

    def __init__(self, machine):
        self.machine = machine

    def unavailable_reason(self):
        uart = getattr(getattr(self.machine, 'board', None), 'uart', None)
        if type(uart) is not UartChannels or uart.machine is not self.machine:
            return 'OT756 native UART is unavailable on this machine'
        return None

    def _port(self):
        reason = self.unavailable_reason()
        if reason:
            raise ValueError(reason)
        return self.machine.board.uart

    def receive(self, data):
        return self._port().receive(self.index, data)

    def drain_tx(self, maximum=16384):
        return self._port().drain_tx(self.index, maximum)

    def clear_host_input(self):
        # Already accepted wire/FIFO bytes belong to the emulated device.
        pass

    def reset_host_buffers(self):
        # Endpoint detach/rebind must never reset guest UART state.
        pass


class Uart0Interface(_UartInterface):
    index = 0


class Uart1Interface(_UartInterface):
    index = 1
