"""Capture output safety and honest unavailable/budget reporting."""
import json

import pytest

from ot756.cli import main, validate_paths
from test_ot756_machine import firmware  # noqa: F401


@pytest.mark.parametrize('protected', ['firmware', 'nvram', 'config', 'host'])
def test_capture_path_cannot_overwrite_a_protected_input(tmp_path, protected):
    output = tmp_path/'run'
    output.mkdir()
    paths = {key:tmp_path/(key+'.input') for key in ('firmware','nvram','config','host')}
    for key,path in paths.items():
        path.write_bytes(key.encode())
    (output/'lcd.png').hardlink_to(paths[protected])
    before = {key:path.read_bytes() for key,path in paths.items()}
    with pytest.raises(ValueError,match='alias'):
        validate_paths(paths['firmware'],output,paths['nvram'],paths['config'],paths['host'],capture=True)
    assert {key:path.read_bytes() for key,path in paths.items()} == before
    assert not (output/'trace.jsonl').exists()


@pytest.mark.parametrize('stale_capture', [False,True])
def test_no_native_gram_content_produces_no_screen_and_preserves_budget_status(firmware, tmp_path, stale_capture):
    output = tmp_path/'run'
    if stale_capture:
        output.mkdir()
        (output/'lcd.png').write_bytes(b'preceding session capture')
    status = main([str(firmware),'--headless','--fresh-nvram','--lcd-capture',
                   '--output',str(output),'--max-quanta','1'])
    assert status == 2 and not (output/'lcd.png').exists()
    summary = json.loads((output/'summary.json').read_text())
    manifest = json.loads((output/'run-manifest.json').read_text())
    assert summary['lcd_capture']['status'] == 'UNAVAILABLE'
    assert summary['lcd_capture']['native_written_pixels'] == 0
    assert summary['lcd_capture']['available'] is False
    assert summary['lcd_capture']['reason']
    assert manifest['exit_status'] == 2 and manifest['status'] == 'BUDGET_EXHAUSTED'
    assert 'lcd.png' not in manifest['evidence_paths']
    assert not summary['milestones'].get('HOME')
