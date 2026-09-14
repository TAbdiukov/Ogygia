"""Bounded W5200 Composer HPS scores with explicitly approximate host voices.

Grammar follows the original writers at file offsets 0x208AEC, 0x208BD4,
0x20C1E0 and readers 0x20E71C/0x20E9B4/0x20F22C. No firmware patches or
reference implementation are included. Yamaha voice definitions and program
selections are reported; their timbres are NOT emulated by the harmonic renderer.
"""
from __future__ import annotations

from array import array
from binascii import crc_hqx
from dataclasses import asdict, dataclass
import math
import sys


MAX_BYTES = 65535
MAX_EVENTS = 512
MAX_NOTES = 256
MAX_DURATION_MS = 60000
MAX_POLYPHONY = 16
TIMEBASE_MS = {0: 1, 1: 2, 2: 4, 3: 5, 0x10: 10, 0x11: 20, 0x12: 40, 0x13: 50}
RENDERING = 'approximate harmonic voices; Yamaha FM patches and program timbres are not emulated'


@dataclass(frozen=True)
class SmafNote:
    track: int
    channel: int
    start_ms: int
    gate_ms: int
    pitch: int
    velocity: int
    program: int
    bank: int
    volume: int
    expression: int


@dataclass(frozen=True)
class SmafLevel:
    track: int
    channel: int
    time_ms: int
    volume: int
    expression: int


@dataclass(frozen=True)
class SmafTrack:
    track: int
    time_base_duration: int
    time_base_gate: int
    duration_ms: int
    events: int
    notes: int
    start_offset: int
    stop_offset: int
    setup_programs: tuple[int, ...]


@dataclass(frozen=True)
class SmafScore:
    notes: tuple[SmafNote, ...]
    levels: tuple[SmafLevel, ...]
    tracks: tuple[SmafTrack, ...]
    duration_ms: int
    polyphony: int

    def metadata(self):
        return dict(format='SMAF HPS', duration_ms=self.duration_ms,
                    notes=[asdict(note) for note in self.notes],
                    tracks=[asdict(track) for track in self.tracks],
                    levels=[asdict(level) for level in self.levels],
                    polyphony=self.polyphony, rendering=RENDERING)


def _chunks(data, start, end):
    while start < end:
        if end - start < 8:
            raise ValueError('Truncated SMAF chunk header')
        following = start + 8 + int.from_bytes(data[start + 4:start + 8], 'big')
        if following > end:
            raise ValueError('SMAF chunk extends beyond its parent')
        yield data[start:start + 4], data[start + 8:following]
        start = following


def _variable(data, index):
    if index >= len(data):
        raise ValueError('Truncated HPS sequence number')
    first = data[index]
    if first < 128:
        return first, index + 1
    if index + 1 >= len(data) or data[index + 1] >= 128:
        raise ValueError('Unsupported HPS sequence number')
    return 128 + ((first & 127) << 7) + data[index + 1], index + 2


def _setup(data):
    """Recognize only the Composer's 12-byte Yamaha FM voice definition form."""
    programs = []
    position = 0
    while position < len(data):
        if data[position:position + 3] != bytes((255, 240, 18)):
            raise ValueError('Unsupported HPS setup extension')
        payload = data[position + 3:position + 21]
        if (len(payload) != 18 or payload[:4] != bytes((67, 3, 0, 0))
                or payload[4] > 127 or payload[-1] != 247):
            raise ValueError('Unsupported or truncated Yamaha FM voice definition')
        if payload[4] in programs or len(programs) >= 16:
            raise ValueError('Duplicate or excessive Yamaha voice definitions')
        programs.append(payload[4])
        position += 21
    return tuple(programs)


def _markers(data):
    if len(data) != 16:
        raise ValueError('Unsupported HPS seek/phrase extension')
    fields = {}
    for index in (0, 8):
        name = data[index:index + 3]
        if name not in (b'st:', b'sp:') or name in fields or data[index + 7] != 44:
            raise ValueError('Malformed HPS seek/phrase markers')
        fields[name] = int.from_bytes(data[index + 3:index + 7], 'big')
    return fields[b'st:'], fields[b'sp:']


def _track(track_id, body):
    if (len(body) < 6 or body[:2] != bytes(2)
            or body[4:6] != bytes((170, 170))):
        raise ValueError('Unsupported HPS track format, sequence, or channel status')
    duration_code, gate_code = body[2:4]
    if duration_code not in TIMEBASE_MS or gate_code != duration_code:
        raise ValueError('Unsupported HPS duration/gate timebases')
    timebase = TIMEBASE_MS[duration_code]
    parts = {}
    for tag, content in _chunks(body, 6, len(body)):
        if tag not in (b'MspI', b'Mtsu', b'Mtsq') or tag in parts:
            raise ValueError('Unsupported or duplicate HPS score subchunk')
        parts[tag] = content
    if b'Mtsq' not in parts:
        raise ValueError('Missing HPS score sequence')
    setup_programs = _setup(parts.get(b'Mtsu', b''))
    sequence = parts[b'Mtsq']
    start, stop = _markers(parts[b'MspI']) if b'MspI' in parts else (0, len(sequence))
    if not 0 <= start <= stop <= len(sequence):
        raise ValueError('HPS seek/phrase markers exceed the sequence')

    # Require explicit setup rather than invent undocumented reset values.
    # HPS notes carry no velocity byte; volume/expression determine their level.
    channels = [dict(program=None, bank=None, octave=None, volume=None, expression=127)
                for _ in range(4)]
    notes, levels, boundaries = [], [], {}
    position = elapsed = events = 0
    note_offsets = []
    ended = False
    while position < len(sequence):
        offset = position
        boundaries[offset] = elapsed
        if len(sequence) - position == 4 and sequence[position:] == bytes(4):
            ended = True
            position += 4
            boundaries[position] = elapsed
            break
        delay, position = _variable(sequence, position)
        elapsed += delay * timebase
        # Markers refer to the delta's position, hence the time before it.
        if elapsed > MAX_DURATION_MS:
            raise ValueError('HPS score exceeds sixty seconds')
        events += 1
        if events > MAX_EVENTS or position >= len(sequence):
            raise ValueError('Excessive or truncated HPS events')
        event = sequence[position]
        position += 1
        if event == 255:
            if position >= len(sequence) or sequence[position] != 0:
                raise ValueError('Unsupported HPS sequence extension')
            position += 1
            continue
        if event == 0:
            if position + 1 >= len(sequence):
                raise ValueError('Truncated HPS control')
            control, value = sequence[position:position + 2]
            position += 2
            if control & 0x30 != 0x30:
                raise ValueError('Unsupported compact HPS control')
            state = channels[control >> 6]
            operation = control & 15
            if operation == 2:
                state['octave'] = -(value & 127) if value & 128 else value
            elif operation in (0, 1, 7, 11):
                if value > 127 or operation == 1 and value != 0:
                    raise ValueError('Unsupported HPS program/bank/level value')
                name = {0: 'program', 1: 'bank', 7: 'volume', 11: 'expression'}[operation]
                state[name] = value
                if operation in (7, 11) and state['volume'] is not None:
                    levels.append(SmafLevel(track_id, control >> 6, elapsed,
                                            state['volume'], state['expression']))
            else:
                raise ValueError('Unsupported HPS control operation')
            continue
        channel, semitone = event >> 6, event & 15
        if not 1 <= semitone <= 12:
            raise ValueError('Invalid or unsupported HPS note code')
        state = channels[channel]
        if any(state[name] is None for name in ('program', 'bank', 'octave', 'volume')):
            raise ValueError('HPS note lacks explicit program, bank, octave, or volume')
        gate, position = _variable(sequence, position)
        pitch = 36 + 12 * state['octave'] + 12 * ((event >> 4) & 3) + semitone
        if not 0 <= pitch <= 127 or not gate or elapsed + gate * timebase > MAX_DURATION_MS:
            raise ValueError('HPS note pitch/gate is outside the supported bounds')
        notes.append(SmafNote(track_id, channel, elapsed, gate * timebase, pitch, 127,
                              state['program'], state['bank'], state['volume'], state['expression']))
        note_offsets.append(offset)
        if len(notes) > MAX_NOTES:
            raise ValueError('Too many HPS notes')
    if not ended:
        raise ValueError('Missing or malformed HPS end marker')
    if start not in boundaries or stop not in boundaries:
        raise ValueError('HPS seek/phrase marker is not an event boundary')
    if boundaries[start] != 0 or any(offset < start or offset >= stop for offset in note_offsets):
        raise ValueError('Unsupported HPS seek/phrase selection')
    if boundaries[stop] != elapsed:
        raise ValueError('Unsupported HPS trailing phrase events')
    duration = max(elapsed, max((note.start_ms + note.gate_ms for note in notes), default=0))
    if stop != len(sequence) and duration > boundaries[stop]:
        raise ValueError('HPS phrase stop truncates a sounding note')
    return notes, levels, SmafTrack(track_id, duration_code, gate_code, duration,
                                   events, len(notes), start, stop, setup_programs)


def decode_smaf_score(data):
    """Validate a complete HPS asset and return an immutable score timeline.

    Limits: 65535 bytes, four melodic tracks, 512 total events, 256 notes,
    sixteen simultaneous voices, and sixty seconds, including rests/gates.
    Malformed input and unsupported extensions raise ValueError.
    """
    if not isinstance(data, (bytes, bytearray)) or not 18 <= len(data) <= MAX_BYTES or data[:4] != b'MMMD':
        raise ValueError('Expected a bounded complete MMMD score')
    data = bytes(data)
    if int.from_bytes(data[4:8], 'big') + 8 != len(data):
        raise ValueError('MMMD length mismatch')
    if crc_hqx(data[:-2], 0xffff) ^ 0xffff != int.from_bytes(data[-2:], 'big'):
        raise ValueError('MMMD checksum mismatch')
    notes, levels, tracks = [], [], []
    content_seen = False
    for tag, body in _chunks(data, 8, len(data) - 2):
        if tag == b'CNTI' and not content_seen and not tracks and len(body) >= 5:
            if body[0] not in (0, 32) or body[1] & 0xf0 not in (0, 0x10):
                raise ValueError('Unsupported SMAF contents format')
            content_seen = True
            continue
        if (not content_seen or tag[:3] != b'MTR' or not 1 <= tag[3] <= 4
                or tag[3] in {track.track for track in tracks}):
            raise ValueError('Unknown, duplicate, or mixed SMAF score track')
        track_notes, track_levels, track = _track(tag[3], body)
        notes.extend(track_notes)
        levels.extend(track_levels)
        tracks.append(track)
        if len(notes) > MAX_NOTES or sum(track.events for track in tracks) > MAX_EVENTS:
            raise ValueError('Too many HPS score notes/events')
    if not tracks or not notes:
        raise ValueError('SMAF score contains no supported notes')
    active = polyphony = 0
    for _, change in sorted([(note.start_ms, 1) for note in notes]
                            + [(note.start_ms + note.gate_ms, -1) for note in notes]):
        active += change
        polyphony = max(polyphony, active)
    if polyphony > MAX_POLYPHONY:
        raise ValueError('HPS score exceeds sixteen simultaneous voices')
    return SmafScore(tuple(sorted(notes, key=lambda note: (note.start_ms, note.track, note.channel))),
                     tuple(levels), tuple(tracks), max(track.duration_ms for track in tracks), polyphony)


def render_smaf_score(score, sample_rate=22050, volume=1.0):
    """Render decoded notes as bounded signed-16-bit little-endian mono PCM.

    Generic fundamental/second/third-harmonic voices use a 3ms gate fade.
    Harmonics at/above Nyquist are omitted; an inaudible fundamental is rejected.
    Global polyphony headroom prevents clipping and preserves linear volume.
    Pass only a score returned by decode_smaf_score.
    """
    if not isinstance(score, SmafScore) or not 0 < score.duration_ms <= MAX_DURATION_MS:
        raise ValueError('Expected a bounded decoded HPS score')
    if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 96000:
        raise ValueError('Audio sample_rate must be from 8000 through 96000')
    if not math.isfinite(volume) or not 0 <= volume <= 1:
        raise ValueError('Audio volume must be between zero and one')
    if not 1 <= len(score.notes) <= MAX_NOTES or not 1 <= score.polyphony <= MAX_POLYPHONY:
        raise ValueError('Invalid HPS rendering bounds')
    frequencies = [440 * 2 ** ((note.pitch - 69) / 12) for note in score.notes]
    if any(frequency >= sample_rate / 2 for frequency in frequencies):
        raise ValueError('HPS note frequency reaches the output Nyquist limit')
    count = round(score.duration_ms * sample_rate / 1000)
    values = array('d', [0]) * count
    for note, frequency in zip(score.notes, frequencies):
        start = round(note.start_ms * sample_rate / 1000)
        end = round((note.start_ms + note.gate_ms) * sample_rate / 1000)
        if not 0 <= start < end <= count:
            raise ValueError('HPS note extends beyond the decoded timeline')
        changes = [(start, note.volume, note.expression)]
        changes.extend((round(level.time_ms * sample_rate / 1000), level.volume, level.expression)
                       for level in score.levels if level.track == note.track and level.channel == note.channel
                       and note.start_ms <= level.time_ms < note.start_ms + note.gate_ms)
        changes.append((end, 0, 0))
        fade = max(1, min(round(sample_rate * 0.003), (end - start) // 2))
        harmonics = [(number, gain) for number, gain in ((1, 1.0), (2, 0.2), (3, 0.08))
                     if number * frequency < sample_rate / 2]
        headroom = sum(gain for _, gain in harmonics) * score.polyphony
        phase_step = math.tau * frequency / sample_rate
        for (left, channel_volume, expression), (right, _, _) in zip(changes, changes[1:]):
            amplitude = 32767 * volume * channel_volume / 127 * expression / 127 / headroom
            if not amplitude:
                continue
            for index in range(left, right):
                phase = (index - start) * phase_step
                envelope = min(1.0, (index - start) / fade, (end - 1 - index) / fade)
                values[index] += amplitude * envelope * sum(gain * math.sin(number * phase)
                                                            for number, gain in harmonics)
    pcm = array('h', (max(-32767, min(32767, round(value))) for value in values))
    if sys.byteorder != 'little':
        pcm.byteswap()
    return pcm.tobytes()
