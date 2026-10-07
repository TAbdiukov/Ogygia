"""Math and input contracts for development-only acoustic comparison.

All WAV/NPZ inputs below are generated numeric fixtures, never phone captures.
NumPy belongs to the analysis environment; emulator runtime does not need it.
"""
import argparse
import json
from pathlib import Path
import shutil
import wave

import pytest

np = pytest.importorskip('numpy', reason='Development acoustic analysis requires NumPy')
from scripts import analyse_ot715_c_sound as tool


def arguments(pack, output, **changes):
    values = dict(reference_pack=pack, output_dir=output, reference_channel=1,
                  reference_interval=None, candidate_wav=None, candidate_channel=1,
                  candidate_interval=None, candidate_offset=None, candidate_gain=1,
                  candidate_label='Numeric fixture, not emulator evidence',
                  candidate_evidence_type='tool_fixture', resample_candidate=False,
                  ffmpeg=None, section=None, plots=False)
    values.update(changes)
    return argparse.Namespace(**values)


@pytest.fixture
def pack(tmp_path):
    folder = tmp_path/'pack'
    folder.mkdir()
    rate = 48000
    t = np.arange(13091)/rate
    tone = .03*np.sin(2*np.pi*281.25*t)+.01*np.sin(2*np.pi*480.46875*t)
    pcm = np.round(np.column_stack((tone, tone*.5))*32768).astype('<i2')
    with wave.open(str(folder/'original.wav'), 'wb') as writer:
        writer.setparams((2, 2, rate, 0, 'NONE', 'not compressed'))
        writer.writeframes(pcm.tobytes())
    annotations = dict(background_only=None, target_sound=None,
                       button_press_time_s=None, shutdown_time_s=None)
    (folder/'annotations.json').write_text(json.dumps(annotations), encoding='utf-8')
    samples, _ = tool.load_wav(folder/'original.wav')
    for ch in (1, 2):
        for kind, n, hop in (('attack', 512, 128), ('resonances', 4096, 256)):
            values = tool.stft(samples[:, ch-1], rate, n, hop)
            values['psd_fs2_per_hz'] = values['psd_fs2_per_hz'].astype(np.float32)
            np.savez_compressed(folder/f'ch{ch}_{kind}.npz', **values)
    manifest = dict(source_id='analysis-math-fixture', source_type='tool_fixture',
                    evidence_scope='math validation only', original_file='original.wav',
                    tools={'python': 'source-provided generation marker'},
                    files_sha256={path.name: tool.sha256(path) for path in folder.iterdir()})
    (folder/'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return folder


def test_reference_preserves_identity_annotations_environment_and_full_counts(pack, tmp_path):
    report = tool.run(arguments(pack, tmp_path/'output'))
    assert report['source_id'] == 'analysis-math-fixture'
    assert report['source_type'] == 'tool_fixture'
    assert report['reference_annotations_unchanged']['background_only'] is None
    assert report['reference_annotations_unchanged']['target_sound'] is None
    assert report['reference_generation_environment_source_provided']['python'] == 'source-provided generation marker'
    assert report['environment']['python'] != 'source-provided generation marker'
    assert report['views']['attack']['reference']['complete_windows_inside_explicit_interval'] == 99
    assert report['views']['resonances']['reference']['complete_windows_inside_explicit_interval'] == 36


@pytest.mark.parametrize('missing', ['candidate_interval', 'reference_interval', 'candidate_offset', 'candidate_evidence_type'])
def test_candidate_requires_explicit_comparison_metadata(pack, tmp_path, missing):
    changes = dict(candidate_wav=pack/'original.wav', reference_interval=(.04, .20),
                   candidate_interval=(.04, .20), candidate_offset=0)
    changes[missing] = None
    with pytest.raises(ValueError, match='requires explicit'):
        tool.run(arguments(pack, tmp_path/'output', **changes))
    assert not (tmp_path/'output').exists()


def test_nonoverlapping_alignment_rejected_before_outputs(pack, tmp_path):
    with pytest.raises(ValueError, match='do not overlap'):
        tool.run(arguments(pack, tmp_path/'output', candidate_wav=pack/'original.wav',
                 reference_interval=(.04, .20), candidate_interval=(.04, .20), candidate_offset=1))
    assert not (tmp_path/'output').exists()


def test_output_cannot_mutate_reference_or_candidate_inputs(pack, tmp_path):
    with pytest.raises(ValueError, match='outside the reference pack'):
        tool.run(arguments(pack, pack/'new-output'))
    output = tmp_path/'output'
    output.mkdir()
    candidate = output/'comparison.json'
    shutil.copyfile(pack/'original.wav', candidate)
    before = candidate.read_bytes()
    with pytest.raises(ValueError, match='overwrite the candidate input'):
        tool.run(arguments(pack, output, candidate_wav=candidate,
                 reference_interval=(.04, .20), candidate_interval=(.04, .20), candidate_offset=0))
    assert candidate.read_bytes() == before


def test_manifest_paths_cannot_escape_reference_directory(pack, tmp_path):
    outside = tmp_path/'outside.wav'
    shutil.copyfile(pack/'original.wav', outside)
    manifest = json.loads((pack/'manifest.json').read_text())
    manifest['files_sha256']['../outside.wav'] = tool.sha256(outside)
    (pack/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='escapes reference directory'):
        tool.run(arguments(pack, tmp_path/'output'))
    assert not (tmp_path/'output').exists()


def test_object_arrays_are_rejected_without_pickle_execution(pack, tmp_path):
    path = pack/'ch1_attack.npz'
    np.savez(path, harmless_object_fixture=np.array(['untrusted data'], dtype=object))
    manifest = json.loads((pack/'manifest.json').read_text())
    manifest['files_sha256'][path.name] = tool.sha256(path)
    (pack/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='Object arrays cannot be loaded'):
        tool.run(arguments(pack, tmp_path/'output'))
    assert not (tmp_path/'output').exists()


@pytest.mark.parametrize('key', ['time_s', 'frequency_hz', 'frame_start_sample', 'full_frame_mask'])
def test_stft_geometry_and_padded_frame_flags_are_independently_checked(pack, tmp_path, key):
    path = pack/'ch1_attack.npz'
    with np.load(path, allow_pickle=False) as archive:
        values = {name: archive[name].copy() for name in archive.files}
    if key == 'full_frame_mask':
        values[key][0] = True
    else:
        values[key][0] += 1
    np.savez_compressed(path, **values)
    manifest = json.loads((pack/'manifest.json').read_text())
    manifest['files_sha256'][path.name] = tool.sha256(path)
    (pack/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(AssertionError, match=f'Invalid reference STFT {key}'):
        tool.run(arguments(pack, tmp_path/'output'))
    assert not (tmp_path/'output').exists()


def test_scalar_gain_preserves_timing_and_has_square_power_law(pack, tmp_path):
    before = tool.sha256(pack/'original.wav')
    report = tool.run(arguments(pack, tmp_path/'output', candidate_wav=pack/'original.wav',
                     reference_interval=(.04, .20), candidate_interval=(.04, .20),
                     candidate_offset=0, candidate_gain=2, section=[('body', .07, .11)]))
    assert before == tool.sha256(pack/'original.wav')
    assert report['reference_timing']['first_sample_at_10pct_interval_peak_s'] == report['candidate']['timing']['first_sample_at_10pct_interval_peak_s']
    assert report['candidate']['timing']['rms_fs'] == pytest.approx(2*report['reference_timing']['rms_fs'])
    for kind, view in report['views'].items():
        assert [peak['hz'] for peak in view['reference']['peak_bins']] == [peak['hz'] for peak in view['candidate']['peak_bins']]
        assert view['candidate']['mean_power_db_fs2']-view['reference']['mean_power_db_fs2'] == pytest.approx(20*np.log10(2), abs=1e-5)
        with np.load(tmp_path/'output'/f'{kind}_comparison.npz', allow_pickle=False) as arrays:
            np.testing.assert_allclose(arrays['candidate_psd_fs2_per_hz'], 4*arrays['reference_psd_fs2_per_hz'], rtol=2e-6, atol=1e-30)


def test_pcm24_signed_endpoints(tmp_path):
    path = tmp_path/'24bit.wav'
    values = [-8388608, -1, 0, 1, 8388607]
    with wave.open(str(path), 'wb') as writer:
        writer.setparams((1, 3, 48000, 0, 'NONE', 'not compressed'))
        writer.writeframes(b''.join((value & 0xFFFFFF).to_bytes(3, 'little') for value in values))
    samples, rate = tool.load_wav(path)
    assert rate == 48000
    np.testing.assert_array_equal(samples[:, 0], np.array(values)/8388608)


def test_periodic_hann_tone_frequency_and_one_sided_power():
    rate = 48000
    tone = .25*np.sin(2*np.pi*375*np.arange(rate//2)/rate)
    view = tool.stft(tone, rate, 512, 128)
    features = tool.spectrum_features(view, (0, .5), 1)
    assert features['peak_bins'][0]['hz'] == 375
    assert features['mean_power_db_fs2'] == pytest.approx(10*np.log10(.25**2/2), abs=1e-8)


def test_rms_envelope_keeps_original_sample_lattice_for_selected_interval():
    timing = tool.timing_features(np.ones(48000), 48000, (.05053, .18653), 1)
    centres = timing['rms_envelope_centres_s']
    assert centres[0] == pytest.approx(.057)
    assert all((centre-.005)/.002 == pytest.approx(round((centre-.005)/.002)) for centre in centres)


def test_different_rate_requires_explicit_comparison_only_resampling(pack, tmp_path):
    path = tmp_path/'44k-fixture.wav'
    with wave.open(str(path), 'wb') as writer:
        writer.setparams((1, 2, 44100, 0, 'NONE', 'not compressed'))
        tone = np.round(3000*np.sin(2*np.pi*375*np.arange(8820)/44100)).astype('<i2')
        writer.writeframes(tone.tobytes())
    with pytest.raises(ValueError, match='Different rates require explicit'):
        tool.run(arguments(pack, tmp_path/'output', candidate_wav=path,
                 reference_interval=(0, .2), candidate_interval=(0, .2), candidate_offset=0))
    assert not (tmp_path/'output').exists()
