"""Image-bound native SEQ transport, separate from startup and key-tone history.

Original ARM code owns resource reads, staging, the ring, timers and cleanup.
The optional host instruments are substitutes. As with the startup endpoint,
the playback epoch is a provisional EOF policy, not recovered DSP timing.
"""
import struct

from phoneemu.errors import Trap
from .melody_cleanup import MelodyCleanupGuard
from . import file_sound_prestart
from . import file_sound_precontrol


class MelodyStream:
    CONTROL, STOP, RELEASE = (0x0225, 3), (0x0225, 2), (0x0437, 1, 0x1CBA, 1)
    START_SOURCES = tuple(base + 2*i for base in (0x03093FA4, 0x030979EE) for i in range(4))
    CONTROL_SOURCES = (0x0309797E, 0x03097980)
    DATA_SOURCES = tuple(0x03097982 + 2*i for i in range(9))
    RELEASE_SOURCES = tuple(0x03093FA4 + 2*i for i in range(4))
    CHANNEL = 'ot715-melody'
    CLEANUP = (0x0243, 0xE0E7, 0x035E, 0x8300, 0)

    def __init__(self, machine, guard):
        self.machine, self.guard = machine, guard
        self.phase = 'idle'
        self.pending_descriptor = self.descriptor = None
        self.inflight = self.terminal = None
        self.delivered = self.reply_pending = False
        self.payload = b''
        self.request_id = self.allocation = None
        self.read_cursor = self.origin = 0
        self.starts = self.controls = self.data_frames = 0
        self.replies = self.acknowledgements = self.stops = self.releases = 0
        self.scheduled = 0
        self.cancel_candidate = None
        self.cancelled = 0
        self.playback_ticks = 0
        self.rendered = False
        self.output_error = None
        self.wake_origin = self.wake_epoch = None
        self.cleanup = MelodyCleanupGuard(self)
        file_sound_precontrol.initialize(self)
        file_sound_prestart.initialize(self)
        self._resources = None
        self._plans = {}
        self.hooks = [machine._code_hook(self.observe_request, 0x03C04228)]

    def resources(self):
        if self._resources is None:
            from .melody_resources import MelodyResources
            self._resources = MelodyResources(self.machine.firmware.data)
        return self._resources

    def plan(self, descriptor=None):
        descriptor = descriptor or self.descriptor
        if getattr(self,'wake_origin',None) is not None and descriptor == self.descriptor:
            from . import melody_wake
            return melody_wake.plan(self,descriptor)
        if descriptor not in self._plans:
            self._plans[descriptor] = self.resources().plan(descriptor, approximate=True)
        return self._plans[descriptor]

    def admits(self, descriptor):
        try:
            self.plan(descriptor)
            return True
        except ValueError:
            return False

    def _code(self):
        self.guard.sound_endpoint.validate_code()
        for address, expected in self.guard.code + self.guard.boot_stream_code + self.guard.stream_data_code + self.guard.stream_stop_code + self.guard.stream_release_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 melody original code changed at {address:#010x}')
        for start, end in ((0x03C041E6, 0x03C04290), (0x03C03CF4, 0x03C03EC6),
                           (0x03C03492, 0x03C03534),
                           (0x03CD8624, 0x03CD86EC), (0x03CD88F8, 0x03CD8938),
                           (0x03CD85AA, 0x03CD861C), (0x03CB5146, 0x03CB518A)):
            raw = self.machine.firmware.data[start-0x03A00000:end-0x03A00000]
            if self.machine.read(start, end-start) != raw:
                raise Trap(f'OT715 melody original producer changed at {start:#010x}')

    def observe_request(self, uc, address, size, data):
        m = self.machine
        descriptor = m.read(0x0307EBDC, 12)
        if descriptor[4:6] != b'\1\1':
            return
        # The first Drum request retains the unchanged startup endpoint.
        if (int.from_bytes(descriptor[:4], 'little') == 0x90A3A307
                and not self.guard.sound_endpoint.started):
            return
        if not self.admits(descriptor):
            return
        self._code()
        if (m.cpu.cpsr & 0x3F != 0x33 or m.cpu.reg(5) != 0x0307EB84
                or m.cpu.reg(6) != 0x0307EBE8):
            raise Trap('OT715 melody descriptor lacks its original copy consumer')
        if self.pending_descriptor is not None:
            raise Trap('OT715 melody has an unconsumed native descriptor')
        self.machine.host_audio.stop_finished()
        self.pending_descriptor = descriptor

    @staticmethod
    def is_start(packet):
        from .melody_wake import is_start as is_wake_start
        return (is_wake_start(tuple(packet)) or len(packet) == 8 and packet[:5] == (0x0437, 1, 0x1CBA, 0, 0x04F5)
                and packet[7] == 0xFF)

    def handles(self, packet):
        packet = tuple(packet)
        if file_sound_prestart.handles_release(self, packet):
            return True
        if file_sound_prestart.handles_cleanup(self, packet):
            return True
        if packet == self.inflight:
            return True
        if packet == self.CLEANUP and (self.cleanup.queued or self.cleanup.inflight is not None):
            return True
        if self.is_start(packet):
            return self.pending_descriptor is not None
        return ((self.phase != 'idle' or self.reply_pending)
                and (packet in (self.CONTROL, self.STOP, self.RELEASE)
                     or len(packet) == 9 and packet[0] == 0x093C))

    def _sources(self, packet, sources, addresses):
        m = self.machine
        if (m.cpu.reg(15) != 0x6022 or m.cpu.cpsr & 0x3F != 0x33
                or sources != dict(enumerate(zip(addresses, packet)))):
            raise Trap('OT715 melody lacks original halfword publication sources')

    def _ring(self, *, fresh=False):
        m = self.machine
        control = m.u32(0x03098718)
        if control & 3 or not 0x03000000 <= control <= 0x031FFFF0:
            raise Trap('OT715 melody control allocation outside RAM')
        ring = m.u32(control + 12)
        if ring & 3 or not 0x03000000 <= ring <= 0x031FFFF4:
            raise Trap('OT715 melody ring allocation outside RAM')
        capacity, amount, read, write, buffer = struct.unpack('<4HI', m.read(ring, 12))
        if (capacity != 504 or amount > 504 or read >= 504 or write >= 504
                or (write-read) % 504 != amount % 504
                or not 0x03000000 <= buffer <= 0x03200000-504):
            raise Trap('OT715 melody ring bounds or cursors changed')
        extents = sorted(((control, control+16), (ring, ring+12), (buffer, buffer+504)))
        if any(a[1] > b[0] for a, b in zip(extents, extents[1:])):
            raise Trap('OT715 melody allocations overlap')
        allocation = (control, ring, buffer)
        # A proven fresh idle setup may follow a START retired by signed
        # cleanup alone. Preserve the old proof until actual START reservation.
        if not fresh and self.allocation is not None and allocation != self.allocation:
            raise Trap('OT715 melody live allocation changed')
        return allocation, (capacity, amount, read, write, buffer)

    def _action(self, state, action, delay, *, release=False, wake_origin=None):
        m = self.machine
        origin=wake_origin or getattr(self,'wake_origin',None)
        if origin is not None:
            from . import melody_wake
            melody_wake.origin_shape(self,origin)
        radio=int(origin is None)
        frame, deadline = m.u32(0x03093E50), m.u32(0x03093DAC)
        flags = m.read(0x03093DA4, 2)
        if (not m.factory_fallback._clock_cache(2)
                or m.read(0x03098714, 2) != bytes((1, state))
                or m.read(0x0309872B, 1) != b'\0'
                or m.read(0x03093DA8, 1) != bytes((action,))
                or frame >= 0x297000 or deadline >= 0x297000
                or (flags[0] != 0 or flags[1] not in (0, 1) if release
                    else deadline != (frame+delay) % 0x297000)
                or not file_sound_precontrol.matches_clock(self, active=not release, radio=radio)):
            raise Trap('OT715 melody original clock/action context changed')

    def validate(self, packet, sources):
        packet = tuple(packet)
        if any(type(w) is not int or not 0 <= w <= 0xFFFF for w in packet):
            raise Trap('OT715 melody requires unsigned halfwords')
        self._code()
        if self.inflight is not None:
            if packet != self.inflight:
                raise Trap('OT715 melody transaction differs from reservation')
            return True
        if self.reply_pending and packet == self.terminal:
            return True  # Retained authorization, independent of later scratch RAM.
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
                        or self.stops != self._serviced_count()
                        or self.acknowledgements+self.cancelled != self._serviced_count())):
                raise Trap('OT715 melody cleanup lacks its native matching1919 queue token')
            tail = pointer+4 if pointer+10 < self.cleanup.QUEUE_END else self.cleanup.QUEUE_BASE
            self._sources(packet, sources, (pointer, pointer+2, tail, tail+2, tail+4))
            self.guard(packet[2:])
            return True
        if self.is_start(packet):
            if self.phase != 'idle' or self.pending_descriptor is None:
                raise Trap('OT715 melody setup overlaps another request')
            from . import melody_wake
            wake=melody_wake.is_start(packet)
            origin=melody_wake.validate_start(self,packet) if wake else None
            plan = melody_wake.plan(self,self.pending_descriptor) if wake else self.plan(self.pending_descriptor)
            self._sources(packet, sources, melody_wake.SOURCES if wake else self.START_SOURCES)
            start=packet[1:] if wake else packet
            tick = plan.tick_microseconds
            if (start[5] != tick & 0xFFFF or start[6] & 255 != tick >> 16
                    or m.u32(0x0307EBD0) != tick
                    or m.read(0x0309872C, 8) != struct.pack('<IHBB', tick, 0xFFFF, 0, start[6] >> 8)
                    or m.read(0x03098733, 1)[0] != start[6] >> 8
                    or m.read(0x0307EBE1, 1) != b'\1'
                    or self.guard.sound_endpoint.acknowledgements != 1):
                raise Trap('OT715 melody setup differs from native parsed SEQ request')
            self._action(2, 6, 3,wake_origin=origin)
            allocation, desc = self._ring(fresh=True)
            if desc[1] != 0 or desc[2] != desc[3]:
                raise Trap('OT715 melody setup requires an empty original ring')
            return True
        if packet == self.CONTROL:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            if self.phase != 'started':
                raise Trap('OT715 melody CONTROL precedes setup completion')
        elif len(packet) == 9 and packet[0] == 0x093C:
            self._sources(packet, sources, self.DATA_SOURCES)
            if self.phase != 'controlled' or packet[-1] != 0x0400:
                raise Trap('OT715 melody DATA outside active selector-zero stream')
            plan = self.plan()
            data = struct.pack('<7H', *packet[1:8])
            if not plan.transport_data.startswith(self.payload + data):
                raise Trap('OT715 melody DATA differs from original ordered resource/repeats')
            allocation, desc = self._ring()
            if desc[2] != (self.read_cursor + 14) % 504 or desc[1] > 490:
                raise Trap('OT715 melody DATA lacks one original ring consumption')
            actual = b''.join(m.read(allocation[2]+(self.read_cursor+i)%504, 1) for i in range(14))
            if actual != data:
                raise Trap('OT715 melody DATA differs from consumed ring bytes')
            if len(self.payload)+14 == len(plan.transport_data):
                if (desc[1] != 0 or desc[2] != desc[3]
                        or m.u32(0x0307EBC8) != len(plan.section_data)
                        or m.u32(0x0307EBCC) != len(plan.section_data)
                        or m.read(0x0307EBE3, 1) != b'\0'
                        or m.read(0x0307EBD9, 1) != b'\xff'
                        or m.read(0x0309871D, 14) != bytes(14)):
                    raise Trap('OT715 melody terminal DATA lacks exhausted producer and native padding')
        elif packet == self.STOP:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            cancel = self.phase in ('controlled', 'reply') and self.cancel_candidate == (self.starts, self.request_id)
            if self.phase != 'acknowledged' and not cancel:
                raise Trap('OT715 melody STOP lacks completion or original cancellation')
            self._action(8, 6, 3)
            if m.read(0x03098738, 1) != b'\0':
                raise Trap('OT715 melody STOP precedes native flag clear')
            return True
        elif packet == self.RELEASE:
            self._sources(packet, sources, self.RELEASE_SOURCES)
            if self.phase != 'stopped':
                raise Trap('OT715 melody RELEASE precedes STOP')
            self._action(0, 6, 0, release=True)
            if m.read(0x0309870C, 8) != bytes(8):
                raise Trap('OT715 melody RELEASE precedes native cleanup')
            return True
        else:
            raise Trap('OT715 melody packet outside modeled SEQ lifecycle')
        interval = m.read(0x03CDD80C+m.read(0x03093E49, 1)[0], 1)[0]
        self._action(3, 7, interval)
        if m.read(0x03098738, 1) != b'\1' or m.read(0x03098733, 1)[0] != self.request_id:
            raise Trap('OT715 melody active driver generation changed')
        return True

    def submitted(self, packet, sources):
        if self.reply_pending and tuple(packet) == self.terminal:
            raise Trap('OT715 melody terminal transaction cannot be submitted again')
        self.validate(packet, sources)
        if self.inflight is not None:
            raise Trap('OT715 melody transaction already reserved')
        if self.is_start(packet):
            file_sound_prestart.start_submitted(self)
            file_sound_precontrol.start_submitted(self)
            from . import melody_wake
            if melody_wake.is_start(tuple(packet)):
                self.wake_origin=melody_wake.validate_start(self,packet)
                self.wake_epoch=None
            self.descriptor, self.pending_descriptor = self.pending_descriptor, None
            self.allocation, ring = self._ring(fresh=True)
            self.origin = self.read_cursor = ring[2]
            self.request_id = packet[-2] >> 8
            self.payload = b''
            self.cancel_candidate = None
            self.rendered, self.output_error = False, None
            duration = self.plan().score.duration_us
            self.playback_ticks = (duration*5200+2_999_999)//3_000_000
        elif file_sound_prestart.handles_cleanup(self, tuple(packet)):
            file_sound_prestart.reserve_cleanup(self, sources[0][0])
        elif packet == self.CLEANUP:
            self.cleanup.reserve(sources[0][0])
        elif file_sound_prestart.handles_release(self, tuple(packet)):
            file_sound_prestart.reserve_release(self)
        self.inflight, self.delivered = tuple(packet), False

    def receive(self, packet):
        packet = tuple(packet)
        if self.inflight != packet or self.delivered:
            raise Trap('OT715 melody completion lacks retained transaction')
        self._code()
        self.delivered = True
        if self.is_start(packet):
            self.starts += 1
            self.phase = 'started'
        elif packet == self.CONTROL:
            self.controls += 1
            self.phase = 'controlled'
        elif len(packet) == 9 and packet[0] == 0x093C:
            self.payload += struct.pack('<7H', *packet[1:8])
            self.read_cursor = (self.read_cursor+14) % 504
            self.data_frames += 1
            if len(self.payload) == len(self.plan().transport_data):
                if getattr(self,'wake_origin',None) is not None:
                    self.wake_epoch=self.machine.dsp_mailbox.due
                    if type(self.wake_epoch) is not int:
                        raise Trap('OT715 post-cancel melody EOF lacks its native TX completion epoch')
                self.scheduled += 1
                self.terminal, self.reply_pending = packet, True
                self.phase = 'reply'
                self._render()
                return (0x02B7, self.request_id)
        elif packet == self.STOP:
            natural_completion = self.phase == 'acknowledged'
            if self.phase in ('controlled', 'reply'):
                self.cancelled += 1
                box = self.machine.dsp_mailbox
                if self.reply_pending:
                    if box.sound_request != self.terminal or box.sound_due is None or box.reply_request == self.terminal:
                        raise Trap('OT715 melody cancellation cannot retire published or unrelated RX')
                    box.sound_due = box.sound_reply = box.sound_request = None
                    self.reply_pending = False
            self.phase = 'stopped'
            self.stops += 1
            # The matched native B7/ACK has finished synthesis. Preserve the
            # guest STOP exactly, but drain PCM already queued to SDL if guest
            # elapsed-time catch-up ran ahead of its wall-clock channel.
            if natural_completion:
                self.machine.host_audio.finish(self.CHANNEL)
            else:
                self.machine.host_audio.stop(self.CHANNEL)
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
        return None

    def completed(self, packet):
        if self.inflight != tuple(packet) or not self.delivered:
            raise Trap('OT715 melody transport lost retained authorization')
        if file_sound_prestart.handles_cleanup(self, packet):
            self.prestart_cleanup.completed_pointer = None
        self.inflight = None
        if (self.phase == 'idle' and self.releases == self._serviced_count()
                and self.cleanup.completions == self.starts):
            self.wake_origin=self.wake_epoch=None

    def validate_state(self):
        file_sound_prestart.validate_state(self)
        file_sound_precontrol.validate_state(self)
        from . import melody_wake
        melody_wake.validate_state(self)

    def ack(self, packet):
        self._code()
        if not self.reply_pending or self.terminal != tuple(packet):
            raise Trap('OT715 melody ACK lacks terminal authorization')
        self.reply_pending = False
        self.acknowledgements += 1
        self.replies += 1
        self.phase = 'acknowledged'

    def _serviced_count(self):
        return file_sound_precontrol.serviced_count(self)

    def _native_request(self):
        return self.request_id

    def _pending_data_cancellation(self):
        """The native callback can precede its owned DATA transport completion."""
        packet, box = self.inflight, self.machine.dsp_mailbox
        return (self.phase == 'controlled' and isinstance(packet, tuple)
                and len(packet) == 9 and packet[0] == 0x093C and packet[-1] == 0x0400
                and all(type(word) is int and 0 <= word <= 0xFFFF for word in packet)
                and not self.delivered and box.active == packet
                and box.packet is None and box.reply is None
                and type(box.due) is int
                and box.ticks < box.due <= box.ticks + box.reply_ticks)

    def cancel_started(self, uc, address, size, data):
        if self.phase not in ('controlled', 'reply'):
            return
        box = self.machine.dsp_mailbox
        if self.phase == 'reply' and (box.sound_due is None or box.sound_request != self.terminal
                or box.reply_request == self.terminal):
            raise Trap('OT715 melody cancellation races an already published terminal RX')
        m, cpu = self.machine, self.machine.cpu
        self._code()
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(14) != 0x03CB515B
                or (cpu.reg(0), cpu.reg(1), cpu.reg(4), cpu.reg(5)) != (3, 0x03098714, 0x03098734, 0)
                or m.read(0x03098714, 2) != b'\1\3'
                or m.read(0x03098733, 1)[0] != self.request_id
                or (self.inflight is not None and not self._pending_data_cancellation())
                or m.u32(0x25D4) != 0x1B20
                or m.u32(cpu.reg(13)+4) != 0x03093D6C
                or m.u32(cpu.reg(13)+12) != 0x03CB515B
                or m.u32(0x03093D74) != 0x03CD8689):
            raise Trap('OT715 melody cancellation lacks original driver callback')
        self.cancel_candidate = (self.starts, self.request_id)

    def _render(self, *, elapsed_us=0):
        from .approximate_synthesis import render_approximate_sequence
        from phoneemu.audio.codecs import fade_pcm_edges
        from phoneemu.audio.host import SHORT_TRANSITION_MS
        output = self.machine.host_audio
        plan = self.plan()
        try:
            if getattr(self,'wake_origin',None) is not None:
                from .melody_wake import pitch_table
                tuning=pitch_table(self)
            else:
                tuning=self.guard.sound_endpoint.pitch_table
            pcm = render_approximate_sequence(plan.score, output.sample_rate,
                pitch_table=tuning)
            # Native score extent can cut a substitute instrument's release
            # while it is still nonzero. Taper only the host clip boundaries,
            # before selecting a restored suffix; retain all guest event timing.
            pcm = fade_pcm_edges(pcm, output.sample_rate)
            offset = round(elapsed_us*output.sample_rate/1_000_000)*2
            if offset < len(pcm):
                self.rendered = output.firmware_pcm_clip(pcm[offset:], output.sample_rate,
                    channel=self.CHANNEL, transition_ms=SHORT_TRANSITION_MS)
            self.machine.trace('audio', 'ot715_melody', source=plan.source,
                rendering='APPROXIMATE instruments; provisional EOF playback epoch',
                elapsed_us=elapsed_us, **plan.score.metadata())
        except Exception as error:
            self.output_error = str(error)
            self.machine.trace('audio', 'ot715_melody_output_error', reason=self.output_error)

    def resume_audio(self):
        box = self.machine.dsp_mailbox
        if self.reply_pending and box.sound_due is not None and box.sound_request == self.terminal:
            elapsed = max(0, box.ticks-(box.sound_due-self.playback_ticks))
            self._render(elapsed_us=elapsed*3_000_000//5200)

    def snapshot(self):
        return dict(policy='native SEQ transport; explicitly approximate instruments/EOF epoch',
            phase=self.phase, request_id=self.request_id, descriptor=self.descriptor.hex() if self.descriptor else None,
            starts=self.starts, controls=self.controls, data_frames=self.data_frames,
            transport_bytes=len(self.payload), replies=self.replies, scheduled=self.scheduled, acknowledgements=self.acknowledgements,
            stops=self.stops, releases=self.releases, cancelled=self.cancelled,
            discarded_before_control=self.discarded_before_control,
            prestart_cancellations=self.prestart_cancellations,
            prestart_releases=self.prestart_releases,
            prestart_cleanup=self.prestart_cleanup.snapshot(),
            reply_pending=self.reply_pending, playback_ticks=self.playback_ticks,
            rendered=self.rendered, output_error=self.output_error, cleanup=self.cleanup.snapshot(),
            wake_origin=(dict(radio_generation=self.wake_origin[0],cancelled_request=self.wake_origin[1][1],
                              descriptor=self.wake_origin[2].hex()) if getattr(self,'wake_origin',None) else None),
            wake_epoch=getattr(self,'wake_epoch',None))
