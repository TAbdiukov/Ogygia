"""Explicit OT-715 substitute instruments for decoded native SEQ events.

Alcatel's original MSEQ family numbers identify piano, bass, brass and lead
synthesizer; they do not specify oscillator algorithms. The additive spectra
and envelopes below are APPROXIMATE compatibility sounds authorized by the
user, not recovered DSP patches or General MIDI samples. Original event pitch,
gate, tick, channel volume and velocity are preserved. ROM-selected kit voices
are delegated to percussion_synthesis, including its original noise basis.
Melodic programs without a dedicated OT-715 voice use the shared melodic HLE.
No field recordings, device flags, channel defaults or synthetic firmware
responses enter the generator.

Program8 reuses the separately documented empirical startup modal model. Its
existing short-score renderer remains the exact path for startup-sized scores.
"""
from __future__ import annotations

from array import array
from dataclasses import asdict, dataclass
import math
import sys

from phoneemu.audio.melodic import mix_voice, voice_for_program

from .sequence import SequenceScore
from .percussion_synthesis import metadata as percussion_metadata, mix_percussion
from .synthesis import (REFERENCE_MODE_HZ, STARTUP_PERCUSSION, note_modes,
                        render_sequence)


MAX_DURATION_US = 60_000_000
MAX_NOTES = 4096
MAX_OSCILLATOR_STEPS = 50_000_000


@dataclass(frozen=True)
class ApproximateInstrument:
    program: int
    family_name: str
    harmonics: tuple[tuple[int, float], ...]
    attack_seconds: float
    decay_fraction: float
    sustain: float
    release_fraction: float

    def metadata(self):
        return dict(**asdict(self), classification='APPROXIMATE substitute',
                    original_dsp_algorithm=False)


_INSTRUMENTS = {
    0: ApproximateInstrument(0, 'piano', ((1, 1.0), (2, .5), (3, .23),
        (4, .13), (5, .08), (6, .04)), .003, .85, 0.0, .12),
    32: ApproximateInstrument(32, 'bass', ((1, 1.0), (2, .3), (3, .12),
        (4, .05)), .004, .95, 0.0, .12),
    56: ApproximateInstrument(56, 'brass', tuple((n, 1 / n) for n in range(1, 9)),
        .015, .65, .65, .15),
    80: ApproximateInstrument(80, 'lead synthesizer',
        tuple((n, (-1) ** ((n - 1) // 2) / n ** 2) for n in range(1, 12, 2)),
        .008, .6, .8, .12),
}

MODELED_PROGRAMS = frozenset((8, *_INSTRUMENTS))


def instrument_metadata(program: int) -> dict:
    """Expose uncertainty alongside every supported packed native program."""
    if type(program) is not int or not 0 <= program <= 127:
        raise ValueError('OT715 approximate program must be a seven-bit integer')
    if program == 8:
        return dict(program=8, family_name='chromatic percussion',
                    classification='PROVISIONAL empirical startup modal model',
                    original_dsp_algorithm=False, **asdict(STARTUP_PERCUSSION))
    if program not in _INSTRUMENTS:
        return dict(program=program, family_name='generic melodic voice',
                    classification='APPROXIMATE melodic HLE substitute', original_dsp_algorithm=False)
    return _INSTRUMENTS[program].metadata()


def _frequency(pitch: int, pitch_table) -> float:
    # The original tuning table is C4..B4; no global percussion octave shift.
    if pitch_table is None:
        return 440 * 2 ** ((pitch - 69) / 12)
    return pitch_table[pitch % 12] * 2 ** (pitch // 12 - 5)


def _validate(score, sample_rate, pitch_table):
    if not isinstance(score, SequenceScore):
        raise ValueError('OT715 approximate renderer requires a decoded SEQ score')
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('OT715 sample rate must be from 8000 through 96000')
    if (type(score.tick_microseconds) is not int or score.tick_microseconds <= 0
            or type(score.duration_ticks) is not int
            or not 0 < score.duration_us <= MAX_DURATION_US
            or len(score.notes) > MAX_NOTES):
        raise ValueError('OT715 approximate render exceeds bounded sixty-second score')
    if pitch_table is not None:
        if (len(pitch_table) != 12 or any(not math.isfinite(value) or value <= 0
                                        for value in pitch_table)):
            raise ValueError('OT715 pitch table requires twelve finite positive frequencies')
    for note in score.notes:
        for value, low, high in ((note.channel, 0, 15), (note.pitch, 0, 127),
                (note.volume, 0, 127), (note.velocity, 0, 63),
                (note.start_tick, 0, score.duration_ticks),
                (note.duration_ticks, 0, score.duration_ticks)):
            if type(value) is not int or not low <= value <= high:
                raise ValueError('OT715 approximate note has invalid decoded fields')
        if note.start_tick + note.duration_ticks > score.duration_ticks:
            raise ValueError('OT715 approximate note extends past decoded score')
        if note.instrument is not None:
            percussion_metadata(note.instrument)
        else:
            instrument_metadata(note.program)
            if note.channel == 9 and note.program not in MODELED_PROGRAMS:
                raise ValueError('OT715 channel 9 requires ROM percussion resolution for this program')


def render_approximate_sequence(score: SequenceScore, sample_rate: int = 22050,
                                *, pitch_table=None) -> bytes:
    """Render bounded mono signed16 LE PCM without altering native event timing.

    Starts and gates derive independently from absolute integer guest ticks.
    Notes on the same channel remain independent voices. Above-Nyquist partials
    are omitted; a fundamental above Nyquist is an explicit unsupported state.
    Fixed gain preserves relative volume/velocity; only final mixed samples are
    saturated. This function does not decide defaults, allocate DSP streams or
    assert firmware completion. Those remain the caller's responsibilities.
    """
    _validate(score, sample_rate, pitch_table)
    if (all(note.program == 8 and note.instrument is None for note in score.notes)
            and score.duration_us <= 5_000_000 and len(score.notes) <= 1024):
        return render_sequence(score, sample_rate, pitch_table=pitch_table)

    count = round(score.duration_us * sample_rate / 1_000_000)
    plans = []
    work = 0
    for note in score.notes:
        if note.instrument is not None:
            continue
        if not note.velocity or not note.volume or not note.duration_ticks:
            continue
        start = note.start_tick * score.tick_microseconds / 1_000_000
        duration = note.duration_ticks * score.tick_microseconds / 1_000_000
        first_index = round(note.start_tick * score.tick_microseconds * sample_rate / 1_000_000)
        generic = None
        if note.program == 8:
            first, upper = note_modes(note.pitch, 8, pitch_table)
            partials = ((first, 1.0),) + (((upper, STARTUP_PERCUSSION.upper_mode_level),)
                       if upper < sample_rate / 2 else ())
            release = duration * STARTUP_PERCUSSION.release_fraction
        elif note.program in _INSTRUMENTS:
            model = _INSTRUMENTS[note.program]
            first = _frequency(note.pitch, pitch_table)
            partials = tuple((first * harmonic, amplitude)
                for harmonic, amplitude in model.harmonics if first * harmonic < sample_rate / 2)
            release = duration * model.release_fraction
        else:
            first = _frequency(note.pitch, pitch_table)
            generic = voice_for_program(note.program, first, sample_rate, start=start, gate=duration,
                                        gain=12000 * (note.volume / 127) * (note.velocity / 63))
            release, partials = generic.release, generic.partials
        if first >= sample_rate / 2:
            raise ValueError('OT715 approximate instrument fundamental exceeds output Nyquist')
        last_index = min(count, round((start + duration + release * 8) * sample_rate))
        work += max(0, last_index - first_index) * len(partials)
        if work > MAX_OSCILLATOR_STEPS:
            raise ValueError('OT715 approximate render exceeds bounded oscillator work')
        plans.append((note, start, duration, release, first_index, last_index, partials, generic))

    # Optional generic host arithmetic; firmware work/deadlines are unchanged.
    # The short startup branch above deliberately keeps its established bytes.
    from phoneemu.audio.additive import Partial, Voice, render_additive
    voices = []
    for note, start, duration, release, _, _, partials, generic in plans:
        if generic is not None:
            voices.append(generic)
            continue
        level = 12000 * (note.volume / 127) * (note.velocity / 63)
        if note.program == 8:
            model = STARTUP_PERCUSSION
            first = partials[0][0]
            attack = 1 / (4 * first)
            components = [Partial(first, 1.0, duration * model.main_decay_fraction)]
            if len(partials) > 1:
                components.append(Partial(partials[1][0], model.upper_mode_level,
                    duration * model.upper_decay_fraction * (REFERENCE_MODE_HZ / first) ** 2,
                    duration * model.upper_hold_fraction))
        else:
            model = _INSTRUMENTS[note.program]
            attack = min(model.attack_seconds, duration / 8)
            components = []
            for frequency, amplitude in partials:
                loss = 1 + .35 * (frequency / partials[0][0] - 1) if not model.sustain else 1
                components.append(Partial(frequency, amplitude,
                    duration * model.decay_fraction / loss, sustain=model.sustain))
        voices.append(Voice(start, duration, attack, release, level, tuple(components)))
    kit_notes = tuple(note for note in score.notes if note.instrument is not None)
    kit_mix = (mix_percussion(kit_notes, score, sample_rate, pitch_table=pitch_table)
               if kit_notes else None)
    native = render_additive(voices, sample_rate, score.duration_us, initial_mix=kit_mix)
    if native is not None:
        return native

    mixed = kit_mix if kit_mix is not None else [0.0] * count
    for note, start, duration, release, first_index, last_index, partials, generic in plans:
        if generic is not None:
            mix_voice(mixed, generic, sample_rate, first_index, last_index)
            continue
        level = 12000 * (note.volume / 127) * (note.velocity / 63)
        if note.program == 8:
            # Same empirical parameters and expression order as the established
            # renderer; this only permits longer/mixed scores using that model.
            model = STARTUP_PERCUSSION
            first = partials[0][0]
            upper = first * model.upper_mode_ratio
            attack = 1 / (4 * first)
            main_decay = duration * model.main_decay_fraction
            upper_hold = duration * model.upper_hold_fraction
            upper_decay = duration * model.upper_decay_fraction * (REFERENCE_MODE_HZ / first) ** 2
            for index in range(first_index, last_index):
                time = index / sample_rate - start
                if time < 0:
                    continue
                envelope = min(1.0, time / attack)
                if time > duration:
                    envelope *= math.exp(-(time - duration) / release)
                value = math.sin(math.tau * first * time) * math.exp(-time / main_decay)
                if upper < sample_rate / 2:
                    value += (model.upper_mode_level * math.sin(math.tau * upper * time)
                              * math.exp(-max(0.0, time - upper_hold) / upper_decay))
                mixed[index] += level * value * envelope
        else:
            model = _INSTRUMENTS[note.program]
            attack = min(model.attack_seconds, duration / 8)
            decay = duration * model.decay_fraction
            # Algorithmic band-limited harmonic voices. Faster high-partial
            # decay on piano/bass is a substitute design, not DSP evidence.
            for index in range(first_index, last_index):
                time = index / sample_rate - start
                if time < 0:
                    continue
                envelope = min(1.0, time / attack)
                if time > duration:
                    envelope *= math.exp(-(time - duration) / release)
                value = 0.0
                for frequency, amplitude in partials:
                    loss = 1 + .35 * (frequency / partials[0][0] - 1) if not model.sustain else 1
                    weight = model.sustain + (1 - model.sustain) * math.exp(-time * loss / decay)
                    value += amplitude * weight * math.sin(math.tau * frequency * time)
                mixed[index] += level * envelope * value
    result = array('h', (max(-32768, min(32767, round(value))) for value in mixed))
    if sys.byteorder != 'little':
        result.byteswap()
    return result.tobytes()
