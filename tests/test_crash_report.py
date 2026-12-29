"""Verify single-file reports through each machine's ordinary launcher."""

from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from phoneemu import crash_report
from phoneemu.errors import Trap


@pytest.mark.parametrize(('machine_id', 'variable', 'module', 'machine_class'), [
    ('lg-w5200', 'W5200_FIRMWARE', 'w5200.models.lg_w5200.machine', 'LGW5200Machine'),
    ('alcatel-ot715', 'OT715_FIRMWARE', 'ot715.machine', 'OT715Machine'),
    ('alcatel-ot756', 'OT756_FIRMWARE', 'ot756.machine', 'OT756Machine'),
    ('alcatel-ot208', 'OT208_FIRMWARE', 'ot208.machine', 'OT208Machine'),
])
def test_original_firmware_failure_writes_one_report(machine_id, variable, module, machine_class,
                                                     tmp_path, monkeypatch, capsys):
    firmware = os.environ.get(variable)
    if not firmware:
        pytest.skip(f'Set {variable} to the external original image')
    from w5200.cli import main

    reports = tmp_path / 'crashreports'
    monkeypatch.setattr(crash_report, 'report_directory', lambda: reports)
    phone_type = getattr(import_module(module), machine_class)
    run = phone_type.run
    fault_pc = None

    def fail_after_guest_work(machine, *args, **kwargs):
        nonlocal fault_pc
        run(machine, *args, **kwargs)
        fault_pc = machine.cpu.reg(15)
        raise Trap('Deliberate test failure after native work')

    monkeypatch.setattr(phone_type, 'run', fail_after_guest_work)
    assert main(['--machine', machine_id, firmware, '--headless', '--mute', '--max-quanta', '1',
                 '--output', str(tmp_path / 'runtime')]) == 1
    report_file, = reports.iterdir()
    report = json.loads(report_file.read_text(encoding='utf8'))
    assert report_file.suffix == '.json'
    assert str(report_file) in capsys.readouterr().out
    assert report['schema_version'] == 1 and report['machine'] == machine_id
    assert report['phase'] == 'execution'
    assert report['firmware']['sha256'] == sha256(Path(firmware).read_bytes()).hexdigest()
    assert report['guest']['cpu']['pc'] == fault_pc and fault_pc is not None
    assert report['error']['type'] == 'Trap'
    assert report['error']['message'] == 'Deliberate test failure after native work'
    assert report['error']['stack'][-1]['function'] == 'fail_after_guest_work'


def test_report_keeps_bounded_mmio_context_and_excludes_payload_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(crash_report, 'report_directory', lambda: tmp_path)
    trace = SimpleNamespace(recent=[dict(category='mmio', event='access', address=0x20000 + index,
                                         width=2, pc=0x10000, task='native', payload='private data')
                                    for index in range(40)])
    path = crash_report.save_crash_report('lg-w5200', 'test', firmware=tmp_path / 'image.bif', trace=trace)
    text = path.read_text(encoding='utf8')
    report = json.loads(text)
    events = report['guest']['recent_events']
    assert len(events) == 32 and events[0]['address'] == 0x20008
    assert events[-1] == dict(category='mmio', event='access', address=0x20027, width=2,
                              pc=0x10000, task='native')
    assert report['firmware'] == dict(name='image.bif', sha256=None)
    assert 'private data' not in text and str(tmp_path) not in text


def test_report_falls_back_to_user_data_and_handles_unwritable_locations(tmp_path, monkeypatch):
    blocked = tmp_path / 'blocked'
    blocked.touch()
    monkeypatch.setattr(crash_report, 'report_directory', lambda: blocked)
    monkeypatch.setattr(crash_report, 'user_data_root', lambda: tmp_path / 'user-data')
    path = crash_report.save_crash_report('alcatel-ot208', 'startup failure', phase='startup')
    assert path.parent == tmp_path / 'user-data' / 'crashreports'
    assert list(path.parent.iterdir()) == [path]
    monkeypatch.setattr(crash_report, 'user_data_root', lambda: blocked)
    assert crash_report.save_crash_report('alcatel-ot208', 'startup failure') is None
