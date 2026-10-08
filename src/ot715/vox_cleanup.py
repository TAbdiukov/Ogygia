"""Native1919/1918 VOX cleanup tokens; stream1 needs no fabricated B7 ACK."""
from phoneemu.errors import Trap
from .key_sound_cleanup import KeySoundCleanupGuard
from . import file_sound_precontrol


class VoxCleanupGuard(KeySoundCleanupGuard):
    CANCEL_RETURN = 0x03C0461E

    def parameter(self, uc, address, size, data):
        m, cpu, stream = self.machine, self.machine.cpu, self.stream
        if cpu.reg(14) not in (self.RETURN | 1, self.CANCEL_RETURN | 1):
            return
        self._context(address)
        precontrol = file_sound_precontrol.cleanup_pending(stream)
        if (self.candidate is not None or self.queued or self.inflight is not None
                or self.generation >= stream.starts or stream.request_id is None
                or not precontrol and (stream.stops != stream._serviced_count()
                    or stream.phase not in ('stopped', 'released')
                    or not (stream.eof or stream.cancel_candidate == (stream.starts, stream.request_id)))):
            raise Trap('OT715 VOX cleanup lacks its newly stopped native request')
        if cpu.reg(14) == self.RETURN | 1:
            if not stream.eof or stream.cancel_candidate is not None:
                raise Trap('OT715 VOX END cleanup lacks its original file EOF')
            stack = self._matching_context(stream.request_id, mode=12)
        else:
            if (not (precontrol or stream.cancel_candidate == (stream.starts, stream.request_id)
                     or self._ended_before_cancel())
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
            if precontrol and m.read(packet+16, 1) != b'\0':
                raise Trap('OT715 VOX precontrol cleanup lacks its native state2 zero request')
        self.requests += 1
        self.generation = stream.starts
        self.candidate = (stack, False)

    def _ended_before_cancel(self):
        """Original1918 can retire a request whose last DATA already reached EOF.

        The driver cancellation observer deliberately records no cancel token
        after EOF. A queued replacement may still enter the original1918
        handler, which clears the native driver before its signed cleanup.
        Retain the completed stream's provenance; do not turn natural STOP
        into a cancellation or supply another completion response.
        """
        m, stream = self.machine, self.stream
        if not stream.eof or stream.cancel_candidate is not None or stream.descriptor is None:
            return False
        plan = stream.plan()
        terminal_descriptor = stream.descriptor[:7] + b'\0' + stream.descriptor[8:]
        if (stream.payload != plan.transport_data
                or stream.controls != stream._serviced_count()
                or stream.inflight not in (None, stream.RELEASE)
                or m.read(0x0307EBDC, 12) != terminal_descriptor
                or m.u32(0x0307EBC8) != len(plan.source_body)
                or m.u32(0x0307EBCC) != len(plan.source_body)
                or m.read(0x0307EB98, 1) != b'\x1a'
                or m.read(0x03098714, 2) != b'\0\0'
                or m.read(0x0309872B, 1) != b'\1'
                or m.read(0x03098733, 1)[0] != stream.request_id
                or m.read(0x03098736, 1) != b'\0'
                or m.read(0x03098738, 1) != b'\0'
                or m.read(plan.resource_address, len(plan.resource_data)) != plan.resource_data):
            return False
        stream._code()
        return True

    def snapshot(self):
        return super().snapshot() | dict(limitation=
            'matching native1919 EOF or1918 owned cancellation/retired EOF; successful signed queue copy')
