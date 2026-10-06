"""Native1919/1918 VOX cleanup tokens; stream1 needs no fabricated B7 ACK."""
from phoneemu.errors import Trap
from .key_sound_cleanup import KeySoundCleanupGuard


class VoxCleanupGuard(KeySoundCleanupGuard):
    CANCEL_RETURN = 0x03C0461E

    def parameter(self, uc, address, size, data):
        m, cpu, stream = self.machine, self.machine.cpu, self.stream
        if cpu.reg(14) not in (self.RETURN | 1, self.CANCEL_RETURN | 1):
            return
        self._context(address)
        if (self.candidate is not None or self.queued or self.inflight is not None
                or self.generation >= stream.starts or stream.request_id is None
                or stream.stops != stream.starts
                or stream.phase not in ('stopped', 'released')
                or not (stream.eof or stream.cancel_candidate == (stream.starts, stream.request_id))):
            raise Trap('OT715 VOX cleanup lacks its newly stopped native request')
        if cpu.reg(14) == self.RETURN | 1:
            if not stream.eof or stream.cancel_candidate is not None:
                raise Trap('OT715 VOX END cleanup lacks its original file EOF')
            stack = self._matching_context(stream.request_id, mode=12)
        else:
            if (stream.cancel_candidate != (stream.starts, stream.request_id)
                    or m.u32(0x25D4) != 0x19A0
                    or tuple(cpu.reg(i) for i in (0, 1, 4, 5, 6, 7))
                       != (0, 0xFFFFFFE7, 0x0307EB94, 0x0307EB84, 0, 1)
                    or m.read(0x0307EBE1, 1) != b'\2'
                    or m.read(0x0307EB9B, 1) != b'\10'
                    or m.read(0x0307EBA1, 1) != b'\0'
                    or m.read(0x0307EBA7, 1)[0] != (stream.request_id+1) & 255):
                raise Trap('OT715 VOX cleanup lacks its original1918 cancelled caller')
            for start, end in ((0x03C04574, 0x03C04672), (0x03C468B0, 0x03C468B4)):
                raw = m.firmware.data[start-0x03A00000:end-0x03A00000]
                if m.read(start, end-start) != raw:
                    raise Trap('OT715 VOX original cancellation parameter code changed')
            stack = cpu.reg(13)
            if stack & 3 or not 0x03000028 <= stack <= 0x031FFFE0:
                raise Trap('OT715 VOX cancelled parameter stack outside RAM')
            packet = m.u32(stack+0x10)
            if packet & 3 or not 0x03000000 <= packet <= 0x031FFFEC or m.read(packet+12, 2) != b'\x18\x19':
                raise Trap('OT715 VOX cancelled parameter lacks original1918 packet')
        self.requests += 1
        self.generation = stream.starts
        self.candidate = (stack, False)

    def snapshot(self):
        return super().snapshot() | dict(limitation=
            'matching native1919 stream1 EOF or1918 owned cancellation; successful signed queue copy')
