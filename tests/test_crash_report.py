"""Verify single-file reports through each machine's ordinary launcher."""

from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from unicorn import UC_MEM_READ_UNMAPPED

from phoneemu import build_identity, crash_report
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
        machine.invalid(machine.uc, UC_MEM_READ_UNMAPPED, 0xDEAD1000, 2, 0, None)
        try:
            raise ValueError('Original test failure')
        except ValueError as error:
            raise Trap('Deliberate test failure after native work') from error

    monkeypatch.setattr(phone_type, 'run', fail_after_guest_work)
    assert main(['--machine', machine_id, firmware, '--headless', '--mute', '--max-quanta', '1',
                 '--output', str(tmp_path / 'runtime')]) == 1
    report_file, = reports.iterdir()
    contents = report_file.read_bytes()
    report = json.loads(contents)
    assert report_file.suffix == '.json'
    assert b'\n\t"schema_version":1,\n' in contents and b'\r\n' not in contents
    assert len(contents) < len((json.dumps(report, indent=2) + '\n').encode('utf8'))
    assert str(report_file) in capsys.readouterr().out
    assert report['schema_version'] == 1 and report['machine'] == machine_id
    assert report['phase'] == 'execution'
    assert report['firmware']['sha256'] == sha256(Path(firmware).read_bytes()).hexdigest()
    assert report['launch']['headless'] and report['launch']['max_quanta'] == 1
    assert report['guest']['cpu']['pc'] == fault_pc and fault_pc is not None
    assert report['guest']['runtime']['cpu_model'] in ('TI925T', 'ARM926')
    event = report['guest']['recent_events'][-1]
    assert (event['access'], event['address'], event['width'], event['pc']) == (
        UC_MEM_READ_UNMAPPED, 0xDEAD1000, 2, fault_pc)
    assert report['error']['type'] == 'Trap'
    assert report['error']['message'] == 'Deliberate test failure after native work'
    assert report['error']['stack'][-1]['function'] == 'fail_after_guest_work'
    assert report['error']['stack'][-1]['module'] == __name__
    assert report['error']['causes'][0]['message'] == 'Original test failure'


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


def test_report_keeps_cpu_and_trace_when_bus_history_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(crash_report, 'report_directory', lambda: tmp_path)

    class Board:
        @property
        def transactions(self):
            raise ValueError('Unavailable bus history')

    machine = SimpleNamespace(cpu=SimpleNamespace(snapshot=lambda: dict(registers=list(range(16)), cpsr=32)),
                              board=Board(), trace=SimpleNamespace(recent=[dict(category='cpu', event='invalid')]))
    path = crash_report.save_crash_report('alcatel-ot756', 'test', machine=machine)
    guest = json.loads(path.read_text(encoding='utf8'))['guest']
    assert guest['cpu']['pc'] == 15
    assert guest['unavailable'] == {'recent_mmio': 'ValueError'}
    assert guest['recent_events'] == [dict(category='cpu', event='invalid')]


def test_packaged_identity_records_source_revision_and_actual_executable_hash(tmp_path, monkeypatch):
    binary = tmp_path / 'ogygia-release.exe'
    binary.write_bytes(b'example executable')
    monkeypatch.setattr(sys, 'executable', str(binary))
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    (tmp_path / 'build-source.json').write_text(json.dumps(dict(source_revision='1' * 40, source_dirty=False,
                                                              extra='private data')), encoding='utf8')
    assert build_identity.build_identity() == dict(executable=binary.name, source_revision='1' * 40,
                                                   source_dirty=False,
                                                   executable_sha256=sha256(binary.read_bytes()).hexdigest())
