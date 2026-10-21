"""Acoustic diagnostics must distinguish startup latency and ongoing loss."""
import importlib.util
from pathlib import Path
import struct
import json
import pytest


spec = importlib.util.spec_from_file_location('vox_throughput_tool',
    Path(__file__).resolve().parents[1]/'scripts/measure_ot715_vox_throughput.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def pcm(*values):
    return struct.pack('<'+'h'*len(values), *values)


def test_complete_stream_ignores_initial_callback_padding_and_source_silence():
    chunks = [pcm(0, 0, 11, 12), pcm(0, 0, 0, 0), pcm(31, 32, 0, 0)]
    actual = pcm(*([0]*512))+b''.join(chunks)+pcm(*([0]*512))
    row = tool.continuity(actual, chunks)
    assert row['complete_contiguous']
    assert row['initial_pad_samples'] == 512
    assert row['ongoing_gap_samples'] == 0
    assert row['ongoing_gap_count'] == 0


def test_inserted_silence_is_reported_as_an_ongoing_gap():
    chunks = [pcm(11, 12, 13), pcm(21, 22, 23), pcm(31, 32, 33)]
    actual = chunks[0]+pcm(0, 0)+chunks[1]+chunks[2]
    row = tool.continuity(actual, chunks)
    assert not row['complete_contiguous']
    assert row['ongoing_gap_count'] == 1
    assert row['ongoing_gap_samples'] == 2
    assert row['exact_nonsilent_chunks_found'] == 3


def test_duplicated_or_missing_sound_never_passes_continuity():
    chunks = [pcm(11, 12), pcm(21, 22), pcm(31, 32)]
    assert not tool.continuity(chunks[0]+chunks[0]+b''.join(chunks[1:]), chunks)['complete_contiguous']
    assert not tool.continuity(b''.join(chunks)+chunks[-1], chunks)['complete_contiguous']
    assert not tool.continuity(chunks[0]+chunks[2], chunks)['complete_contiguous']


def test_exact_contract_comparison_reports_state_and_pcm_differences():
    before = dict(guest={'cpu': [1, 2], 'ram_sha256': 'a'}, dsp={'sequence': 7}, raw_pcm_sha256='p')
    after = dict(guest={'cpu': [1, 3], 'ram_sha256': 'a'}, dsp={'sequence': 7}, raw_pcm_sha256='q')
    assert tool.compare_contracts(before, before) == dict(equal=True, changed_fields=[])
    assert tool.compare_contracts(before, after) == dict(equal=False,
        changed_fields=['guest', 'raw_pcm_sha256'])


def test_partial_native_output_is_only_valid_as_a_deterministic_prefix():
    media = dict(accepted_native_frames=3, correct_resource=True, correct_prefix=True,
        correct_sample_rate=True,
        errors=[], output_error=None, cancellations=0, complete_resource=False,
        starts=1, eof=False, phase='controlled')
    assert tool.media_passed(media, complete=False)
    assert not tool.media_passed(media, complete=True)
    media.update(complete_resource=True, eof=True, phase='idle')
    assert tool.media_passed(media, complete=True)
    media['correct_sample_rate'] = False
    assert not tool.media_passed(media, complete=True)
    media['correct_sample_rate'] = True
    media['cancellations'] = 1
    assert not tool.media_passed(media, complete=True)


def test_complete_prebuffering_cannot_mask_a_slow_native_producer():
    rows = [dict(board=0, wall=0, process=0), dict(board=5200, wall=6, process=5)]
    assert not tool.producer_timing(rows, 22050, 512)['keeps_realtime']
    rows[-1].update(wall=3.01, process=1)
    assert tool.producer_timing(rows, 22050, 512)['keeps_realtime']


def test_controlled_clock_supplies_exact_phases_to_the_elapsed_policy():
    from phoneemu.timing import HostTickClock
    clock = tool.PhaseClock()
    elapsed = HostTickClock('5200/3', clock_ns=clock)
    assert elapsed.advance(True) == 0
    assert [elapsed.advance(True) for _ in range(5200)] == [1]*5200
    assert elapsed.elapsed_ns == 3_000_000_000


@pytest.mark.parametrize('field', ['success','validation_passed','source_unchanged','tool_unchanged'])
def test_compare_rejects_failed_or_mutated_measurements(tmp_path, field):
    report = dict(success=True, validation_passed=True, source_unchanged=True,
        tool_unchanged=True, contract={'guest': {'cpu': [1]}})
    report[field] = False
    path = tmp_path/'measurement.json'
    path.write_text(json.dumps(report))
    with pytest.raises(SystemExit) as error:
        tool.main(['compare', str(path), str(path)])
    assert error.value.code == 2
