"""Bounded offline DSP mailbox transactions; native queues and IRQ consumers run.

Only bounded startup identity, diagnostic and resource-setup exchanges are
defined. Reply fields and timing are explicit virtual-DSP policy, not recovered
DSP firmware. Unknown commands and unverified consumers remain blockers.
"""
from phoneemu.errors import Trap
from .dsp_boot_stream import WAKE_START, RADIO_AFTER_WAKE


class DspMailbox:
    HEADER = 0x06003800
    WINDOW = 0x06003804
    CONTROL = 0x06004000
    MAX_WORDS = 127
    MMIO_RANGES = ((HEADER, 0x06003A00), (CONTROL, CONTROL + 2))
    QUERY = (0x012B,)
    START = (0x0437, 1, 0x3024, 1)
    RESULT = (0x0336, 1, 0x3023)
    RESOURCE_SETUP = (0x045D, 4, 0x03FE, 0xA000)
    SELECTOR = (0x027C, 0xFF06)
    VOICE_SELECTOR = (0x027C, 0xFF07)
    AUDIO_SETUP = (0x035E, 0x8000, 0)
    AUDIO_DISABLE = (0x035E, 0, 0)
    # Distinct rows of the original C464D8..C46504 configuration table.
    AUDIO_SETUPS = (AUDIO_SETUP, (0x035E, 0x8300, 0), (0x035E, 0x8304, 0))
    SOUND_PARAMETER = (0x0243, 0xE100)
    SOUND_BATCH = (0x035E, 0x8300, 0) + SOUND_PARAMETER
    SOUND_CLEANUP_BATCH = (0x0243, 0xE0E7, 0x035E, 0x8300, 0)
    ACTIVATION_BATCH = (0x013A, 0x0B37, 0xF008, 0) + (0,) * 8 + (0x0115,)
    BOOT_STREAM_BATCH = (0x0437, 1, 0x1CBA, 0, 0x04F5, 0x1458, 0, 0xFF)
    STREAM_CONTROL = (0x0225, 3)
    STREAM_STOP = (0x0225, 2)
    STREAM_RELEASE = (0x0437, 1, 0x1CBA, 1)
    RADIO_RESET = (0x0134,)

    @staticmethod
    def is_stream_data(packet):
        # Original selector-zero producer: fourteen opaque bytes bracketed by
        # its nine-word header and fixed trailer. The machine guard separately
        # proves native ring consumption and exact transmitted source addresses.
        return (len(packet) == 9 and packet[0] == 0x093C and packet[-1] == 0x0400
                and all(type(word) is int and 0 <= word <= 0xFFFF for word in packet))

    def __init__(self, frame_timer=None, trace=None, context=None, *, offline=False,
                 guard=None, reply_ticks=2, selftest_ticks=2):
        if type(offline) is not bool:
            raise ValueError('OT715 DSP mailbox offline selection must be boolean')
        for name, value in (('reply_ticks', reply_ticks), ('selftest_ticks', selftest_ticks)):
            if type(value) is not int or value <= 0:
                raise ValueError(f'OT715 DSP mailbox {name} must be a positive integer')
        self.frame_timer, self.trace, self.context = frame_timer, trace, context
        self.offline, self.guard = offline, guard
        self.reply_ticks, self.selftest_ticks = reply_ticks, selftest_ticks
        self.ticks = self.sequence = 0
        self.staged = {}
        self.header = self.control = None
        self.packet = self.active = None
        self.due = None
        self.reply = self.reply_header = self.reply_request = None
        self.reply_reads = set()
        self.sound_due = self.sound_reply = self.sound_request = None
        self.selftest_due = None
        self.selftest_started = self.selftest_complete = False
        self.published = self.completed = self.replies = self.acknowledgements = 0
        self.last_packet = None
        self.resource_setup = None
        self.selector = None
        self.audio_setup = None
        self.sound_parameter = None
        self.activation_batch = None
        self.activation_completions = 0
        self.boot_stream_batch = None
        self.boot_stream_completions = 0
        self.stream_control = None
        self.stream_control_completions = 0
        self.stream_data = None
        self.stream_data_completions = 0
        self.stream_stop = None
        self.stream_stop_completions = 0
        self.stream_release = None
        self.stream_release_completions = 0
        self.sound_cleanup_batch = None
        self.sound_cleanup_completions = 0
        self.radio_reset_completions = 0

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('dsp', event, **(context | dict(ticks=self.ticks) | fields))

    def _offline(self):
        if not self.offline:
            raise Trap('OT715 DSP mailbox requires explicit offline profile')

    def _context(self, pcs):
        if self.context:
            context = self.context()
            if (context.get('state') != 'Thumb' or context.get('mode') != 0x13
                    or context.get('pc') not in pcs):
                raise Trap('OT715 DSP mailbox access has an unverified native consumer')

    def _guard(self, packet):
        if self.guard is None or self.guard(packet) is not True:
            raise Trap('OT715 DSP mailbox request lacks a verified original consumer')

    def _radio_endpoint(self, packet):
        endpoint = getattr(self.guard, 'radio_transport', None)
        return endpoint if endpoint is not None and endpoint.handles(packet) else None

    def _stream_endpoint(self, packet):
        vox = getattr(self.guard, 'vox_stream', None)
        if vox is not None and vox.handles(packet):
            return vox
        melody = getattr(self.guard, 'melody_stream', None)
        if melody is not None and melody.handles(packet):
            return melody
        endpoint = getattr(self.guard, 'key_sound_stream', None)
        return endpoint if endpoint is not None and endpoint.handles(packet) else None

    @property
    def sound_publishable(self):
        """A playback deadline must not overwrite an unfinished native TX/RX."""
        return (self.active is None and self.reply is None and self.packet is None
                and not self.staged)

    def command_ready(self):
        """Native command-service IRQ may admit TX only to an unowned window."""
        return self.sound_publishable

    def _refresh_command_ready(self):
        if self.frame_timer is not None:
            self.frame_timer.refresh_command_ready()

    def _publish_reply(self, reply, packet, completed_at):
        if not self.sound_publishable:
            raise Trap('OT715 DSP mailbox response would overwrite an active transaction or unread reply')
        endpoint = self._stream_endpoint(packet)
        if endpoint is not None and hasattr(endpoint, 'reply_published'):
            endpoint.reply_published(packet)
        self.reply, self.reply_request = reply, packet
        self.reply_header = (len(reply) << 8) | self.sequence
        self.sequence = (self.sequence + 1) & 0xFF
        self.control = 0x0201  # One actual reply, receiver strobe bit9.
        self.replies += 1
        if self.frame_timer is not None:
            self.frame_timer.raise_response()
        self._event('mailbox_reply_ready', header=self.reply_header,
                    words=list(reply), completed_at=completed_at,
                    confidence='explicit virtual DSP response; opaque fields provisional')

    def _access(self, address, width):
        self._offline()
        if width != 2 or (address not in (self.HEADER, self.CONTROL) and not (
                self.WINDOW <= address < self.WINDOW + 4 * self.MAX_WORDS
                and (address - self.WINDOW) % 4 == 0)):
            raise Trap(f'OT715 DSP mailbox unsupported register/width {address:#010x}/{width}')

    def _packet(self, header):
        count = header >> 8
        if not 1 <= count <= self.MAX_WORDS or (header & 0xFF) != self.sequence:
            raise Trap('OT715 DSP mailbox invalid count or native sequence')
        if set(self.staged) != set(range(count)):
            raise Trap('OT715 DSP mailbox header does not match staged halfwords')
        packet = tuple(self.staged[n] for n in range(count))
        shutdown = getattr(self.guard, 'shutdown', None)
        if shutdown is not None and shutdown.handles(packet):
            self._guard(packet)
            return packet
        if self._radio_endpoint(packet) is not None:
            self._guard(packet)
            return packet
        if self._stream_endpoint(packet) is not None:
            # Later native tones/melodies own separate bounded lifecycles.
            # Startup counters remain the history of the separate boot sound.
            self._guard(packet)
            return packet
        if packet not in ((self.QUERY, self.START, self.RESULT, self.RESOURCE_SETUP,
                           self.SELECTOR, self.VOICE_SELECTOR, self.SOUND_PARAMETER, self.SOUND_BATCH,
                           self.ACTIVATION_BATCH, RADIO_AFTER_WAKE, self.BOOT_STREAM_BATCH, WAKE_START,
                           self.STREAM_CONTROL, self.STREAM_STOP,
                           self.STREAM_RELEASE, self.SOUND_CLEANUP_BATCH,
                           self.AUDIO_DISABLE, self.RADIO_RESET) + self.AUDIO_SETUPS) and not self.is_stream_data(packet):
            raise Trap(f'OT715 DSP mailbox unknown command packet: {packet!r}')
        if packet == self.RESULT and not self.selftest_started:
            raise Trap('OT715 DSP diagnostic read without its preceding start transaction')
        if packet == self.START and self.selftest_due is not None:
            raise Trap('OT715 DSP diagnostic start while its operation is pending')
        if packet == self.RESOURCE_SETUP and not self.selftest_complete:
            raise Trap('OT715 DSP resource setup before the native diagnostic completes')
        if packet in (self.SELECTOR, self.VOICE_SELECTOR) and self.resource_setup != self.RESOURCE_SETUP[1:]:
            raise Trap('OT715 DSP selector before its completed resource setup')
        if packet in self.AUDIO_SETUPS + (self.SOUND_BATCH,) and self.selector != 6:
            raise Trap('OT715 DSP audio setup before its completed selector transaction')
        if packet == self.AUDIO_DISABLE and (self.selector != 6 or self.audio_setup != (0x8000, 0)):
            raise Trap('OT715 DSP audio disable before its completed native 8000 configuration')
        if packet == self.SOUND_PARAMETER and self.audio_setup != (0x8300, 0):
            raise Trap('OT715 DSP sound parameter before its completed native audio configuration')
        if packet == self.ACTIVATION_BATCH:
            setup_complete = (self.resource_setup == self.RESOURCE_SETUP[1:] and self.selector == 6)
            sound_complete = self.audio_setup == (0x8300, 0) and self.sound_parameter == 0xE100
            # Native radio activation can win the race with the independent
            # audio task. Retain the historical configured order, and admit
            # only the separately proved, wholly unconfigured audio state.
            # The image guard owns its original code/clock/state provenance;
            # a component's generic command guard cannot authorize this path.
            unconfigured = getattr(self.guard, 'unconfigured_activation', None)
            native_unconfigured = (setup_complete and self.audio_setup is None
                                   and self.sound_parameter is None
                                   and unconfigured is not None and unconfigured() is True)
            if not setup_complete or not (sound_complete or native_unconfigured):
                raise Trap('OT715 DSP activation before its completed native setup sequence')
        if packet == self.BOOT_STREAM_BATCH and self.activation_completions != 1:
            raise Trap('OT715 DSP boot stream transfer requires its completed initial activation')
        if packet == WAKE_START and (self.activation_completions or self.boot_stream_completions):
            raise Trap('OT715 DSP audio wake requires its first audio-only startup transfer')
        if packet == RADIO_AFTER_WAKE and (self.boot_stream_batch != WAKE_START
                or self.boot_stream_completions != 1 or self.activation_completions):
            calibration = getattr(self.guard,'calibration_activation',None)
            if calibration is None or calibration() is not True:
                raise Trap('OT715 DSP radio activation requires its preceding audio-only wake or exact calibration wake')
        if packet == self.STREAM_CONTROL and self.boot_stream_completions != 1:
            raise Trap('OT715 DSP stream control requires its completed initial stream transfer')
        if self.is_stream_data(packet) and (self.stream_control_completions != 1 or self.stream_control != 3):
            raise Trap('OT715 DSP stream data requires its completed initial stream control')
        if packet == self.STREAM_STOP and (self.stream_control_completions != 1
                or self.stream_control != 3 or self.stream_data_completions != 8
                or self.stream_stop_completions != 0):
            raise Trap('OT715 DSP stream stop requires its completed startup data sequence')
        if packet == self.STREAM_RELEASE and (self.stream_stop_completions != 1
                or self.stream_stop != 2 or self.stream_release_completions != 0):
            raise Trap('OT715 DSP stream release requires its completed startup stop')
        if packet == self.SOUND_CLEANUP_BATCH and (self.stream_release_completions != 1
                or self.stream_release != self.STREAM_RELEASE or self.sound_cleanup_completions):
            raise Trap('OT715 DSP sound cleanup requires its completed startup release')
        if packet == self.RADIO_RESET and (
                self.resource_setup != self.RESOURCE_SETUP[1:] or self.selector != 6
                or self.sound_cleanup_completions != 1
                or getattr(self, 'radio_reset_completions', 0)):
            raise Trap('OT715 DSP radio reset requires its first native post-startup reset')
        self._guard(packet)
        return packet

    def read(self, address, width):
        self._access(address, width)
        if address == self.CONTROL:
            self._context((0x6270, 0x6288))
            if self.control is None:
                raise Trap('OT715 DSP mailbox control has no established initial value')
            if self.reply is not None:
                self._guard(self.reply_request)
            return self.control
        if address == self.HEADER:
            self._context((0x5F26, 0x5F44))
            if self.reply is None:
                raise Trap('OT715 DSP mailbox receive header without a completed reply')
            self._guard(self.reply_request)
            return self.reply_header
        self._context((0x03C39144,))
        index = (address - self.WINDOW) // 4
        if self.reply is not None:
            self._guard(self.reply_request)
            if index >= len(self.reply):
                raise Trap('OT715 DSP mailbox receive read exceeds the actual reply')
            self.reply_reads.add(index)
            return self.reply[index]
        if index not in self.staged:
            raise Trap('OT715 DSP mailbox read from an unwritten halfword')
        return self.staged[index]  # Native outgoing-history copy, before publication.

    def write(self, address, width, value):
        self._access(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 DSP mailbox write must fit a halfword')
        if address == self.CONTROL and self.reply is not None:
            self._context((0x6292,))
            self._guard(self.reply_request)
            if value != (self.control & 0xFDFF) or self.reply_reads != set(range(len(self.reply))):
                raise Trap('OT715 DSP mailbox reply acknowledgement before its full native copy')
            if hasattr(self.guard, 'reply_acknowledged'):
                self.guard.reply_acknowledged(self.reply_request)
            self.control = value
            self.reply = self.reply_header = self.reply_request = None
            self.reply_reads.clear()
            self.acknowledgements += 1
            self._refresh_command_ready()
            self._event('mailbox_reply_acknowledged', value=value)
            return
        if self.active is not None or self.reply is not None:
            raise Trap('OT715 DSP mailbox write during an active transaction or unread reply')
        if address == self.CONTROL:
            self._context((0x63C2,))
            # Native63B8..63C2 combines bit8 with the queued command count,
            # which differs from the header's halfword count.
            expected_strobe = {self.SOUND_BATCH: 0x0102,
                               self.SOUND_CLEANUP_BATCH: 0x0102,
                               self.ACTIVATION_BATCH: 0x0103,
                               RADIO_AFTER_WAKE: 0x0102,
                               self.BOOT_STREAM_BATCH: 0x0102,
                               WAKE_START: 0x0103}.get(self.packet, 0x0101)
            radio = self._radio_endpoint(self.packet or ())
            if radio is not None:
                expected_strobe = 0x100 | radio.command_count(self.packet)
            key_stream = self._stream_endpoint(self.packet or ())
            if key_stream is getattr(self.guard,'melody_stream',None):
                from .melody_wake import is_start as is_melody_wake_start
                if is_melody_wake_start(self.packet):
                    expected_strobe=0x0103
            if key_stream is not None and ((key_stream.is_start(self.packet) and len(self.packet) == 8)
                                           or self.packet == getattr(key_stream, 'CLEANUP', None)
                                           or self.packet == getattr(key_stream, 'WAKE_RELEASE', None)):
                expected_strobe = 0x0102
            if value != expected_strobe or self.packet is None:
                raise Trap('OT715 DSP mailbox unsupported publish strobe or missing packet')
            self._guard(self.packet)
            self.control = value
            self.active, self.packet = self.packet, None
            self.last_packet = self.active
            self.sequence = (self.sequence + 1) & 0xFF
            self.due = self.ticks + self.reply_ticks
            self.published += 1
            self._refresh_command_ready()
            self._event('mailbox_transaction', packet=list(self.active), header=self.header,
                        due=self.due, confidence='native TX; explicit offline DSP commands')
            return
        if address == self.HEADER:
            self._context((0x6022,))
            if self.packet is not None:
                raise Trap('OT715 DSP mailbox header repeated before its publish strobe')
            packet = self._packet(value)
            if hasattr(self.guard, 'staged'):
                self.guard.staged(packet)
            self.header, self.packet = value, packet
            self._refresh_command_ready()
            return
        self._context((0x03C39136,))
        if self.packet is not None:
            raise Trap('OT715 DSP mailbox staged payload changed after its header')
        if hasattr(self.guard, 'word_staged'):
            self.guard.word_staged(address, value)
        newly_owned = not self.staged
        self.staged[(address - self.WINDOW) // 4] = value
        if newly_owned:
            self._refresh_command_ready()

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 DSP mailbox advancement must be nonnegative integer ticks')
        target = self.ticks + ticks
        if self.active is not None and self.due <= target:
            packet, completed_at = self.active, self.due
            self._guard(packet)
            if self.selftest_due is not None and self.selftest_due <= completed_at:
                self.selftest_complete = True
                self.selftest_due = None
            key_stream = self._stream_endpoint(packet)
            if key_stream is not None:
                reply = key_stream.receive(packet)
                if packet == getattr(key_stream, 'CLEANUP', None):
                    self.sound_parameter, self.audio_setup = packet[1], packet[3:]
                if reply is not None and (key_stream is getattr(self.guard, 'melody_stream', None)
                        or key_stream is getattr(self.guard, 'key_sound_stream', None)
                        and getattr(key_stream, 'playback_ticks', 0) > 0):
                    if self.sound_due is not None:
                        raise Trap('OT715 key/melody completion overlaps pending playback')
                    self.sound_due = completed_at + key_stream.playback_ticks
                    self.sound_reply, self.sound_request = tuple(reply), packet
                    reply = None
                event = ('mailbox_offline_vox' if key_stream is getattr(self.guard, 'vox_stream', None)
                         else 'mailbox_offline_melody' if key_stream is getattr(self.guard, 'melody_stream', None)
                         else 'mailbox_offline_key_sound')
                self._event(event, packet=list(packet),
                            phase=key_stream.phase, request_id=key_stream.request_id,
                            confidence='native sound transport; endpoint-specific decoding policy')
            elif self._radio_endpoint(packet) is not None:
                # Native-owned virtual RF TX is retired after the existing
                # board transport delay. No RX,
                # radio status or guest callback is manufactured.
                reply = None
                self._event('mailbox_offline_radio_calibration', packet=list(packet),
                            confidence='native RF TX; virtual calibration; physical effects unknown; no RX/status')
            elif (getattr(self.guard, 'shutdown', None) is not None
                  and self.guard.shutdown.handles(packet)):
                # Final0129 has an original A0-or-counter-four consumer.
                # Retire only this TX. No A0, status or callback is injected;
                # the original counter fallback and power routine still run.
                reply = None
                self._event('mailbox_offline_shutdown', packet=list(packet),
                            confidence='native final TX only; native counter fallback; no synthesized A0')
            elif packet == self.START:
                self.selftest_started = True
                self.selftest_complete = False
                self.selftest_due = completed_at + self.selftest_ticks
                reply = None
            elif packet == self.QUERY:
                # Original startup only interprets word10 here; zero selects
                # a no-download virtual DSP. Other identity words are opaque.
                reply = (0x0BA1,) + (0,) * 10
            elif packet == self.RESOURCE_SETUP:
                # Original CC7CE0 publishes this exact setup and enqueues a
                # native frame-completion callback. C6A4 drains that callback
                # even when its DSP receive queue is empty; no reply opcode
                # or success status is fabricated. DSP execution is omitted.
                self.resource_setup = packet[1:]
                reply = None
            elif packet == self.SELECTOR:
                # Native C1A0C8 verifies selector in word1's low byte and
                # result in its high byte. The exact offline selector6 is
                # accepted only after resource setup, not by echoing FF06.
                # RX routing, busy release and callbacks all execute natively.
                self.selector = 6
                reply = (0x02A8, self.selector)
            elif packet == self.VOICE_SELECTOR:
                # Explicit offline boundary: the original C1A0C8 parser
                # recognizes a nonzero high-byte result as failure. Our
                # unavailable policy runs that callback. Retain selector6; no voice
                # channel, speech synthesis or GSM call has been activated.
                reply = (0x02A8, 0x0107)
                self._event('mailbox_offline_voice_unavailable', selector=7,
                            confidence='HLE unavailable voice domain; native failure consumer')
            elif packet in self.AUDIO_SETUPS + (self.AUDIO_DISABLE,):
                # C02A94 copies two native configuration halfwords. Its
                # caller C02FB0 schedules a real RTOS timer at C03086; that
                # transition does not consume a DSP acknowledgement.
                self.audio_setup = packet[1:]
                reply = None
                if packet == self.AUDIO_DISABLE:
                    self._event('mailbox_offline_audio_disable', packet=list(packet),
                                confidence='PROVISIONAL silent configuration; native timer remains unchanged')
            elif packet == self.SOUND_PARAMETER:
                # Original C052C8 submits the signed row11 parameter then
                # schedules event1922 through C02CE0. No DSP RX is consumed.
                self.sound_parameter = packet[1]
                reply = None
            elif packet == self.SOUND_BATCH:
                # Native TX can concatenate these two queued commands into
                # one five-word transfer. Preserve their observed order.
                self.audio_setup = packet[1:3]
                self.sound_parameter = packet[4]
                reply = None
            elif packet in (self.ACTIVATION_BATCH, RADIO_AFTER_WAKE):
                # Exact observed013A + native invalid-factory defaults +0115.
                # PROVISIONAL offline policy: retain this opaque transfer and
                # finish after its deadline, without inventing a DSP RX result.
                # Original activation flags, clock references, queues, frame
                # callbacks and any later receive dependency remain native.
                self.activation_batch = packet
                self.activation_completions += 1
                reply = None
                self._event('mailbox_offline_activation', packet=list(packet),
                            confidence='PROVISIONAL silent completion; physical effects and later RX unknown')
            elif packet in (self.BOOT_STREAM_BATCH, WAKE_START):
                # Original CD8CD8 queues these exact writes and schedules
                # action6 independently. Only transport completion is modeled.
                # B5/B7 receive handlers exist; no stream result or later RX
                # is implied, and the original action/state machine runs.
                if hasattr(self.guard, 'stream_started'):
                    self.guard.stream_started(packet)
                self.boot_stream_batch = packet
                self.boot_stream_completions += 1
                reply = None
                self._event('mailbox_offline_boot_stream', packet=list(packet),
                            confidence='PROVISIONAL silent transport; stream operation and later RX unknown')
            elif packet == self.STREAM_CONTROL:
                # Native action6 advances to state3, queues these two words,
                # and arms action7. Retain the observed control value without
                # reporting playback started, finished or ready for data.
                self.stream_control = packet[1]
                self.stream_control_completions += 1
                reply = None
                self._event('mailbox_offline_stream_control', value=packet[1],
                            confidence='PROVISIONAL silent transport; playback lifecycle remains native')
            elif packet == self.STREAM_STOP:
                # State8 clears its flag and schedules the next action6 itself.
                # Complete only transport; native cleanup needs no new DSP RX.
                self.stream_stop = packet[1]
                self.stream_stop_completions += 1
                reply = None
                self._event('mailbox_offline_stream_stop', value=packet[1],
                            confidence='PROVISIONAL silent transport; original state8 cleanup remains native')
            elif packet == self.STREAM_RELEASE:
                # The original state8 cleanup already notified its service,
                # released client6 and queued this original four-word command.
                self.stream_release = packet
                self.stream_release_completions += 1
                reply = None
                self._event('mailbox_offline_stream_release', packet=list(packet),
                            confidence='PROVISIONAL silent transport; original completion callback remains native')
            elif packet == self.SOUND_CLEANUP_BATCH:
                # Original1919 consumer queues the signed parameter followed
                # by035E. Native timers and service notifications remain native.
                self.sound_parameter = packet[1]
                self.audio_setup = packet[3:]
                self.sound_cleanup_batch = packet
                self.sound_cleanup_completions += 1
                reply = None
                self._event('mailbox_offline_sound_cleanup', packet=list(packet),
                            confidence='PROVISIONAL silent transport; original service cleanup remains native')
            elif packet == self.RADIO_RESET:
                # CB9646 -> CDB41C -> low13A06 queues template23, then
                # CC1970 unregisters native DSP channels. Model this exact
                # transport only: no radio response, reset-success flag or
                # guest callback is fabricated. Native frame work continues.
                self.radio_reset_completions = getattr(self, 'radio_reset_completions', 0) + 1
                reply = None
                self._event('mailbox_offline_radio_reset', packet=list(packet),
                            confidence='PROVISIONAL silent transport; physical reset effects and later RX unknown')
            elif self.is_stream_data(packet):
                # Native CD8B10 has already consumed fourteen ring bytes.
                # Transport EOF is distinct from decoded musical playback EOF.
                # Native receive routing waits for the emulated score duration,
                # independently of host mute/output availability.
                reply = self.guard.stream_received(packet) if hasattr(self.guard, 'stream_received') else None
                self.stream_data = packet
                self.stream_data_completions += 1
                self._event('mailbox_offline_stream_data', packet=list(packet),
                            confidence='native sequence transport; decoded output at startup EOF')
                if reply is not None:
                    endpoint = getattr(self.guard, 'sound_endpoint', None)
                    if endpoint is not None:
                        duration = getattr(endpoint, 'playback_ticks', None)
                        if type(duration) is not int or duration <= 0:
                            raise Trap('OT715 startup completion requires a positive decoded playback duration')
                        if self.sound_due is not None:
                            raise Trap('OT715 startup completion already has a pending playback deadline')
                        self.sound_due = completed_at + duration
                        self.sound_reply, self.sound_request = tuple(reply), packet
                        self._event('mailbox_startup_sound_playback', request_id=reply[1],
                                    playback_ticks=duration, sound_due=self.sound_due,
                                    confidence='decoded firmware sequence duration; virtual DSP output')
                        reply = None
            else:
                # Word1 is provisional/opaque and accepted only by the exact
                # guarded self-test path. Result reflects a prior timed start.
                reply = (0x03E0, 0, int(self.selftest_complete))
            self.active = self.due = None
            self.staged.clear()
            self.completed += 1
            if reply is not None:
                self._publish_reply(reply, packet, completed_at)
            else:
                self.control = 0  # Accepted write has no response packet.
            self._event('mailbox_transaction_complete', packet=list(packet), completed_at=completed_at)
            if hasattr(self.guard, 'completed'):
                self.guard.completed(packet)
            self._refresh_command_ready()
        if self.selftest_due is not None and self.selftest_due <= target:
            self._guard(self.START)
            self.selftest_due = None
            self.selftest_complete = True
            self._event('mailbox_diagnostic_complete', confidence='offline virtual operation')
        if self.sound_due is not None and self.sound_due <= target and self.sound_publishable:
            # Retained terminal authorization survives native stream bookkeeping
            # changes but still verifies the original receiver and request ID.
            self._guard(self.sound_request)
            self._publish_reply(self.sound_reply, self.sound_request, self.sound_due)
            self._event('mailbox_startup_sound_complete', request_id=self.sound_reply[1],
                        completed_at=self.sound_due,
                        confidence='decoded firmware sequence playback finished')
            self.sound_due = self.sound_reply = self.sound_request = None
        self.ticks = target

    def snapshot(self):
        return dict(offline=self.offline, ticks=self.ticks, sequence=self.sequence,
                    header=self.header, control=self.control, staged=dict(self.staged),
                    packet=self.packet, active=self.active, due=self.due,
                    reply=self.reply, reply_header=self.reply_header,
                    sound_due=self.sound_due, sound_reply=self.sound_reply,
                    sound_request=self.sound_request,
                    selftest_started=self.selftest_started, selftest_complete=self.selftest_complete,
                    selftest_due=self.selftest_due, published=self.published, completed=self.completed,
                    replies=self.replies, acknowledgements=self.acknowledgements,
                    reply_ticks=self.reply_ticks, selftest_ticks=self.selftest_ticks,
                    resource_setup=self.resource_setup,
                    selector=self.selector,
                    audio_setup=self.audio_setup,
                    sound_parameter=self.sound_parameter,
                    activation_batch=self.activation_batch,
                    activation_completions=self.activation_completions,
                    boot_stream_batch=self.boot_stream_batch,
                    boot_stream_completions=self.boot_stream_completions,
                    stream_control=self.stream_control,
                    stream_control_completions=self.stream_control_completions,
                    stream_data=self.stream_data,
                    stream_data_completions=self.stream_data_completions,
                    stream_stop=self.stream_stop,
                    stream_stop_completions=self.stream_stop_completions,
                    stream_release=self.stream_release,
                    stream_release_completions=self.stream_release_completions,
                    sound_cleanup_batch=self.sound_cleanup_batch,
                    sound_cleanup_completions=self.sound_cleanup_completions,
                    radio_reset_completions=getattr(self, 'radio_reset_completions', 0),
                    radio_transport=self.guard.radio_transport.snapshot()
                    if hasattr(self.guard, 'radio_transport') else None,
                    shutdown=self.guard.shutdown.snapshot()
                    if hasattr(self.guard, 'shutdown') else None,
                    sound_endpoint=self.guard.sound_endpoint.snapshot()
                    if hasattr(self.guard, 'sound_endpoint') else None,
                    melody_stream=self.guard.melody_stream.snapshot()
                    if hasattr(self.guard, 'melody_stream') else None,
                    vox_stream=self.guard.vox_stream.snapshot()
                    if hasattr(self.guard, 'vox_stream') else None,
                    key_sound_stream=self.guard.key_sound_stream.snapshot()
                    if hasattr(self.guard, 'key_sound_stream') else None,
                    limitation='virtual DSP identity, timed self-test, exact setup/selector/audio/activation/stream transfers; no DSP execution')
