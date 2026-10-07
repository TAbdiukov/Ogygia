"""Original generated-key transport with a bounded alternate-key audio model.

Only native producer bytes and a consumed, padded ring frame can complete a
request. Mailbox timing, RX, task dispatch and subsequent cleanup remain native.
"""
import struct

from phoneemu.errors import Trap
from .key_sound_resources import PACKED_PARAMETERS, KEY_SOUND_PARAMETERS
from .key_sound_cleanup import KeySoundCleanupGuard
from . import key_sound_prestart as prestart


class KeySoundStream:
    CONTROL, STOP, RELEASE = (0x0225, 3), (0x0225, 2), (0x0437, 1, 0x1CBA, 1)
    WAKE_RELEASE = (0x013A,) + RELEASE
    DATA = (0x093C, 3, 2, 0, 62, 0, 0, 0, 0x0400)
    CLEANUP = (0x0243, 0xE0E7, 0x035E, 0x8300, 0)
    SOURCE, SOURCE_SIZE, CAPACITY = 0x0307EBFC, 8, 504
    START_SOURCES = tuple(base + 2 * index for base in (0x03093FA4, 0x030979EE)
                          for index in range(4))
    CONTROL_SOURCES = (0x0309797E, 0x03097980)
    DATA_SOURCES = tuple(0x03097982 + 2 * index for index in range(9))
    RELEASE_SOURCES = tuple(0x03093FA4 + 2 * index for index in range(4))
    WAKE_RELEASE_SOURCES = (0x03097922,) + RELEASE_SOURCES
    CANCEL_RANGES = ((0x03CD8624, 0x03CD86EC), (0x03CD88F8, 0x03CD8938),
                     (0x03CD85AA, 0x03CD861C), (0x03CB5146, 0x03CB518A))
    CODE_RANGES = ((0x03C04B78, 0x03C04CFE), (0x03C03B42, 0x03C03CB0),
                   (0x03C46658, 0x03C46660))
    CHANNEL = 'ot715-key-cue'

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
        self.start_cursor = 0
        self.start_retained = 0
        self.fifo = None  # Previous archives describe exactly one fresh eight-byte tone.
        self.source = PACKED_PARAMETERS
        self.audio_data = b''  # Accepted meaningful bytes; native padding is excluded.
        self.audio_source_offset = 0
        self.audio_transport_cursor = 0
        self.audio_sample_rate = 22050
        self.audio_owner = None
        self.audio_epoch = None
        self.playback_ticks = 0
        self.rendered = False
        self.output_error = None
        self.audio_cancelled = False
        self.excitation_seed = 0x715C
        self.read_cursor = 0
        self.row_generation = 0
        self.starts = self.controls = self.data_frames = self.replies = 0
        self.acknowledgements = self.stops = self.releases = 0
        self.superseded = self.superseded_generation = 0
        self.cancelled = self.cancelled_generation = 0
        self.cancelled_driver_request = None
        self.cancel_candidate = None
        self.prestart_setup = self.prestart_cancel = None
        self.prestart_publication = None
        self.prestart_released = None
        self.prestart_cancellations = self.prestart_releases = 0
        self.prestart_update = None
        self.prestart_update_completions = 0
        self.started_update = None
        self.started_update_completions = 0
        self.started_configured = None
        self.replacement_setup = None
        self.discarded_before_data = 0
        self.cleanup = KeySoundCleanupGuard(self)
        self.code = [(start, machine.firmware.data[start - 0x03A00000:end - 0x03A00000])
                     for start, end in self.CODE_RANGES]

    def handles(self, packet):
        packet = tuple(packet)
        if self.inflight == packet:
            return True
        if self.is_start(packet):
            return True
        if (packet in (self.RELEASE,self.WAKE_RELEASE) and self.prestart_cancel is not None
                and not self.prestart_cancel['released']):
            return True
        if packet == self.CLEANUP and self.starts > self._terminal_count():
            return True
        return ((self.phase != 'idle' or self.inflight is not None or self.reply_pending)
                and (packet in (self.CONTROL, self.STOP, self.RELEASE)
                     or (len(packet) == 9 and packet[0] == 0x093C)))

    def _code(self, *, transport=True, retired=()):
        from .radio_resources import unretired_code_ranges
        self.machine.factory_fallback.key_sound_resources.validate()
        prestart.validate_publication(self)
        own_code = [(start, self.machine.firmware.data[start-0x03A00000:end-0x03A00000])
                    for start, end in self.CODE_RANGES]
        shared = []
        if transport:
            if retired:
                endpoint=self.guard.sound_endpoint
                for start,end,delta in unretired_code_ranges(endpoint.RANGES,retired):
                    if self.machine.read(start,end-start) != self.machine.firmware.data[start+delta:end+delta]:
                        raise Trap(f'OT715 key sound stream native code changed at {start:#010x}')
            else:
                self.guard.sound_endpoint.validate_code()
            shared = (self.guard.code + self.guard.boot_stream_code + self.guard.stream_data_code
                      + self.guard.stream_stop_code + self.guard.stream_release_code)
        for address, expected in own_code + shared:
            for start,end,_ in unretired_code_ranges(((address,address+len(expected),0),),retired):
                if self.machine.read(start,end-start) != expected[start-address:end-address]:
                    raise Trap(f'OT715 key sound stream native code changed at {start:#010x}')
        for start, end in self.CANCEL_RANGES:
            expected = self.machine.firmware.data[start - 0x03A00000:end - 0x03A00000]
            if self.machine.read(start, end - start) != expected:
                raise Trap(f'OT715 key sound cancellation native code changed at {start:#010x}')

    def _retired_audio_ranges(self):
        shutdown=self.guard.shutdown
        if shutdown.powered_off is False:
            return ()
        retired=shutdown.retired_code_ranges()
        box=self.machine.dsp_mailbox
        if (self.phase != 'idle' or self.inflight is not None or self.reply_pending is not False
                or self.prestart_setup is not None
                or self.prestart_cancel is not None or self.prestart_publication is not None
                or self.replacement_setup is not None
                or self.stops != self._serviced_count() or self.releases != self.stops
                or self.cleanup.completions != self.stops
                or self.acknowledgements+self.cancelled != self.stops
                or box.packet is not None or box.active is not None
                or box.sound_due is not None or box.sound_request is not None):
            raise ValueError('Saved OT715 terminal key cue has unfinished transport ownership')
        return retired

    def _sources(self, packet, sources, expected):
        cpu = self.machine.cpu
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 0x3F != 0x33
                or sources != dict(enumerate(zip(expected, packet)))):
            raise Trap('OT715 key sound stream lacks its original transmitted sources')

    def _action(self, state, action, delay, *, released=False, retired=False):
        m = self.machine
        frame = m.u32(0x03093E50)
        deadline = m.u32(0x03093DAC)
        # Release uses the same queued native producer as the startup stream.
        # The state8 cleanup queues RELEASE after action6 completes. It does
        # not query/clear action7: its original feeder can still be armed until
        # a later callback, which returns without rearming in state0/8. The
        # guarded producer, feeder/table, completed STOP and exact release
        # sources establish this local ordering; action6 must remain clear.
        flags = m.read(0x03093DA4, 2)
        timing_invalid = (flags[0] != 0 or flags[1] not in (0, 1) if released
                          else deadline != (frame + delay) % 0x297000)
        if (not m.factory_fallback._clock_cache(2)
                or retired and (not released or state != 0 or action != 6)
                or m.read(0x03094FA4, 2) != (bytes(2) if retired else b'\0\1' if released else b'\1\1')
                or m.read(0x0307EB6C, 1) != (b'\0' if retired else b'\1' if released else b'\2')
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
        replacement = prestart.replacement_start(self, packet)
        if ((self.phase != 'idle' and not replacement)
                or self._terminal_count() != self.starts - int(replacement)
                or self.prestart_cancel is not None and not self.prestart_cancel['released']
                or self.prestart_update is not None
                or self.started_update is not None
                or self.releases != self._serviced_count() - int(replacement)
                or mailbox.sound_cleanup_completions != 1
                or self.guard.sound_endpoint.acknowledgements != 1
                or key.packed <= self.row_generation
                or m.read(self.SOURCE, 8) != self.current_source()
                or m.read(0x0307EBAC, 8) != struct.pack('<IHH', self.SOURCE, 8, 8 if replacement else 0)
                or m.read(0x0307EBE1, 1) != b'\3'
                or m.u32(0x0307EBD0) != 5000
                or m.read(0x03098733, 1)[0] != packet[6] >> 8
                or m.read(0x0309872C, 8) != struct.pack('<IHH', 5000, 0xFFFF, packet[6])):
            raise Trap('OT715 key sound stream lacks its newly packed original eight-byte producer')
        self._action(2, 6, 3)
        allocation, descriptor = self._allocation()
        if not self._new_ring_origin(allocation, descriptor) and not replacement:
            raise Trap('OT715 key sound stream requires a new empty native ring')
        return allocation

    def _new_ring_origin(self, allocation, descriptor):
        """A native setup may reuse only its terminal tone's exact FIFO.

        State1 can be cancelled before START after the previous state3 tone
        left an unconsumed prefix. Apply the same allocation/cursor/bytes and
        completed-cancellation provenance at setup and at eventual START.
        """
        retained = (self.superseded_generation == self.starts and self.starts > 0
                    and allocation == self.allocation
                    and descriptor[1:4] == (0, self.read_cursor, self.read_cursor))
        remaining = self._pending_bytes()
        cancelled_prefix = (self.cancelled_generation == self.superseded_generation == self.starts
                            and self.starts > 0 and allocation == self.allocation
                            and descriptor[1:4] == (len(remaining), self.read_cursor,
                                                    (self.read_cursor + len(remaining)) % self.CAPACITY)
                            and self._ring_bytes(allocation[2], self.read_cursor, len(remaining)) == remaining)
        return descriptor[1:4] == (0, 0, 0) or retained or cancelled_prefix

    def _terminal_count(self):
        return self.cleanup.completions + self.superseded + self.discarded_before_data

    def _serviced_count(self):
        """STARTs needing real STOP/RELEASE, excluding native pre-DATA replacement."""
        return self.starts - self.discarded_before_data

    def _native_request(self):
        candidate = self.cancel_candidate
        if candidate is not None:
            return candidate.get('driver_request', self.request_id)
        if self.cancelled_generation == self.starts and self.cancelled_driver_request is not None:
            return self.cancelled_driver_request
        return self.request_id

    def _pending_bytes(self):
        return self.source if self.fifo is None else self.fifo

    def current_source(self):
        """Only original packed zero1708 or the declared fitted1709 unit."""
        current = self.machine.read(self.SOURCE, 8)
        key = self.machine.factory_fallback.key_sound_resources
        last = getattr(key, 'last_source', None)
        if (current not in KEY_SOUND_PARAMETERS.values()
                or last is not None and current != last):
            raise Trap('OT715 key sound stream source differs from its last native row packing')
        return current

    def _cancellable_source(self):
        if self.phase != 'reply':
            return self._unconsumed_source()
        box = self.machine.dsp_mailbox
        allocation, descriptor = self._allocation()
        return (self.audio_epoch is not None and self.playback_ticks > 0
                and self.reply_pending and box.sound_request == self.terminal
                and box.sound_reply == (0x02B7, self.request_id)
                and box.sound_due == self.audio_epoch + self.playback_ticks
                and box.reply_request != self.terminal and box.reply is None
                and allocation == self.allocation and descriptor[1:4] == (0, self.read_cursor, self.read_cursor)
                and not self._pending_bytes() and self.audio_data == self.source
                and self.machine.read(0x0307EBAC, 8) == struct.pack('<IHH', self.SOURCE, 8, 8))

    def _ring_bytes(self, buffer, cursor, amount):
        return b''.join(self.machine.read(buffer + (cursor + index) % self.CAPACITY, 1)
                        for index in range(amount))

    def _unconsumed_source(self):
        allocation, descriptor = self._allocation()
        cursor, pending = self.read_cursor, self._pending_bytes()
        payload = self._ring_bytes(allocation[2], cursor, len(pending))
        return (allocation == self.allocation
                and 0 < len(pending) <= self.CAPACITY
                and descriptor[1:4] == (len(pending), cursor, (cursor + len(pending)) % self.CAPACITY)
                and payload == pending
                and self.machine.read(self.SOURCE, 8) == self.current_source()
                and self.machine.read(0x0307EBAC, 8) == struct.pack('<IHH', self.SOURCE, 8, 8))

    def cancel_started(self, uc, address, size, data):
        # Native key-tone service invokes this original cancellation callback
        # before terminal consumption. It has no message-ID argument;
        # bind its live request/allocation and original action6 arm/return.
        if (prestart.replacement_cancel_started(self, address)
                or prestart.cancel_started(self, address)):
            return
        if self.phase not in ('controlled', 'reply'):
            return
        if self.phase == 'reply' and self.audio_epoch is None:
            return  # Existing zero1708 publishes its bounded transport B7 immediately.
        m, cpu = self.machine, self.machine.cpu
        m.factory_fallback._context_guard(address)
        self._code()
        if (self.cancel_candidate is not None or self.inflight is not None
                or self.reply_pending and self.phase != 'reply'
                or self.starts != self.controls or self._serviced_count() != self.replies + self.cancelled + 1
                or self._serviced_count() != self.acknowledgements + self.cancelled + 1
                or self.stops != self._serviced_count() - 1 or self.releases != self._serviced_count() - 1
                or cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x1B20
                or cpu.reg(14) != 0x03CB515B
                or tuple(cpu.reg(index) for index in (0, 1, 4, 5)) != (3, 0x03098714, 0x03098734, 0)
                or m.u32(cpu.reg(13) + 4) != 0x03093D6C
                or m.u32(cpu.reg(13) + 12) != 0x03CB515B
                or m.u32(0x03093D74) != 0x03CD8689
                or m.read(0x03098714, 2) != b'\1\3'
                or m.read(0x03098733, 1)[0] != self.request_id
                or not self._cancellable_source()):
            raise Trap('OT715 key sound cancellation lacks its original unconsumed callback request')
        self.cancel_candidate = dict(generation=self.starts, request=self.request_id,
                                     stack=cpu.reg(13), allocation=self.allocation,
                                     cursor=self.read_cursor, armed=False,
                                     stopped=False, returned=False)

    def cancel_armed(self, uc, address, size, data):
        if prestart.setup_armed(self, address) or prestart.cancel_armed(self, address):
            return
        candidate = self.cancel_candidate
        m, cpu = self.machine, self.machine.cpu
        if candidate is None or cpu.reg(13) != candidate['stack'] - 8:
            return
        m.factory_fallback._context_guard(address)
        self._code()
        # The original timer enqueue has returned, but CDB0DC can suspend
        # this callback before its final armed-flag store and outer return.
        # An actual action6 expiry/STOP can therefore precede that return.
        if (candidate.get('armed', False) or candidate.get('stopped', False)
                or (candidate['generation'], candidate['request']) != (self.starts, self.request_id)
                or cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x1B20
                or m.u32(cpu.reg(13) + 4) != 0x03CD86DF
                or cpu.reg(4) != m.u32(0x03093DAC) or cpu.reg(4) >= 0x297000
                or m.read(0x03093DA8, 1) != b'\6'
                or m.read(0x03098714, 2) != b'\1\10'
                or m.read(0x03098733, 1)[0] != self._native_request()
                or m.read(0x03098737, 1) != b'\1' or not self._cancellable_source()):
            raise Trap('OT715 key sound cancellation original action6 arm changed')
        candidate['armed'] = True
        candidate['deadline'] = cpu.reg(4)

    def cancel_returned(self, uc, address, size, data):
        if prestart.cancel_returned(self, address):
            return
        candidate = self.cancel_candidate
        if candidate is None:
            return
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(13) != candidate['stack']:
            return
        m.factory_fallback._context_guard(address)
        self._code()
        stopped = candidate.get('stopped', False)
        if (candidate['returned'] or cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x1B20
                or m.u32(cpu.reg(13) + 12) != 0x03CB515B
                or (stopped and (not candidate.get('armed', False)
                                 or candidate['generation'] != self.cancelled_generation))
                or (not stopped and ((candidate['generation'], candidate['request'])
                     != (self.starts, self.request_id)
                     or m.read(0x03098714, 2) != b'\1\10'
                     or m.read(0x03098733, 1)[0] != self._native_request()
                     or m.read(0x03098737, 1) != b'\1' or not self._cancellable_source()))):
            raise Trap('OT715 key sound cancellation original callback return changed')
        candidate['returned'] = True
        if stopped:
            self.cancel_candidate = None

    def update_generation(self):
        """Bind original1918 to the acknowledged, stopped tone it supersedes."""
        if (self.phase == 'started' or self.phase == 'idle'
                and self.inflight is not None and self.is_start(self.inflight)):
            return self._started_configuration()
        if ((self.prestart_cancel is not None or self.prestart_released is not None)
                and self.phase == 'idle'):
            return prestart.configuration_generation(self)
        if (self.phase not in ('stopped', 'released') or self.request_id is None
                or self._serviced_count() != self.replies + self.cancelled
                or self._serviced_count() != self.acknowledgements + self.cancelled
                or self._serviced_count() != self.stops or self.reply_pending
                or self.releases not in (self._serviced_count() - 1, self._serviced_count())
                or self._terminal_count() != self.starts - 1
                or self.cleanup.candidate is not None or self.cleanup.queued
                or self.cleanup.inflight is not None or self.cleanup.generation >= self.starts
                or self.machine.read(0x0307EBA7, 1)[0] != (self._native_request() + 1) & 255):
            raise Trap('OT715 key sound update lacks its superseded native1918 generation')
        return self.starts, self.request_id

    def _pending_start_configuration(self):
        """The native1918 task can run before the reserved START finishes."""
        mailbox = self.machine.dsp_mailbox
        return (self.phase == 'idle'
                and self.inflight is not None and self.is_start(self.inflight)
                and not self.delivered and self.request_id == self.inflight[6] >> 8
                and mailbox.active == self.inflight and mailbox.packet is None
                and mailbox.reply is None and mailbox.sound_reply is None
                and type(mailbox.due) is int
                and mailbox.ticks < mailbox.due <= mailbox.ticks + mailbox.reply_ticks)

    def _started_configuration(self):
        # Native1918 can refresh mode11 before CONTROL/source publication,
        # including while its exact queued START still owns delayed transport.
        # Bind that pending request to its future receive generation; neither
        # configuration order grants a terminal/supersession witness.
        m = self.machine
        pending = self.phase == 'idle'
        generation = self.starts + int(pending)
        serviced = self._serviced_count() + int(pending)
        transport_owned = (self._pending_start_configuration() if pending
                           else self.inflight is None)
        allocation, descriptor = self._allocation()
        if (self.started_update is not None or self.request_id is None
                or not transport_owned or self.reply_pending
                or self._terminal_count() != generation - 1
                or self.stops != serviced - 1 or self.releases != serviced - 1
                or self.controls != generation - 1
                or m.factory_fallback.key_sound_resources.packed != self.row_generation + 1
                or m.read(0x0307EBA7, 1)[0] != (self.request_id + 1) & 255
                or m.read(0x03098714, 2) != b'\1\2'
                or m.read(0x03098738, 1) != b'\0'
                or m.read(0x03098733, 1)[0] != self.request_id
                or allocation != self.allocation
                or descriptor[1:4] != (self.start_retained, self.start_cursor,
                                       (self.start_cursor + self.start_retained) % self.CAPACITY)
                or m.read(self.SOURCE, 8) != self.current_source()
                or m.read(0x0307EBAC, 8) != struct.pack('<IHH', self.SOURCE, 8, 0)):
            raise Trap('OT715 sound update lacks its original START-before-CONTROL configuration')
        token = ('started_configuration', generation, self.request_id)
        self.started_update = token
        return token

    def update_completed(self, generation):
        if len(generation) == 3 and generation[0] == 'started_configuration':
            self._started_configuration_finished(generation, completed=True)
            return
        if len(generation) == 3 and generation[0] == 'prestart_configuration':
            prestart.configuration_completed(self, generation)
            return
        # Called only after this exact1918 producer returned and its copied
        # E100 queue token completed through the delayed mailbox. This records
        # an alternative terminal path, never a fabricated1919/E0E7 cleanup.
        if (tuple(generation) != (self.starts, self.request_id)
                or self.starts <= self.superseded_generation
                or self.phase not in ('stopped', 'released')
                or self._terminal_count() != self.starts - 1 or self.reply_pending
                or self.cleanup.candidate is not None or self.cleanup.queued
                or self.cleanup.inflight is not None or self.cleanup.generation >= self.starts):
            raise Trap('OT715 key sound update completion has no matching superseded generation')
        self.superseded += 1
        self.superseded_generation = self.starts
        if self.phase == 'released':
            self.phase = 'idle'
        self.machine.trace('hle', 'key_sound_generation_superseded',
                           generation=self.starts, request_id=self.request_id,
                           evidence='original1918 returned and copied0243,E100 completed',
                           **self.machine.context())

    def update_failed(self, generation):
        # A full native parameter queue grants no delayed completion token.
        if generation is not None and len(generation) == 3 and generation[0] == 'started_configuration':
            self._started_configuration_finished(generation, completed=False)
            return
        if generation is not None and len(generation) == 3 and generation[0] == 'prestart_configuration':
            prestart.configuration_failed(self, generation)

    def _started_configuration_finished(self, generation, *, completed):
        token = tuple(generation)
        # A failed native queue copy may return before START receives. A
        # successful copied parameter must complete after the genuine START;
        # it cannot itself advance the stream or manufacture that completion.
        pending_failure = (not completed and token[1:] == (self.starts + 1, self.request_id)
                           and self._pending_start_configuration())
        if (self.started_update is None or token != tuple(self.started_update)
                or token[1:] != (self.starts, self.request_id) and not pending_failure):
            raise Trap('OT715 sound update lacks its retained started configuration token')
        self._code()
        self.started_update = None
        if completed:
            self.started_update_completions += 1
            self.started_configured = token
        # Delayed parameter completion/full-queue failure changes no stream
        # phase, retirement, reply, acknowledgement, STOP or RELEASE counter.

    def validate(self, packet, sources):
        packet = tuple(packet)
        if any(type(word) is not int or not 0 <= word <= 0xFFFF for word in packet):
            raise Trap('OT715 key sound stream requires native unsigned halfwords')
        self._code()
        if self.inflight is not None:
            if packet != self.inflight:
                raise Trap('OT715 key sound stream transaction differs from its reservation')
            return True
        if self.reply_pending and packet != self.STOP:
            if packet != self.terminal:
                raise Trap('OT715 key sound stream reply lacks its terminal transaction')
            return True
        if (packet in (self.RELEASE,self.WAKE_RELEASE) and self.prestart_cancel is not None
                and not self.prestart_cancel['released']):
            return prestart.validate_release(self, sources,wake=packet == self.WAKE_RELEASE)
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
                    or cleanup.generation != self.starts or self._terminal_count() >= self.starts
                    or self.phase not in ('stopped', 'released')
                    or self.stops != self._serviced_count()
                    or self.acknowledgements + self.cancelled != self._serviced_count()):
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
        elif len(packet) == 9 and packet[0] == 0x093C:
            self._sources(packet, sources, self.DATA_SOURCES)
            if self.phase != 'controlled':
                raise Trap('OT715 key sound stream data requires its completed control')
            allocation, descriptor = self._allocation()
            pending = self._pending_bytes()
            payload = pending[:14].ljust(14, b'\0')
            remaining = max(0, len(pending) - 14)
            end = (self.read_cursor + 14) % self.CAPACITY
            write = (end + remaining) % self.CAPACITY
            expected_packet = (0x093C, *struct.unpack('<7H', payload), 0x0400)
            if (not pending or packet != expected_packet or allocation != self.allocation
                    or descriptor[1:4] != (remaining, end, write)
                    or self._ring_bytes(allocation[2], self.read_cursor, 14) != payload
                    or self.machine.read(0x0307EBAC, 8) != struct.pack('<IHH', self.SOURCE, 8, 8)
                    or self.machine.read(self.SOURCE, 8) != self.current_source()
                    or self.machine.read(0x0307EBE1, 1) != b'\3'
                    or self.machine.read(0x0309871D, 14) != bytes(14)):
                raise Trap('OT715 key sound stream lacks its native exhausted source and padded ring consumption')
        elif packet == self.STOP:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            candidate = self.cancel_candidate
            cancellation = (self.phase in ('controlled', 'reply') and candidate is not None
                            and (candidate['returned'] or candidate.get('armed', False))
                            and not candidate.get('stopped', False)
                            and (candidate['generation'], candidate['request'], candidate['allocation'], candidate['cursor'])
                            == (self.starts, self.request_id, self.allocation, self.read_cursor)
                            and (not self.reply_pending or self.phase == 'reply')
                            and self._cancellable_source())
            if self.phase != 'acknowledged' and not cancellation:
                raise Trap('OT715 key sound stream stop requires its acknowledged terminal frame')
            self._action(8, 6, 3)
            if (self.machine.read(0x03098738, 1) != b'\0'
                    or self.machine.read(0x03098733, 1)[0] != self._native_request()):
                raise Trap('OT715 key sound stream stop lacks its cleared native flag')
            return True
        elif packet == self.RELEASE:
            self._sources(packet, sources, self.RELEASE_SOURCES)
            if self.phase != 'stopped':
                raise Trap('OT715 key sound stream release requires its completed stop')
            self._action(0, 6, 0, released=True)
            if (self.machine.read(0x0309870C, 8) != bytes(8)
                    or self.machine.read(0x03098733, 1)[0] != self._native_request()):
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
        if self.inflight is not None or self.reply_pending and packet != self.STOP:
            raise Trap('OT715 key sound stream authorization already reserved')
        if self.is_start(packet):
            self.allocation = self._start(packet)
            replacement = prestart.replacement_start(self, packet)
            if replacement:
                self.discarded_before_data += 1
                self.replacement_setup = None
            descriptor = self._allocation()[1]
            self.start_cursor, self.start_retained = descriptor[2], descriptor[1]
            self.read_cursor = self.start_cursor
            self.source = self.current_source()
            self.fifo = self._ring_bytes(self.allocation[2], self.start_cursor, self.start_retained)
            if not replacement:
                self.fifo += self.source
            # Old cancelled-prefix bytes remain obligatory transport. Only
            # the newly appended current source may start the new cue. A
            # pre-DATA replacement can reuse exactly the still untouched unit;
            # mismatched old bytes do not authorize unheard fitted audio.
            self.audio_source_offset = (self.start_retained if not replacement else
                                        0 if self.fifo == self.source else None)
            self.audio_data = b''
            self.audio_transport_cursor = 0
            self.audio_epoch = self.audio_owner = None
            self.playback_ticks = 0
            self.audio_cancelled = self.rendered = False
            self.output_error = None
            self.request_id = packet[6] >> 8
            self.cancelled_driver_request = None
            self.row_generation = self.machine.factory_fallback.key_sound_resources.packed
            self.prestart_setup = None
            self.prestart_released = None
            self.started_configured = None
        elif (packet in (self.RELEASE,self.WAKE_RELEASE) and self.prestart_cancel is not None
              and not self.prestart_cancel['released']):
            prestart.reserved(self)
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
            self.excitation_seed = self._seed(self.starts, self.request_id)
            output = getattr(self.machine, 'host_audio', None)
            if output is not None:
                output.stop(self.CHANNEL)
            self.phase = 'started'
        elif packet == self.CONTROL:
            self.controls += 1
            self.phase = 'controlled'
        elif len(packet) == 9 and packet[0] == 0x093C:
            self.data_frames += 1
            pending = self._pending_bytes()
            meaningful = pending[:14]
            offset = self.audio_source_offset
            if offset is not None:
                first = max(offset, self.audio_transport_cursor)
                last = min(offset + 8, self.audio_transport_cursor + len(meaningful))
                if first < last:
                    self.audio_data += meaningful[first-self.audio_transport_cursor:last-self.audio_transport_cursor]
            self.audio_transport_cursor += len(meaningful)
            self.fifo = self._pending_bytes()[14:]
            self.read_cursor = (self.read_cursor + 14) % self.CAPACITY
            if self.fifo:
                self.phase = 'controlled'
                return None
            self.terminal, self.reply_pending = packet, True
            self.phase = 'reply'
            self._prepare_audio()
            return (0x02B7, self.request_id)
        elif packet == self.STOP:
            natural = self.phase == 'acknowledged'
            if self.phase in ('controlled', 'reply'):
                if self.reply_pending:
                    box = self.machine.dsp_mailbox
                    if not self._cancellable_source():
                        raise Trap('OT715 key cancellation cannot retire published or unrelated RX')
                    box.sound_due = box.sound_reply = box.sound_request = None
                    self.reply_pending = False
                self.cancelled += 1
                self.cancelled_generation = self.starts
                self.cancelled_driver_request = self.cancel_candidate.get('driver_request', self.request_id)
                self.cancel_candidate['stopped'] = True
                if self.cancel_candidate['returned']:
                    self.cancel_candidate = None
                self.audio_cancelled = True
            output = getattr(self.machine, 'host_audio', None)
            if output is not None and self.audio_epoch is not None:
                (output.finish if natural else output.stop)(self.CHANNEL)
            self.stops += 1
            self.phase = 'stopped'
        elif packet in (self.RELEASE,self.WAKE_RELEASE):
            if (self.prestart_cancel is not None and self.prestart_cancel['reserved']
                    and not self.prestart_cancel['released']):
                prestart.received(self,keep_publication=packet == self.WAKE_RELEASE)
            else:
                self.releases += 1
                self.phase = 'idle' if self._terminal_count() == self.starts else 'released'
        elif packet == self.CLEANUP:
            self.cleanup.complete()
            if self.releases == self._serviced_count():
                self.phase = 'idle'
        else:
            raise Trap('OT715 key sound stream completed an unsupported packet')
        return None

    def completed(self, packet):
        if self.inflight != tuple(packet) or not self.delivered:
            raise Trap('OT715 key sound stream transport has no reserved authorization')
        self.inflight = None
        if tuple(packet) == self.WAKE_RELEASE or self.is_start(tuple(packet)):
            # The publication is a one-use setup/first-START handoff, not
            # permanent authority for a later packed row/request.
            self.prestart_publication = None

    def reply_published(self, packet):
        if (tuple(packet) != self.terminal or not self.reply_pending or self.phase != 'reply'
                or self.replies + self.cancelled != self._serviced_count() - 1):
            raise Trap('OT715 key sound B7 publication lacks its retained generation')
        self.replies += 1

    def ack(self, packet):
        self._code()
        if not self.reply_pending or self.terminal != tuple(packet):
            raise Trap('OT715 key sound stream acknowledgement lacks its retained terminal frame')
        self.reply_pending = False
        self.acknowledgements += 1
        self.phase = 'acknowledged'

    @staticmethod
    def _seed(generation, request_id):
        return (0x715C ^ generation * 0x9E3779B1 ^ request_id) & 0xFFFFFFFF or 1

    def _audio_score(self):
        from .key_sound_synthesis import decode_generated_key, CUE_PACKED_PARAMETERS
        if self.source != CUE_PACKED_PARAMETERS or self.audio_data != self.source:
            raise ValueError('OT715 alternate key audio lacks its complete native generated unit')
        return decode_generated_key(self.audio_data, tick_microseconds=5000, volume=127)

    def _prepare_audio(self):
        from .key_sound_synthesis import CUE_PACKED_PARAMETERS
        # A native STOP/RELEASE may cancel before any current-generation bytes
        # reach DSP DATA. Its earlier packing is no authority to play a cue.
        if self.source != CUE_PACKED_PARAMETERS or self.audio_data != self.source:
            return
        score = self._audio_score()
        box = self.machine.dsp_mailbox
        self.playback_ticks = (score.duration_us * 5200 + 2_999_999) // 3_000_000
        self.audio_epoch = box.due if type(box.due) is int else box.ticks
        self.audio_owner = (self.starts, self.request_id)
        output = getattr(self.machine, 'host_audio', None)
        self.audio_sample_rate = getattr(output, 'sample_rate', 22050)
        self._render_audio()

    def _render_audio(self, *, offset_frames=0):
        from .key_sound_synthesis import render_key_sequence, POLICY, SOURCE_ID
        score = self._audio_score()
        output = getattr(self.machine, 'host_audio', None)
        if output is None:
            return
        try:
            pcm = render_key_sequence(score, self.audio_sample_rate,
                pitch_table=self.guard.sound_endpoint.pitch_table,
                excitation_seed=self.excitation_seed)
            suffix = pcm[offset_frames * 2:]
            if suffix:
                self.rendered = output.firmware_pcm_clip(suffix, self.audio_sample_rate,
                    channel=self.CHANNEL, transition_ms=0) or self.rendered
                if self.phase in ('stopped', 'released', 'idle') and not self.audio_cancelled:
                    output.finish(self.CHANNEL)
            self.output_error = None
            self.machine.trace('audio', 'ot715_key_cue', policy=POLICY, source_id=SOURCE_ID,
                request_id=self.request_id, generation=self.starts, offset_frames=offset_frames,
                rendering='model_fit; missing1709 calibration and physical instrument unresolved',
                **score.metadata())
        except Exception as error:
            # Host output cannot alter gate time, original RX or completion.
            self.output_error = str(error)
            self.machine.trace('audio', 'ot715_key_output_error', reason=self.output_error,
                               request_id=self.request_id)

    def _elapsed_audio_frames(self):
        if self.audio_epoch is None:
            return 0
        ticks = max(0, self.machine.dsp_mailbox.ticks - self.audio_epoch)
        return ticks * 3 * self.audio_sample_rate // 5200

    @property
    def audio_pending(self):
        from .key_sound_synthesis import rendered_frame_count
        return (self.audio_epoch is not None and not self.audio_cancelled
                and self.audio_owner == (self.starts, self.request_id)
                and self._elapsed_audio_frames() < rendered_frame_count(
                    self._audio_score(), self.audio_sample_rate,
                    pitch_table=self.guard.sound_endpoint.pitch_table))

    def resume_audio(self):
        if self.audio_pending:
            self._render_audio(offset_frames=self._elapsed_audio_frames())

    def _validate_retained_audio_transfer(self):
        """Bind a saved reservation to its accepted bytes, after RAM reuse."""
        def fail():
            raise ValueError('Saved OT715 key cue audio ownership is malformed')

        packet, box = self.inflight, self.machine.dsp_mailbox
        if type(self.delivered) is not bool:
            fail()
        if packet is None:
            return
        if (type(packet) is not tuple or not packet
                or any(type(word) is not int or not 0 <= word <= 65535 for word in packet)):
            fail()
        if self.is_start(packet):
            addresses = self.START_SOURCES
            if self.phase not in (('started',) if self.delivered else ('idle', 'controlled')):
                fail()
        elif packet in (self.CONTROL, self.STOP):
            addresses = self.CONTROL_SOURCES
            if packet == self.CONTROL:
                if self.phase != ('controlled' if self.delivered else 'started'):
                    fail()
            elif self.delivered:
                if self.phase != 'stopped':
                    fail()
            elif self.phase != 'acknowledged':
                candidate = self.cancel_candidate
                if (self.phase not in ('controlled', 'reply') or type(candidate) is not dict
                        or not (candidate.get('returned') or candidate.get('armed'))
                        or candidate.get('stopped')
                        or (candidate.get('generation'), candidate.get('request')) !=
                           (self.starts, self.request_id)):
                    fail()
        elif packet in (self.RELEASE, self.WAKE_RELEASE):
            addresses = self.WAKE_RELEASE_SOURCES if packet == self.WAKE_RELEASE else self.RELEASE_SOURCES
            # State1 cancellation has no START and deliberately stays idle.
            prestart_release = (self.phase == 'idle'
                                and (self.prestart_cancel is not None or self.prestart_released is not None))
            if not prestart_release and self.phase not in (
                    ('released', 'idle') if self.delivered else ('stopped',)):
                fail()
            if packet == self.WAKE_RELEASE:
                token = self.prestart_cancel if self.prestart_cancel is not None else self.prestart_released
                publication = self.prestart_publication
                prior = publication.get('prior') if type(publication) is dict else None
                if prior is not None:
                    prestart.completed_prior(self,prior,reserved=True)
                if (not prestart_release or self.starts != (prior['starts'] if prior is not None else 0)
                        or type(token) is not dict
                        or type(publication) is not dict or publication.get('phase') != 'consumed'
                        or token.get('prior') != prior
                        or any(type(token.get(key)) is not int or type(publication.get(key)) is not int
                               for key in ('generation', 'request'))
                        or (token.get('generation'), token.get('request')) !=
                           (publication.get('generation'), publication.get('request'))
                        or any(token.get(key) is not True for key in ('armed', 'returned', 'reserved'))
                        or token.get('released') is not self.delivered
                        or type(box.reply_ticks) is not int or box.reply_ticks != 2
                        or not self.guard.radio_transport.calibration_start(retained=True)
                        or type(box.radio_reset_completions) is not int or box.radio_reset_completions != 1
                        or type(self.guard.radio_reset_consumed) is not int or self.guard.radio_reset_consumed != 1
                        or self.guard.radio_reset_inflight is not None):
                    fail()
        elif packet == self.CLEANUP:
            sources = self.guard.transmitted_words
            first = sources.get(0) if type(sources) is dict else None
            pointer = first[0] if type(first) is tuple and len(first) == 2 else None
            if (type(pointer) is not int or pointer & 1
                    or not self.cleanup.QUEUE_BASE <= pointer <= self.cleanup.QUEUE_END-10):
                fail()
            addresses = tuple(pointer+2*index for index in range(5))
            if (self.phase not in (('stopped', 'released', 'idle') if self.delivered else ('stopped', 'released'))
                    or self.cleanup.generation != self.starts
                    or self.cleanup.reserved-self.cleanup.completions != int(not self.delivered)
                    or (self.cleanup.inflight is None) != self.delivered
                    or not self.delivered and self.cleanup.inflight != pointer):
                fail()
        elif len(packet) == 9 and packet[0] == 0x093C:
            addresses = self.DATA_SOURCES
            if packet[-1] != 0x0400:
                fail()
            if not self.delivered:
                pending = self._pending_bytes()
                expected = (0x093C, *struct.unpack('<7H', pending[:14].ljust(14, b'\0')), 0x0400)
                if self.phase != 'controlled' or not pending or packet != expected:
                    fail()
            elif self.phase == 'reply':
                if self.terminal != packet or self.fifo != b'':
                    fail()
            elif self.phase != 'controlled' or not self.fifo:
                fail()
            if self.delivered:
                if self.audio_transport_cursor <= 0:
                    fail()
                first_frame_byte = (self.audio_transport_cursor-1)//14*14
                meaningful = self.audio_transport_cursor-first_frame_byte
                payload = struct.pack('<7H', *packet[1:8])
                if payload[meaningful:] != bytes(14-meaningful):
                    fail()
                if self.audio_source_offset is not None:
                    first = max(first_frame_byte, self.audio_source_offset)
                    last = min(self.audio_transport_cursor, self.audio_source_offset+8)
                    if (first < last and payload[first-first_frame_byte:last-first_frame_byte]
                            != self.source[first-self.audio_source_offset:last-self.audio_source_offset]):
                        fail()
        else:
            fail()
        sources = self.guard.transmitted_words
        for candidate in (box.packet, box.active):
            if candidate == packet and (type(candidate) is not tuple
                    or any(type(word) is not int for word in candidate)):
                fail()
        if (type(sources) is not dict
                or any(type(index) is not int or type(pair) is not tuple or len(pair) != 2
                       or any(type(value) is not int for value in pair) for index, pair in sources.items())
                or sources != dict(enumerate(zip(addresses, packet)))
                or type(box.staged) is not dict
                or any(type(index) is not int or type(word) is not int for index, word in box.staged.items())
                or box.staged != dict(enumerate(packet))
                or type(box.sequence) is not int or not 0 <= box.sequence <= 255
                or box.reply is not None or box.reply_request is not None or box.reply_reads):
            fail()
        if box.packet == packet:
            if (box.active is not None or box.due is not None or self.delivered
                    or box.header != len(packet) << 8 | box.sequence):
                fail()
        elif (box.active != packet or box.packet is not None or type(box.due) is not int
                or type(box.reply_ticks) is not int or box.reply_ticks <= 0
                or not box.ticks <= box.due <= box.ticks+box.reply_ticks
                or box.header != len(packet) << 8 | ((box.sequence-1) & 255)
                or box.control != (0x0102 if self.is_start(packet)
                                   or packet in (self.CLEANUP, self.WAKE_RELEASE) else 0x0101)):
            fail()

    def validate_audio_state(self):
        """Validate saved generated bytes/deadlines before live owner replacement."""
        def fail():
            raise ValueError('Saved OT715 key cue audio ownership is malformed')
        box = self.machine.dsp_mailbox
        if (type(self.source) is not bytes or self.source not in KEY_SOUND_PARAMETERS.values()
                or type(self.audio_data) is not bytes or len(self.audio_data) > 8
                or not self.source.startswith(self.audio_data)
                or self.audio_source_offset is not None and (type(self.audio_source_offset) is not int
                    or not 0 <= self.audio_source_offset <= self.CAPACITY)
                or type(self.audio_transport_cursor) is not int
                or not 0 <= self.audio_transport_cursor <= self.CAPACITY + 8
                or self.fifo is not None and (type(self.fifo) is not bytes or len(self.fifo) > self.CAPACITY + 8)
                or type(self.audio_sample_rate) is not int or not 8000 <= self.audio_sample_rate <= 96000
                or type(self.playback_ticks) is not int or self.playback_ticks < 0
                or type(self.excitation_seed) is not int or not 1 <= self.excitation_seed <= 0xFFFFFFFF
                or type(self.audio_cancelled) is not bool or type(self.rendered) is not bool
                or type(self.reply_pending) is not bool or type(self.phase) is not str
                or self.phase not in ('idle', 'started', 'controlled', 'reply',
                                      'acknowledged', 'stopped', 'released')
                or self.output_error is not None and type(self.output_error) is not str
                or type(box.ticks) is not int or box.ticks < 0):
            fail()
        expected_bytes = (0 if self.audio_source_offset is None else
                          max(0, min(8, self.audio_transport_cursor-self.audio_source_offset)))
        if self.audio_data != self.source[:expected_bytes]:
            fail()
        counters = (self.starts, self.controls, self.data_frames, self.replies,
                    self.acknowledgements, self.stops, self.releases, self.cancelled,
                    self.discarded_before_data, self.superseded, self.cleanup.completions,
                    self.prestart_cancellations, self.prestart_releases)
        if (any(type(value) is not int or value < 0 for value in counters)
                or not self.releases <= self.stops <= self._serviced_count() <= self.starts
                or not self.acknowledgements <= self.replies <= self._serviced_count()
                or self.replies+self.cancelled > self._serviced_count()
                or self.controls > self.starts or self._terminal_count() > self.starts):
            fail()
        if self.phase in ('started', 'controlled') and (
                type(self.request_id) is not int or not 0 <= self.request_id <= 255
                or self.starts <= 0 or self.excitation_seed != self._seed(self.starts, self.request_id)):
            fail()
        # Expected code always comes from this external image, not restored
        # mutable cache ranges. Shared lifecycle guards are refreshed by state.
        try:
            self._code(transport=self.starts > 0 or self.inflight is not None,
                       retired=self._retired_audio_ranges())
        except Exception as error:
            raise ValueError('Saved OT715 key cue original code differs') from error
        self._validate_retained_audio_transfer()
        if self.audio_epoch is None:
            # Consuming the complete current cue always establishes its epoch,
            # even with a muted/failed sink or after cancellation/tail expiry.
            # Jointly erasing timing must not retain a successful native B7
            # while silently dropping the audio owner on state installation.
            if (self.audio_owner is not None or self.playback_ticks != 0 or self.rendered
                    or self.source == KEY_SOUND_PARAMETERS[1] and self.audio_data == self.source):
                fail()
            return
        if (type(self.audio_epoch) is not int or not 0 <= self.audio_epoch <= box.ticks
                or type(self.starts) is not int or self.starts <= 0
                or type(self.request_id) is not int or not 0 <= self.request_id <= 255
                or type(self.audio_owner) is not tuple or self.audio_owner != (self.starts, self.request_id)
                or any(type(value) is not int for value in self.audio_owner)
                or self.excitation_seed != self._seed(self.starts, self.request_id)
                or self.phase not in ('reply', 'acknowledged', 'stopped', 'released', 'idle')):
            fail()
        try:
            score = self._audio_score()
        except Exception as error:
            raise ValueError('Saved OT715 key cue source differs from its model policy') from error
        if self.playback_ticks != (score.duration_us * 5200 + 2_999_999) // 3_000_000:
            fail()
        if (type(self.data_frames) is not int or self.data_frames <= 0
                or self.audio_source_offset is None
                or type(self.start_retained) is not int
                or self.audio_source_offset != self.start_retained and not (
                    self.discarded_before_data > 0 and self.start_retained == 8
                    and self.audio_source_offset == 0)
                or self.audio_transport_cursor != self.audio_source_offset + 8
                or self.fifo != b'' or self.controls != self.starts
                or type(self.terminal) is not tuple or len(self.terminal) != 9
                or self.terminal[0] != 0x093C or self.terminal[-1] != 0x0400
                or any(type(word) is not int or not 0 <= word <= 65535 for word in self.terminal)):
            fail()
        # The final native fourteen-byte frame may contain a cancelled FIFO
        # prefix or just the final two bytes of this unit. Bind its meaningful
        # current-generation suffix and zero padding, rather than accepting a
        # jointly changed terminal/mailbox pair with unrelated zero1708 data.
        last_frame = (self.audio_transport_cursor - 1) // 14 * 14
        payload = struct.pack('<7H', *self.terminal[1:8])
        first = max(0, self.audio_source_offset - last_frame)
        source_start = max(0, last_frame - self.audio_source_offset)
        suffix = self.source[source_start:]
        meaningful = self.audio_transport_cursor - last_frame
        if payload[first:first + len(suffix)] != suffix or payload[meaningful:] != bytes(14-meaningful):
            fail()
        if self.phase == 'reply':
            held = (box.sound_request == self.terminal and box.sound_reply == (0x02B7, self.request_id)
                    and box.sound_due == self.audio_epoch + self.playback_ticks)
            published = (box.reply_request == self.terminal and box.reply == (0x02B7, self.request_id)
                         and box.sound_due is None)
            if (not self.reply_pending or self.audio_cancelled or not (held or published)
                    or self.replies+self.cancelled != self._serviced_count()-int(held)
                    or self.acknowledgements+self.cancelled != self._serviced_count()-1
                    or self.stops != self._serviced_count()-1
                    or self.releases != self._serviced_count()-1):
                fail()
            try:
                allocation, ring = self._allocation()
            except Exception as error:
                raise ValueError('Saved OT715 key cue consumed DATA ring is malformed') from error
            if (allocation != self.allocation or ring[1:4] != (0, self.read_cursor, self.read_cursor)
                    or self._ring_bytes(allocation[2], (self.read_cursor-14) % self.CAPACITY, 14) != payload
                    or self.machine.read(0x0307EBAC, 8) != struct.pack('<IHH', self.SOURCE, 8, 8)
                    or self.machine.read(0x0307EBE1, 1) != b'\3'):
                fail()
        elif self.reply_pending:
            fail()
        if self.phase == 'acknowledged' and (
                self.acknowledgements+self.cancelled != self._serviced_count()
                or self.stops != self._serviced_count()-1
                or self.releases != self._serviced_count()-1):
            fail()
        if self.phase in ('stopped', 'released', 'idle') and (
                self.stops != self._serviced_count()
                or self.acknowledgements+self.cancelled != self._serviced_count()
                or self.releases != self._serviced_count()-int(self.phase == 'stopped')):
            fail()
        if self.audio_cancelled and (self.phase not in ('stopped', 'released', 'idle')
                or box.sound_request == self.terminal or box.reply_request == self.terminal):
            fail()

    def snapshot(self):
        return dict(policy='native generated-key transport;1709 approximate modal fit;1708 silent', phase=self.phase,
                    request_id=self.request_id, allocation=self.allocation,
                    start_cursor=self.start_cursor,
                    start_retained=self.start_retained,
                    pending_bytes=len(self._pending_bytes()), read_cursor=self.read_cursor,
                    source=self.SOURCE, source_bytes=8, transport_bytes=14,
                    pinned_source=self.source.hex(), audio_data=self.audio_data.hex(),
                    audio_source_offset=self.audio_source_offset,
                    audio_transport_cursor=self.audio_transport_cursor,
                    audio_epoch=self.audio_epoch, audio_owner=self.audio_owner,
                    playback_ticks=self.playback_ticks, excitation_seed=self.excitation_seed,
                    rendered=self.rendered, output_error=self.output_error,
                    audio_cancelled=self.audio_cancelled,
                    starts=self.starts, controls=self.controls, data_frames=self.data_frames,
                    replies=self.replies, acknowledgements=self.acknowledgements,
                    stops=self.stops, releases=self.releases, reply_pending=self.reply_pending,
                    superseded=self.superseded, superseded_generation=self.superseded_generation,
                    cancelled=self.cancelled, cancelled_generation=self.cancelled_generation,
                    cancelled_driver_request=self.cancelled_driver_request,
                    prestart_cancellations=self.prestart_cancellations,
                    prestart_releases=self.prestart_releases,
                    prestart_setup=self.prestart_setup, prestart_cancel=self.prestart_cancel,
                    prestart_publication=(dict(self.prestart_publication,
                        body=self.prestart_publication['body'].hex(),source=self.prestart_publication['source'].hex())
                        if self.prestart_publication is not None else None),
                    prestart_released=self.prestart_released,
                    prestart_update=self.prestart_update,
                    prestart_update_completions=self.prestart_update_completions,
                    started_update=self.started_update,
                    started_update_completions=self.started_update_completions,
                    started_configured=self.started_configured,
                    replacement_setup=(dict(self.replacement_setup,
                        fifo=self.replacement_setup['fifo'].hex())
                        if self.replacement_setup is not None else None),
                    discarded_before_data=self.discarded_before_data,
                    cleanup=self.cleanup.snapshot(),
                    limitation='only complete current1709 native units render; factory/instrument model approximate')
