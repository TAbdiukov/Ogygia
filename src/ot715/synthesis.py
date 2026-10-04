"""OT-only modal percussion HLE for the verified startup SEQ instrument.

This generates samples from guest notes, not from the reference recording.
The original DSP instrument algorithm has not been decoded. Program8
(family1, variant0) is
therefore an explicitly empirical two-mode instrument: the raw recording
supports a first mode four times the MIDI-code frequency and an inharmonic
mode at 2.372 times that frequency. Both modes transpose with all three
observed pitches; integer harmonics are weak, ruling out square/saw output.

Envelope fractions describe the recorded short hold/decay, scaled by each
guest note's duration. They are PROVISIONAL timbre parameters, not recovered
DSP registers. Speaker/microphone transfer, stereo imbalance and hiss are
deliberately excluded. Other instruments require separate evidence.
"""
from __future__ import annotations

from array import array
from dataclasses import dataclass
import math
import sys

from .sequence import SequenceScore


@dataclass(frozen=True)
class PercussionModel:
    first_mode_multiplier: float = 4.0
    upper_mode_ratio: float = 2.372
    upper_mode_level: float = 0.64
    main_decay_fraction: float = 0.72
    upper_hold_fraction: float = 0.25
    upper_decay_fraction: float = 0.13
    release_fraction: float = 0.16


STARTUP_PERCUSSION = PercussionModel()
REFERENCE_MODE_HZ = 440 * 2 ** ((58 - 69) / 12) * 4


def note_modes(pitch: int, program: int = 8, pitch_table=None):
    """Strongly inferred tuning of this instrument, not a global MIDI offset."""
    if type(pitch) is not int or not 0 <= pitch <= 127:
        raise ValueError('OT715 pitch must be a seven-bit integer')
    if type(program) is not int or program != 8:
        raise ValueError('OT715 synthesis has no verified model for this instrument')
    if pitch_table is None:
        frequency = 440 * 2 ** ((pitch - 69) / 12)
    else:
        if (len(pitch_table) != 12 or any(not math.isfinite(value) or value <= 0
                                        for value in pitch_table)):
            raise ValueError('OT715 pitch table requires twelve finite positive frequencies')
        # Original DSP table is C4..B4; transpose its selected semitone by
        # exact powers of two, preserving the guest's quantized tuning.
        frequency = pitch_table[pitch % 12] * 2 ** (pitch // 12 - 5)
    first = frequency * STARTUP_PERCUSSION.first_mode_multiplier
    return first, first * STARTUP_PERCUSSION.upper_mode_ratio


def render_sequence(score: SequenceScore, sample_rate: int = 22050, *, pitch_table=None) -> bytes:
    """Mix independent note voices into mono signed-16 little-endian PCM.

    All starts/releases are calculated from integer guest microseconds, never
    rounded durations accumulated per event. Channel selection does not replace
    an already sounding voice: consecutive notes without a wait form a chord.
    Fixed gain preserves velocity/volume and chord loudness; no peak matching
    to a recording or per-note normalization is performed.
    """
    if not isinstance(score, SequenceScore):
        raise ValueError('OT715 renderer requires a decoded SEQ score')
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('OT715 sample rate must be from 8000 through 96000')
    if not 0 < score.duration_us <= 5_000_000 or len(score.notes) > 1024:
        raise ValueError('OT715 render exceeds the bounded five-second score')
    count = round(score.duration_us * sample_rate / 1_000_000)
    mixed = [0.0] * count
    model = STARTUP_PERCUSSION
    for note in score.notes:
        first, upper = note_modes(note.pitch, note.program, pitch_table)
        if not note.velocity or not note.volume or not note.duration_ticks:
            continue
        if first >= sample_rate / 2:
            raise ValueError('OT715 instrument first mode exceeds output Nyquist')
        start_us = note.start_tick * score.tick_microseconds
        gate_us = (note.start_tick + note.duration_ticks) * score.tick_microseconds
        duration = (gate_us - start_us) / 1_000_000
        release = duration * model.release_fraction
        first_index = round(start_us * sample_rate / 1_000_000)
        last_index = min(count, round((gate_us / 1_000_000 + release * 8) * sample_rate))
        # A quarter-period attack avoids a discontinuous onset without adding
        # a host key-click. Frequency-dependent modal loss is approximate;
        # the measured lower pitch's upper mode decays more slowly.
        attack = 1 / (4 * first)
        main_decay = duration * model.main_decay_fraction
        upper_hold = duration * model.upper_hold_fraction
        upper_decay = duration * model.upper_decay_fraction * (REFERENCE_MODE_HZ / first) ** 2
        level = (note.volume / 127) * (note.velocity / 63)
        amplitude = 12000 * level
        for index in range(first_index, last_index):
            time = index / sample_rate - start_us / 1_000_000
            if time < 0:
                continue
            envelope = min(1.0, time / attack)
            if time > duration:
                envelope *= math.exp(-(time - duration) / release)
            value = math.sin(math.tau * first * time) * math.exp(-time / main_decay)
            # Omit inaudible modes above Nyquist instead of folding them into
            # a false pitch; the three observed startup pitches retain both.
            if upper < sample_rate / 2:
                value += (model.upper_mode_level * math.sin(math.tau * upper * time)
                          * math.exp(-max(0.0, time - upper_hold) / upper_decay))
            mixed[index] += amplitude * value * envelope
    # Wide floating accumulation followed by saturation prevents signed wrap.
    # The startup's two-voice chords fit without clipping at full host volume.
    result = array('h', (max(-32768, min(32767, round(value))) for value in mixed))
    if sys.byteorder != 'little':
        result.byteswap()
    return result.tobytes()
