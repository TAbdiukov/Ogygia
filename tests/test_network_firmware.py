"""Real firmware registration, no RF retries, and original unavailable-call handling."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_original_registration_call_rejection_and_sim_removal(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    output = tmp_path / 'local-network'
    output.mkdir()
    with (output / 'process.txt').open('w', encoding='utf-8') as log:
        completed = subprocess.run([sys.executable, str(ROOT / 'scripts/validate_local_network.py'),
            firmware, '--output', str(output), '--operator-name', 'Local Test'],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=100)
    result = json.loads((output / 'validation.json').read_text(encoding='utf-8'))
    assert completed.returncode == 0, result
    assert result['error'] is None
    assert result['safe_point_sampling']['probes'] > 0, 'Formerly stalled round-quantum path was not exercised'
    assert result['milestones']['sim_ready'] and result['milestones']['nonblank_frame']
    stages = {stage['name'] for stage in result['stages']}
    assert {'registered', 'original_startup_dialog_closed', 'native_network_contexts_restored', 'sim_removed'} <= stages
    assert any(row['command'] == 'ATD123;' and 'NO CARRIER' in row['reply'] for row in result['commands'])
    assert any(row['command'] == 'AT+COPS?' and 'Local Test' in row['reply'] for row in result['commands'])
    assert not result['sim']['firmware_ready'] and not result['network']['registered']
    assert (output / 'registered.png').is_file()
