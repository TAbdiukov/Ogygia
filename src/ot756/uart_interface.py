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

    def preparation_action(self):
        return 'toggle_uart_force'

    def preparation_label(self):
        from .uart_host import enabled,native_open
        uart=self._port()
        if enabled(self.machine,self.index) and (
                uart.ports[self.index]['line'] is None or not native_open(self.machine,self.index)):
            return 'Force UART enabled — waiting for firmware'
        return 'Force UART enabled (virtual wire)'

    def preparation_checked(self):
        from .uart_host import enabled
        return enabled(self.machine,self.index)

    def perform_preparation(self):
        from .uart_host import enabled,set_enabled
        set_enabled(self.machine,self.index,not enabled(self.machine,self.index))


class Uart0Interface(_UartInterface):
    index = 0

    def _needs_native_open(self):
        from .uart_host import native_open
        return self._port().ports[0]['line'] is None or not native_open(self.machine,0)

    def perform_preparation(self):
        from .uart_host import enabled
        from .native_at import service_for
        service = None
        if not enabled(self.machine,0) and self._needs_native_open():
            service = service_for(self.machine)
            if service is None:
                raise ValueError('UART 0 activation requires its native wired service adapter')
        super().perform_preparation()
        if service is not None:
            service.request()  # Original producer runs later at its owned receive boundary.

    def receive(self,data):
        from .uart_host import enabled
        from .native_at import service_for
        if not isinstance(data,(bytes,bytearray)):
            raise ValueError('Native UART accepts bytes only')
        if data and enabled(self.machine,0):
            service = service_for(self.machine)
            if service is not None and (self._needs_native_open() or
                    service.requested or service.active is not None or service.connection is not None):
                if service.ready() is None:
                    service.request()
                    return 0  # Host backpressure until actual framing/parser initialization.
        return super().receive(data)

    def after_run(self,result):
        from .uart_host import enabled
        from .native_at import service_for
        if enabled(self.machine,0) and self._needs_native_open():
            service = service_for(self.machine)
            if service is not None:
                service.request()  # Live checkbox intent, never restored from phone state.
        return result


class Uart1Interface(_UartInterface):
    index = 1


class WiredATInterface(_UartInterface):
    """Original firmware AT service above UART0; no host command interpreter."""
    index = 0

    def __init__(self,machine):
        super().__init__(machine)
        from .native_at import NativeATService
        self.service=NativeATService(machine)
        self._ready_at_drain = False

    def preparation_action(self):
        return None if self.service.active is not None or self.service.connection is not None else 'start_native_at'

    def preparation_label(self):
        if self.service.ready() is not None:return 'Native AT service ready'
        if self.service.active is not None:return 'Starting original AT service…'
        if self.service.connection is not None:return 'Waiting for native UART/AT initialization'
        return self.service.last_error or 'Start native wired AT service'

    def preparation_checked(self):return None

    def perform_preparation(self):self.service.request()

    def receive(self,data):
        if not isinstance(data,(bytes,bytearray)):
            raise ValueError('Native AT accepts bytes only')
        if not data:return 0
        if self.service.ready() is None:
            self.service.request()
            return 0  # Keep bounded host bytes until actual native initialization.
        return super().receive(data)

    def drain_tx(self,maximum=16384):
        self._ready_at_drain = self.service.ready() is not None
        return super().drain_tx(maximum) if self._ready_at_drain else b''

    def console_status(self):
        # The console calls this after drain_tx, which already checked the
        # native UART and parser binding for this poll.
        if self._ready_at_drain:
            return None
        service = self.service
        if service.last_error:
            return service.last_error
        if service.active is not None:
            return 'Opening the guest AT connection…'
        if service.connection is not None:
            return 'Guest AT opened. Waiting for UART…'
        if service.requested:
            return 'Waiting to open the guest AT connection…'
        return 'The first command opens the guest AT connection.'

    def after_run(self,result):return self.service.after_run(result)

    def close_service(self):self.service.close()
