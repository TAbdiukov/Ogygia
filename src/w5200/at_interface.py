"""LG's evidenced firmware-message AT channel, without a host interpreter."""


class NativeATPort:
    def __init__(self, machine):
        self.machine = machine

    def unavailable_reason(self):
        if self.machine.kernel is not None:
            return 'Native AT requires the original firmware RTOS task path.'
        if self.machine.at.script_busy:
            return 'Native AT is busy with an AT script; wait until the script finishes.'
        return None

    def receive(self, data):
        if self.unavailable_reason() is not None:
            return 0
        return self.machine.at.receive(data)

    def drain_tx(self, max_bytes):
        return self.machine.at.drain_tx(max_bytes)

    def clear_host_input(self):
        self.machine.at.clear_host_input()

    def reset_host_buffers(self):
        self.machine.at.reset_host_buffers()
