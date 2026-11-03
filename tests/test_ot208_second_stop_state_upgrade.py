"""Prospective policy selection; no guest execution, history repair or UI."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import upgrade_ot208_second_stop_state as tool


@pytest.fixture(scope='module')
def genuine_inputs():
    firmware, run = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WARM_STATE_RUN')
    if not firmware or not run:
        pytest.skip('external unlocked package and genuine no-SIM/Star archive run are required')
    return Path(firmware), Path(run)


@pytest.mark.parametrize('relative', ['standby.ppst', 'uninterrupted-star/star.ppst'])
def test_genuine_archive_upgrades_without_execution_or_history_changes(genuine_inputs, tmp_path, monkeypatch, relative):
    firmware, run = genuine_inputs
    from ot208.machine import OT208Machine
    def forbidden_run(*args, **kwargs):
        pytest.fail('prospective archive upgrade must never execute firmware')
    monkeypatch.setattr(OT208Machine, 'run', forbidden_run)
    source, target = run / relative, tmp_path / 'approved-second-stop.ppst'
    before = sha256(source.read_bytes()).hexdigest()
    result = tool.upgrade(firmware, source, target)
    assert result['active_profile_roundtrip_verified'] and result['prior_histories_preserved']
    assert result['native_second_requests'] == 0
    assert result['guest_execution'] is result['guest_memory_writes'] is result['reconstructed_request_history'] is False
    assert result['second_wt_stop_policy'] == 'virtual-second-stop'
    assert result['chosen_policy'] == 'second-wt-stop'
    assert result['second_keytone_start_policy'] == 'strict'
    assert result['output_profile']['second_keytone_start_policy'] == 'strict'
    assert sha256(source.read_bytes()).hexdigest() == before == result['input_sha256']
    assert target.is_file() and sha256(target.read_bytes()).hexdigest() == result['output_sha256']


def test_actual_legacy_committed_second_flag_is_refused_without_a_new_output(genuine_inputs, tmp_path):
    firmware, _ = genuine_inputs
    source = os.environ.get('OT208_SECOND_WT_STOP_RUN') or os.environ.get('OT208_SECOND_STOP_SOURCE')
    if not source:
        pytest.skip('genuine legacy second-stop committed archive is required')
    archive, target = Path(source) / 'committed.ppst', tmp_path / 'refused.ppst'
    before = sha256(archive.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match='before the future stop store'):
        tool.upgrade(firmware, archive, target)
    assert not target.exists() and sha256(archive.read_bytes()).hexdigest() == before


@pytest.mark.parametrize('alias', ['input', 'firmware', 'config', 'existing'])
def test_output_aliases_or_existing_targets_are_refused_before_loading(tmp_path, monkeypatch, alias):
    firmware, archive, config, existing = [tmp_path / name for name in ('firmware.bin', 'input.ppst', 'config.toml', 'existing.ppst')]
    for path in (firmware, archive, config, existing):
        path.write_bytes(b'explicit path-only fixture; never loaded as firmware or archive')
    target = {'input': archive, 'firmware': firmware, 'config': config, 'existing': existing}[alias]
    before = {path: path.read_bytes() for path in (firmware, archive, config, existing)}
    with pytest.raises(ValueError, match='protected|never overwritten'):
        tool.upgrade(firmware, archive, target, config=config)
    assert {path: path.read_bytes() for path in before} == before


def test_missing_input_is_refused_without_creating_output(tmp_path):
    firmware = tmp_path / 'firmware.bin'
    firmware.write_bytes(b'path fixture, not firmware')
    with pytest.raises(ValueError, match='must exist'):
        tool.upgrade(firmware, tmp_path / 'missing.ppst', tmp_path / 'output.ppst')
    assert not (tmp_path / 'output.ppst').exists()


@pytest.mark.parametrize('field,value', [('_pre', {'unproved': 'pre-store'}), ('_request', {'unproved': 'request'}),
    ('_invalid', {'reason': 'already invalidated'}), ('_inputs', [{'unproved': 'input'}]), ('_saw_store', True)])
def test_existing_observation_cannot_be_discarded_to_create_fresh_credit(field, value):
    """Explicit host-only malformed fixtures, not runtime or archive evidence."""
    attrs = dict(enabled=False, _pre=None, _request=None, _invalid=None, _clear=None,
        _control_stop=None, _vbi_stop=None, _native_clear=None, _deadline=None, _last_tick=None,
        _saw_store=False, _event=0, _completed=0, _stage=0, _inputs=[], _end_store=False, _native_state2=False)
    attrs[field] = deepcopy(value)
    owner = SimpleNamespace(**attrs)
    machine = SimpleNamespace(virtual_second_wt_stop_service=owner)
    before = deepcopy(owner.__dict__)
    with pytest.raises(ValueError, match='Existing second-stop'):
        tool._require_unobserved(machine)
    assert owner.__dict__ == before


def test_help_does_not_load_or_upgrade_firmware(monkeypatch):
    monkeypatch.setattr(tool, 'upgrade', lambda *args, **kwargs: pytest.fail('help loaded firmware'))
    with pytest.raises(SystemExit) as result:
        tool.main(['--help'])
    assert result.value.code == 0
