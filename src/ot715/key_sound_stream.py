"""Silent consumption of the original eight-byte row-zero key-tone stream.

Only native producer bytes and a consumed, padded ring frame can complete a
request. Mailbox timing, RX, task dispatch and subsequent cleanup remain native.
"""
import struct

from phoneemu.errors import Trap
from .key_sound_resources import PACKED_PARAMETERS
from .key_sound_cleanup import KeySoundCleanupGuard


class KeySoundStream:
    CONTROL, STOP, RELEASE = (0x0225, 3), (0x0225, 2), (0x0437, 1, 0x1CBA, 1)
    DATA = (0x093C, 3, 2, 0, 62, 0, 0, 0, 0x0400)
    CLEANUP = (0x0243, 0xE0E7, 0x035E, 0x8300, 0)
    SOURCE, SOURCE_SIZE, CAPACITY = 0x0307EBFC, 8, 504
    START_SOURCES = tuple(base + 2 * index for base in (0x03093FA4, 0x030979EE)
                          for index in range(4))
    CONTROL_SOURCES = (0x0309797E, 0x03097980)
    DATA_SOURCES = tuple(0x03097982 + 2 * index for index in range(9))
    RELEASE_SOURCES = tuple(0x03093FA4 + 2 * index for index in range(4))

    @staticmethod
    def is_start(packet):
        return (len(packet) == 8 and packet[:6] == (0x0437, 1, 0x1CBA, 0, 0x04F5, 5000)
                and type(packet[6]) is int and 0 <= packet[6] <= 0xFF00
                and packet[6] & 255 == 0 and packet[7] == 255)

    def __init__(self, machine, guard):
        self.machine, self.guard = machine, guard
        self.phase = 'idle'
        self.inflight = self.terminal = None
        self.delivered = False
        self.reply_pending = False
        self.request_id = None
        self.allocation = None
        self.row_generation = 0
        self.starts = self.controls = self.data_frames = self.replies = 0
        self.acknowledgements = self.stops = self.releases = 0
        self.cleanup = KeySoundCleanupGuard(self)
        self.code = [(start, machine.firmware.data[start - 0x03A00000:end - 0x03A00000])
                     for start, end in ((0x03C04B78, 0x03C04CFE),
                                        (0x03C03B42, 0x03C03CB0),
                                        (0x03C46658, 0x03C46660))]

    def handles(self, packet):
        packet = tuple(packet)
        if self.inflight == packet:
            return True
        if self.is_start(packet):
            return True
        if packet == self.CLEANUP and self.starts > self.cleanup.completions:
            return True
        return ((self.phase != 'idle' or self.inflight is not None or self.reply_pending)
                and (packet in (self.CONTROL, self.STOP, self.RELEASE)
                     or (len(packet) == 9 and packet[0] == 0x093C)))

    def _code(self):
        self.machine.factory_fallback.key_sound_resources.validate()
        self.guard.sound_endpoint.validate_code()
        for address, expected in (self.code + self.guard.code + self.guard.boot_stream_code
                                  + self.guard.stream_data_code
                                  + self.guard.stream_stop_code
                                  + self.guard.stream_release_code):
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 key sound stream native code changed at {address:#010x}')

    def _sources(self, packet, sources, expected):
        cpu = self.machine.cpu
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 0x3F != 0x33
                or sources != dict(enumerate(zip(expected, packet)))):
            raise Trap('OT715 key sound stream lacks its original transmitted sources')

    def _action(self, state, action, delay, *, released=False):
        m = self.machine
        frame = m.u32(0x03093E50)
        deadline = m.u32(0x03093DAC)
        # Release uses the same queued native producer as the startup stream.
        # Completed action flags, rather than a stale deadline's equality to
        # the later TX frame, establish that no sound action remains pending.
        timing_invalid = (m.read(0x03093DA4, 2) != bytes(2) if released
                          else deadline != (frame + delay) % 0x297000)
        if (not m.factory_fallback._clock_cache(2)
                or m.read(0x03094FA4, 2) != (b'\0\1' if released else b'\1\1')
                or m.read(0x0307EB6C, 1) != (b'\1' if released else b'\2')
                or m.read(0x03098714, 2) != bytes((1, state))
                or m.read(0x0309872B, 1) != b'\0'
                or m.read(0x03093DA8, 1) != bytes((action,))
                or frame >= 0x297000 or deadline >= 0x297000 or timing_invalid):
            raise Trap('OT715 key sound stream native action or clock context changed')

    def _allocation(self):
        m = self.machine
        control = m.u32(0x03098718)
        if not 0x03000000 <= control <= 0x031FFFF0 or control & 3:
            raise Trap('OT715 key sound stream control allocation is outside RAM')
        ring = m.u32(control + 12)
        if not 0x03000000 <= ring <= 0x031FFFF4 or ring & 3:
            raise Trap('OT715 key sound stream ring allocation is outside RAM')
        descriptor = struct.unpack('<4HI', m.read(ring, 12))
        capacity, amount, read, write, buffer = descriptor
        if (capacity != self.CAPACITY or not 0x03000000 <= buffer <= 0x03200000 - capacity
                or amount > capacity or read >= capacity or write >= capacity):
            raise Trap('OT715 key sound stream ring bounds changed')
        return (control, ring, buffer), descriptor

    def _start(self, packet):
        m, mailbox = self.machine, self.machine.dsp_mailbox
        key = m.factory_fallback.key_sound_resources
        if (self.phase != 'idle' or self.cleanup.completions != self.starts
                or self.releases != self.starts or mailbox.sound_cleanup_completions != 1
                or self.guard.sound_endpoint.acknowledgements != 1
                or key.packed <= self.row_generation
                or m.read(self.SOURCE, 8) != PACKED_PARAMETERS
                or m.read(0x0307EBAC, 8) != struct.pack('<IHH', self.SOURCE, 8, 0)
                or m.read(0x0307EBE1, 1) != b'\3'
                or m.u32(0x0307EBD0) != 5000
                or m.read(0x03098733, 1)[0] != packet[6] >> 8
                or m.read(0x0309872C, 8) != struct.pack('<IHH', 5000, 0xFFFF, packet[6])):
            raise Trap('OT715 key sound stream lacks its newly packed original eight-byte producer')
        self._action(2, 6, 3)
        allocation, descriptor = self._allocation()
        if descriptor[1:4] != (0, 0, 0):
            raise Trap('OT715 key sound stream requires a new empty native ring')
        return allocation

    def validate(self, packet, sources):
        packet = tuple(packet)
        if any(type(word) is not int or not 0 <= word <= 0xFFFF for word in packet):
            raise Trap('OT715 key sound stream requires native unsigned halfwords')
        self._code()
        if self.inflight is not None:
            if packet != self.inflight:
                raise Trap('OT715 key sound stream transaction differs from its reservation')
            return True
        if self.reply_pending:
            if packet != self.terminal:
                raise Trap('OT715 key sound stream reply lacks its terminal transaction')
            return True
        if self.is_start(packet):
            self._sources(packet, sources, self.START_SOURCES)
            self._start(packet)
            return True
        if packet == self.CLEANUP:
            cleanup = self.cleanup
            cleanup.validate()
            first = sources.get(0)
            pointer = first[0] if first else None
            if (pointer is None or not cleanup.QUEUE_BASE <= pointer <= cleanup.QUEUE_END - 10
                    or cleanup.candidate is not None or cleanup.queued != [pointer]
                    or cleanup.generation != self.starts or cleanup.completions >= self.starts
                    or self.phase not in ('stopped', 'released')
                    or self.stops != self.starts or self.acknowledgements != self.starts):
                raise Trap('OT715 key sound cleanup packet lacks its successful native producer')
            self._sources(packet, sources, tuple(pointer + 2 * index for index in range(5)))
            for address, expected in self.guard.audio_code + self.guard.parameter_code:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap('OT715 key sound cleanup original configuration code changed')
            # The existing native035E configuration guard supplies its own
            # exact table/context checks. This grants no separate DSP reply.
            self.guard(packet[2:])
            return True
        if packet == self.CONTROL:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            if self.phase != 'started':
                raise Trap('OT715 key sound stream control requires its completed start')
        elif packet == self.DATA:
            self._sources(packet, sources, self.DATA_SOURCES)
            if self.phase != 'controlled':
                raise Trap('OT715 key sound stream data requires its completed control')
            allocation, descriptor = self._allocation()
            if (allocation != self.allocation or descriptor[1:4] != (0, 14, 14)
                    or self.machine.read(allocation[2], 14) != PACKED_PARAMETERS + bytes(6)
                    or self.machine.read(0x0307EBAC, 8) != struct.pack('<IHH', self.SOURCE, 8, 8)
                    or self.machine.read(self.SOURCE, 8) != PACKED_PARAMETERS
                    or self.machine.read(0x0307EBE1, 1) != b'\3'
                    or self.machine.read(0x0309871D, 14) != bytes(14)):
                raise Trap('OT715 key sound stream lacks its native exhausted source and padded ring consumption')
        elif packet == self.STOP:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            if self.phase != 'acknowledged':
                raise Trap('OT715 key sound stream stop requires its acknowledged terminal frame')
            self._action(8, 6, 3)
            if (self.machine.read(0x03098738, 1) != b'\0'
                    or self.machine.read(0x03098733, 1)[0] != self.request_id):
                raise Trap('OT715 key sound stream stop lacks its cleared native flag')
            return True
        elif packet == self.RELEASE:
            self._sources(packet, sources, self.RELEASE_SOURCES)
            if self.phase != 'stopped':
                raise Trap('OT715 key sound stream release requires its completed stop')
            self._action(0, 6, 0, released=True)
            if (self.machine.read(0x0309870C, 8) != bytes(8)
                    or self.machine.read(0x03098733, 1)[0] != self.request_id):
                raise Trap('OT715 key sound stream release precedes native cleanup')
            return True
        else:
            raise Trap('OT715 key sound stream packet or data is outside its bounded tone')
        m = self.machine
        interval = m.read(0x03CDD80C + m.read(0x03093E49, 1)[0], 1)[0]
        self._action(3, 7, interval)
        if (m.read(0x03098738, 1) != b'\1'
                or m.read(0x03098733, 1)[0] != self.request_id):
            raise Trap('OT715 key sound stream active request identifier changed')
        return True

    def submitted(self, packet, sources):
        packet = tuple(packet)
        self.validate(packet, sources)
        if self.inflight is not None or self.reply_pending:
            raise Trap('OT715 key sound stream authorization already reserved')
        if self.is_start(packet):
            self.allocation = self._start(packet)
            self.request_id = packet[6] >> 8
            self.row_generation = self.machine.factory_fallback.key_sound_resources.packed
        elif packet == self.CLEANUP:
            self.cleanup.reserve(sources[0][0])
        self.inflight = packet
        self.delivered = False

    def receive(self, packet):
        packet = tuple(packet)
        if self.inflight != packet or self.delivered:
            raise Trap('OT715 key sound stream completion lacks its retained transaction')
        self._code()
        self.delivered = True
        if self.is_start(packet):
            self.starts += 1
            self.phase = 'started'
        elif packet == self.CONTROL:
            self.controls += 1
            self.phase = 'controlled'
        elif packet == self.DATA:
            self.data_frames += 1
            self.replies += 1
            self.terminal, self.reply_pending = packet, True
            self.phase = 'reply'
            return (0x02B7, self.request_id)
        elif packet == self.STOP:
            self.stops += 1
            self.phase = 'stopped'
        elif packet == self.RELEASE:
            self.releases += 1
            self.phase = 'idle' if self.cleanup.completions == self.starts else 'released'
        elif packet == self.CLEANUP:
            self.cleanup.complete()
            if self.releases == self.starts:
                self.phase = 'idle'
        else:
            raise Trap('OT715 key sound stream completed an unsupported packet')
        return None

    def completed(self, packet):
        if self.inflight != tuple(packet) or not self.delivered:
            raise Trap('OT715 key sound stream transport has no reserved authorization')
        self.inflight = None

    def ack(self, packet):
        self._code()
        if not self.reply_pending or self.terminal != tuple(packet):
            raise Trap('OT715 key sound stream acknowledgement lacks its retained terminal frame')
        self.reply_pending = False
        self.acknowledgements += 1
        self.phase = 'acknowledged'

    def snapshot(self):
        return dict(policy='PROVISIONAL silent original row-zero key tone', phase=self.phase,
                    request_id=self.request_id, allocation=self.allocation,
                    source=self.SOURCE, source_bytes=8, transport_bytes=14,
                    starts=self.starts, controls=self.controls, data_frames=self.data_frames,
                    replies=self.replies, acknowledgements=self.acknowledgements,
                    stops=self.stops, releases=self.releases, reply_pending=self.reply_pending,
                    cleanup=self.cleanup.snapshot(),
                    limitation='one original generated row-zero tone per native request; no rendered audio')
