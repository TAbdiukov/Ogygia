"""Prospective third stop selection preserves an actual End pre-store state."""
from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.savestates import load_state
from scripts import upgrade_ot208_second_stop_state as tool


@pytest.fixture(scope='module')
def actual():
    firmware, source = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_THIRD_WT_STOP_STATE')
    if not firmware or not source:
        pytest.skip('external unlocked image and genuine End pre-store archive are required')
    return Path(firmware), Path(source)


def test_normal_archive_upgrade_runs_no_cpu_and_preserves_every_old_history(actual, tmp_path, monkeypatch):
    firmware, source = actual
    active = replace(load_profile('profiles/ot208-unlocked.toml'), keytone_cycle_policy='strict')
    baseline = load_state(OT208Machine(firmware, replace(active, third_wt_stop_policy='strict')), source)
    before = tool._inspection(baseline)
    source_hash = sha256(source.read_bytes()).hexdigest()
    def forbidden(*args, **kwargs):
        pytest.fail('prospective policy selection must not execute the guest')
    monkeypatch.setattr(OT208Machine, 'run', forbidden)
    target = tmp_path/'future-third-stop.ppst'
    report = tool.upgrade(firmware, source, target, policy='third-wt-stop')
    restored = load_state(OT208Machine(firmware, active), target)
    assert tool._inspection(restored) == before | {'third_stop': before['third_stop'] | {'enabled': True}}
    assert report['native_third_requests'] == 0
    assert report['third_wt_stop_policy'] == 'virtual-third-stop'
    assert report['chosen_policy'] == 'third-wt-stop'
    assert report['active_profile_roundtrip_verified'] and report['prior_histories_preserved']
    assert report['guest_execution'] is report['guest_memory_writes'] is report['reconstructed_request_history'] is False
    assert report['input_sha256'] == source_hash == sha256(source.read_bytes()).hexdigest()


@pytest.mark.parametrize('field,value', [('_pre', {}), ('_request', {}), ('_invalid', {}), ('_event', 1)])
def test_third_upgrade_refuses_any_existing_native_or_input_history(actual, field, value):
    firmware, source = actual
    profile = replace(load_profile('profiles/ot208-unlocked.toml'), third_wt_stop_policy='strict',
                      keytone_cycle_policy='strict')
    m = load_state(OT208Machine(firmware, profile), source)
    # Explicit owner corruption fixture, never firmware evidence or live input.
    setattr(m.virtual_third_wt_stop_service, field, value)
    with pytest.raises(ValueError, match='history cannot be upgraded'):
        tool._require_third_stop_unobserved(m)


@pytest.mark.parametrize('variable', ['OT208_SECOND_KEYTONE_ACTIVE_STANDBY', 'OT208_NATIVE_STAR_ONE_STATE'])
def test_earlier_released_genuine_state_can_select_only_future_third_capability(variable, tmp_path, monkeypatch):
    firmware, source = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(variable)
    if not firmware or not source:
        pytest.skip('external unlocked image and genuine earlier complete archive are required')
    profile = replace(load_profile('profiles/ot208-unlocked.toml'), keytone_cycle_policy='strict')
    baseline = load_state(OT208Machine(firmware, replace(profile, third_wt_stop_policy='strict')), source)
    before = tool._inspection(baseline)
    def forbidden(*args, **kwargs):
        pytest.fail('an earlier state may select a future policy without executing its producer')
    monkeypatch.setattr(OT208Machine, 'run', forbidden)
    output = tmp_path/'future-third.ppst'
    report = tool.upgrade(firmware, source, output, policy='third-wt-stop')
    restored = load_state(OT208Machine(firmware, profile), output)
    assert tool._inspection(restored) == before | {'third_stop': before['third_stop'] | {'enabled': True}}
    assert report['native_third_requests'] == 0 and report['prior_histories_preserved']
    assert report['guest_execution'] is report['guest_memory_writes'] is False
