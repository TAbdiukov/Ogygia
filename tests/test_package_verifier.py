"""Package feature checks reject host substitutes and inconsistent output artifacts."""
import importlib.util
import json
from pathlib import Path
import wave
import pytest

spec = importlib.util.spec_from_file_location('verify_packages', Path(__file__).resolve().parents[1] / 'scripts/verify_packages.py')
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


def at_fixture(output):
    output.mkdir()
    summary = {'result': 'budget_exhausted', 'at': {'completed': 5, 'active': None,
        'waiting': None, 'queued': [], 'session_open': True}}
    replies = ['\r\nOK\r\n', '\r\nLG Electronics Inc.\r\nLG-G5200 GSM Mobile Station\r\nOK\r\n',
               '\r\n+CSQ: 0,0\r\nOK\r\n', '\r\n+COPS: 0\r\nOK\r\n', '\r\nERROR\r\n']
    rows = []
    for index, (command, reply) in enumerate(zip(verifier.AT_COMMANDS, replies), 1):
        rows.append(dict(origin='host', direction='queued', text=command, command_id=index))
        rows.append(dict(origin='firmware', direction='tx', text=reply,
                         raw_hex=reply.encode().hex(), command_id=index))
    (output / 'summary.json').write_text(json.dumps(summary))
    (output / 'at-transcript.jsonl').write_text('\n'.join(json.dumps(row) for row in rows))
    return rows


def test_at_verification_requires_firmware_tx_and_rejects_blanket_success(tmp_path):
    output = tmp_path / 'at'
    rows = at_fixture(output)
    assert verifier.verify_at_artifacts(output)['passed']
    rows[-1].update(text='\r\nOK\r\n', raw_hex=b'\r\nOK\r\n'.hex())
    (output / 'at-transcript.jsonl').write_text('\n'.join(json.dumps(row) for row in rows))
    report = verifier.verify_at_artifacts(output)
    assert not report['passed']
    assert 'Unknown AT command incorrectly received OK' in report['errors']
    rows[-1].update(origin='emulator', text='\r\nERROR\r\n', raw_hex=b'\r\nERROR\r\n'.hex())
    (output / 'at-transcript.jsonl').write_text('\n'.join(json.dumps(row) for row in rows))
    assert not verifier.verify_at_artifacts(output)['passed']


def test_at_verification_rejects_changed_bytes_and_timeouts(tmp_path):
    output = tmp_path / 'at'
    rows = at_fixture(output)
    rows[1]['raw_hex'] = b'\r\nERROR\r\n'.hex()
    rows.append(dict(origin='emulator', direction='timeout', text='No response'))
    (output / 'at-transcript.jsonl').write_text('\n'.join(json.dumps(row) for row in rows))
    report = verifier.verify_at_artifacts(output)
    assert not report['passed']
    assert any('raw bytes' in error for error in report['errors'])
    assert any('timeout' in error for error in report['errors'])


def test_at_missing_artifacts_fail_as_report(tmp_path):
    assert not verifier.verify_at_artifacts(tmp_path / 'missing')['passed']


def test_audio_verification_matches_wav_and_both_origins(tmp_path):
    summary = {'audio': {'counts': {'smaf_waves': 1, 'host_keyclick': 1}, 'frames_written': 4, 'sample_rate': 22050}}
    with wave.open(str(tmp_path / 'audio.wav'), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(22050)
        output.writeframes(b'\x01\x00' * 4)
    assert verifier.verify_audio_artifacts(summary, tmp_path)['passed']
    summary['audio']['frames_written'] = 5
    assert not verifier.verify_audio_artifacts(summary, tmp_path)['passed']
    summary['audio']['frames_written'] = 4
    summary['audio']['counts']['smaf_waves'] = 0
    assert not verifier.verify_audio_artifacts(summary, tmp_path)['passed']


def test_runtime_diagnostics_are_distinct_from_bundled_assets(tmp_path):
    for relative in ['at-transcript.jsonl', 'audio.wav', 'audio-summary.json',
                     'audio-startup.wav', 'artifacts/a/frame.png', 'phone.nv']:
        assert verifier.is_runtime_diagnostic(tmp_path / relative, tmp_path)
    assert not verifier.is_runtime_diagnostic(tmp_path / '_internal/pygame/examples/data/car_door.wav', tmp_path)
    assert not verifier.is_runtime_diagnostic(tmp_path / 'examples/at-basic.txt', tmp_path)

@pytest.mark.parametrize('variation', ['local_absent', 'missing_state', 'disabled', 'registered', 'inserted', 'ready'])
def test_empty_operator_reply_requires_explicit_absent_sim_local_state(tmp_path, variation):
    output = tmp_path / 'at'
    rows = at_fixture(output)
    summary = json.loads((output / 'summary.json').read_text())
    if variation != 'missing_state':
        summary.update(network={'enabled': variation != 'disabled', 'registered': variation == 'registered'},
                       sim={'firmware_ready': variation == 'ready', 'card': {'inserted': variation == 'inserted'}})
    (output / 'summary.json').write_text(json.dumps(summary))
    reply = '\r\n+COPS: 0,0,""\r\nOK\r\n'
    rows[7].update(text=reply, raw_hex=reply.encode().hex())
    (output / 'at-transcript.jsonl').write_text('\n'.join(json.dumps(row) for row in rows))
    assert verifier.verify_at_artifacts(output)['passed'] == (variation == 'local_absent')
