"""Authorize the original startup sound completion's signed DSP parameter.

This observer never changes guest instructions, registers, queues or return
values. It records the successful native copy of0243,E0E7, separately from
the mode11 initialization parameter0243,E100.
"""
from phoneemu.errors import Trap


class SoundCleanupGuard:
    ENTRY, COPIED, RETURN = 0x03C029E2, 0x57C6, 0x03C046A8
    PACKET = (0x0243, 0xE0E7)
    PACKET_BYTES = b'\x43\2\xe7\xe0'
    QUEUE_BASE, QUEUE_END = 0x0307EC98, 0x0307EF90
    RANGES = tuple((start, end, 0x507188 if start < 0x03000000 else -0x03A00000)
                   for start, end in (
        (0x03C029E2, 0x03C02A02), (0x03C02B64, 0x03C02B68),
        (0x03C04672, 0x03C046F0), (0x03C04864, 0x03C04868),
        (0x03C413D0, 0x03C413E0),
        (0x5754, 0x5808), (0x592C, 0x5948), (0xC5F4, 0xC60C),
        (0x2EC88, 0x2ECA8), (0x2F338, 0x2F348),
    ))

    def __init__(self, fallback, *, install_hooks=True):
        self.fallback, self.machine = fallback, fallback.machine
        self.code = [(start, fallback.raw[start + delta:end + delta])
                     for start, end, delta in self.RANGES]
        self.candidate = None
        self.queued = []
        self.inflight = None
        self.requests = self.enqueued = self.reserved = self.completions = 0
        self.delegates_key_cleanup = install_hooks
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.parameter, self.ENTRY), (self.copied, self.COPIED),
            (self.returned, self.RETURN), (self.returned, 0x03C0461E))] if install_hooks else []

    def _key_cleanup(self):
        if not self.delegates_key_cleanup:
            return None
        mailbox = getattr(self.machine, 'dsp_mailbox', None)
        guard = getattr(mailbox, 'guard', None)
        for stream in (getattr(guard, 'vox_stream', None), getattr(guard, 'melody_stream', None)):
            if stream is not None:
                from .file_sound_prestart import owns_cleanup
                if owns_cleanup(stream):
                    return stream.prestart_cleanup
        vox = getattr(guard, 'vox_stream', None)
        if vox is not None and vox.starts and (vox.phase != 'idle'
                or vox.cleanup.candidate is not None or vox.cleanup.queued
                or vox.cleanup.inflight is not None):
            return vox.cleanup
        melody = getattr(guard, 'melody_stream', None)
        if melody is not None and melody.starts and (melody.phase != 'idle'
                or melody.cleanup.candidate is not None or melody.cleanup.queued
                or melody.cleanup.inflight is not None):
            return melody.cleanup
        stream = getattr(guard, 'key_sound_stream', None)
        return stream.cleanup if stream is not None and stream.starts else None

    def validate(self):
        # FactoryResourceFallback has already verified the exact original hash.
        if not self.fallback.active:
            raise Trap('OT715 sound cleanup requires its active factory compatibility profile')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 sound cleanup original code changed at {address:#010x}')
        return True

    def _context(self, address):
        self.fallback._context_guard(address)
        if self.machine.cpu.cpsr & 31 != 0x13:
            raise Trap('OT715 sound cleanup requires its original supervisor context')
        self.validate()

    def parameter(self, uc, address, size, data):
        key = self._key_cleanup()
        if key is not None:
            return key.parameter(uc, address, size, data)
        machine, cpu = self.machine, self.machine.cpu
        if cpu.reg(14) != self.RETURN | 1:
            return  # Other original producers retain their separate policies.
        self._context(address)
        if self.requests or self.candidate is not None:
            raise Trap('OT715 sound cleanup supports one original startup completion producer')
        mailbox = getattr(machine, 'dsp_mailbox', None)
        guard = getattr(mailbox, 'guard', None)
        endpoint = getattr(guard, 'sound_endpoint', None)
        # The producer actually runs while release transport is still active.
        # Publication of its later combined packet checks completed release.
        if (endpoint is None or endpoint.request_id != 0 or endpoint.packets != 8
                or endpoint.completions != 1 or endpoint.acknowledgements != 1
                or endpoint.reply_pending or mailbox.stream_stop_completions != 1
                or mailbox.stream_stop != 2 or guard.stream_release_consumed != 1
                or not (guard.stream_release_inflight == guard.STREAM_RELEASE
                        or (mailbox.stream_release_completions == 1
                            and mailbox.stream_release == guard.STREAM_RELEASE))):
            raise Trap('OT715 sound cleanup requires its acknowledged startup and accepted release')
        stack = self._matching_context(0)
        self.requests += 1
        self.candidate = (stack, False)

    def _matching_context(self, request_id, *, mode=11):
        machine, cpu = self.machine, self.machine.cpu
        stack, payload = cpu.reg(13), cpu.reg(4)
        if (stack & 3 or not 0x03000028 <= stack <= 0x031FFFE0
                or payload & 3 or not 0x03000010 <= payload < 0x03200000
                or cpu.reg(0) != 0 or cpu.reg(1) != 0xFFFFFFE7
                or cpu.reg(5) != 0x0307EC14 or cpu.reg(6) != 0x0307EB84
                or cpu.reg(7) != 0x1919 or machine.read(stack, 1) != b'\3'
                or machine.u32(stack + 4) != payload - 0x10
                or machine.read(payload - 4, 2) != b'\x19\x19'
                or machine.read(payload, 1)[0] != request_id
                or machine.read(0x0307EBA7, 1)[0] != ((request_id + 1) & 255)
                or machine.read(0x0307EB98, 1) != bytes((mode,))):
            raise Trap('OT715 sound cleanup requires its exact native matching1919 caller')
        return stack

    def copied(self, uc, address, size, data):
        if self.candidate is None:
            key = self._key_cleanup()
            if key is not None:
                return key.copied(uc, address, size, data)
            return
        machine, cpu = self.machine, self.machine.cpu
        stack, copied = self.candidate
        if cpu.reg(13) != stack - 40:
            return  # Another task may enqueue while this producer is suspended.
        self._context(address)
        pointer = cpu.reg(4)
        if (copied or pointer & 1 or not self.QUEUE_BASE <= pointer <= self.QUEUE_END - 4
                or cpu.reg(5) != 0x0307EF98 or cpu.reg(6) != 0x0307EF58
                or machine.u32(cpu.reg(13) + 4) != stack - 8
                or machine.u32(cpu.reg(13) + 8) != 2
                or machine.u32(cpu.reg(13) + 28) != 0x03C02A01
                or machine.read(stack - 8, 4) != self.PACKET_BYTES
                or machine.read(pointer, 4) != self.PACKET_BYTES):
            raise Trap('OT715 sound cleanup native successful queue copy changed')
        self.queued.append(pointer)
        self.enqueued += 1
        self.candidate = (stack, True)
        machine.trace('hle', 'sound_cleanup_parameter_queued', pointer=pointer,
                      packet=list(self.PACKET), confidence='CONFIRMED native signed parameter copy',
                      **machine.context())

    def returned(self, uc, address, size, data):
        if self.candidate is None:
            key = self._key_cleanup()
            if key is not None:
                return key.returned(uc, address, size, data)
            return
        stack, copied = self.candidate
        cpu = self.machine.cpu
        if cpu.reg(13) != stack:
            return  # A different task cannot finish this producer's candidate.
        self._context(address)
        if cpu.reg(0) != (0 if copied else 0x10003800):
            raise Trap('OT715 sound cleanup native enqueue result changed')
        self.candidate = None

    def reserve(self, pointer):
        self.validate()
        if self.reserved or self.inflight is not None or self.queued != [pointer]:
            raise Trap('OT715 sound cleanup lacks its one successful native queue token')
        self.queued.pop()
        self.inflight = pointer
        self.reserved += 1

    def complete(self):
        self.validate()
        if self.inflight is None or self.reserved != 1 or self.completions:
            raise Trap('OT715 sound cleanup completion has no reserved native queue token')
        self.inflight = None
        self.completions += 1

    def snapshot(self):
        return dict(requests=self.requests, enqueued=self.enqueued,
                    queued=list(self.queued), inflight=self.inflight,
                    reserved=self.reserved, completions=self.completions,
                    limitation='one original matching1919 startup cleanup parameter; no guest mutation')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
