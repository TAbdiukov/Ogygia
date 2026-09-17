"""External original firmware exercises the entire SDL text/editor route."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest


def test_original_sms_editor_receives_sdl_W_and_unicode(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    root = Path(__file__).resolve().parents[1]
    with (tmp_path/'process.txt').open('w', encoding='utf-8') as log:
        result = subprocess.run([sys.executable, str(root/'scripts/validate_text_input.py'),
            firmware, '--output', str(tmp_path)], cwd=root, stdout=log,
            stderr=subprocess.STDOUT, timeout=75)
    report = json.loads((tmp_path/'validation.json').read_text(encoding='utf-8'))
    assert result.returncode == 0, report
    assert report['error'] is None
    assert report['reason'] == 'original_editor_text_completed'
    assert report['original_frame_changed']
    assert report['text_input']['counts']['completed'] == len(report['text'])
    assert report['text_input']['pending'] == [] and report['text_input']['active'] is None
    assert report['callbacks']['completed_key_callbacks'] == 6
    assert report['idle_ready'] is not None
    assert [step['name'] for step in report['steps']] == ['menu', 'messages', 'write']
    assert [step['menu_after']['count'] for step in report['steps'][:2]] == [8, 9]
    assert report['editor_ready']['flushed_frame'] > report['editor_ready']['frame_before']
    assert report['pending'] is None
    assert (tmp_path/'W.png').is_file()
