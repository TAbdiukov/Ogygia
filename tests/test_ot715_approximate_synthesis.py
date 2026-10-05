"""Native event timing and explicitly substituted instrument rendering."""
from array import array
from dataclasses import replace
import hashlib
import math
import os
from pathlib import Path
import sys

import pytest

from ot715.approximate_synthesis import instrument_metadata, render_approximate_sequence
from ot715.sequence import SequenceNote, SequenceScore, decode_pitch_table, decode_sequence
from ot715.synthesis import render_sequence


def score(*notes, ticks=400, tick_us=1000):
    return SequenceScore(tuple(notes), (), tick_us, ticks, len(notes))


def note(program=0, pitch=69, *, start=0, gate=200, volume=60, velocity=50, channel=0):
    return SequenceNote(channel, pitch, program, volume, velocity, start, gate)


def samples(pcm):
    output = array('h')
    output.frombytes(pcm)
    if sys.byteorder != 'little':
        output.byteswap()
    return output


def magnitude(values, frequency, rate=8000):
    return abs(sum(value * complex(math.cos(math.tau * frequency * index / rate),
                                  math.sin(math.tau * frequency * index / rate))
                   for index, value in enumerate(values))) / len(values)


@pytest.mark.parametrize('program,name', [(0, 'piano'), (32, 'bass'), (56, 'brass'),
                                         (80, 'lead synthesizer')])
def test_substitutes_report_uncertainty_and_keep_native_pitch(program, name):
    metadata = instrument_metadata(program)
    assert metadata['family_name'] == name
    assert metadata['classification'] == 'APPROXIMATE substitute'
    assert metadata['original_dsp_algorithm'] is False
    values = samples(render_approximate_sequence(score(note(program)), 8000))[40:800]
    assert magnitude(values, 440) > 20 * magnitude(values, 330)
    if program in (0, 32, 56):
        assert magnitude(values, 880) > 10 * magnitude(values, 700)
    else:
        assert magnitude(values, 880) < magnitude(values, 1320) / 3


def test_established_startup_renderer_is_reused_byte_for_byte():
    original = score(note(8, 58), note(8, 50, channel=1))
    assert render_approximate_sequence(original) == render_sequence(original)
    assert instrument_metadata(8)['classification'].startswith('PROVISIONAL')


def test_long_modal_scores_reuse_existing_waveform_and_leave_later_voice_independent():
    first = note(8, 58)
    short = samples(render_sequence(score(first), 8000))
    long = samples(render_approximate_sequence(score(first, note(8, 50, start=6000),
                                                      ticks=8000), 8000))
    assert len(long) == 64000
    assert all(abs(a - b) <= 1 for a, b in zip(short, long))
    assert not any(long[16000:48000]) and any(long[48001:49000])


def test_same_channel_polyphony_is_additive_without_peak_normalisation():
    a, b = note(0, 69, volume=35), note(32, 57, volume=35)
    left = samples(render_approximate_sequence(score(a), 8000))
    right = samples(render_approximate_sequence(score(b), 8000))
    mixed = samples(render_approximate_sequence(score(a, b), 8000))
    assert max(abs(value) for value in mixed) < 32767
    assert all(abs(value - x - y) <= 1 for value, x, y in zip(mixed, left, right))
    window = mixed[40:800]
    assert magnitude(window, 440) > 100 and magnitude(window, 220) > 100


def test_absolute_fractional_start_and_gate_timing_does_not_accumulate_rounding():
    original = score(note(start=3, gate=2), ticks=12, tick_us=16667)
    values = samples(render_approximate_sequence(original, 8000))
    assert len(values) == round(12 * 16667 * 8000 / 1_000_000)
    assert not any(values[:400]) and any(values[401:450])
    # Same exact absolute onset with a shorter gate, not an earlier onset.
    shorter = samples(render_approximate_sequence(replace(original,
        notes=(replace(original.notes[0], duration_ticks=1),)), 8000))
    assert not any(shorter[:400]) and any(shorter[401:450])
    assert sum(abs(x) for x in shorter[600:800]) < sum(abs(x) for x in values[600:800])


def test_volume_velocity_scale_linearly_and_muted_notes_do_not_allocate_sound():
    base = note(56, volume=100, velocity=60)
    full = samples(render_approximate_sequence(score(base), 8000))
    for quiet in (replace(base, volume=50), replace(base, velocity=30)):
        values = samples(render_approximate_sequence(score(quiet), 8000))
        assert all(abs(a / 2 - b) <= 1 for a, b in zip(full, values))
    for silent in (replace(base, volume=0), replace(base, velocity=0), replace(base, duration_ticks=0)):
        assert not any(render_approximate_sequence(score(silent), 8000))


def test_saturation_happens_after_wide_voice_mixing_without_integer_wrap():
    crowded = score(*(note(56, volume=127, velocity=63) for _ in range(16)))
    values = samples(render_approximate_sequence(crowded, 8000))
    assert max(values) == 32767 and min(values) == -32768
    assert values[0] == 0


def test_partials_above_nyquist_are_omitted_rather_than_aliased():
    table = [261.0] * 12
    table[9] = 1800.0
    values = samples(render_approximate_sequence(score(note(0)), 8000,
                                                 pitch_table=table))[40:1200]
    # Piano keeps 1800/3600 Hz. An unfiltered 5400 Hz partial aliases to2600.
    assert magnitude(values, 1800) > 100
    assert magnitude(values, 3600) > 100
    assert magnitude(values, 2600) < magnitude(values, 1800) / 100


@pytest.mark.parametrize('program', [-1, 1, 9, 33, 127, True, None])
def test_unsupported_variants_and_unknown_programs_remain_explicit(program):
    with pytest.raises(ValueError, match='program|instrument'):
        instrument_metadata(program)
    with pytest.raises(ValueError):
        render_approximate_sequence(score(note(program)), 8000)


@pytest.mark.parametrize('rate', [True, 7999, 96001])
def test_invalid_output_rate_is_rejected(rate):
    with pytest.raises(ValueError, match='sample rate'):
        render_approximate_sequence(score(note()), rate)


def test_score_and_aggregate_work_bounds_precede_output_allocation():
    with pytest.raises(ValueError, match='sixty-second'):
        render_approximate_sequence(score(note(), ticks=60001))
    with pytest.raises(ValueError, match='oscillator work'):
        render_approximate_sequence(score(*(note(56, gate=60000) for _ in range(100)),
                                          ticks=60000), 8000)
    with pytest.raises(ValueError, match='fields'):
        render_approximate_sequence(score(replace(note(), start_tick=-1)), 8000)
    with pytest.raises(ValueError, match='Nyquist'):
        render_approximate_sequence(score(note(0, 127)), 8000)
    with pytest.raises(ValueError, match='pitch table'):
        render_approximate_sequence(score(note()), pitch_table=[math.nan] * 12)


def test_external_original_circus_long_polyphonic_program8_is_renderable():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
    tuning = decode_pitch_table(raw[0x5EA72A:0x5EA742])
    original = decode_sequence(raw[0xFC052:0xFC052 + 708], tick_microseconds=2604)
    assert original.polyphony == 8 and original.duration_us == 9_124_416
    assert {note.program for note in original.notes} == {8}
    pcm = render_approximate_sequence(original, 22050, pitch_table=tuning)
    assert len(pcm) == 2 * round(original.duration_us * 22050 / 1_000_000)
    assert any(pcm) and hashlib.sha256(raw).hexdigest() == '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
