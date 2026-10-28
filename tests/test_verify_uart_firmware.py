"""Independent file comparison; synthetic acquisition files only."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

import pytest


SPEC = importlib.util.spec_from_file_location('verify_uart_firmware_test',
    Path(__file__).resolve().parents[1] / 'scripts' / 'verify_uart_firmware.py')
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


def acquisition(tmp_path, data):
    output = tmp_path / 'acquisition'
    output.mkdir()
    (output / 'firmware.bin').write_bytes(data)
    manifest = dict(format='uart-acquisition-v1', complete=True, status='complete',
                    output='firmware.bin', length=len(data), completed_bytes=len(data),
                    sha256=sha256(data).hexdigest())
    (output / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    original = tmp_path / 'original.bin'
    original.write_bytes(data)
    return output, original, manifest


def test_every_byte_is_compared_across_chunk_boundaries(tmp_path):
    data = bytes(range(256)) * 9
    output, original, _ = acquisition(tmp_path, data)
    result = verifier.compare(output, original, chunk_size=127)
    assert result['status'] == 'MATCH' and result['byte_for_byte_equal'] is True
    assert result['acquired_bytes'] == result['original_bytes'] == len(data)
    assert result['acquired_sha256'] == result['original_sha256'] == sha256(data).hexdigest()
    assert result['mismatch_count'] == 0 and result['mismatch_sample'] == []


def test_mismatch_sample_is_bounded_but_count_is_exhaustive(tmp_path):
    data = bytes(range(256))
    output, original, _ = acquisition(tmp_path, data)
    original.write_bytes(bytes(value ^ 0xff for value in data))
    result = verifier.compare(output, original, sample_limit=3, chunk_size=17)
    assert result['status'] == 'MISMATCH' and result['byte_for_byte_equal'] is False
    assert result['mismatch_count'] == 256
    assert result['mismatch_sample'] == [dict(offset=i, acquired=i, original=255-i) for i in range(3)]


@pytest.mark.parametrize('original_data,missing_side', [(b'abc', 'original'), (b'abcde12345', 'acquired')])
def test_length_difference_counts_each_missing_byte_position(tmp_path, original_data, missing_side):
    output, original, _ = acquisition(tmp_path, b'abcde')
    original.write_bytes(original_data)
    result = verifier.compare(output, original, chunk_size=3)
    assert result['status'] == 'MISMATCH'
    assert result['mismatch_count'] == abs(5-len(original_data))
    assert [item['offset'] for item in result['mismatch_sample']] == list(range(min(5, len(original_data)), max(5, len(original_data))))
    assert all(item[missing_side] is None for item in result['mismatch_sample'])


def test_zero_sample_limit_still_checks_all_data(tmp_path):
    output, original, _ = acquisition(tmp_path, b'abcdef')
    original.write_bytes(b'xbcxef')
    result = verifier.compare(output, original, sample_limit=0, chunk_size=2)
    assert result['mismatch_count'] == 2 and result['mismatch_sample'] == []


@pytest.mark.parametrize('changed', [dict(complete=False), dict(complete=1), dict(status='acquiring'),
    dict(output='firmware.bin.part'), dict(output='../original.bin'), dict(format='other'),
    dict(length=True), dict(length=0), dict(completed_bytes=3), dict(sha256='bogus')])
def test_incomplete_or_malformed_manifest_cannot_pass(tmp_path, changed):
    output, original, manifest = acquisition(tmp_path, b'data')
    manifest.update(changed)
    (output / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(verifier.VerificationError):
        verifier.compare(output, original)


@pytest.mark.parametrize('replacement', [b'dat', b'data!', b'DATA'])
def test_changed_completed_output_cannot_pass_even_if_original_matches_it(tmp_path, replacement):
    output, original, _ = acquisition(tmp_path, b'data')
    (output / 'firmware.bin').write_bytes(replacement)
    original.write_bytes(replacement)
    with pytest.raises(verifier.VerificationError):
        verifier.compare(output, original)


def test_partial_file_is_never_used_as_completed_firmware(tmp_path):
    output, original, _ = acquisition(tmp_path, b'data')
    (output / 'firmware.bin').rename(output / 'firmware.bin.part')
    with pytest.raises(verifier.VerificationError, match='file size'):
        verifier.compare(output, original)


def test_self_comparison_is_refused(tmp_path):
    output, _, _ = acquisition(tmp_path, b'data')
    with pytest.raises(verifier.VerificationError, match='separate'):
        verifier.compare(output, output / 'firmware.bin')


@pytest.mark.parametrize('original_data,expected_status,expected_exit', [
    (b'data', 'MATCH', 0), (b'DATA', 'MISMATCH', 1)])
def test_cli_writes_json_and_appropriate_exit_code(tmp_path, original_data, expected_status, expected_exit, capsys):
    output, original, _ = acquisition(tmp_path, b'data')
    original.write_bytes(original_data)
    report = tmp_path / 'comparison.json'
    assert verifier.main(['--acquisition', str(output), '--original', str(original),
                          '--report', str(report)]) == expected_exit
    result = json.loads(report.read_text(encoding='utf-8'))
    assert result['status'] == expected_status
    assert json.loads(capsys.readouterr().out) == result


def test_cli_invalid_acquisition_records_failure_not_prefix_match(tmp_path):
    output, original, manifest = acquisition(tmp_path, b'data')
    manifest['complete'] = False
    (output / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    report = tmp_path / 'comparison.json'
    assert verifier.main(['--acquisition', str(output), '--original', str(original),
                          '--report', str(report)]) == 2
    result = json.loads(report.read_text(encoding='utf-8'))
    assert result['status'] == 'INVALID_INPUT' and result['byte_for_byte_equal'] is False


def test_cli_preserves_existing_report(tmp_path):
    output, original, _ = acquisition(tmp_path, b'data')
    report = tmp_path / 'comparison.json'
    report.write_text('User notes', encoding='utf-8')
    with pytest.raises(SystemExit) as raised:
        verifier.main(['--acquisition', str(output), '--original', str(original), '--report', str(report)])
    assert raised.value.code == 2 and report.read_text(encoding='utf-8') == 'User notes'
