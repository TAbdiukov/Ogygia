"""Image-bound native VOX stream1 transport, separate from SEQ playback.

The original ARM producer owns descriptor copies, the encoded ring, EOF,
STOP and RELEASE. This endpoint accepts only its eighteen-byte 0990-to-093C
records. It supplies no B5 readiness or B7 completion: the native stream1
empty-ring/EOF branch performs completion independently. Codec identification
is a separate requirement; opaque bytes are never interpreted as SEQ notes.
"""
import struct
from functools import lru_cache

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from .vox_resources import VoxResources
from .vox_codec import ENGINE_POLICY, PACKING
from .vox_cleanup import VoxCleanupGuard
from . import file_sound_prestart
from . import file_sound_precontrol


AUDIO_POLICY = 'native-vox-stream1-framed-v1:' + ENGINE_POLICY + ':' + PACKING


def _merged_code_spans(proofs):
    """Combine exact original byte proofs without adding unproved gap bytes.

    The cache retains only immutable expected bytes, never a successful memory
    comparison. Every caller still reads and verifies the complete byte union.
    Its key includes the current proof contents, so restored or replaced lists
    cannot accidentally reuse a preceding mapping.
    """
    try:
        return _merge_checked_code_spans(proofs)
    except TypeError:
        # Runtime proofs are immutable tuples. Normalize list-based diagnostic
        # inputs before caching; mutable bytes and malformed rows still fail.
        return _merge_checked_code_spans(_checked_code_proofs(proofs))


def _checked_code_proofs(proofs):
    if not isinstance(proofs, (tuple, list)):
        raise Trap('OT715 VOX original code proof has malformed bounds or bytes')
    checked = []
    for item in proofs:
        if (not isinstance(item, (tuple, list)) or len(item) != 2
                or type(item[0]) is not int or not 0 <= item[0] < 1 << 32
                or not isinstance(item[1], bytes) or not item[1]
                or item[0] + len(item[1]) > 1 << 32):
            raise Trap('OT715 VOX original code proof has malformed bounds or bytes')
        checked.append((item[0], item[1]))
    return tuple(checked)


@lru_cache(maxsize=16)
def _merge_checked_code_spans(proofs):
    merged = []
    for address, expected in sorted(_checked_code_proofs(proofs)):
        if not merged or address > merged[-1][0] + len(merged[-1][1]):
            merged.append((address, expected))
            continue
        start, previous = merged[-1]
        offset = address - start
        overlap = min(len(previous) - offset, len(expected))
        if previous[offset:offset + overlap] != expected[:overlap]:
            raise Trap('OT715 VOX original code proofs disagree on overlapping bytes')
        if len(expected) > overlap:
            merged[-1] = start, previous + expected[overlap:]
    return tuple(merged)


class VoxStream:
    CONTROL, STOP, RELEASE = (0x0225, 1), (0x0225, 0), (0x0437, 1, 0x1CBA, 1)
    START = (0x0437, 1, 0x1CBA, 0)
    START_SOURCES = tuple(0x03093FA4 + 2 * i for i in range(4))
    CONTROL_SOURCES = (0x0309797E, 0x03097980)
    DATA_SOURCES = tuple(0x03097982 + 2 * i for i in range(9))
    RELEASE_SOURCES = tuple(0x03093FA4 + 2 * i for i in range(4))
    CHANNEL = 'ot715-vox'
    CLEANUP = (0x0243, 0xE0E7, 0x035E, 0x8300, 0)
    CAPACITY, FRAME_BYTES = 504, 18
    RANGES = ((0x03C04180, 0x03C04290), (0x03C03CF4, 0x03C03EC6),
              (0x03C03492, 0x03C034F4), (0x03CD89BC, 0x03CD8C68),
              (0x03CD8CD8, 0x03CD9100), (0x03CD8624, 0x03CD86EC),
              (0x03CD88F8, 0x03CD8938), (0x03CD85AA, 0x03CD861C),
              (0x03CB5146, 0x03CB518A))

    def __init__(self, machine, guard):
        self.machine, self.guard = machine, guard
        self.phase = 'idle'
        self.pending_descriptor = self.descriptor = None
        self.inflight = None
        self.delivered = False
        self.request_id = self.allocation = None
        self.read_cursor = self.origin = 0
        self.payload = b''
        self.starts = self.controls = self.data_frames = self.stops = self.releases = 0
        self.eof = False
        self.cancel_candidate = None
        self.cancelled = 0
        self.rendered = False
        self.output_error = None
        self.audio_epoch = None
        self.decoded_frames = 0
        self._decoder = None  # Derived codec history; rebuild from accepted DATA after load.
        self.cleanup = VoxCleanupGuard(self)
        file_sound_precontrol.initialize(self)
        file_sound_prestart.initialize(self)
        self._resources, self._plans = None, {}
        self.hooks = [machine._code_hook(self.observe_request, 0x03C04228)]

    def resources(self):
        if self._resources is None:
            self._resources = VoxResources(self.machine.firmware.data)
        return self._resources

    def plan(self, descriptor=None):
        descriptor = self.descriptor if descriptor is None else descriptor
        if descriptor not in self._plans:
            self._plans[descriptor] = self.resources().plan(descriptor)
        return self._plans[descriptor]

    def admits(self, descriptor):
        try:
            self.plan(descriptor)
            return True
        except ValueError:
            return False

    def _code_proofs(self):
        guard = self.guard
        image = self.machine.firmware.data
        # The native stream1 driver requests activation4/client5, whereas
        # SEQ uses activation5/client6. Bind the copied map and callers too.
        return (tuple(guard.sound_endpoint.code) + tuple(guard.code)
                + tuple(guard.boot_stream_code) + tuple(guard.stream_data_code)
                + tuple(guard.stream_stop_code) + tuple(guard.stream_release_code)
                + tuple((start, image[start-0x03A00000:end-0x03A00000])
                        for start, end in self.RANGES)
                + tuple(self.machine.factory_fallback._activation_clock_guards))

    def _code(self):
        proofs = _merged_code_spans(self._code_proofs())
        memory = getattr(self.machine, 'memory', None)
        compare = getattr(memory, 'first_mismatch', None)
        if compare is not None and getattr(self.machine.read, '__func__', None) is CoreMachine.read:
            address = compare(proofs)
            if address is not None:
                raise Trap(f'OT715 VOX original code/resource changed at {address:#010x}')
            return
        for address, expected in proofs:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 VOX original code/resource changed at {address:#010x}')

    def observe_request(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        descriptor = m.read(0x0307EBDC, 12)
        if descriptor[4:6] != b'\1\2' or not self.admits(descriptor):
            return
        self._code()
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(5) != 0x0307EB84
                or cpu.reg(6) != 0x0307EBE8):
            raise Trap('OT715 VOX descriptor lacks its original copy consumer')
        if self.pending_descriptor is not None:
            raise Trap('OT715 VOX has an unconsumed native descriptor')
        self.pending_descriptor = descriptor

    @staticmethod
    def is_start(packet):
        return tuple(packet) == VoxStream.START

    def handles(self, packet):
        packet = tuple(packet)
        if file_sound_prestart.handles_release(self, packet):
            return True
        if file_sound_prestart.handles_cleanup(self, packet):
            return True
        if self.inflight == packet:
            return True
        if packet == self.CLEANUP and (self.cleanup.queued or self.cleanup.inflight is not None):
            return True
        if self.is_start(packet):
            return (self.pending_descriptor is not None
                    and self.machine.read(0x0309872B, 1) == b'\1')
        return (self.phase != 'idle' and (packet in (self.CONTROL, self.STOP, self.RELEASE)
                or len(packet) == 9 and packet[0] == 0x093C))

    def _sources(self, packet, sources, addresses):
        cpu = self.machine.cpu
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 0x3F != 0x33
                or sources != dict(enumerate(zip(addresses, packet)))):
            raise Trap('OT715 VOX lacks original halfword publication sources')

    def _ring(self, *, fresh=False):
        m = self.machine
        control = m.u32(0x03098718)
        if control & 3 or not 0x03000000 <= control <= 0x031FFFF0:
            raise Trap('OT715 VOX control allocation outside RAM')
        ring = m.u32(control+12)
        if ring & 3 or not 0x03000000 <= ring <= 0x031FFFF4:
            raise Trap('OT715 VOX ring allocation outside RAM')
        capacity, amount, read, write, buffer = struct.unpack('<4HI', m.read(ring, 12))
        if (capacity != self.CAPACITY or amount > capacity or read >= capacity or write >= capacity
                or (write-read) % capacity != amount % capacity
                or not 0x03000000 <= buffer <= 0x03200000-capacity):
            raise Trap('OT715 VOX ring bounds or cursors changed')
        extents = sorted(((control, control+16), (ring, ring+12), (buffer, buffer+capacity)))
        if any(a[1] > b[0] for a, b in zip(extents, extents[1:])):
            raise Trap('OT715 VOX allocations overlap')
        allocation = (control, ring, buffer)
        # A proven fresh idle setup may follow a START retired by signed
        # cleanup alone. Retain its old proof until the next START reservation,
        # while bounding the new native ring independently.
        if not fresh and self.allocation is not None and allocation != self.allocation:
            raise Trap('OT715 VOX ring ownership changed during playback')
        return allocation, (capacity, amount, read, write, buffer)

    def _action(self, state, action, delay, *, release=False):
        m = self.machine
        frame, deadline = m.u32(0x03093E50), m.u32(0x03093DAC)
        flags = m.read(0x03093DA4, 2)
        timing_bad = (flags[0] != 0 or flags[1] not in (0, 1) if release
                      else deadline != (frame+delay) % 0x297000)
        if (not m.factory_fallback._clock_cache(2)
                or m.read(0x03098714, 2) != bytes((1, state))
                or m.read(0x0309872B, 1) != b'\1'
                or m.read(0x03093DA8, 1) != bytes((action,))
                or frame >= 0x297000 or deadline >= 0x297000 or timing_bad
                or not file_sound_precontrol.matches_clock(self, active=not release)):
            raise Trap('OT715 VOX native action or clock context changed')

    def validate(self, packet, sources):
        packet = tuple(packet)
        if any(type(word) is not int or not 0 <= word <= 0xFFFF for word in packet):
            raise Trap('OT715 VOX requires unsigned halfwords')
        self._code()
        if packet == self.inflight:
            return True  # Authorization survives native queue reuse.
        if file_sound_prestart.handles_release(self, packet):
            return file_sound_prestart.validate_release(self, sources)
        if file_sound_prestart.handles_cleanup(self, packet):
            return file_sound_prestart.validate_cleanup(self, sources)
        m = self.machine
        if packet == self.CLEANUP:
            self.cleanup.validate()
            precontrol = file_sound_precontrol.cleanup_pending(self)
            first = sources.get(0)
            pointer = first[0] if first else None
            if (pointer is None or self.cleanup.queued != [pointer]
                    or self.cleanup.generation != self.starts
                    or not precontrol and (self.phase not in ('stopped', 'released')
                                          or self.stops != self._serviced_count())):
                raise Trap('OT715 VOX cleanup lacks its native matching queue token')
            tail = pointer+4 if pointer+10 < self.cleanup.QUEUE_END else self.cleanup.QUEUE_BASE
            self._sources(packet, sources, (pointer, pointer+2, tail, tail+2, tail+4))
            self.guard(packet[2:])
            return True
        if self.is_start(packet):
            if self.phase != 'idle' or self.pending_descriptor is None:
                raise Trap('OT715 VOX start lacks a fresh native descriptor')
            self._sources(packet, sources, self.START_SOURCES)
            self.plan(self.pending_descriptor)
            # Selector1's original CD8D34 branch skips the SEQ04F5 producer.
            # Its descriptor/request live in native RAM; START is four words.
            if (m.read(0x0307EBE1, 1) != b'\2' or m.read(0x0307EBA5, 1) != b'\0'):
                raise Trap('OT715 VOX native setup parameters changed')
            self._action(2, 6, 3)
            _, ring = self._ring(fresh=True)
            if ring[1] or ring[2] != ring[3]:
                raise Trap('OT715 VOX start requires its empty original ring')
        elif packet == self.CONTROL:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            if self.phase != 'started':
                raise Trap('OT715 VOX control requires its completed start')
        elif len(packet) == 9 and packet[0] == 0x093C:
            self._sources(packet, sources, self.DATA_SOURCES)
            if self.phase != 'controlled' or self.eof:
                raise Trap('OT715 VOX data requires its owned controlled stream')
            plan = self.plan()
            offset = len(self.payload)
            encoded = struct.pack('<9H', *packet)
            if encoded != plan.transport_data[offset:offset+self.FRAME_BYTES]:
                raise Trap('OT715 VOX payload or framing differs from its original resource')
            _, ring = self._ring()
            capacity, amount, read, write, buffer = ring
            original = b'\x90\x09' + encoded[2:]
            consumed = bytes(m.read(buffer+(self.read_cursor+i) % capacity, 1)[0]
                             for i in range(self.FRAME_BYTES))
            if (read != (self.read_cursor+self.FRAME_BYTES) % capacity
                    or amount > capacity-self.FRAME_BYTES or consumed != original):
                raise Trap('OT715 VOX lacks its exact original eighteen-byte ring consumption')
            if offset+self.FRAME_BYTES == len(plan.transport_data):
                if (amount or read != write or m.u32(0x0307EBC8) != len(plan.source_body)
                        or m.u32(0x0307EBCC) != len(plan.source_body)
                        or m.read(0x0307EBE3, 1) != b'\0'
                        or m.read(0x03098736, 1) != b'\1'):
                    raise Trap('OT715 VOX terminal transport lacks its native file EOF')
        elif packet == self.STOP:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            if self.phase != 'controlled' or not (self.eof or self.cancel_candidate == (self.starts, self.request_id)):
                raise Trap('OT715 VOX STOP lacks original EOF or owned cancellation')
            self._action(8, 6, 3)
            if m.read(0x03098738, 1) != b'\0':
                raise Trap('OT715 VOX STOP still has an armed original feeder')
        elif packet == self.RELEASE:
            self._sources(packet, sources, self.RELEASE_SOURCES)
            if self.phase != 'stopped':
                raise Trap('OT715 VOX RELEASE requires its completed STOP')
            self._action(0, 6, 0, release=True)
            if m.read(0x0309870C, 8) != bytes(8):
                raise Trap('OT715 VOX RELEASE retains original driver ownership')
        else:
            raise Trap('OT715 VOX unsupported packet')
        if packet == self.CONTROL or len(packet) == 9 and packet[0] == 0x093C:
            interval = m.read(0x03CDD80C+m.read(0x03093E49, 1)[0], 1)[0]
            self._action(3, 7, interval)
            if (m.read(0x03098738, 1) != b'\1'
                    or m.read(0x03098733, 1)[0] != self.request_id):
                raise Trap('OT715 VOX feeder does not own its original request')
        return True

    def submitted(self, packet, sources):
        packet = tuple(packet)
        self.validate(packet, sources)
        if self.inflight is not None:
            raise Trap('OT715 VOX mailbox transfer already owned')
        if self.is_start(packet):
            file_sound_prestart.start_submitted(self)
            file_sound_precontrol.start_submitted(self)
            self.descriptor, self.pending_descriptor = self.pending_descriptor, None
            self.allocation, ring = self._ring(fresh=True)
            self.origin = self.read_cursor = ring[2]
            self.request_id = self.machine.read(0x03098733, 1)[0]
            self.payload = b''
            self.eof = self.rendered = False
            self.cancel_candidate = self.output_error = None
            self.audio_epoch = None
            self.decoded_frames = 0
            self._close_decoder()
        elif file_sound_prestart.handles_cleanup(self, packet):
            file_sound_prestart.reserve_cleanup(self, sources[0][0])
        elif packet == self.CLEANUP:
            self.cleanup.reserve(sources[0][0])
        elif file_sound_prestart.handles_release(self, packet):
            file_sound_prestart.reserve_release(self)
        self.inflight, self.delivered = packet, False

    def receive(self, packet):
        packet = tuple(packet)
        if packet != self.inflight or self.delivered:
            raise Trap('OT715 VOX receive lacks its retained native transfer')
        self._code()
        self.delivered = True
        if self.is_start(packet):
            if self.starts:
                # A new native request owns this channel. Retire only its
                # preceding naturally draining tail, never another stream.
                self.machine.host_audio.stop(self.CHANNEL)
            self.starts += 1
            self.phase = 'started'
        elif packet == self.CONTROL:
            self.controls += 1
            self.phase = 'controlled'
        elif len(packet) == 9 and packet[0] == 0x093C:
            self.payload += struct.pack('<9H', *packet)
            self.read_cursor = (self.read_cursor+self.FRAME_BYTES) % self.CAPACITY
            self.data_frames += 1
            self.eof = len(self.payload) == len(self.plan().transport_data)
            if self.audio_epoch is None:
                box = self.machine.dsp_mailbox
                self.audio_epoch = box.due if type(box.due) is int else box.ticks
            self._render_frame()
        elif packet == self.STOP:
            self._close_decoder()
            self.stops += 1
            natural = self.eof and self.cancel_candidate is None
            self.cancelled += int(not natural)
            self.phase = 'stopped'
            (self.machine.host_audio.finish if natural else self.machine.host_audio.stop)(self.CHANNEL)
        elif file_sound_prestart.handles_release(self, packet):
            file_sound_prestart.receive_release(self)
        elif packet == self.RELEASE:
            self.releases += 1
            self.phase = 'idle' if self.cleanup.completions == self.starts else 'released'
            self.allocation = None
        elif file_sound_prestart.handles_cleanup(self, packet):
            file_sound_prestart.receive_cleanup(self)
        elif packet == self.CLEANUP:
            precontrol = file_sound_precontrol.cleanup_pending(self)
            self.cleanup.complete()
            if precontrol:
                file_sound_precontrol.cleanup_completed(self)
            elif self.releases == self._serviced_count():
                self.phase = 'idle'
        return None  # Native EOF drives STOP. No fabricated ready/success RX.

    def completed(self, packet):
        if tuple(packet) != self.inflight or not self.delivered:
            raise Trap('OT715 VOX completion lacks its delivered native transfer')
        if file_sound_prestart.handles_cleanup(self, packet):
            self.prestart_cleanup.completed_pointer = None
        self.inflight = None

    def cancel_started(self, uc, address, size, data):
        if self.phase != 'controlled' or self.eof:
            return
        m, cpu = self.machine, self.machine.cpu
        self._code()
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(14) != 0x03CB515B
                or tuple(cpu.reg(i) for i in (0, 1, 4, 5)) != (3, 0x03098714, 0x03098734, 0)
                or m.read(0x03098714, 2) != b'\1\3'
                or m.read(0x0309872B, 1) != b'\1'
                or m.read(0x03098733, 1)[0] != self.request_id
                or self.inflight is not None and not self._pending_data_cancellation()
                or m.u32(0x25D4) != 0x1B20
                or m.u32(cpu.reg(13)+4) != 0x03093D6C
                or m.u32(cpu.reg(13)+12) != 0x03CB515B
                or m.u32(0x03093D74) != 0x03CD8689):
            raise Trap('OT715 VOX cancellation lacks its original driver callback')
        self.cancel_candidate = (self.starts, self.request_id)

    def _pending_data_cancellation(self):
        packet, box = self.inflight, self.machine.dsp_mailbox
        return (packet is not None and not self.delivered and len(packet) == 9
                and packet[0] == 0x093C and packet[-1] in (0x0200, 0x4200)
                and box.active == packet and box.packet is None and box.reply is None
                and type(box.due) is int and box.ticks < box.due <= box.ticks+box.reply_ticks)

    def _serviced_count(self):
        return file_sound_precontrol.serviced_count(self)

    def _decoded_prefix(self):
        from .vox_codec import decode
        plan = self.plan()
        count = len(self.payload)//self.FRAME_BYTES
        result = decode(plan.encoded_frames[:count], plan.frame_flags[:count])
        if (result.sample_rate != 8000 or result.sample_count != count*160
                or not isinstance(result.pcm, bytes) or len(result.pcm) != count*320):
            raise ValueError('OT715 VOX decoder returned an invalid accepted-frame extent')
        return result

    def _output_failed(self, error):
        self.output_error = str(error)
        self.machine.trace('audio', 'ot715_vox_output_error', request_id=self.request_id,
                           reason=self.output_error)

    def _render_frame(self):
        """Submit only the new decoded frame, after its native TX completes."""
        try:
            decoded = self._decode_new_frame()
            self.decoded_frames = len(self.payload)//self.FRAME_BYTES
            self.rendered = self.machine.host_audio.firmware_pcm_append(
                decoded.pcm, decoded.sample_rate, channel=self.CHANNEL,
                transition_ms=0) or self.rendered
            self.output_error = None
        except Exception as error:
            # Host decode/output failure cannot fabricate a device error RX,
            # alter original time or repair the Games admission byte.
            self._output_failed(error)

    def _close_decoder(self):
        if self._decoder is not None:
            self._decoder.close()
            self._decoder = None

    def _decode_new_frame(self):
        """Advance one live codec history; only restored history needs replay.

        Replaying every preceding frame on each DATA delivery grows quadratically
        and can starve the real-time sink. The cache is never saved or used to
        authorize data: the native transport validates each frame before receive.
        """
        from .vox_codec import Decoder
        plan = self.plan()
        count = len(self.payload)//self.FRAME_BYTES
        if self._decoder is None:
            self._decoder = Decoder()
        try:
            decoded = None
            for index in range(self._decoder.decoded_frames, count):
                decoded = self._decoder.decode(plan.encoded_frames[index], plan.frame_flags[index])
            if decoded is None or decoded.sample_rate != 8000 or len(decoded.pcm) != 320:
                raise ValueError('OT715 VOX incremental decoder returned an invalid frame')
            return decoded
        except Exception:
            # A failed decode must not leave a partially advanced cache behind.
            self._close_decoder()
            raise

    def resume_audio(self):
        if not self.audio_pending:
            return
        try:
            decoded = self._decoded_prefix()
            elapsed = max(0, self.machine.dsp_mailbox.ticks-self.audio_epoch)
            # The retained epoch is the first native TX delivery deadline.
            # Regenerate only already transmitted frames, at saved board time.
            offset = min(len(decoded.pcm), elapsed*24000//5200*2)
            if offset < len(decoded.pcm):
                self.rendered = self.machine.host_audio.firmware_pcm_append(
                    decoded.pcm[offset:], decoded.sample_rate, channel=self.CHANNEL,
                    transition_ms=0) or self.rendered
                if self.phase in ('stopped', 'released', 'idle') and self.eof:
                    self.machine.host_audio.finish(self.CHANNEL)
            self.output_error = None
        except Exception as error:
            self._output_failed(error)

    @property
    def audio_pending(self):
        return (self.audio_epoch is not None and bool(self.payload)
                and self.cancel_candidate is None)

    def validate_state(self):
        prestart_owned = file_sound_prestart.validate_state(self)
        precontrol_retired = file_sound_precontrol.validate_state(self)
        """Reject damaged retained provenance before installing a saved phone."""
        def fail():
            raise ValueError('Saved OT715 VOX transport ownership is malformed')
        if self.machine is None or self.machine is not getattr(self.guard, 'machine', None):
            fail()
        if self.inflight is not None and (type(self.inflight) is not tuple or not self.inflight
                or any(type(w) is not int or not 0 <= w <= 65535 for w in self.inflight)):
            fail()
        box = self.machine.dsp_mailbox
        if type(box.ticks) is not int or box.ticks < 0:
            fail()
        for name in ('starts', 'controls', 'data_frames', 'stops', 'releases', 'cancelled'):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                fail()
        cleanup = self.cleanup
        if getattr(cleanup, 'stream', None) is not self or getattr(cleanup, 'machine', None) is not self.machine:
            fail()
        for name in ('requests', 'enqueued', 'reserved', 'completions', 'generation'):
            if type(getattr(cleanup, name)) is not int or getattr(cleanup, name) < 0:
                fail()
        if (not cleanup.completions <= cleanup.reserved <= cleanup.enqueued <= cleanup.requests
                or cleanup.generation > self.starts
                or not isinstance(cleanup.queued, list) or len(cleanup.queued) > 1
                or any(type(p) is not int or p & 1
                       or not cleanup.QUEUE_BASE <= p <= cleanup.QUEUE_END-4 for p in cleanup.queued)):
            fail()
        if cleanup.inflight is not None:
            if (type(cleanup.inflight) is not int or cleanup.inflight & 1
                    or not cleanup.QUEUE_BASE <= cleanup.inflight <= cleanup.QUEUE_END-4
                    or self.inflight != self.CLEANUP or cleanup.queued):
                fail()
        if cleanup.candidate is not None:
            candidate = cleanup.candidate
            if (type(candidate) is not tuple or len(candidate) != 2
                    or type(candidate[0]) is not int or candidate[0] & 3
                    or not 0x03000028 <= candidate[0] <= 0x031FFFE0
                    or type(candidate[1]) is not bool):
                fail()
        if self.phase not in ('idle', 'started', 'controlled', 'stopped', 'released'):
            fail()
        if not isinstance(self.payload, bytes):
            fail()
        if (type(self.decoded_frames) is not int or not 0 <= self.decoded_frames <= len(self.payload)//18
                or self.audio_epoch is not None and (type(self.audio_epoch) is not int
                    or not 0 <= self.audio_epoch <= self.machine.dsp_mailbox.ticks)
                or bool(self.payload) != (self.audio_epoch is not None)
                or self.output_error is not None and not isinstance(self.output_error, str)):
            fail()
        serviced = self._serviced_count()
        if (not self.releases <= self.stops <= self.controls <= serviced
                or serviced-self.releases > 1 or self.cancelled > self.stops
                or type(self.eof) is not bool or type(self.delivered) is not bool
                or type(self.rendered) is not bool or not isinstance(self.payload, bytes)
                or len(self.payload) % self.FRAME_BYTES
                or type(self.read_cursor) is not int or not 0 <= self.read_cursor < self.CAPACITY
                or type(self.origin) is not int or not 0 <= self.origin < self.CAPACITY):
            fail()
        if self.pending_descriptor is not None:
            if not isinstance(self.pending_descriptor, bytes) or not self.admits(self.pending_descriptor):
                fail()
        if self.cancel_candidate is not None:
            if (type(self.cancel_candidate) is not tuple
                    or self.cancel_candidate != (self.starts, self.request_id)
                    or self.phase not in ('controlled', 'stopped', 'released', 'idle')):
                fail()
        if self.descriptor is None:
            if self.starts or self.payload or self.request_id is not None or self.phase != 'idle':
                fail()
        else:
            if (not isinstance(self.descriptor, bytes) or not self.admits(self.descriptor)
                    or type(self.request_id) is not int or not 0 <= self.request_id <= 255):
                fail()
            if (self.phase in ('started', 'controlled')
                    and self.machine.read(0x03098733, 1)[0] != self.request_id):
                fail()
            plan = self.plan()
            if (len(self.payload) > len(plan.transport_data)
                    or self.payload != plan.transport_data[:len(self.payload)]
                    or self.eof != (len(self.payload) == len(plan.transport_data))
                    or self.data_frames < len(self.payload)//self.FRAME_BYTES
                    or self.read_cursor != (self.origin+len(self.payload)) % self.CAPACITY):
                fail()
            if (self.phase in ('stopped', 'released', 'idle') and self.starts
                    and not (self.inflight is not None and self.is_start(self.inflight))
                    and not precontrol_retired
                    and not self.eof and self.cancel_candidate != (self.starts, self.request_id)):
                fail()
        expected = {'idle': (0, 0, 0), 'started': (1, 1, 1),
                    'controlled': (0, 1, 1), 'stopped': (0, 0, 1),
                    'released': (0, 0, 0)}[self.phase]
        if (serviced-self.controls, serviced-self.stops,
                serviced-self.releases) != expected:
            # A START can be reserved before its delayed transport delivery.
            if not (self.phase == 'idle' and self.inflight is not None
                    and self.is_start(self.inflight) and not self.delivered
                    and (self.starts, self.controls, self.stops, self.releases) == (0, 0, 0, 0)):
                fail()
        if ((self.phase == 'idle' and cleanup.completions != self.starts)
                or (self.phase == 'released' and cleanup.completions >= self.starts)
                or cleanup.completions > self.starts):
            fail()
        if self.inflight is not None:
            packet = self.inflight
            if (type(packet) is not tuple or not packet
                    or any(type(w) is not int or not 0 <= w <= 65535 for w in packet)
                    or packet not in (box.packet, box.active)):
                fail()
            # Mutable native source slots may be reused after reservation.
            # The retained transfer must still be the exact original frame
            # and lifecycle operation, rather than just a matching box token.
            if self.is_start(packet):
                if (self.descriptor is None or self.payload
                        or self.phase != ('started' if self.delivered else 'idle')
                        or self.pending_descriptor is not None
                        or self.machine.read(0x03098733, 1)[0] != self.request_id):
                    fail()
            elif packet == self.CONTROL:
                if self.phase != ('controlled' if self.delivered else 'started') or self.payload:
                    fail()
            elif len(packet) == 9 and packet[0] == 0x093C:
                offset = len(self.payload) - (self.FRAME_BYTES if self.delivered else 0)
                if (self.descriptor is None or self.phase != 'controlled' or offset < 0
                        or (not self.delivered and self.eof)
                        or struct.pack('<9H', *packet)
                           != self.plan().transport_data[offset:offset+self.FRAME_BYTES]):
                    fail()
            elif packet == self.STOP:
                if self.phase != ('stopped' if self.delivered else 'controlled'):
                    fail()
                if not (self.eof or self.cancel_candidate == (self.starts, self.request_id)):
                    fail()
            elif packet == self.RELEASE:
                if not prestart_owned and self.phase not in (('idle', 'released') if self.delivered else ('stopped',)):
                    fail()
            elif packet == self.CLEANUP:
                precontrol = file_sound_precontrol.cleanup_pending(self)
                if not prestart_owned and (not self.starts or cleanup.generation != self.starts
                        or not precontrol and self.stops != serviced
                        or not precontrol and self.phase not in (('idle', 'stopped') if self.delivered else ('stopped', 'released'))
                        or cleanup.reserved-cleanup.completions != int(not self.delivered)
                        or (cleanup.inflight is None) != self.delivered):
                    fail()
            else:
                fail()
            if (type(box.sequence) is not int or not 0 <= box.sequence <= 255
                    or box.reply is not None or box.reply_request is not None
                    or box.reply_reads or box.staged != dict(enumerate(packet))):
                fail()
            if box.packet == packet:
                if (box.active is not None or box.due is not None or self.delivered
                        or box.header != len(packet) << 8 | box.sequence):
                    fail()
            elif (box.packet is not None or type(box.due) is not int
                    or type(box.reply_ticks) is not int or box.reply_ticks <= 0
                    or not box.ticks <= box.due <= box.ticks+box.reply_ticks
                    or box.header != len(packet) << 8 | ((box.sequence-1) & 255)
                    or box.control != (0x0102 if packet == self.CLEANUP else 0x0101)):
                fail()
        if self.phase != 'idle' or self.inflight is not None:
            try:
                self._code()
                if self.phase in ('started', 'controlled') or (self.inflight is not None
                                                               and self.is_start(self.inflight)):
                    self._ring()
            except Trap as error:
                raise ValueError('Saved OT715 VOX native transport provenance changed') from error

    def snapshot(self):
        return dict(policy='native VOX stream1 transport; no synthetic DSP readiness/completion',
                    phase=self.phase, request_id=self.request_id,
                    descriptor=self.descriptor.hex() if self.descriptor else None,
                    starts=self.starts, controls=self.controls, data_frames=self.data_frames,
                    transport_bytes=len(self.payload), eof=self.eof, stops=self.stops,
                    releases=self.releases, cancelled=self.cancelled,
                    discarded_before_control=self.discarded_before_control,
                    prestart_cancellations=self.prestart_cancellations,
                    prestart_releases=self.prestart_releases,
                    prestart_cleanup=self.prestart_cleanup.snapshot(),
                    codec=self.plan().codec if self.descriptor else None,
                    audio_epoch=self.audio_epoch, decoded_frames=self.decoded_frames,
                    rendered=self.rendered, output_error=self.output_error,
                    cleanup=self.cleanup.snapshot())

    def close(self):
        self._close_decoder()
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
