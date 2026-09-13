"""Original ringtone UI cleanup and its disabled-policy control."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_original_ringtone_empty_back_reopen_and_strict_control(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    deadline = time.monotonic()+80
    def run(name, *extra):
        output = tmp_path/name
        output.mkdir()
        with (output/'process.txt').open('w', encoding='utf-8') as log:
            completed = subprocess.run([sys.executable, str(ROOT/'scripts/validate_ringtone_ui.py'),
                firmware, '--output', str(output), *extra], cwd=ROOT, stdout=log,
                stderr=subprocess.STDOUT, timeout=max(1, deadline-time.monotonic()))
        result = json.loads((output/'validation.json').read_text(encoding='utf-8'))
        assert completed.returncode == 0, result
        return result
    repaired = run('repaired')
    assert repaired['reason'] == 'ringtone_sequence_completed' and repaired['error'] is None
    assert repaired['tolerated_count'] >= 2
    assert repaired['cleanup']['completed'] >= repaired['tolerated_count']
    assert repaired['callbacks']['completed_key_callbacks'] == 2*repaired['expected_steps']
    assert all(step['changed'] for step in repaired['steps'])
    assert not repaired['audio']['errors']
    assert repaired['milestones']['frame_after_key']
    assert (tmp_path/'repaired'/'04-ringtone_4.png').is_file()
    assert (tmp_path/'repaired'/'07-ringtone_reopen.png').is_file()
    strict = run('strict', '--strict')
    assert strict['reason'] == 'strict_ringtone_diagnostic_confirmed'
    assert strict['error'] is not None and strict['tolerated_count'] == 0
    assert strict['pending']['name'] == 'ringtone_4'
    assert strict['cpu']['registers'][15] == 0x011D4168
