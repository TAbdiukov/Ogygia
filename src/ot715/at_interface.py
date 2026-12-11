"""AT byte adapter for the OT-715's explicit native wired UART0 path.

UART1 in SIR mode carries the original IrDA/IrCOMM stack. That protocol path
does not supply a host decoded-byte AT channel and is deliberately not exposed.
"""


class WiredATPort:
    def __init__(self, machine):
        self.machine = machine

    def unavailable_reason(self):
        guard = getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None)
        if getattr(getattr(guard, 'shutdown', None), 'powered_off', False):
            return 'Phone is off. Reset the phone to use Wired AT.'
        profile = self.machine.profile
        if not profile.factory_resource_fallback:
            return 'Wired AT requires the guarded factory-resource compatibility profile.'
        fallback = self.machine.factory_fallback
        if fallback is None or not fallback.active:
            return 'Wired AT requires the supported firmware and active factory-resource guards.'
        if not profile.serial_cable:
            return 'Virtual cable disconnected.'
        return None

    def preparation_action(self):
        if self.machine.profile.serial_cable:
            return 'detach_at_cable_requested'
        if (self.machine.profile.factory_resource_fallback and
                not self.machine.profile.serial_cable and
                self.machine.factory_fallback is not None and self.machine.factory_fallback.active):
            return 'attach_at_cable_requested'
        return None

    def preparation_label(self):
        return ('Detach cable and reset…' if self.machine.profile.serial_cable else
                'Attach cable and reset…')

    def preparation_hint(self):
        if self.preparation_action() == 'attach_at_cable_requested':
            return 'After reset, reopen Wired AT to choose a connection.'

    def receive(self, data):
        if self.unavailable_reason() is not None:
            return 0
        return self.machine.wired_serial.receive(data)

    def drain_tx(self, max_bytes):
        return self.machine.wired_serial.drain_tx(max_bytes)

    def clear_host_input(self):
        # All bytes accepted by this adapter belong to the guest UART. Its
        # FIFOs, transfer deadlines and IRQ levels survive endpoint changes.
        pass

    def reset_host_buffers(self):
        pass
