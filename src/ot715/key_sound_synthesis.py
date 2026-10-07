"""Approximate OT715 immediate held-C cue, driven by native SEQ parameters.

The erased 1709 row is a model fit, not recovered factory or instrument data.
The original ARM packer and DSP stream still supply pitch, gate and velocity.
This model is private to that key cue; it never selects a GM patch, changes the
startup renderer or reads the acoustic recording. See ot715-c-key-sound.md.
"""
from dataclasses import dataclass
import math
import struct

from .sequence import SequenceControl, SequenceNote, SequenceScore


SOURCE_ID = 'ot715-c-drum-field-001'
POLICY = 'ot715-1709-row0-modal-fit-v1'
# Explicit model choices for otherwise erased bytes: channel0, C#4, gate16,
# maximum six-bit velocity, conventional program0 placeholder, gain column0.
CUE_FIELD_ROW = bytes((0, 61, 16, 63, 0, 0, 0))
CUE_PACKED_PARAMETERS = bytes.fromhex('0300027a3f043e00')
DEFAULT_EXCITATION_SEED = 0x715C
MAX_NOTES, MAX_DURATION_US, MAX_WORK = 64, 2_000_000, 50_000_000


@dataclass(frozen=True)
class KeyCueModel:
    # model_fit: approximate acoustic resonances, relative to the original
    # C#4 tuning anchor. Window bins and capture response limit their accuracy.
    ratios: tuple[float, ...] = (1.0, 1.7334, 2.6213)
    levels: tuple[float, ...] = (1.0, 0.44, 0.25)
    attack_seconds: float = 0.014
    decay_seconds: float = 0.085
    release_seconds: float = 0.014
    tail_seconds: float = 0.056
    # Weak broadband activity tracks both edges in the recorded mixture.
    # Its attribution is unresolved; this is a reproducible substitute, not
    # proof that the hardware used noise excitation or this filter.
    excitation_level: float = 0.14
    excitation_decay_seconds: float = 0.006
    excitation_center_hz: float = 3100.0
    excitation_q: float = 1.2
    digital_gain: float = 12_000.0  # HLE reference gain; no acoustic calibration.


MODEL = KeyCueModel()


def decode_generated_key(data, *, tick_microseconds=5000, volume=127):
    """Decode one original eight-byte program/note/003E generated key unit.

    Format3 has no opcode4. ``volume`` is the caller's explicit HLE reference
    gain, not a guessed native channel reset or the separately unknown 1700
    electrical calibration. Note velocity and gate retain their packed units.
    """
    if not isinstance(data, bytes) or len(data) != 8:
        raise ValueError('OT715 generated key requires one eight-byte native unit')
    if type(tick_microseconds) is not int or not 1 <= tick_microseconds <= 0xFFFFFF:
        raise ValueError('OT715 generated key requires a positive 24-bit timebase')
    if type(volume) is not int or not 0 <= volume <= 127:
        raise ValueError('OT715 generated key reference volume must be seven-bit')
    instrument, command, parameter, terminal = struct.unpack('<4H', data)
    channel = (instrument >> 5) & 15
    if (instrument & 31 != 3 or command & 31 != 2
            or (command >> 5) & 15 != channel or terminal != 0x003E
            or parameter >> 6 > 255):
        raise ValueError('OT715 generated key differs from the original parameter packer')
    gate = parameter >> 6
    if gate * tick_microseconds > MAX_DURATION_US:
        raise ValueError('OT715 generated key exceeds its bounded gate')
    note = SequenceNote(channel, command >> 9, instrument >> 9, volume,
                        parameter & 63, 0, gate)
    return SequenceScore((note,), (SequenceControl(3, instrument >> 5, 0),),
                         tick_microseconds, gate,
                         int(bool(volume and note.velocity and gate)))


def _plans(score, sample_rate, pitch_table, model):
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('OT715 key output rate is outside the host PCM contract')
    if not isinstance(score, SequenceScore) or not 0 <= len(score.notes) <= MAX_NOTES:
        raise ValueError('OT715 key score exceeds its software note bound')
    if (type(score.tick_microseconds) is not int or score.tick_microseconds <= 0
            or type(score.duration_ticks) is not int or score.duration_ticks < 0
            or score.duration_us > MAX_DURATION_US):
        raise ValueError('OT715 key score exceeds its software duration bound')
    if pitch_table is not None and (len(pitch_table) != 12
            or any(not math.isfinite(value) or value <= 0 for value in pitch_table)):
        raise ValueError('OT715 key tuning requires twelve finite positive frequencies')
    if (not isinstance(model, KeyCueModel) or len(model.ratios) != 3 or len(model.levels) != 3
            or any(not math.isfinite(value) or value <= 0
                   for value in (*model.ratios, *model.levels, model.attack_seconds,
                                 model.decay_seconds, model.release_seconds, model.tail_seconds,
                                 model.excitation_decay_seconds, model.excitation_center_hz,
                                 model.excitation_q, model.digital_gain))
            or not 0 <= model.excitation_level <= 1 or model.tail_seconds > 0.1
            or model.excitation_center_hz >= sample_rate / 2):
        raise ValueError('OT715 key model contains an invalid bounded coefficient')
    plans, work, end = [], 0, 0
    for note in score.notes:
        if (not isinstance(note, SequenceNote)
                or any(type(value) is not int for value in (
                    note.channel, note.pitch, note.program, note.volume, note.velocity,
                    note.start_tick, note.duration_ticks))
                or not 0 <= note.channel <= 15 or not 0 <= note.pitch <= 127
                or note.program != 0 or not 0 <= note.volume <= 127
                or not 0 <= note.velocity <= 63 or note.start_tick < 0
                or not 0 <= note.duration_ticks <= 255
                or note.start_tick + note.duration_ticks > score.duration_ticks):
            raise ValueError('OT715 key note has unsupported generated parameters')
        if not note.volume or not note.velocity or not note.duration_ticks:
            continue
        start_seconds = note.start_tick * score.tick_microseconds / 1_000_000
        gate_seconds = note.duration_ticks * score.tick_microseconds / 1_000_000
        frequency = (440 * 2 ** ((note.pitch - 69) / 12) if pitch_table is None else
                     pitch_table[note.pitch % 12] * 2 ** ((note.pitch - 60) // 12))
        if frequency >= sample_rate / 2:
            raise ValueError('OT715 key pitch exceeds the selected output Nyquist bound')
        modes = tuple((frequency * ratio, level) for ratio, level in zip(model.ratios, model.levels)
                      if frequency * ratio < sample_rate / 2)
        start = round(start_seconds * sample_rate)
        count = math.ceil((gate_seconds + model.tail_seconds) * sample_rate)
        work += count * (len(modes) + 8)
        if work > MAX_WORK:
            raise ValueError('OT715 key voices exceed the software rendering work bound')
        end = max(end, start + count)
        plans.append((note, start, count, gate_seconds, modes))
    return plans, max(end, math.ceil(score.duration_us * sample_rate / 1_000_000))


def rendered_frame_count(score, sample_rate=22050, *, pitch_table=None, model=MODEL):
    return _plans(score, sample_rate, pitch_table, model)[1]


def render_key_sequence(score, sample_rate=22050, *, pitch_table=None,
                        excitation_seed=DEFAULT_EXCITATION_SEED, model=MODEL):
    """Render parameterized independent cue voices, mix wide, saturate once.

    A modal term is not an independent DSP voice. Overlapping input notes are
    separate voices, bounded by software work rather than a hardware-capacity
    claim. The seeded edge excitation needs no external asset or host clock.
    """
    if type(excitation_seed) is not int or not 1 <= excitation_seed <= 0xFFFFFFFF:
        raise ValueError('OT715 key excitation seed must be a nonzero unsigned word')
    plans, frames = _plans(score, sample_rate, pitch_table, model)
    mixed = [0.0] * frames
    omega = 2 * math.pi * model.excitation_center_hz / sample_rate
    alpha = math.sin(omega) / (2 * model.excitation_q)
    a0 = 1 + alpha
    b0, b2 = alpha / a0, -alpha / a0
    a1, a2 = -2 * math.cos(omega) / a0, (1 - alpha) / a0
    for voice, (note, start, count, gate, modes) in enumerate(plans):
        gain = model.digital_gain * (note.volume / 127) * (note.velocity / 63)
        gate_level = math.exp(-max(0, gate - model.attack_seconds) / model.decay_seconds)
        state = (excitation_seed ^ (voice * 0x9E3779B9)) & 0xFFFFFFFF or DEFAULT_EXCITATION_SEED
        x1 = x2 = y1 = y2 = 0.0
        for index in range(count):
            t = index / sample_rate
            if t < min(gate, model.attack_seconds):
                envelope = t / model.attack_seconds
            elif t < gate:
                envelope = math.exp(-(t - model.attack_seconds) / model.decay_seconds)
            else:
                envelope = min(1.0, gate / model.attack_seconds) * gate_level * math.exp(
                    -(t - gate) / model.release_seconds)
            # Taper only the final3ms of the fitted release, inside its bound.
            envelope *= min(1.0, (count - index) / max(1, sample_rate * 0.003))
            value = envelope * sum(level * math.sin(2 * math.pi * frequency * t)
                                   for frequency, level in modes)
            state ^= (state << 13) & 0xFFFFFFFF
            state ^= state >> 17
            state ^= (state << 5) & 0xFFFFFFFF
            state &= 0xFFFFFFFF
            noise = state / 0x80000000 - 1
            filtered = b0 * noise + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, noise, y1, filtered
            excitation = math.exp(-t / model.excitation_decay_seconds)
            if t >= gate:
                excitation += math.exp(-(t - gate) / model.excitation_decay_seconds)
            value += model.excitation_level * filtered * excitation
            mixed[start + index] += gain * value
    values = [max(-32768, min(32767, round(value))) for value in mixed]
    return struct.pack('<' + 'h' * len(values), *values)
