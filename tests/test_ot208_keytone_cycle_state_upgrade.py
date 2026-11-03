"""Prospective cycle3 selection; genuine archives and labelled host negatives.

No CPU run, MMIO write, input credit or missing-request reconstruction is used.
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
from ot208.virtual_keytone_cycle import ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC, REQUEST_COMMIT


ROOT = Path(__file__).resolve().parents[1]
EMPTY = ('_idle', '_pre', '_accepted_request', '_request_commit', '_request',
         '_initial_poll', '_sleep_call', '_sleep_return', '_reply', '_invalidated', '_parents', '_frame_hash')
CREDITS = ('issued_test_inputs', 'issued_idle_inputs', 'issued_start_replies',
           'recorded_native_requests', 'initial_authored_polls')


@pytest.fixture(scope='module')
def selected_config(tmp_path_factory):
    text = (ROOT / 'profiles/ot208-unlocked.toml').read_text()
    for name, value in (('second_keytone_start_policy', 'virtual-second-keytone-start'),
                        ('third_wt_stop_policy', 'virtual-third-stop'),
                        ('keytone_cycle_policy', 'virtual-cycle3-start')):
        declaration = name + ' = "' + value + '"'
        if re.search(r'^' + name + r'\s*=', text, re.MULTILINE):
            text = re.sub(r'^' + name + r'\s*=.*$', declaration, text, flags=re.MULTILINE)
        else:
            text = text.rstrip() + '\n' + declaration + '\n'
    path = tmp_path_factory.mktemp('cycle3-selected') / 'selected.toml'
    path.write_text(text)
    return path


@pytest.fixture
def synthetic():
    """Malformed host metadata doubles; not runtime/firmware observations."""
    state = dict.fromkeys(CREDITS, 0)
    owner = SimpleNamespace(enabled=False, cycle_serial=3, _observed_total=None,
                            _queued_zero=None, _queued_ff=None, **dict.fromkeys(EMPTY))
    owner.snapshot = lambda: deepcopy(state)
    def forbidden(*args, **kwargs):
        pytest.fail('refusal unexpectedly reached native context/provenance')
    owner._context = owner._predecessors = owner._history = forbidden
    program = dict(phase='unissued', completed=False,
        captured_native_request=None, captured_am_enqueue=None, captured_am_dequeue=None,
        captured_am_dequeue_store=None, captured_notification=None, predecessor_history_sha256=None,
        source_analog_history_sha256=None, third_stop_history_sha256=None, invalidating_native_observation=None,
        native_am_store_history=[], prefix_stores=[], fir=dict(captured_halfwords=0),
        med=dict(captured_accesses=[]), operation=dict(issued=False))
    words = {ADDRESS: 3}
    machine = SimpleNamespace(virtual_keytone_cycle=owner,
        native_audio_programming_cycle=SimpleNamespace(snapshot=lambda: deepcopy(program)),
        cpu=SimpleNamespace(reg=lambda n: IDLE_PC),
        board=SimpleNamespace(sherif=SimpleNamespace(_words=words, word_known_mask=lambda a: 0xFFFF)),
        virtual_initial_playback_ack=SimpleNamespace(snapshot=lambda: {'issued_test_inputs': 1}),
        virtual_wt_stop_service=SimpleNamespace(snapshot=lambda: {'issued_notifications': 7}),
        virtual_keytone_start=SimpleNamespace(snapshot=lambda: {'issued_test_inputs': 2}),
        virtual_second_wt_stop_service=SimpleNamespace(snapshot=lambda: {'issued_notifications': 7}),
        virtual_second_keytone_start=SimpleNamespace(snapshot=lambda: {'issued_test_inputs': 2}),
        virtual_third_wt_stop_service=SimpleNamespace(enabled=True, snapshot=lambda: {'issued_notifications': 0}),
        keypad=SimpleNamespace(pressed=set(), snapshot=lambda: {'status': 0}), _pending_contact_irq=False)
    memory = {0x12748: b'\x03\0', 0x712C6: bytes.fromhex('ed36ed36'), 0x42E38: b'\0', 0x42E39: b'\0'}
    machine.diagnostic_memory_read = lambda address, size: memory[address]
    return SimpleNamespace(machine=machine, owner=owner, public=state, program=program, words=words, memory=memory)


@pytest.mark.parametrize('field', (*EMPTY, '_pending_analog_ff'))
def test_existing_cycle_stage_or_proof_cannot_be_reinterpreted_as_unobserved(synthetic, field):
    setattr(synthetic.owner, field, {'synthetic': 'existing observation'})
    before = dict(vars(synthetic.owner))
    with pytest.raises(ValueError, match='Existing keytone-cycle3'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)
    assert vars(synthetic.owner) == before


def test_missing_required_history_field_is_not_fresh_none(synthetic):
    del synthetic.owner._request_commit
    with pytest.raises(ValueError, match='Existing keytone-cycle3'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('value', (True, 0, -1, 1.0, '1'))
def test_malformed_pre_idle_cursor_is_not_rebased(synthetic, value):
    synthetic.owner._observed_total = value
    with pytest.raises(ValueError, match='accepted-write observation'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('field,value', (('issued_test_inputs', 1), ('recorded_native_requests', 1),
                                       ('initial_authored_polls', True)))
def test_public_credit_cannot_hide_behind_empty_private_fields(synthetic, field, value):
    synthetic.public[field] = value
    with pytest.raises(ValueError, match='credit must remain unused'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('field,count', (('_queued_zero', 'mcu_zero_requests'), ('_queued_ff', 'mcu_ff_requests')))
def test_late_output_history_is_not_permission_to_reconstruct_a_wait(synthetic, field, count):
    setattr(synthetic.owner, field, lambda: {count: 1, 'captured_request': {'synthetic': True}})
    with pytest.raises(ValueError, match='queued-output history'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('pc', (REQUEST_PC, REQUEST_COMMIT, POLL_PC))
def test_late_pc_after_programming_does_not_bootstrap_idle_history(synthetic, pc):
    synthetic.program.update(phase='complete', completed=True)
    synthetic.machine.cpu.reg = lambda n: pc
    with pytest.raises(ValueError, match='idle precondition'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('word,mask', ((1, 0xFFFF), (3, 1), (3, 0x7FFF)))
def test_retained_request_or_partial_control_word_is_not_a_native_idle_boundary(synthetic, word, mask):
    synthetic.program.update(phase='complete', completed=True)
    synthetic.words[ADDRESS] = word
    synthetic.machine.board.sherif.word_known_mask = lambda a: mask
    with pytest.raises(ValueError, match='idle precondition'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('field,value', (('phase', 'fir'), ('captured_native_request', {'synthetic': True}),
    ('captured_am_enqueue', {'synthetic': True}), ('invalidating_native_observation', {'synthetic': True})))
def test_partial_programming_is_not_an_earlier_released_state(synthetic, field, value):
    synthetic.program[field] = value
    with pytest.raises(ValueError, match='unissued earlier programming'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


@pytest.mark.parametrize('bad', ('held', 'status', 'irq', 'ring'))
def test_earlier_checkpoint_must_have_released_contacts_and_drained_key_delivery(synthetic, bad):
    if bad == 'held': synthetic.machine.keypad.pressed = {7}
    elif bad == 'status': synthetic.machine.keypad.snapshot = lambda: {'status': 1}
    elif bad == 'irq': synthetic.machine._pending_contact_irq = True
    else: synthetic.memory[0x42E39] = b'\1'
    with pytest.raises(ValueError, match='earlier released standby/editor'):
        tool._require_keytone_cycle_unobserved(synthetic.machine)


def test_earlier_guard_does_not_require_third_stop_disabled_or_create_any_history(synthetic):
    synthetic.owner._observed_total = 120
    before = dict(vars(synthetic.owner))
    assert synthetic.machine.virtual_third_wt_stop_service.enabled is True
    tool._require_keytone_cycle_unobserved(synthetic.machine)
    assert vars(synthetic.owner) == before and all(getattr(synthetic.owner, k) is None for k in EMPTY)


def test_parser_names_the_new_target_and_defaults_to_only_second_stop():
    parser = tool.build_parser()
    assert parser.parse_args(['external', '--input', 'before', '--output', 'after']).policy == 'second-wt-stop'
    assert parser.parse_args(['external', '--input', 'before', '--output', 'after', '--policy', 'keytone-cycle3']).policy == 'keytone-cycle3'


def test_genuine_earlier_nosim_selects_cycle3_without_cpu_or_history_reconstruction(selected_config, tmp_path, monkeypatch):
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import load_state, save_state
    from tests.ot208_state_comparison import compare
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_KEYTONE_CYCLE_EARLIER_STATE')
    if not firmware or not archive:
        pytest.skip('external image and genuine earlier second-tone-selected standby archive are required')
    source = Path(archive)
    source_hash = sha256(source.read_bytes()).hexdigest()
    monkeypatch.setattr(OT208Machine, 'run', lambda *a, **k: pytest.fail('upgrade executed guest CPU'))
    # Earlier capability selection is itself explicit and runs no guest code.
    third_active = tmp_path / 'earlier-third-stop-selected.ppst'
    third_report = tool.upgrade(firmware, source, third_active, config=selected_config, policy='third-wt-stop')
    assert third_report['keytone_cycle_policy'] == 'strict'
    selected = load_profile(selected_config)
    strict = replace(selected, keytone_cycle_policy='strict')
    baseline = load_state(OT208Machine(firmware, strict), third_active)
    before = tool._inspection(baseline)
    target = tmp_path / 'future-keytone-cycle3.ppst'
    report = tool.upgrade(firmware, third_active, target, config=selected_config, policy='keytone-cycle3')
    assert report['chosen_policy'] == 'keytone-cycle3' and report['keytone_cycle_policy'] == 'virtual-cycle3-start'
    assert report['native_keytone_cycle_requests'] == 0
    assert report['guest_execution'] is report['guest_memory_writes'] is report['reconstructed_request_history'] is False
    restored = load_state(OT208Machine(firmware, selected), target)
    assert tool._inspection(restored) == before | {'keytone_cycle': before['keytone_cycle'] | {'enabled': True}}
    assert all(getattr(restored.virtual_keytone_cycle, field) is None for field in EMPTY)
    with pytest.raises(ValueError): load_state(OT208Machine(firmware, selected), third_active)
    roundtrip = tmp_path / 'future-keytone-cycle3-roundtrip.ppst'
    save_state(restored, roundtrip)
    clone = load_state(OT208Machine(firmware, selected), roundtrip)
    result = compare(restored, clone)
    assert result['equal'], result['differences']
    assert sha256(source.read_bytes()).hexdigest() == source_hash


def test_genuine_e6_archive_selects_only_future_cycle3_capability(selected_config, tmp_path, monkeypatch):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile, load_profile
    from phoneemu.savestates import load_state
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_KEYTONE_CYCLE_IDLE_STATE')
    if not firmware or not archive:
        pytest.skip('external image and genuine fourth-programming E6 archive are required')
    source = Path(archive)
    diagnostic = __import__('json').loads((source.parent / 'boundary-diagnostic.json').read_text())
    original_hash = sha256(source.read_bytes()).hexdigest()
    assert original_hash == 'ff24be3f14a714096489df8a4741355a23b2f53de6911ff187d56a031c2783f2'
    baseline = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])), source)
    before = tool._inspection(baseline)
    assert baseline.cpu.reg(15) == IDLE_PC and baseline.board.sherif._words[ADDRESS] == 3
    monkeypatch.setattr(OT208Machine, 'run', lambda *a, **k: pytest.fail('upgrade executed guest CPU'))
    target = tmp_path / 'actual-e6-future-cycle3.ppst'
    report = tool.upgrade(firmware, source, target, config=selected_config, policy='keytone-cycle3')
    restored = load_state(OT208Machine(firmware, load_profile(selected_config)), target)
    assert tool._inspection(restored) == before | {'keytone_cycle': before['keytone_cycle'] | {'enabled': True}}
    assert all(getattr(restored.virtual_keytone_cycle, field) is None for field in EMPTY)
    assert report['native_keytone_cycle_requests'] == 0 and restored.board.sherif._words[ADDRESS] == 3
    assert report['guest_execution'] is report['guest_memory_writes'] is report['reconstructed_request_history'] is False
    assert report['active_profile_roundtrip_verified'] and report['prior_histories_preserved']
    assert sha256(source.read_bytes()).hexdigest() == original_hash
