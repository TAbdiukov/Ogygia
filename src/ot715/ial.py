"""Bounded original OT-715 IAL melody-event decoding, without a timbre model.

CONFIRMED fields: original binary-to-iMelody exporter 03C48C36, note formatter
03C48998, repeat/rest helpers 03C48ACE/03C48AEE and header builders 03C49D40..EF0.
Whole/half/quarter note and dotted/triplet timing follow the exported iMelody
notation; this is not a measurement of DSP clocks or its oscillator waveform.
Unknown device controls and loops stop explicitly instead of creating success.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from fractions import Fraction


MAX_BYTES = 65545  # Native unsigned-halfword payload length plus its header.
MAX_EVENTS = 4096
MAX_DURATION_US = 60_000_000
PITCH_NAMES = ('c', '#c', 'd', '#d', 'e', 'f', '#f', 'g', '#g', 'a', '#a', 'b')
MODIFIER_SUFFIX = ('', '.', ':', ';')
MODIFIER_MULTIPLIER = (Fraction(1), Fraction(3, 2), Fraction(7, 4), Fraction(2, 3))


@dataclass(frozen=True)
class IalEvent:
    kind: str
    byte_offset: int
    octave: int | None
    pitch_class: int | None
    duration_code: int
    modifier: int
    volume_change: int
    repeated_note: bool
    start_us: int
    duration_us: int

    @property
    def midi_pitch(self) -> int | None:
        """Pitch number under the standard C4=60 octave convention.

        This conversion does not establish an OT oscillator's tuning or timbre.
        Raw octave/pitch-class fields remain available independently.
        """
        if self.kind == 'rest':
            return None
        return 12 * (self.octave + 1) + self.pitch_class

    def notation(self) -> str:
        """Original exporter's note/rest spelling (without its line wrapping)."""
        if self.kind == 'rest':
            return 'r' + str(self.duration_code) + MODIFIER_SUFFIX[self.modifier]
        octave = '' if self.octave in (0, 4) else '*' + str(self.octave)
        suffix = ('', '+', '-')[self.volume_change]
        return (octave + PITCH_NAMES[self.pitch_class] + str(self.duration_code)
                + MODIFIER_SUFFIX[self.modifier] + suffix)


@dataclass(frozen=True)
class IalScore:
    tempo_bpm: int
    style: int
    initial_volume: int
    events: tuple[IalEvent, ...]
    duration_us: int

    def notation(self) -> str:
        return ''.join(event.notation() for event in self.events)

    def metadata(self) -> dict:
        return dict(format='OT-715 IAL melody', tempo_bpm=self.tempo_bpm,
                    style=self.style, initial_volume=self.initial_volume,
                    duration_us=self.duration_us, events=[asdict(e) for e in self.events],
                    notation=self.notation(),
                    timing_provenance='Nominal iMelody notation timing; physical '
                                      'style gates and DSP oscillator remain unestablished')


def decode_ial(data: bytes) -> IalScore:
    """Decode the original header and verified notes/rest/repeat-note subset.

    Start/end positions use exact rational quarter-note beats, rounded only at
    absolute microsecond boundaries. Style is retained rather than assigning an
    unverified release ratio. Volume change is retained rather than guessing its
    DSP update phase. No reset instrument or audio waveform is supplied.
    """
    if (not isinstance(data, bytes) or not 11 <= len(data) <= MAX_BYTES
            or data[:4] != b'.IAL'):
        raise ValueError('IAL requires a bounded original ten-byte header and payload')
    length = int.from_bytes(data[4:6], 'little')
    if length != len(data) - 10:
        raise ValueError('IAL payload length differs from its native header')
    if data[6:8] != b'\x10\x20':
        raise ValueError('Unsupported IAL version/format beyond the original stored assets')
    header = int.from_bytes(data[8:10], 'big')
    tempo, style, volume = header >> 6, (header >> 4) & 3, header & 15
    if not 25 <= tempo <= 187:
        raise ValueError('IAL tempo is outside the original ARM parser range')
    if style == 3:
        raise ValueError('Unsupported IAL style')
    events = []
    position = 10
    beat = Fraction(0)
    last_note = None
    ended = False
    while position < len(data):
        offset = position
        command = data[position]
        position += 1
        duration, modifier, volume_change = (command >> 3) & 7, command >> 6, (command >> 1) & 3
        repeated = False
        if not command & 1:
            if position == len(data):
                raise ValueError('Truncated IAL note pitch byte')
            pitch = data[position]
            position += 1
            octave, pitch_class = pitch >> 4, pitch & 15
            # The native exporter clamps malformed values. This bounded decoder
            # rejects those inputs rather than silently changing stored notes.
            if octave > 8 or pitch_class > 11:
                raise ValueError('IAL note has unsupported octave/pitch class')
            if octave == 0:
                raise ValueError('IAL zero-octave export/reset meaning is not established')
            if volume_change == 3:
                raise ValueError('Unsupported IAL volume-change code')
            kind = 'note'
            last_note = (octave, pitch_class, volume_change)
        elif command & 7 == 3:
            kind, octave, pitch_class, volume_change = 'rest', None, None, 0
        elif command & 7 == 5:
            if last_note is None:
                raise ValueError('IAL repeated note lacks its original preceding pitch')
            kind, repeated = 'note', True
            octave, pitch_class, volume_change = last_note
        elif command & 7 == 7:
            if position != len(data):
                raise ValueError('IAL ending appears before the payload boundary')
            ended = True
            break
        else:
            raise ValueError(f'Unsupported IAL control {command:#04x} at byte {offset}')
        if duration > 5:
            raise ValueError('IAL duration code is outside the verified iMelody range')
        length_beats = Fraction(4, 1 << duration) * MODIFIER_MULTIPLIER[modifier]
        start = round(beat * 60_000_000 / tempo)
        beat += length_beats
        end = round(beat * 60_000_000 / tempo)
        if end > MAX_DURATION_US:
            raise ValueError('IAL duration exceeds the bounded decoder')
        events.append(IalEvent(kind, offset, octave, pitch_class, duration, modifier,
                               volume_change, repeated, start, end - start))
        if len(events) > MAX_EVENTS:
            raise ValueError('IAL event count exceeds the bounded decoder')
    if not ended:
        raise ValueError('IAL lacks its original terminal command')
    return IalScore(tempo, style, volume, tuple(events), round(beat * 60_000_000 / tempo))
