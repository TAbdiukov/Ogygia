"""Tuning, independent modal voices, envelopes and bounded signed PCM."""
from array import array
import math
import os
from pathlib import Path
import sys

import pytest

from ot715.sequence import decode_pitch_table, decode_sequence
from ot715.synthesis import note_modes, render_sequence
from test_ot715_sequence import instrument, volume, note, section


def score(*notes, level=73, wait=80, clock=5208):
    return decode_sequence(section(instrument(0, 8), volume(0, level),
                                   *(word for event in notes for word in event),
                                   (wait << 5) | 0x16, 0x01FE), tick_microseconds=clock)


def samples(pcm):
    result = array('h')
    result.frombytes(pcm)
    if sys.byteorder != 'little': result.byteswap()
    return result


def magnitude(values, frequency, rate):
    return abs(sum(value * complex(math.cos(math.tau * frequency * index / rate),
                                   math.sin(math.tau * frequency * index / rate))
                   for index, value in enumerate(values))) / len(values)


@pytest.mark.parametrize('pitch,expected', [(58, 932.3275), (50, 587.3295), (57, 880.0)])
def test_recorded_mode_pairs_transpose_with_guest_pitch(pitch, expected):
    first, upper = note_modes(pitch)
    assert first == pytest.approx(expected, abs=0.001)
    assert upper / first == pytest.approx(2.372)


def test_external_original_tuning_reaches_pitch_modes_and_rendered_pcm():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    tuning = decode_pitch_table(raw[0x5EA72A:0x5EA742])
    # Original quantized semitones, lowered one octave from C4..B4 and using
    # the startup instrument's first mode. Equal-tempered fallback alone
    # would silently ignore the firmware table's sub-Hz tuning differences.
    for pitch, expected in [(58, 932.342529296875), (50, 587.34130859375),
                            (57, 880.0048828125)]:
        first, upper = note_modes(pitch, pitch_table=tuning)
        assert first == expected and upper == pytest.approx(expected * 2.372)
    decoded = score(note(0, 58, 47, 55))
    tuned = samples(render_sequence(decoded, pitch_table=tuning))
    fallback = samples(render_sequence(decoded))
    assert len(tuned) == len(fallback) and tuned != fallback
    first, upper = note_modes(58, pitch_table=tuning)
    portion = tuned[110:882]
    assert magnitude(portion, first, 22050) > 20 * magnitude(portion, 700, 22050)
    assert magnitude(portion, upper, 22050) > 20 * magnitude(portion, 1700, 22050)


@pytest.mark.parametrize('rate', [8000, 22050, 48000])
def test_sample_rate_changes_sample_count_without_changing_pitch_or_inharmonic_modes(rate):
    decoded = score(note(0, 58, 23, 55))
    signal = samples(render_sequence(decoded, rate))
    assert len(signal) == round(decoded.duration_us * rate / 1_000_000)
    first, upper = note_modes(58)
    start, end = round(rate * .005), round(rate * .040)
    portion = signal[start:end]
    assert magnitude(portion, first, rate) > 20 * magnitude(portion, 700, rate)
    assert magnitude(portion, upper, rate) > 20 * magnitude(portion, 1700, rate)
    assert magnitude(portion, first * 2, rate) < magnitude(portion, upper, rate) / 20
    assert signal[0] == 0 and not any(signal[-round(rate * .01):])


def test_same_channel_chord_mixes_both_notes_without_replacing_a_voice_or_normalizing():
    a = samples(render_sequence(score(note(0, 58, 23, 55))))
    b = samples(render_sequence(score(note(0, 50, 23, 55))))
    chord = samples(render_sequence(score(note(0, 58, 23, 55), note(0, 50, 23, 55))))
    assert max(abs(value) for value in chord) < 32767
    assert all(abs(mix - left - right) <= 1 for mix, left, right in zip(chord, a, b))
    portion = chord[110:2205]
    assert magnitude(portion, 932.3275, 22050) > 200
    assert magnitude(portion, 587.3295, 22050) > 200


def test_volume_velocity_and_zero_notes_do_not_change_timing():
    original = score(note(0, 58, 23, 60), level=100)
    half_velocity = score(note(0, 58, 23, 30), level=100)
    half_volume = score(note(0, 58, 23, 60), level=50)
    full = samples(render_sequence(original))
    for quieter in (half_velocity, half_volume):
        rendered = samples(render_sequence(quieter))
        assert len(rendered) == len(full)
        assert all(abs(left / 2 - right) <= 1 for left, right in zip(full, rendered))
    assert not any(render_sequence(score(note(0, 58, 23, 0))))


def test_upper_mode_decays_faster_than_first_mode_and_longer_guest_note_rings_longer():
    rate = 22050
    short = samples(render_sequence(score(note(0, 58, 23, 55)), rate))
    long = samples(render_sequence(score(note(0, 58, 47, 55)), rate))
    first, upper = note_modes(58)
    early = short[round(rate*.005):round(rate*.040)]
    late = short[round(rate*.060):round(rate*.105)]
    assert magnitude(late, upper, rate) / magnitude(late, first, rate) < (
        magnitude(early, upper, rate) / magnitude(early, first, rate)) / 2
    window = slice(round(rate*.16), round(rate*.22))
    assert magnitude(long[window], first, rate) > 5 * magnitude(short[window], first, rate)


def test_many_voices_saturate_signed_samples_without_integer_overflow():
    crowded = score(*(note(0, 58, 23, 63) for _ in range(20)), level=127)
    values = samples(render_sequence(crowded))
    assert max(values) == 32767 and min(values) == -32768
    assert values[0] == 0


@pytest.mark.parametrize('pitch,program', [(-1, 8), (128, 8), (True, 8), (58, 0), (58, True)])
def test_unknown_tuning_or_instrument_is_explicit(pitch, program):
    with pytest.raises(ValueError): note_modes(pitch, program)


@pytest.mark.parametrize('rate', [0, True, 7999, 96001])
def test_invalid_sample_rate_is_rejected(rate):
    with pytest.raises(ValueError): render_sequence(score(note(0, 58, 23, 55)), rate)


def test_out_of_band_first_mode_and_long_capture_are_rejected():
    with pytest.raises(ValueError, match='Nyquist'):
        render_sequence(score(note(0, 127, 23, 55)), 8000)
    with pytest.raises(ValueError, match='five-second'):
        render_sequence(score(note(0, 58, 23, 55), wait=1200))
