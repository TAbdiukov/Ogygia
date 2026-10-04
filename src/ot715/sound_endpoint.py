"""Exact startup .SEQ consumption and synthesis by a provisional DSP endpoint.

This is not a general sequence decoder. Original firmware supplies every byte,
and the mailbox owns delay, IRQ, receive transport and acknowledgement. This
helper never writes guest state or manufactures queued requests.
"""
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .factory_resources import EXPECTED_SHA256
from .sequence import decode_pitch_table, decode_sequence


class SoundEndpoint:
    BOOT_STREAM_BATCH = (0x0437, 1, 0x1CBA, 0, 0x04F5, 0x1458, 0, 0xFF)
    RESOURCE, SECTION, DATA, DATA_SIZE = 0x03AFB880, 0x03AFB898, 0x03AFB8A0, 100
    TRANSFER_SIZE, CHUNK_SIZE = 112, 14
    PITCH_TABLE = 0x03FEA72A
    # Captured no-SIM fixture defaults, not required runtime addresses.
    CONTROL, RING, BUFFER = 0x0300A994, 0x0300A9A8, 0x030134D0
    STAGING, NEXT_STAGING = 0x03014DE8, 0x03015204
    RANGES = tuple((start, end, 0x507188 if start < 0x03000000 else -0x03A00000)
                   for start, end in (
        (RESOURCE, DATA + DATA_SIZE), (PITCH_TABLE, PITCH_TABLE + 24),
        (0x03C03CB0, 0x03C03EC6), (0x03C03F70, 0x03C041A8),
        (0x03C04458, 0x03C04480), (0x03C056A0, 0x03C05720),
        (0x03C3D2DC, 0x03C3D2EC), (0x2DBFC, 0x2E0A4),
        (0x03CD82D2, 0x03CD83F2), (0x03CD8468, 0x03CD846C),
        (0x03CD8624, 0x03CD868C), (0x03CD88F8, 0x03CD8918),
        (0x03CD8956, 0x03CD8996), (0x03CD89A8, 0x03CD89BC),
        (0x03CD89E4, 0x03CD8BA2), (0x03CD8C28, 0x03CD8CA8),
        (0x03CD8E26, 0x03CD8E90), (0x03CD8F32, 0x03CD9100),
        (0x03CDBA4C, 0x03CDBA5C), (0x170D6, 0x170DE),
        (0x2FB88, 0x2FB98), (0x03C05B7E, 0x03C05BB0),
        (0x03C04672, 0x03C046F0),
        # Original RX filter/dispatch and all fourteen B7 handler columns.
        (0xC6A4, 0xCCB8), (0x2EDE8, 0x2EDF8),
        (0x03CDBB82, 0x03CDBC42), (0x31B50, 0x31B88),
    ))

    def __init__(self, machine):
        self.machine = machine
        fallback = getattr(machine, 'factory_fallback', None)
        raw = machine.firmware.data
        if (fallback is None or not fallback.active or fallback.raw != raw or
                machine.firmware.sha256 != EXPECTED_SHA256 or
                sha256(raw).hexdigest() != EXPECTED_SHA256):
            raise Trap('OT715 sound endpoint requires its exact-image factory compatibility profile')
        section = raw[self.SECTION - 0x03A00000:self.DATA - 0x03A00000]
        if (raw[self.RESOURCE - 0x03A00000:self.RESOURCE - 0x03A00000 + 4] != b'.SEQ'
                or section[0] & 0x3F != 0x1E or section[2] & 0x3F != 1
                or int.from_bytes(section[3:6], 'little') * 2 - 8 != self.DATA_SIZE):
            raise Trap('OT715 sound endpoint original .SEQ section extent changed')
        self.data = raw[self.DATA - 0x03A00000:self.DATA - 0x03A00000 + self.DATA_SIZE]
        if len(self.data) != self.DATA_SIZE or self.data[-2:] != b'\xfe\1':
            raise Trap('OT715 sound endpoint original startup .SEQ ending changed')
        self.expected = self.data + bytes(self.TRANSFER_SIZE - self.DATA_SIZE)
        pitch_offset = self.PITCH_TABLE - 0x03A00000
        self.pitch_table = decode_pitch_table(raw[pitch_offset:pitch_offset + 24])
        score = decode_sequence(self.data, tick_microseconds=self.BOOT_STREAM_BATCH[5])
        # PHASE_HZ=5200/3: round a real score's end upward to a board deadline.
        # Completion is independent of mute, backend availability or CPU speed.
        self.playback_ticks = (score.duration_us * 5200 + 2_999_999) // 3_000_000
        self.render_attempts = 0
        self.rendered = False
        self.output_error = None
        self.code = []
        for start, end, delta in self.RANGES:
            offset = start + delta
            self.code.append((start, raw[offset:offset + end - start]))
        self.started = False
        self.request_id = None
        self.payload = b''
        self.packets = self.completions = self.acknowledgements = 0
        self.terminal_packet = None
        self.reply_pending = False
        self.allocation = None

    def validate_code(self):
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 sound endpoint original code/resource changed at {address:#010x}')
        return True

    @staticmethod
    def _words(packet):
        packet = tuple(packet)
        if any(type(word) is not int or not 0 <= word <= 0xFFFF for word in packet):
            raise Trap('OT715 sound endpoint requires unsigned native halfwords')
        return packet

    def start(self, packet):
        """Called only after the mailbox accepts and completes the start batch."""
        packet = self._words(packet)
        self.validate_code()
        if self.started or packet != self.BOOT_STREAM_BATCH:
            raise Trap('OT715 sound endpoint supports one exact completed startup request')
        self.request_id = (packet[6] >> 8) & 0xFF  #04F5 word2, not word3.
        self.started = True

    def native_allocation(self):
        """Follow the original allocation links, never a captured heap address."""
        machine = self.machine
        control = machine.u32(0x03098718)
        if control & 3 or not 0x03000000 <= control <= 0x03200000 - 16:
            raise Trap('OT715 sound endpoint original control allocation is outside aligned RAM')
        ring = machine.u32(control + 12)
        if ring & 3 or not 0x03000000 <= ring <= 0x03200000 - 12:
            raise Trap('OT715 sound endpoint original ring allocation is outside aligned RAM')
        buffer = machine.u32(ring + 8)
        if not 0x03000000 <= buffer <= 0x03200000 - 504:
            raise Trap('OT715 sound endpoint original buffer allocation is outside RAM')
        extents = sorted(((control, control + 16), (ring, ring + 12), (buffer, buffer + 504)))
        if any(left[1] > right[0] for left, right in zip(extents, extents[1:])):
            raise Trap('OT715 sound endpoint original allocations overlap')
        allocation = (control, ring, buffer)
        if self.allocation is not None and allocation != self.allocation:
            raise Trap('OT715 sound endpoint original allocation changed during its startup request')
        return allocation

    def bind_allocation(self, allocation):
        if self.allocation is not None and tuple(allocation) != self.allocation:
            raise Trap('OT715 sound endpoint original allocation changed during its startup request')
        self.allocation = tuple(allocation)

    def validate_source(self):
        machine = self.machine
        descriptor = machine.read(0x0307EBAC, 16)
        staging, size, consumed, next_staging, next_size, next_consumed = struct.unpack('<IHHIHH', descriptor)
        # These buffers are native heap allocations, not firmware constants.
        # Startup timing/SIM scheduling can select the adjacent double buffer.
        # Validate the live links and original bytes rather than captured RAM
        # addresses; no buffer or source data is supplied by this endpoint.
        if (staging & 3 or next_staging & 3 or
                not 0x03000000 <= staging <= 0x03200000 - self.DATA_SIZE or
                not 0x03000000 <= next_staging <= 0x03200000 - self.DATA_SIZE or
                abs(staging-next_staging) < self.DATA_SIZE):
            raise Trap('OT715 sound endpoint original staging allocations are invalid')
        if (machine.u32(0x0307EBC8) != self.DATA_SIZE or
                machine.u32(0x0307EBCC) != self.DATA_SIZE or
                machine.read(0x0307EBE1, 1) != b'\1' or
                machine.read(0x0307EBE3, 1) != b'\0' or
                machine.read(0x0307EBD8, 2) != b'\0\xff' or
                (size, consumed, next_size, next_consumed) != (self.DATA_SIZE, self.DATA_SIZE, 0, 0) or
                machine.read(staging, self.DATA_SIZE) != self.data):
            raise Trap('OT715 sound endpoint lacks the original exhausted .SEQ producer')

    def _validate_eof(self):
        self.validate_source()
        machine = self.machine
        control, ring, buffer = self.native_allocation()
        if (machine.read(0x03098714, 2) != b'\1\3' or
                machine.read(0x0309872B, 1) != b'\0' or
                machine.read(0x03098733, 1) != bytes((self.request_id,)) or
                machine.u32(0x03098718) != control or
                machine.u32(control + 12) != ring or
                machine.read(ring, 12) != struct.pack('<4HI',
                    504, 0, self.TRANSFER_SIZE, self.TRANSFER_SIZE, buffer) or
                machine.read(0x0309871D, self.CHUNK_SIZE) != bytes(self.CHUNK_SIZE) or
                machine.read(buffer, self.TRANSFER_SIZE) != self.expected):
            raise Trap('OT715 sound endpoint lacks its original consumed stream and native padding')

    def receive(self, packet):
        """Consume one already authorized, delayed native data transfer."""
        packet = self._words(packet)
        self.validate_code()
        if not self.started or self.completions:
            raise Trap('OT715 sound endpoint data is outside its one startup stream')
        if len(packet) != 9 or packet[0] != 0x093C or packet[8] != 0x0400:
            raise Trap('OT715 sound endpoint requires the original nine-word data frame')
        candidate = self.payload + struct.pack('<7H', *packet[1:8])
        if len(candidate) > self.TRANSFER_SIZE or not self.expected.startswith(candidate):
            raise Trap('OT715 sound endpoint data differs from the ordered original startup stream')
        complete = len(candidate) == self.TRANSFER_SIZE
        allocation = self.native_allocation() if self.allocation is None else self.allocation
        if complete:
            self._validate_eof()
            # Decode the bytes actually accepted from native093C transfers.
            # Padding belongs to transport and is never a sequencer opcode.
            score = decode_sequence(candidate[:self.DATA_SIZE],
                                    tick_microseconds=self.BOOT_STREAM_BATCH[5])
        # Commit only after all checks. The last authorization thereafter owns
        # the reply; native cleanup may legitimately change every EOF global.
        self.payload = candidate
        self.bind_allocation(allocation)
        self.packets += 1
        if complete:
            self.terminal_packet = packet
            self.reply_pending = True
            self.completions += 1
            self._render(score)
            return (0x02B7, self.request_id)
        return None

    def _render(self, score):
        from .synthesis import render_sequence
        output = getattr(self.machine, 'host_audio', None)
        self.render_attempts += 1
        self.machine.trace('audio', 'ot715_sequence', request_id=self.request_id,
                           resource=self.RESOURCE, rendering='PROVISIONAL modal percussion HLE',
                           **score.metadata())
        if output is None:
            return  # Isolated endpoint fixtures need no host resource.
        try:
            pcm = render_sequence(score, output.sample_rate, pitch_table=self.pitch_table)
            self.rendered = output.firmware_pcm(pcm, output.sample_rate,
                                               channel='ot715-startup')
        except Exception as error:
            # A failed host sink cannot become guest DSP status or change the
            # sequencer's duration/IRQ. Preserve the diagnostic for correction.
            self.output_error = str(error)
            self.machine.trace('audio', 'ot715_output_unavailable', reason=self.output_error)

    def resume_audio(self):
        """Reconstruct only the unplayed tail after loading a pending DSP sound.

        Mixer handles and PCM caches are host resources; the original accepted
        sequence and saved emulated deadline suffice to reconstruct the phase.
        This does not advance the guest, replay its start or alter its counters.
        """
        from .synthesis import render_sequence
        mailbox = self.machine.dsp_mailbox
        output = self.machine.host_audio
        if (mailbox.sound_due is None or not self.reply_pending or
                len(self.payload) != self.TRANSFER_SIZE):
            return
        score = decode_sequence(self.payload[:self.DATA_SIZE],
                                tick_microseconds=self.BOOT_STREAM_BATCH[5])
        remaining_ticks = max(0, mailbox.sound_due - mailbox.ticks)
        started_at = mailbox.sound_due - self.playback_ticks
        elapsed_ticks = max(0, mailbox.ticks - started_at)
        elapsed_us = elapsed_ticks * 3_000_000 // 5200
        try:
            pcm = render_sequence(score, output.sample_rate, pitch_table=self.pitch_table)
            offset = round(elapsed_us * output.sample_rate / 1_000_000) * 2
            if offset < len(pcm):
                output.firmware_pcm(pcm[offset:], output.sample_rate, channel='ot715-startup')
            self.machine.trace('audio', 'ot715_sequence_resumed', elapsed_us=elapsed_us,
                               remaining_ticks=remaining_ticks)
        except Exception as error:
            self.machine.trace('audio', 'ot715_output_unavailable', reason=str(error))

    def validate_reply(self, packet):
        packet = self._words(packet)
        self.validate_code()
        if not self.reply_pending or packet != self.terminal_packet:
            raise Trap('OT715 sound endpoint reply lacks its retained terminal transaction')
        return True

    def ack(self, packet):
        self.validate_reply(packet)
        self.reply_pending = False
        self.acknowledgements += 1

    def snapshot(self):
        return dict(policy='PROVISIONAL exact startup .SEQ modal synthesis',
                    started=self.started, request_id=self.request_id,
                    allocation=self.allocation,
                    resource_bytes=self.DATA_SIZE, transport_bytes=len(self.payload),
                    packets=self.packets, completions=self.completions,
                    reply_pending=self.reply_pending, acknowledgements=self.acknowledgements,
                    playback_ticks=self.playback_ticks, render_attempts=self.render_attempts,
                    rendered=self.rendered, output_error=self.output_error,
                    limitation='startup instrument only; empirical modes/envelopes, no DSP ROM execution')
