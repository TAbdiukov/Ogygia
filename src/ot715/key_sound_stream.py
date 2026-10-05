"""Silent consumption of the original eight-byte row-zero key-tone stream.

Only native producer bytes and a consumed, padded ring frame can complete a
request. Mailbox timing, RX, task dispatch and subsequent cleanup remain native.
"""
import struct

from phoneemu.errors import Trap
from .key_sound_resources import PACKED_PARAMETERS
from .key_sound_cleanup import KeySoundCleanupGuard
from . import key_sound_prestart as prestart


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
    CANCEL_RANGES = ((0x03CD8624, 0x03CD86EC), (0x03CD88F8, 0x03CD8938),
                     (0x03CD85AA, 0x03CD861C), (0x03CB5146, 0x03CB518A))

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
        self.read_cursor = 0
        self.row_generation = 0
        self.starts = self.controls = self.data_frames = self.replies = 0
        self.acknowledgements = self.stops = self.releases = 0
        self.superseded = self.superseded_generation = 0
        self.cancelled = self.cancelled_generation = 0
        self.cancelled_driver_request = None
        self.cancel_candidate = None
        self.prestart_setup = self.prestart_cancel = None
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
                     for start, end in ((0x03C04B78, 0x03C04CFE),
                                        (0x03C03B42, 0x03C03CB0),
                                        (0x03C46658, 0x03C46660))]

    def handles(self, packet):
        packet = tuple(packet)
        if self.inflight == packet:
            return True
        if self.is_start(packet):
            return True
        if (packet == self.RELEASE and self.prestart_cancel is not None
                and not self.prestart_cancel['released']):
            return True
        if packet == self.CLEANUP and self.starts > self._terminal_count():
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
        for start, end in self.CANCEL_RANGES:
            expected = self.machine.firmware.data[start - 0x03A00000:end - 0x03A00000]
            if self.machine.read(start, end - start) != expected:
                raise Trap(f'OT715 key sound cancellation native code changed at {start:#010x}')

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
        # The state8 cleanup queues RELEASE after action6 completes. It does
        # not query/clear action7: its original feeder can still be armed until
        # a later callback, which returns without rearming in state0/8. The
        # guarded producer, feeder/table, completed STOP and exact release
        # sources establish this local ordering; action6 must remain clear.
        flags = m.read(0x03093DA4, 2)
        timing_invalid = (flags[0] != 0 or flags[1] not in (0, 1) if released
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
                or m.read(self.SOURCE, 8) != PACKED_PARAMETERS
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
        return PACKED_PARAMETERS if self.fifo is None else self.fifo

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
                and self.machine.read(self.SOURCE, 8) == PACKED_PARAMETERS
                and self.machine.read(0x0307EBAC, 8) == struct.pack('<IHH', self.SOURCE, 8, 8))

    def cancel_started(self, uc, address, size, data):
        # Native key-tone service invokes this original cancellation callback
        # before terminal consumption. It has no message-ID argument;
        # bind its live request/allocation and original action6 arm/return.
        if (prestart.replacement_cancel_started(self, address)
                or prestart.cancel_started(self, address)):
            return
        if self.phase != 'controlled':
            return
        m, cpu = self.machine, self.machine.cpu
        m.factory_fallback._context_guard(address)
        self._code()
        if (self.cancel_candidate is not None or self.inflight is not None or self.reply_pending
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
                or not self._unconsumed_source()):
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
                or m.read(0x03098737, 1) != b'\1' or not self._unconsumed_source()):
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
                     or m.read(0x03098737, 1) != b'\1' or not self._unconsumed_source()))):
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
                or m.read(self.SOURCE, 8) != PACKED_PARAMETERS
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
        if self.reply_pending:
            if packet != self.terminal:
                raise Trap('OT715 key sound stream reply lacks its terminal transaction')
            return True
        if (packet == self.RELEASE and self.prestart_cancel is not None
                and not self.prestart_cancel['released']):
            return prestart.validate_release(self, sources)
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
                    or self.machine.read(self.SOURCE, 8) != PACKED_PARAMETERS
                    or self.machine.read(0x0307EBE1, 1) != b'\3'
                    or self.machine.read(0x0309871D, 14) != bytes(14)):
                raise Trap('OT715 key sound stream lacks its native exhausted source and padded ring consumption')
        elif packet == self.STOP:
            self._sources(packet, sources, self.CONTROL_SOURCES)
            candidate = self.cancel_candidate
            cancellation = (self.phase == 'controlled' and candidate is not None
                            and (candidate['returned'] or candidate.get('armed', False))
                            and not candidate.get('stopped', False)
                            and (candidate['generation'], candidate['request'], candidate['allocation'], candidate['cursor'])
                            == (self.starts, self.request_id, self.allocation, self.read_cursor)
                            and not self.reply_pending and self._unconsumed_source())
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
        if self.inflight is not None or self.reply_pending:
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
            self.fifo = self._ring_bytes(self.allocation[2], self.start_cursor, self.start_retained)
            if not replacement:
                self.fifo += PACKED_PARAMETERS
            self.request_id = packet[6] >> 8
            self.cancelled_driver_request = None
            self.row_generation = self.machine.factory_fallback.key_sound_resources.packed
            self.prestart_setup = None
            self.prestart_released = None
            self.started_configured = None
        elif (packet == self.RELEASE and self.prestart_cancel is not None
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
            self.phase = 'started'
        elif packet == self.CONTROL:
            self.controls += 1
            self.phase = 'controlled'
        elif len(packet) == 9 and packet[0] == 0x093C:
            self.data_frames += 1
            self.fifo = self._pending_bytes()[14:]
            self.read_cursor = (self.read_cursor + 14) % self.CAPACITY
            if self.fifo:
                self.phase = 'controlled'
                return None
            self.replies += 1
            self.terminal, self.reply_pending = packet, True
            self.phase = 'reply'
            return (0x02B7, self.request_id)
        elif packet == self.STOP:
            if self.phase == 'controlled':
                self.cancelled += 1
                self.cancelled_generation = self.starts
                self.cancelled_driver_request = self.cancel_candidate.get('driver_request', self.request_id)
                self.cancel_candidate['stopped'] = True
                if self.cancel_candidate['returned']:
                    self.cancel_candidate = None
            self.stops += 1
            self.phase = 'stopped'
        elif packet == self.RELEASE:
            if (self.prestart_cancel is not None and self.prestart_cancel['reserved']
                    and not self.prestart_cancel['released']):
                prestart.received(self)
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
                    start_cursor=self.start_cursor,
                    start_retained=self.start_retained,
                    pending_bytes=len(self._pending_bytes()), read_cursor=self.read_cursor,
                    source=self.SOURCE, source_bytes=8, transport_bytes=14,
                    starts=self.starts, controls=self.controls, data_frames=self.data_frames,
                    replies=self.replies, acknowledgements=self.acknowledgements,
                    stops=self.stops, releases=self.releases, reply_pending=self.reply_pending,
                    superseded=self.superseded, superseded_generation=self.superseded_generation,
                    cancelled=self.cancelled, cancelled_generation=self.cancelled_generation,
                    cancelled_driver_request=self.cancelled_driver_request,
                    prestart_cancellations=self.prestart_cancellations,
                    prestart_releases=self.prestart_releases,
                    prestart_setup=self.prestart_setup, prestart_cancel=self.prestart_cancel,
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
                    limitation='one original generated row-zero tone per native request; no rendered audio')
