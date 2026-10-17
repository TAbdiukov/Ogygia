"""One bounded external-firmware Composer/UI/audio lifecycle regression."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def assert_freed(state):
    assert state['media_handle'] == state['sequence_handle'] == 0
    assert state['sequence_media_pointer'] == state['sequence_context_pointer'] == 0
    # Original free preserves idle state 1 after natural rewind, or 0 after Stop.
    assert state['sequence_state'] in ('0000', '0100')


def test_original_composer_preview_stop_repeat_and_native_cleanup(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    output = tmp_path / 'composer'
    output.mkdir()
    process_log = output / 'process.txt'
    with process_log.open('w', encoding='utf-8') as log:
        # Finite guest work determines failure even on a busy test host. The
        # outer deadline only lets the separate child watchdog finalize its
        # diagnostics; it cannot admit an incomplete native route.
        process = subprocess.run([
            sys.executable, str(ROOT / 'scripts/validate_composer_ui.py'), firmware,
            '--output', str(output), '--preview', '--stop-first', '--loop-audition',
            '--listen-count', '2', '--deterministic', '--max-quanta', '20000',
            '--watchdog-seconds', '1800',
        ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=1830)
    report = output / 'validation.json'
    assert report.is_file(), process_log.read_text(encoding='utf-8')[-5000:]
    result = json.loads(report.read_text(encoding='utf-8'))
    assert process.returncode == 0, result
    assert result['reason'] == 'composer_sequence_completed' and result['error'] is None
    assert result['timing'] == dict(mode='deterministic', pacing_unit='virtual_ticks',
                                    tick_hz='650/3', quanta_per_tick=1, max_quanta=20000,
                                    host_watchdog_seconds=1800, key_hold=22, route_dwell=325,
                                    budget_exhaustion=None)
    assert 0 < result['quanta'] <= result['timing']['max_quanta']
    snapshot = json.loads((output / 'snapshot.json').read_text(encoding='utf-8'))
    assert snapshot['timing'] == dict(mode='deterministic', host_clock=None)
    assert snapshot['config']['timer']['quanta_per_tick'] == 1
    assert len(result['steps']) == result['expected_steps'] == 12
    assert result['callbacks']['completed_key_callbacks'] == 24
    assert [playback['kind'] for playback in result['playbacks']] == ['preview', 'listen', 'listen', 'listen']
    assert [playback['ending'] for playback in result['playbacks']] == ['completed', 'stopped', 'completed', 'completed']
    for playback in result['playbacks']:
        assert playback['asset']['repeat'] == 1
        assert playback['pcm']['source'] == 'firmware_score'
        if playback['ending'] == 'completed':
            assert playback['completion']['reason'] == 2
        else:
            assert playback['completion'] is None
            assert playback['native_stop']['tick'] < playback['started']['deadline_tick']
        assert_freed(playback['cleanup'])
    assert result['playbacks'][0]['asset']['score']['notes'][0]['pitch'] == 60
    assert all(playback['asset']['format_id'] == 3 for playback in result['playbacks'][1:])
    assert len({playback['asset']['sha256'] for playback in result['playbacks'][1:]}) == 1
    loop = result['loop_audition']
    assert [row['repeat'] for row in loop['starts']] == [0, 0]
    assert loop['starts'][1]['tick'] >= loop['starts'][0]['deadline_tick']
    assert loop['completion_returned']['result'] == 0
    assert result['score_device']['counts']['completion_returned'] >= 4
    assert not result['score_device']['counts'].get('contract_rejected', 0)
    assert result['score_device']['playing'] is None and result['score_device']['active'] is None
    assert_freed(result['cleanup'])
    assert result['source_nvram_preserved']
    assert len(result['wav_segments']) == 4
    assert all(segment['frames'] > 0 and 0 < segment['peak'] < 32767 for segment in result['wav_segments'])
    assert result['audio']['counts']['firmware_score'] >= 6
    assert result['audio']['counts'].get('host_keyclick', 0) == 0
    assert not result['audio']['errors']
    assert (output / 'final.raw').stat().st_size == 4096
    assert (output / 'final.png').is_file()
