"""Probe evidence accounting; no recorded audio or firmware fixture required."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

from ot715.sequence import SequenceNote, SequenceScore


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'render_ot715_ringtone_probe.py'
spec = importlib.util.spec_from_file_location('ot715_ringtone_probe', SCRIPT)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_capture_identity_guards_native_arithmetic_and_loader_priority(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, 'ROOT', tmp_path)
    script = tmp_path / 'probe.py'
    script.write_bytes(b'probe')
    monkeypatch.setattr(probe, '__file__', str(script))
    monkeypatch.setattr(probe.subprocess, 'check_output', lambda *a, **kw: 'revision\n')
    source = tmp_path / 'src/w5200/native/hooks.c'
    source.parent.mkdir(parents=True)
    source.write_bytes(b'arithmetic')
    build = tmp_path / 'build/native/w5200_native.dll'
    build.parent.mkdir(parents=True)
    build.write_bytes(b'built-image')
    first = probe.source_identity()['hashes']
    assert first[str(source.relative_to(tmp_path))] == probe.digest(b'arithmetic')
    assert first[str(build.relative_to(tmp_path))] == probe.digest(b'built-image')
    build.write_bytes(b'rebuilt-image')
    assert probe.source_identity()['hashes'] != first
    packaged = tmp_path / 'src/phoneemu/native/w5200_native.dll'
    packaged.parent.mkdir(parents=True)
    packaged.write_bytes(b'packaged-image')
    selected = probe.source_identity()['hashes']
    assert selected[str(packaged.relative_to(tmp_path))] == probe.digest(b'packaged-image')
    assert str(build.relative_to(tmp_path)) not in selected


def test_voice_frames_use_absolute_emulated_times_without_note_rounding_drift():
    notes = tuple(SequenceNote(2, 69, 32, 127, 63, index, 1) for index in range(100))
    score = SequenceScore(notes, (), 5208, 100, 1)
    rows = probe.voice_metadata(score, 22050)
    assert rows[-1]['gate_frame'] == round(100 * 5208 * 22050 / 1_000_000)
    assert rows[-1]['gate_frame'] != 100 * round(5208 * 22050 / 1_000_000)
    assert all(row['requested_program'] is None and row['resolved_program'] == 32 for row in rows)
    assert all('allocated' not in row and 'rendered' not in row for row in rows)


def test_zero_gain_event_is_retained_and_unallocated_fate_is_not_invented():
    note = SequenceNote(7, 60, 8, 0, 63, 1, 4)
    row, = probe.voice_metadata(SequenceScore((note,), (), 1000, 5, 0), 22050)
    assert not row['render_requested']
    assert row['silent_reason'] == 'zero volume/velocity/duration'
    assert row['start_us'] == 1000 and row['gate_us'] == 5000


def test_pcm_energy_counts_cancellation_and_saturation_without_peak_normalization():
    import struct
    pcm = struct.pack('<5h', -32768, 32767, -10, 10, 0)
    row = probe.pcm_metrics(pcm)
    assert row['frames'] == 5 and row['peak'] == 32768
    assert row['saturated_samples'] == 2
    assert row['sum_squares'] == 32768 ** 2 + 32767 ** 2 + 200


def test_native_observer_delegates_host_results_and_preserves_device_time(tmp_path):
    submitted, stopped = [], []
    audio = SimpleNamespace(sample_rate=22050,
        _emit=lambda pcm, **kw: submitted.append((pcm, kw)) or False,
        stop=lambda channel: stopped.append(channel), finish=lambda channel: None)
    originals = audio._emit, audio.stop, audio.finish
    machine = SimpleNamespace(time=5200, quanta=70, host_audio=audio,
        cpu=SimpleNamespace(reg=lambda number: 0x1000))
    observer = probe.NativeObserver(machine, tmp_path)
    assert audio._emit(b'\1\0\2\0', source='firmware_pcm', channel='diagnostic') is False
    audio.stop('diagnostic')
    observer.close()
    assert machine.time == 5200 and machine.quanta == 70
    assert (audio._emit, audio.stop, audio.finish) == originals
    assert len(submitted) == 1 and stopped == ['diagnostic']
    assert observer.events[0]['emulated_seconds'] == 3
    assert observer.events[0]['host_accepted'] is False
    assert observer.events[1]['event'] == 'stop'
    assert (tmp_path / 'submission-00000.wav').is_file()


def test_preview_shape_preserves_encoded_source_and_actual_format():
    source = 0x90A3A316
    descriptor = probe.preview_descriptor(source, 0, 2)
    assert len(descriptor) == 12
    assert int.from_bytes(descriptor[:4], 'little') == source
    assert descriptor[4:] == bytes.fromhex('01000002ffff0100')


def test_original_command_request_is_distinct_from_decoder_reset_instrument():
    import struct
    from ot715.sequence import SequenceNote, SequenceScore
    note = SequenceNote(1, 69, 0, 127, 63, 0, 10)
    score = SequenceScore((note,), (), 1000, 10, 1)
    words = ((127 << 9) | (1 << 5) | 4, (69 << 9) | (1 << 5) | 2,
             (10 << 6) | 63, 0x01FE)
    row, = probe.voice_metadata(score, 22050, source_body=struct.pack('<4H', *words))
    assert row['requested_program'] is None and row['resolved_program'] == 0
    assert row['instrument_resolution'] == 'implicit channel state; OT-local decoder approximation'
    assert row['requested_volume'] == row['resolved_volume'] == 127
    explicit = struct.pack('<H', (0 << 9) | (1 << 5) | 3) + struct.pack('<4H', *words)
    row, = probe.voice_metadata(score, 22050, source_body=explicit)
    assert row['requested_program'] == row['resolved_program'] == 0
    assert row['instrument_resolution'] == 'explicit original instrument command'
