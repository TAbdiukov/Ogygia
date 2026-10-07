"""ROM routing and independent generated percussion, with no field fixtures."""
from array import array
from dataclasses import replace
import math
import os
from pathlib import Path
import random

import pytest

from ot715.approximate_synthesis import render_approximate_sequence
from ot715.percussion_synthesis import metadata, mix_percussion
from ot715.sequence import SequenceInstrument, SequenceNote, SequenceScore


def note(*, selector=0, pitch=49, volume=60, velocity=50, start=0, gate=200):
    # Synthetic generated data exercises the five-plane algorithm without
    # bundling the original ROM basis or any acoustic field recording.
    rng = random.Random(715)
    basis = tuple(rng.randrange(-8192, 8192) for _ in range(235))
    instrument = SequenceInstrument('rom_percussion', selector, selector + 10, 3, 12,
                                    0x03FEA3F4 + selector * 2, 0x03FEA1C0 + (pitch ^ 1),
                                    noise_basis=basis)
    return SequenceNote(9, pitch, 0, volume, velocity, start, gate, instrument)


def score(*notes, ticks=500, tick_us=1000):
    return SequenceScore(tuple(notes), (), tick_us, ticks, len(notes))


def samples(pcm):
    output = array('h'); output.frombytes(pcm)
    return output


def magnitude(values, frequency, rate=8000):
    return abs(sum(value * complex(math.cos(math.tau * frequency * i / rate),
                                  math.sin(math.tau * frequency * i / rate))
                   for i, value in enumerate(values))) / len(values)


def test_resolved_noise_engine_is_audible_broadband_and_reproducible():
    original = score(note())
    pcm = render_approximate_sequence(original, 8000)
    assert pcm == render_approximate_sequence(original, 8000)
    values = samples(pcm)[40:1200]
    assert sum(x*x for x in values) > 1_000_000
    # This fixture exercises an original manufacturer noise patch. It must
    # have many populated bands instead of the preceding pitched two-mode bell.
    bands = [magnitude(values, f) for f in range(500, 3900, 100)]
    assert sum(value > max(bands)*.03 for value in bands) >= 15
    info = metadata(original.notes[0].instrument)
    assert info['resolution'] == 'original ROM kit0 note map'
    assert info['original_dsp_algorithm'] is False
    assert info['manufacturer_parameters']['firmware_parameter_match'] is False
    assert 'handset application approximate' in info['parameter_scope']


def test_noise_basis_is_required_and_invalid_data_does_not_silently_fallback():
    original = note()
    for invalid in ((), (0,)*234, (32768,)*235, (False,)*235):
        with pytest.raises(ValueError, match='resolved original ROM'):
            render_approximate_sequence(score(replace(original,
                instrument=replace(original.instrument, noise_basis=invalid))), 8000)


def test_original_feedback_impulse_uses_previous_output_and_signed_quarter_scale(monkeypatch):
    from ot715 import percussion_synthesis as synthesis
    # Synthetic patch isolates the independently executed original-code
    # diagnostic: coefficient -7868 and history1000 produced +60, not120.
    header = (0x4000 | 64, 0xfff8, (7 << 12) | (20 << 6) | 20, 0, 0, 0, 0, 32768)
    parameters = header + (65536-7868,) + (0,)*39
    instrument = SequenceInstrument('rom_percussion', 9, 19, 3, 0,
        0x03FEA406, 0x03FEA1C0, 0x03FEA2AC, parameters, (0,)*235)
    monkeypatch.setattr(synthesis, '_noise_excitation', lambda basis, frames: [1.] + [0.]*(frames-1))
    output = synthesis._noise_voice(instrument, 100, 10)
    assert output[0] > 0
    assert output[1] == pytest.approx(output[0] * 7868 / 32768 / 4)
    assert output[2] > 0  # Output history recurs; a feed-forward FIR does not.


def test_kit_fixed_patch_ignores_melodic_program_and_requested_selector_pitch():
    original = note()
    pcm = render_approximate_sequence(score(original), 8000)
    # Once the original lookup resolves the same patch, its fixed pitch owns
    # synthesis. Original key/program remain diagnostic fields, not retuning.
    assert pcm == render_approximate_sequence(score(replace(original, pitch=57, program=127)), 8000)
    assert pcm == render_approximate_sequence(score(replace(original, program=8)), 8000)


def test_volume_velocity_mute_and_shorter_gates_keep_requested_semantics():
    original = note(volume=100, velocity=60)
    full = samples(render_approximate_sequence(score(original), 8000))
    for quiet in (replace(original, volume=50), replace(original, velocity=30)):
        actual = samples(render_approximate_sequence(score(quiet), 8000))
        assert max(abs(a/2-b) for a,b in zip(full, actual)) <= 1
    for muted in (replace(original, volume=0), replace(original, velocity=0),
                  replace(original, duration_ticks=0)):
        assert not any(render_approximate_sequence(score(muted), 8000))
    short = samples(render_approximate_sequence(score(replace(original, duration_ticks=80)), 8000))
    assert sum(abs(v) for v in short[1400:2000]) < sum(abs(v) for v in full[1400:2000]) / 10


def test_overlapping_same_channel_voices_and_retrigger_survive_final_mix():
    a = note(volume=35)
    b = replace(a, start_tick=60)
    left = samples(render_approximate_sequence(score(a), 8000))
    right = samples(render_approximate_sequence(score(b), 8000))
    mixed = samples(render_approximate_sequence(score(a, b), 8000))
    assert all(abs(value-x-y) <= 1 for value,x,y in zip(mixed,left,right))
    assert any(right[481:600]) and not any(right[:480])
    assert any(mixed[500:1500])


def test_melodic_and_noise_voices_mix_before_saturation_and_cancel_in_wide_domain():
    a = note(volume=90)
    melodic = SequenceNote(0, 69, 0, 40, 40, 0, 200)
    left = samples(render_approximate_sequence(score(a), 8000))
    right = samples(render_approximate_sequence(score(melodic), 8000))
    mixed = samples(render_approximate_sequence(score(a, melodic), 8000))
    assert max(abs(v) for v in mixed) < 32767
    assert all(abs(value-x-y) <= 1 for value,x,y in zip(mixed,left,right))


def test_absolute_fractional_onsets_and_bounded_generator_work():
    original = score(note(start=3, gate=2), ticks=10, tick_us=16667)
    values = samples(render_approximate_sequence(original, 8000))
    assert len(values) == round(10 * 16667 * 8000 / 1_000_000)
    assert not any(values[:401]) and any(values[402:460])
    crowded = score(*(note(gate=60000) for _ in range(100)), ticks=60000)
    with pytest.raises(ValueError, match='work'):
        mix_percussion(crowded.notes, crowded, 8000)


def test_reconstruction_keeps_supported_long_note_duration():
    # A 20s note needs >50M reconstruction taps at22050Hz, while its original
    # generation work is within bounds. Conversion must not shorten its gate
    # or refuse it merely because the interpolation algorithm now has128 taps.
    original = score(note(gate=20000), ticks=20000)
    pcm = render_approximate_sequence(original, 22050)
    assert len(pcm) == 2 * 20 * 22050
    assert any(pcm)


@pytest.fixture(scope='module')
def resources():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT image')
    from ot715.melody_resources import MelodyResources
    return MelodyResources(Path(filename).read_bytes())


@pytest.mark.parametrize('filename', ['Ding.SEQ', 'Claps.SEQ', 'Tada.SEQ', 'Bass.SEQ',
                                    'Latinos.SEQ', 'Zouk.SEQ', 'Reggae.SEQ'])
def test_external_all_original_kit_paths_generate_with_no_acoustic_files(resources, filename):
    resource = next(r for r in resources.resources if r.filename == filename)
    # Zouk's full two-pass kit previously exposed incorrect work accounting.
    descriptor = resource.source.to_bytes(4, 'little') + bytes((1, 1, 0, 2, 255, 255, 1, 0))
    plan = resources.plan(descriptor, approximate=True)
    kit_notes = tuple(n for n in plan.score.notes if n.instrument is not None)
    assert kit_notes and all(n.channel == 9 for n in kit_notes)
    stem = replace(plan.score, notes=kit_notes)
    pcm = render_approximate_sequence(stem, 22050)
    assert len(pcm) == 2 * round(plan.score.duration_us * 22050 / 1_000_000)
    assert any(pcm)
    if filename == 'Ding.SEQ':
        values = samples(pcm)[900:6000]
        for frequency in (2793.5, 3069., 3535., 3646.):
            assert magnitude(values, frequency, 22050) > 2
        assert magnitude(values, 8350., 22050) < magnitude(values, 3069., 22050) / 30
