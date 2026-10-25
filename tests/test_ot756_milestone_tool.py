"""Report classification and protected paths; fake reports are not boot evidence."""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tool(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'validate_ot756_milestones.py'
    spec = importlib.util.spec_from_file_location('ot756_report_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    firmware = tmp_path / 'external.bin'
    firmware.write_bytes(b'classifier fixture, not executable')
    monkeypatch.setattr(module, 'load_ot756', lambda path: SimpleNamespace(path=firmware))
    return module, firmware


@pytest.mark.parametrize('boundary,expected', [('POWER_OFF', 1), ('STARTUP_ADMISSION', 0)])
def test_admission_report_requires_its_own_boundary_and_forwards_profile(tool, tmp_path, monkeypatch,
                                                                      boundary, expected):
    module, firmware = tool
    profile = tmp_path / 'inputs.json'
    profile.write_text('{}')
    output = tmp_path / 'run'
    calls = []
    def launch(arguments, *, diagnostic_profile):
        assert diagnostic_profile is True
        calls.append(arguments)
        output.mkdir()
        (output / 'summary.json').write_text(json.dumps(dict(result=boundary,
            milestones={'RUNTIME_RELOCATION': True, boundary: True})))
        return 0
    monkeypatch.setattr(module, 'launch', launch)
    assert module.main([str(firmware), '--scenario', 'startup-admission', '--config', str(profile),
                        '--output', str(output)]) == expected
    report = json.loads((output / 'milestone-report.json').read_text())
    assert report['status'] == ('PASS' if expected == 0 else 'FAIL')
    assert report['requested_stop'] == 'STARTUP_ADMISSION'
    assert 'no Home' in report['scope']
    assert calls[0][-2:] == ['--config', str(profile)]


def test_report_cannot_overwrite_a_configuration_hardlink(tool, tmp_path, monkeypatch):
    module, firmware = tool
    profile = tmp_path / 'inputs.json'
    profile.write_bytes(b'{"hold_startup_contact":true}')
    output = tmp_path / 'run'
    output.mkdir()
    os.link(profile, output / 'milestone-report.json')
    monkeypatch.setattr(module, 'launch', lambda args, *, diagnostic_profile:
                        pytest.fail('must reject before launch'))
    with pytest.raises(SystemExit) as error:
        module.main([str(firmware), '--scenario', 'game', '--config', str(profile), '--output', str(output)])
    assert error.value.code == 1
    assert profile.read_bytes() == b'{"hold_startup_contact":true}'


def test_unchanged_old_summary_cannot_supply_a_current_pass(tool, tmp_path, monkeypatch):
    module, firmware = tool
    output = tmp_path / 'run'
    output.mkdir()
    (output / 'summary.json').write_text(json.dumps(dict(result='RUNTIME_RELOCATION',
        milestones={'RUNTIME_RELOCATION': True})))
    def launch(arguments, *, diagnostic_profile):
        assert diagnostic_profile is True
        return 0
    monkeypatch.setattr(module, 'launch', launch)
    assert module.main([str(firmware), '--output', str(output)]) == 1
    report = json.loads((output / 'milestone-report.json').read_text())
    assert report['status'] == 'FAIL' and report['observed'] == {}


def test_interrupted_home_attempt_retains_stop_status_and_exit_code(tool, tmp_path, monkeypatch):
    module, firmware = tool
    output = tmp_path / 'run'
    def launch(arguments, *, diagnostic_profile):
        assert diagnostic_profile is True
        return 130
    monkeypatch.setattr(module, 'launch', launch)
    assert module.main([str(firmware), '--scenario', 'cold-home', '--output', str(output)]) == 130
    report = json.loads((output / 'milestone-report.json').read_text())
    assert report['status'] == 'STOPPED' and report['exit_status'] == 130
    assert report['blocked_milestone'] == 'M4'


@pytest.mark.parametrize('captured', [False,True])
def test_lcd_startup_report_requires_native_boundary_and_capture(tool,tmp_path,monkeypatch,captured):
    module,firmware = tool
    output = tmp_path/'run'
    def launch(arguments, *, diagnostic_profile):
        assert diagnostic_profile is True
        assert arguments[arguments.index('--stop-at')+1] == 'LCD_STARTUP_FRAME'
        assert '--lcd-capture' in arguments
        output.mkdir()
        (output/'summary.json').write_text(json.dumps(dict(result='LCD_STARTUP_FRAME',
            milestones={'LCD_STARTUP_FRAME':True},
            lcd_capture={'status':'CAPTURED' if captured else 'UNAVAILABLE'})))
        return 0
    monkeypatch.setattr(module,'launch',launch)
    assert module.main([str(firmware),'--scenario','lcd-startup','--output',str(output)]) == (0 if captured else 1)
    report = json.loads((output/'milestone-report.json').read_text())
    assert report['status'] == ('PASS' if captured else 'FAIL')
    assert 'no Home' in report['scope']
