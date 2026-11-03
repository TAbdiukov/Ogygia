"""Prospective second-tone archive selection; no CPU run or history bootstrap.

Positive cases use genuine earlier no-SIM and native E6 complete archives.
Negative unit cases use explicitly synthetic owner metadata, never firmware
observations or reconstructed runtime request history.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from scripts import upgrade_ot208_second_stop_state as tool
from ot208.virtual_second_keytone_start import ADDRESS, IDLE_PC, REQUEST_PC, REQUEST_COMMIT, POLL_PC


ROOT = Path(__file__).resolve().parents[1]
EMPTY_FIELDS = ('_idle', '_pre', '_accepted_request', '_request_commit', '_request',
                '_initial_poll', '_sleep_call', '_sleep_return', '_reply', '_invalidated',
                '_parents', '_frame_hash')
CREDIT_FIELDS = ('issued_test_inputs', 'issued_idle_inputs', 'issued_start_replies',
                 'recorded_native_requests', 'initial_authored_polls')


@pytest.fixture(scope='module')
def selected_config(tmp_path_factory):
    original = ROOT / 'profiles/ot208-unlocked.toml'
    text = original.read_text(encoding='utf8')
    declaration = 'second_keytone_start_policy = "virtual-second-keytone-start"'
    if re.search(r'^second_keytone_start_policy\s*=', text, re.MULTILINE):
        selected = re.sub(r'^second_keytone_start_policy\s*=.*$', declaration, text, flags=re.MULTILINE)
    else:
        selected = text.rstrip() + '\n' + declaration + '\n'
    path = tmp_path_factory.mktemp('second-tone-selection') / 'explicit-selection.toml'
    selected = re.sub(r'^third_wt_stop_policy\s*=.*$', 'third_wt_stop_policy = "strict"', selected, flags=re.MULTILINE)
    selected = re.sub(r'^keytone_cycle_policy\s*=.*$', 'keytone_cycle_policy = "strict"', selected, flags=re.MULTILINE)
    path.write_text(selected, encoding='utf8')
    return path


@pytest.fixture(scope='module')
def actual_inputs():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    standby = os.environ.get('OT208_SECOND_WT_ACTIVE_STANDBY')
    idle = os.environ.get('OT208_SECOND_KEYTONE_START_STATE')
    if not firmware or not standby or not idle:
        pytest.skip('external unlocked image, active-second-stop no-SIM archive and actual E6 archive are required')
    archives = {'no-sim': Path(standby), 'native-idle': Path(idle)}
    assert all(path.is_file() for path in archives.values())
    return Path(firmware), archives


@pytest.mark.parametrize('phase', ['no-sim', 'native-idle'])
def test_genuine_archives_select_future_second_tone_without_guest_execution(
        actual_inputs, selected_config, tmp_path, monkeypatch, phase):
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import load_state
    firmware, archives = actual_inputs
    source, target = archives[phase], tmp_path / 'future-second-tone.ppst'
    original_source_hash = sha256(source.read_bytes()).hexdigest()
    original_config_hash = sha256(selected_config.read_bytes()).hexdigest()

    def forbidden_run(*args, **kwargs):
        pytest.fail('prospective archive selection must not execute firmware')

    monkeypatch.setattr(OT208Machine, 'run', forbidden_run)
    selected = load_profile(selected_config)
    strict = replace(selected, second_keytone_start_policy='strict')
    baseline = load_state(OT208Machine(firmware, strict), source)
    before = tool._inspection(baseline)
    assert baseline.virtual_second_keytone_start.enabled is False
    assert all(getattr(baseline.virtual_second_keytone_start, field) is None for field in EMPTY_FIELDS)
    word = baseline.board.sherif._words[ADDRESS]
    assert word == (1 if phase == 'no-sim' else 3)
    budgets = (baseline.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        baseline.virtual_wt_stop_service.snapshot()['issued_notifications'],
        baseline.virtual_keytone_start.snapshot()['issued_test_inputs'],
        baseline.virtual_second_wt_stop_service.snapshot()['issued_notifications'])
    assert budgets == ((1, 0, 0, 0) if phase == 'no-sim' else (1, 7, 2, 7))
    assert baseline.vbi_third_audio_notification.snapshot()['pending_notification'] is (phase == 'native-idle')

    report = tool.upgrade(firmware, source, target, config=selected_config, policy='second-keytone-start')
    assert report['chosen_policy'] == 'second-keytone-start'
    assert report['second_wt_stop_policy'] == 'virtual-second-stop'
    assert report['second_keytone_start_policy'] == 'virtual-second-keytone-start'
    assert report['guest_execution'] is report['guest_memory_writes'] is report['reconstructed_request_history'] is False
    assert report['active_profile_roundtrip_verified'] and report['prior_histories_preserved']
    assert report['native_second_keytone_requests'] == 0
    assert report['input_sha256'] == original_source_hash == sha256(source.read_bytes()).hexdigest()
    assert original_config_hash == sha256(selected_config.read_bytes()).hexdigest()
    assert report['output_sha256'] == sha256(target.read_bytes()).hexdigest()

    restored = load_state(OT208Machine(firmware, selected), target)
    active = tool._inspection(restored)
    assert active == before | {'second_keytone': before['second_keytone'] | {'enabled': True}}
    assert all(getattr(restored.virtual_second_keytone_start, field) is None for field in EMPTY_FIELDS)
    assert all(restored.virtual_second_keytone_start.snapshot()[field] == 0 for field in CREDIT_FIELDS)
    assert restored.board.sherif._words[ADDRESS] == word
    assert restored.instruction_clock() == baseline.instruction_clock() == report['instruction_clock']
    assert restored.device_clock() == baseline.device_clock() == report['device_clock']
    if phase == 'native-idle':
        assert restored.cpu.reg(15) == IDLE_PC


@pytest.mark.parametrize('phase', ['no-sim', 'native-idle'])
def test_active_profile_cannot_silently_load_old_strict_input_policy(actual_inputs, selected_config, phase):
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import load_state
    firmware, archives = actual_inputs
    with pytest.raises(ValueError):
        load_state(OT208Machine(firmware, load_profile(selected_config)), archives[phase])


@pytest.fixture
def synthetic_machine():
    """Host-only malformed-owner fixture; no native or archive acceptance claim."""
    state = {name: 0 for name in CREDIT_FIELDS}
    attrs = dict.fromkeys(EMPTY_FIELDS)
    owner = SimpleNamespace(enabled=False, _observed_total=None, **attrs)
    owner.snapshot = lambda: deepcopy(state)

    def unexpected(*args, **kwargs):
        pytest.fail('refusal must precede native context or proof callbacks')

    owner._context = owner._predecessors = owner._history = unexpected
    vbi = dict(pending_notification=False, mcu_notification_requests=0, captured_request=None)
    words = {ADDRESS: 3}
    authority = SimpleNamespace(_words=words, word_known_mask=lambda address: 0xFFFF)
    machine = SimpleNamespace(virtual_second_keytone_start=owner,
        vbi_third_audio_notification=SimpleNamespace(snapshot=lambda: deepcopy(vbi)),
        cpu=SimpleNamespace(reg=lambda register: IDLE_PC), board=SimpleNamespace(sherif=authority))
    return SimpleNamespace(machine=machine, owner=owner, public=state, vbi=vbi, authority=authority, words=words)


@pytest.mark.parametrize('field', [*EMPTY_FIELDS, '_pending_analog_ff'])
def test_any_existing_second_tone_stage_or_proof_is_refused_without_repair(synthetic_machine, field):
    f = synthetic_machine
    setattr(f.owner, field, {'synthetic': 'existing observation; never repair'})
    before = dict(f.owner.__dict__)
    with pytest.raises(ValueError, match='Existing second-keytone'):
        tool._require_second_keytone_unobserved(f.machine)
    assert f.owner.__dict__ == before


@pytest.mark.parametrize('value', [True, 0, -1, 1.0, '10'])
def test_malformed_pre_idle_cursor_is_refused_not_rebased(synthetic_machine, value):
    f = synthetic_machine
    f.owner._observed_total = value
    before = dict(f.owner.__dict__)
    with pytest.raises(ValueError, match='accepted-write observation'):
        tool._require_second_keytone_unobserved(f.machine)
    assert f.owner.__dict__ == before


@pytest.mark.parametrize('pc', [REQUEST_PC, REQUEST_COMMIT, POLL_PC])
def test_late_native_request_or_poll_cannot_bootstrap_missing_idle_history(synthetic_machine, pc):
    f = synthetic_machine
    f.vbi.update(pending_notification=True, mcu_notification_requests=1, captured_request={'synthetic': True})
    f.machine.cpu.reg = lambda register: pc
    before = dict(f.owner.__dict__)
    with pytest.raises(ValueError, match='idle precondition'):
        tool._require_second_keytone_unobserved(f.machine)
    assert f.owner.__dict__ == before


@pytest.mark.parametrize('word,mask', [(1, 0xFFFF), (3, 1), (3, 0x7FFF)])
def test_retained_request1_or_partial_control3_cannot_replace_native_idle_authority(synthetic_machine, word, mask):
    f = synthetic_machine
    f.vbi['pending_notification'] = True
    f.words[ADDRESS] = word
    f.authority.word_known_mask = lambda address: mask
    with pytest.raises(ValueError, match='idle precondition'):
        tool._require_second_keytone_unobserved(f.machine)
    assert all(getattr(f.owner, field) is None for field in EMPTY_FIELDS)


@pytest.mark.parametrize('field,value', [('issued_test_inputs', 1), ('recorded_native_requests', 1),
                                       ('initial_authored_polls', True)])
def test_unused_private_fields_cannot_hide_public_input_or_request_credit(synthetic_machine, field, value):
    f = synthetic_machine
    f.public[field] = value
    with pytest.raises(ValueError, match='credit must remain unused'):
        tool._require_second_keytone_unobserved(f.machine)


@pytest.mark.parametrize('changed', [dict(pending_notification=None),
    dict(pending_notification=False, mcu_notification_requests=1),
    dict(pending_notification=False, captured_request={'synthetic': 'missing pending flag'})])
def test_incomplete_third_notification_history_is_refused(synthetic_machine, changed):
    f = synthetic_machine
    f.vbi.update(changed)
    with pytest.raises(ValueError, match='Third-notification history'):
        tool._require_second_keytone_unobserved(f.machine)


def test_legitimate_earlier_cursor_is_preserved_without_creating_input_history(synthetic_machine):
    f = synthetic_machine
    f.owner._observed_total = 100
    before = dict(f.owner.__dict__)
    tool._require_second_keytone_unobserved(f.machine)
    assert f.owner.__dict__ == before
    assert all(getattr(f.owner, field) is None for field in EMPTY_FIELDS)


def test_missing_required_stage_attribute_is_not_treated_as_fresh_history(synthetic_machine):
    f = synthetic_machine
    del f.owner._accepted_request  # Explicit malformed object, not a normal legacy loader.
    before = dict(f.owner.__dict__)
    with pytest.raises(ValueError):
        tool._require_second_keytone_unobserved(f.machine)
    assert f.owner.__dict__ == before
