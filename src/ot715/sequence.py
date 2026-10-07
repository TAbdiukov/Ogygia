"""Bounded OT-715 DSP .SEQ instruction decoding, independent of host audio.

CONFIRMED: native 03C03CB0 scans little-endian halfwords and skips a second
word for opcode 2/17hex. The original key-tone packer at 03C04C2A..68 confirms
the byte-to-halfword shifts and masks used here. STRONG INFERENCE: command
bits 5..8 select a channel, bits 9..15 pitch; parameter bits 6..15 are note
duration, bits 0..5 velocity; opcode 16hex waits;
opcode 3 selects an instrument and opcode 4 its channel volume. These agree with
Alcatel's contemporary SEQ description (US6525256B2) and the supplied recording.
The primary Alcatel MSEQ_FORMAT submission SP-000690, sections3.4.2/4.1.3,
identifies opcode1B as an eleven-bit positive relative time base (RTB).
PlayNote gates are operand * RTB * absolute timebase; Delay16 uses only the
absolute timebase. Original Chimes/Escape data independently fit those rules.

The 24-bit timebase propagated by the ARM parser into packet 04F5 is interpreted
as microseconds per sequence tick. In the startup resource, 24 * 5208 = 124992
microseconds, agreeing with the measured real-device note spacing. This does
not define the ARM, DSP sample or kernel clock. Pitch codes and instrument
identifiers remain unmodified: assigning a General MIDI timbre or an octave
shift here would exceed the evidence. Unknown opcodes stop explicitly.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import struct


MAX_BYTES = 65536
MAX_NOTES = 4096
MAX_DURATION_US = 60_000_000
END_SECTION = 0x01FE


def decode_pitch_table(data: bytes) -> tuple[float, ...]:
    """Read the original twelve-entry C4..B4 tuning table at 03FEA72A.

    CONFIRMED numeric identity: its unsigned little-endian halfwords are the
    twelve equal-tempered frequencies rounded to 16 fractional bits in kHz
    (A4=28836 yields 440.002441 Hz). STRONG INFERENCE: these are tuning constants
    for the adjacent DSP audio code. The actual phase-accumulator width and DSP
    sample clock remain unknown; neither is established by this conversion.
    The supported-image caller must independently guard the table's provenance.
    """
    if not isinstance(data, bytes) or len(data) != 24:
        raise ValueError('SEQ pitch table requires twelve original little-endian halfwords')
    values = struct.unpack('<12H', data)
    scale = 65536 / 1000
    frequencies = tuple(value / scale for value in values)
    if any(abs(frequency - 440 * 2 ** ((index - 9) / 12)) > 0.5 / scale
           for index, frequency in enumerate(frequencies)):
        raise ValueError('SEQ pitch table differs from its established quantized C4..B4 tuning')
    return frequencies


@dataclass(frozen=True)
class SequenceInstrument:
    """ROM instrument identity resolved separately from requested note fields.

    Channel 9 uses an original note-selector table rather than a melodic
    program. These fields describe that lookup, not an acoustic fit or a
    promise that the renderer executes the original DSP algorithm.
    """
    kind: str
    selector: int
    preset_id: int
    engine: int
    synthesis_pitch: int
    descriptor_address: int
    map_address: int
    parameter_address: int | None = None
    parameters: tuple[int, ...] = ()
    noise_basis: tuple[int, ...] = ()


@dataclass(frozen=True)
class SequenceNote:
    channel: int
    pitch: int
    program: int
    volume: int
    velocity: int
    start_tick: int
    duration_ticks: int  # Absolute-timebase ticks: native gate operand * active RTB.
    instrument: SequenceInstrument | None = None

    @property
    def family(self):
        """Four high instrument bits, as packed by the native key-tone code."""
        return self.program >> 3

    @property
    def variant(self):
        return self.program & 7


@dataclass(frozen=True)
class SequenceControl:
    opcode: int
    argument: int
    time_tick: int


@dataclass(frozen=True)
class SequenceScore:
    notes: tuple[SequenceNote, ...]
    controls: tuple[SequenceControl, ...]
    tick_microseconds: int
    duration_ticks: int
    polyphony: int

    @property
    def duration_us(self):
        return self.duration_ticks * self.tick_microseconds

    def metadata(self):
        return dict(format='OT-715 SEQ section', tick_microseconds=self.tick_microseconds,
                    duration_us=self.duration_us, duration_ticks=self.duration_ticks,
                    polyphony=self.polyphony, notes=[asdict(note) for note in self.notes],
                    controls=[asdict(control) for control in self.controls])


def decode_sequence(data: bytes, *, tick_microseconds: int) -> SequenceScore:
    """Decode a verified type 1 section, excluding its header and transport pad.

    The caller supplies the original native 04F5 timebase. Consecutive PlayNote
    commands share a start time, including different pitches on the same
    channel; a channel is an instrument selection, not a monophonic voice.
    The active relative timebase defaults to1 and changes globally for following
    notes at opcode1B. It never changes the absolute Delay16 timeline or notes
    already sounding. The normalized duration_ticks field is in absolute ticks,
    so callers must not multiply it by RTB a second time.
    Instrument and volume must be supplied before a channel's first note;
    otherwise their reset values have not been established by this subset.
    """
    if type(tick_microseconds) is not int or not 1 <= tick_microseconds <= 0xFFFFFF:
        raise ValueError('SEQ timebase requires an original positive 24-bit integer')
    if not isinstance(data, bytes) or not data or len(data) & 1 or len(data) > MAX_BYTES:
        raise ValueError('SEQ section requires bounded complete little-endian halfwords')
    words = struct.unpack(f'<{len(data) // 2}H', data)
    instruments, volumes = {}, {}
    notes, controls = [], []
    tick = position = 0
    relative_time_base = 1
    ended = False
    while position < len(words):
        word = words[position]
        position += 1
        opcode, argument = word & 31, word >> 5
        channel, value = (word >> 5) & 15, word >> 9
        if word == END_SECTION:
            if position != len(words):
                raise ValueError('SEQ data follows its original section ending')
            ended = True
            break
        if opcode == 2:
            if position == len(words):
                raise ValueError('Truncated SEQ PlayNote parameter')
            if channel not in instruments or channel not in volumes:
                raise ValueError('SEQ note lacks an established instrument/channel volume')
            parameter = words[position]
            position += 1
            notes.append(SequenceNote(channel, value, instruments[channel], volumes[channel],
                                      parameter & 63, tick,
                                      (parameter >> 6) * relative_time_base))
            if len(notes) > MAX_NOTES:
                raise ValueError('SEQ note count exceeds the bounded decoder')
        elif opcode == 3:
            instruments[channel] = value
            controls.append(SequenceControl(opcode, argument, tick))
        elif opcode == 4:
            volumes[channel] = value
            controls.append(SequenceControl(opcode, argument, tick))
        elif opcode == 0x16:
            if not argument:
                raise ValueError('SEQ zero wait is outside the verified format subset')
            tick += argument
            if tick * tick_microseconds > MAX_DURATION_US:
                raise ValueError('SEQ duration exceeds the bounded decoder')
        elif opcode == 0x1B:
            # MSEQ_FORMAT Fig18: the positive eleven-bit argument is the new
            # RTB value directly, not a divisor, exponent or channel selector.
            # The supported dump's Chimes11*2=22/Escape1*23=23 gates precede
            # unchanged absolute waits24, corroborating the primary format.
            if not argument:
                raise ValueError('SEQ zero relative time base is forbidden by the original format')
            relative_time_base = argument
            controls.append(SequenceControl(opcode, argument, tick))
        else:
            raise ValueError(f'Unsupported OT-715 SEQ opcode {opcode:#04x} at word {position - 1}')
    if not ended:
        raise ValueError('SEQ section lacks its original ending')
    # A zero-velocity or zero-duration event is retained in metadata but never
    # claims an audible voice. Release precedes start at coincident boundaries.
    boundaries = sorted((time, change) for note in notes
                        if note.velocity and note.volume and note.duration_ticks
                        for time, change in ((note.start_tick, 1),
                                             (note.start_tick + note.duration_ticks, -1)))
    active = polyphony = 0
    for _, change in boundaries:
        active += change
        polyphony = max(polyphony, active)
    last_note = max((note.start_tick + note.duration_ticks for note in notes), default=0)
    duration = max(tick, last_note)
    if duration * tick_microseconds > MAX_DURATION_US:
        raise ValueError('SEQ note release exceeds the bounded decoder')
    return SequenceScore(tuple(notes), tuple(controls), tick_microseconds, duration, polyphony)
