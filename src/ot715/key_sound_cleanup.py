"""Separate native queue tokens for acknowledged generated key-tone cleanup."""
from phoneemu.errors import Trap
from .sound_cleanup import SoundCleanupGuard


class KeySoundCleanupGuard(SoundCleanupGuard):
    def __init__(self, stream):
        super().__init__(stream.machine.factory_fallback, install_hooks=False)
        self.stream = stream
        self.generation = 0

    def parameter(self, uc, address, size, data):
        cpu, stream = self.machine.cpu, self.stream
        if cpu.reg(14) != self.RETURN | 1:
            return
        self._context(address)
        if (self.candidate is not None or self.queued or self.inflight is not None
                or self.generation >= stream.starts or stream.request_id is None
                or stream._serviced_count() != stream.replies + stream.cancelled
                or stream._serviced_count() != stream.acknowledgements + stream.cancelled
                or stream._serviced_count() != stream.stops or stream.reply_pending
                or stream.phase not in ('stopped', 'released')):
            raise Trap('OT715 key sound cleanup requires its newly acknowledged and stopped native request')
        stack = self._matching_context(stream._native_request())
        self.requests += 1
        self.generation = stream.starts
        self.candidate = (stack, False)

    def reserve(self, pointer):
        self.validate()
        if (self.inflight is not None or self.queued != [pointer]
                or self.reserved >= self.enqueued):
            raise Trap('OT715 key sound cleanup lacks its successful native queue token')
        self.queued.pop()
        self.inflight = pointer
        self.reserved += 1

    def complete(self):
        self.validate()
        if self.inflight is None or self.completions >= self.reserved:
            raise Trap('OT715 key sound cleanup completion has no reserved native queue token')
        self.inflight = None
        self.completions += 1

    def snapshot(self):
        return super().snapshot() | dict(generation=self.generation,
            limitation='one matching1919 successful-copy token per acknowledged or natively cancelled, stopped key-tone request')
