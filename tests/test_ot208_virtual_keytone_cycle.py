"""Finite cycle3 protocol tests; synthetic metadata doubles are explicit.

These early tests do not claim actual cycle3 E6 arrival. The protocol double
bypasses task/provenance predicates solely to exercise pre/store/commit/wait
ordering, continuity and finite credit. Production guards remain strict.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked
from ot208.virtual_keytone_cycle import VirtualKeytoneCycle
from ot208.virtual_keytone_start import (
    VirtualKeytoneStart, ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC, SLEEP_CALL,
    SLEEP_RETURN, FRAME_SP, KERNEL_CLOCK, SETUP_WRITES)
from ot208.virtual_second_keytone_start import REQUEST_COMMIT
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external OT208_UNLOCKED_FIRMWARE is required')
    return load_unlocked(path)[0].data


class SyntheticProtocolMetadata(VirtualKeytoneCycle):
    """Unit-only test double, never used by Machine or a firmware launcher."""
    def _context(self, pc, sp, *, phase):
        assert self._regs(15) == pc and sp == self._regs(13) == FRAME_SP
        return 'a'*64

    def _predecessors(self, *, after_request=False):
        return 'b'*64

    def _history(self, expected_word):
        return VirtualKeytoneStart._history(self, expected_word)


@pytest.fixture
def f(image):
    c = SimpleNamespace(regs=[0]*16, word=3, mask=0xFFFF, tick=1000, kernel=100,
        program=dict(cycle_serial=4, phase='complete', completed=True),
        state=dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            counts=dict(writes=100), recent=[dict(operation='write', address=a, width=2, pc=p)
                                           for a, p in SETUP_WRITES]))
    c.regs[13], c.regs[15] = FRAME_SP, IDLE_PC
    def read(address, size):
        if (address, size) == (KERNEL_CLOCK, 4): return struct.pack('<I', c.kernel)
        raise AssertionError('synthetic protocol double unexpectedly read guest state')
    c.args = dict(memory_read=read, registers=lambda n: c.regs[n], authored_word=lambda: (c.word, c.mask),
        sherif_snapshot=lambda: c.state, sherif_write_count=lambda: c.state['counts']['writes'],
        programming_snapshot=lambda: c.program, shutdown_snapshot=lambda: {}, analog_power_snapshot=lambda: {},
        stop_snapshot=lambda: {}, prior_stop_snapshots=(lambda: {}, lambda: {}),
        prior_start_snapshots=(lambda: {}, lambda: {}), initial_ack_snapshot=lambda: {},
        afe_start_snapshot=lambda: {}, device_clock=lambda: c.tick)
    c.owner = SyntheticProtocolMetadata(image, **c.args)
    c.image = image
    return c


def idle(f):
    f.owner.enabled = True
    assert f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) == 0


def pre(f):
    f.regs[0], f.regs[15], f.tick = 1, REQUEST_PC, 1001
    assert f.owner.observe_native_instruction(REQUEST_PC)


def store(f):
    assert f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    f.word, f.state['counts']['writes'] = 1, 101
    f.state['recent'].append(dict(operation='write', address=ADDRESS, width=2, pc=REQUEST_PC))
    assert f.owner.observe_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)


def commit(f):
    f.regs[15], f.tick = REQUEST_COMMIT, 1002
    assert f.owner.observe_native_instruction(REQUEST_COMMIT)


def first_poll(f):
    f.regs[0], f.regs[15], f.tick = 0x58000400, POLL_PC, 1003
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 1


def sleep_call(f):
    f.regs[0], f.regs[15], f.tick = 2, SLEEP_CALL, 1004
    f.owner.observe_native_instruction(SLEEP_CALL)


def test_real_default_disabled_cycle_creates_no_data_or_input_credit(f):
    owner = VirtualKeytoneCycle(f.image, **f.args)
    before = owner.snapshot()
    assert owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert not owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert owner.observe_native_instruction(REQUEST_PC) is False
    assert owner.snapshot() == before and f.word == 3
    f.program['completed'] = False
    owner.enabled = True
    assert owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert owner.snapshot()['issued_test_inputs'] == 0


def test_synthetic_metadata_protocol_preserves_actual_store_before_commit_and_finite_wait_order(f):
    idle(f)
    assert f.word == 3 and f.owner.snapshot()['issued_test_inputs'] == 1
    pre(f)
    before = f.owner.snapshot()
    assert f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert f.owner.snapshot() == before  # Read-only permission does not observe a store.
    store(f)
    assert f.owner._request is None and f.owner._request_commit is None
    assert f.owner._accepted_request['source'] == 'continuously-observed-keytone-cycle-store'
    assert f.owner._accepted_request['cycle_serial'] == 3
    commit(f)
    assert f.owner._request == f.owner._accepted_request
    first_poll(f)
    sleep_call(f)
    f.regs[15], f.tick, f.kernel = SLEEP_RETURN, 2000, 102
    f.owner.observe_native_instruction(SLEEP_RETURN)
    f.regs[0], f.regs[5], f.regs[15], f.tick = 0x58000400, 1, POLL_PC, 2001
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.word == 1 and f.owner.snapshot()['issued_test_inputs'] == 2
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('stage', ('missing_pre', 'missing_store', 'missing_commit', 'missing_poll', 'missing_wait'))
def test_synthetic_metadata_cannot_reconstruct_a_missing_native_stage(f, stage):
    idle(f)
    if stage == 'missing_pre':
        f.regs[15] = REQUEST_PC
        with pytest.raises(Trap): f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    elif stage == 'missing_store':
        pre(f)
        f.regs[15] = REQUEST_COMMIT
        with pytest.raises(Trap): f.owner.observe_native_instruction(REQUEST_COMMIT)
    else:
        pre(f); store(f)
        if stage == 'missing_commit':
            f.regs[15] = POLL_PC
            with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
        else:
            commit(f)
            if stage == 'missing_poll':
                f.regs[15] = SLEEP_CALL
                with pytest.raises(Trap): f.owner.observe_native_instruction(SLEEP_CALL)
            else:
                first_poll(f)
                with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('kernel', (99, 100, 101))
def test_synthetic_first_wait_requires_the_actual_two_kernel_ticks(f, kernel):
    idle(f); pre(f); store(f); commit(f); first_poll(f); sleep_call(f)
    f.regs[15], f.tick, f.kernel = SLEEP_RETURN, 2000, kernel
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_native_instruction(SLEEP_RETURN)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('cursor', (True, 0, -1, 100.0, None))
def test_untyped_or_invalid_accepted_write_cursor_never_falls_back(f, cursor):
    f.state['counts']['writes'] = cursor
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_native_request(0x58000440, 2, 1, pc=0, sp=FRAME_SP)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('cursor', (100, 102))
def test_gap_or_replay_after_idle_permanently_invalidates_without_new_reply(f, cursor):
    idle(f)
    f.state['counts']['writes'] = cursor
    with pytest.raises(Trap): f.owner.observe_native_request(0x58000440, 2, 1, pc=0, sp=FRAME_SP)
    assert f.owner.snapshot()['invalidating_native_write'] is not None
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_same_control_rewrite_retires_the_observed_token_instead_of_reusing_it(f):
    idle(f); pre(f); store(f); commit(f)
    f.state['counts']['writes'] = 102
    assert not f.owner.observe_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['invalidating_native_write'] == dict(address=ADDRESS, width=2, value=1, pc=REQUEST_PC)
    assert f.owner.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('serial', (True, 0, 2, 4, None, 3.0))
def test_untyped_or_future_cycle_is_not_an_input_permission(f, serial):
    with pytest.raises(ValueError): VirtualKeytoneCycle(f.image, cycle_serial=serial, **f.args)


@pytest.mark.parametrize('field,value', (('prior_stop_snapshots', (lambda: {},)),
    ('prior_start_snapshots', []), ('programming_snapshot', None), ('shutdown_snapshot', None),
    ('sherif_write_count', 1), ('queued_zero_snapshot', 1), ('queued_ff_snapshot', 1)))
def test_required_and_optional_callbacks_are_validated_without_side_effects(f, field, value):
    before = f.owner.snapshot()
    with pytest.raises(ValueError): VirtualKeytoneCycle(f.image, **dict(f.args, **{field: value}))
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('key,value', (('cycle_serial', True), ('cycle_serial', 5),
    ('phase', 'prefix'), ('completed', 1), ('completed', False)))
def test_real_readiness_does_not_treat_near_matches_as_completed_programming(f, key, value):
    owner = VirtualKeytoneCycle(f.image, **f.args, enabled=True)
    f.program[key] = value
    assert owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert owner.snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('kind', ('zero', 'ff'))
def test_empty_or_unproved_queued_output_callback_cannot_authorize_a_later_phase(f, kind):
    owner = VirtualKeytoneCycle(f.image, **f.args)
    setattr(owner, '_queued_' + kind, lambda: {})
    with pytest.raises(Trap): owner._register_queue('reply')
    assert owner.snapshot()['issued_test_inputs'] == 0


@pytest.fixture(scope='module')
def actual_idle():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_CYCLE_IDLE_STATE')
    if not firmware or not archive:
        pytest.skip('external image and genuine fourth-programming E6 archive are required')
    archive = Path(archive)
    diagnostic = json.loads((archive.parent / 'boundary-diagnostic.json').read_text())
    manifest = json.loads((archive.parent / 'execution-source-manifest.json').read_text())
    assert manifest['source_changes'] == []
    assert sha256(archive.read_bytes()).hexdigest() == 'ff24be3f14a714096489df8a4741355a23b2f53de6911ff187d56a031c2783f2'
    assert diagnostic['instruction_admissions'] == 199060484 and diagnostic['device_clock_ticks'] == 366031099
    assert diagnostic['registers']['registers'][15] == IDLE_PC
    return Path(firmware), archive, diagnostic


def restored_idle(actual_idle):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    firmware, archive, d = actual_idle
    return load_state(OT208Machine(firmware, OT208Profile(**d['settings'])), archive)


def test_genuine_idle_context_and_all_provenance_are_verified_without_input_or_state_changes(actual_idle):
    from tests.ot208_state_comparison import compare, fingerprint
    m = restored_idle(actual_idle)
    owner = m.virtual_keytone_cycle
    before = fingerprint(m)
    assert owner.enabled is False and owner._ready()
    assert owner._context(IDLE_PC, FRAME_SP, phase='idle')
    assert owner._predecessors()
    total, recent = owner._history(3)
    assert total == 55698 and len(recent) >= 13
    assert owner.snapshot()['issued_test_inputs'] == 0
    result = compare(before, m)
    assert result['equal'], result['differences']


def test_genuine_machine_idle0_actual_request1_commit_and_first_sleep_call(actual_idle):
    from unicorn import UC_HOOK_CODE
    m = restored_idle(actual_idle)
    owner = m.virtual_keytone_cycle
    # Explicit isolated candidate selection; external archive/TOML stay strict.
    m.profile = replace(m.profile, keytone_cycle_policy='virtual-cycle3-start')
    owner.enabled = True
    old_histories = (m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        m.virtual_wt_stop_service.snapshot()['issued_notifications'],
        m.virtual_keytone_start.snapshot()['issued_test_inputs'],
        m.virtual_second_wt_stop_service.snapshot()['issued_notifications'],
        m.virtual_second_keytone_start.snapshot()['issued_test_inputs'],
        m.virtual_third_wt_stop_service.snapshot()['issued_notifications'])
    preflights = []
    original_preflight = owner.preflight_native_request
    def checked_preflight(*args, **kwargs):
        before = owner.snapshot(), m.board.sherif.snapshot(), m.cpu.snapshot()
        value = original_preflight(*args, **kwargs)
        assert (owner.snapshot(), m.board.sherif.snapshot(), m.cpu.snapshot()) == before
        preflights.append(value)
        return value
    owner.preflight_native_request = checked_preflight
    def stop(uc, pc, width, user):
        if pc == SLEEP_CALL and not (m.pending is not None and m.pending[0] == 'trap'):
            m.pending = ('stop', 'test_actual_cycle3_first_sleep_call')
            uc.emu_stop()
    # The native pending-code gate precedes ordinary hooks. Register after the
    # existing observer at this exact call PC so it records the real call first.
    gate = m.uc.hook_add(UC_HOOK_CODE, stop, begin=SLEEP_CALL, end=SLEEP_CALL)
    try:
        result = m.run(1, quantum=256)
    finally:
        m.uc.hook_del(gate)
        owner.preflight_native_request = original_preflight
    assert result == 'test_actual_cycle3_first_sleep_call'
    state = owner.snapshot()
    assert state['issued_idle_inputs'] == 1 and state['issued_start_replies'] == 0
    assert state['issued_test_inputs'] == state['recorded_native_requests'] == state['initial_authored_polls'] == 1
    assert state['native_request_pre'] is not None and state['native_request_commit'] is not None
    assert state['request'] == state['accepted_native_store']
    assert state['request']['source'] == 'continuously-observed-keytone-cycle-store'
    assert state['request']['cycle_serial'] == 3 and state['request']['write_ordinal'] == 55699
    assert state['native_sleep_call'] is not None and state['native_sleep_return'] is None and state['start_reply'] is None
    assert True in preflights
    assert m.board.sherif._words[ADDRESS] == 1 and m.board.sherif.word_known_mask(ADDRESS) == 0xFFFF
    assert old_histories == (1, 7, 2, 7, 2, 7)
    assert old_histories == (m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        m.virtual_wt_stop_service.snapshot()['issued_notifications'], m.virtual_keytone_start.snapshot()['issued_test_inputs'],
        m.virtual_second_wt_stop_service.snapshot()['issued_notifications'], m.virtual_second_keytone_start.snapshot()['issued_test_inputs'],
        m.virtual_third_wt_stop_service.snapshot()['issued_notifications'])


@pytest.fixture(scope='module')
def actual_ff():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_KEYTONE_CYCLE_FF_STATE')
    if not firmware or not archive:
        pytest.skip('external image and genuine cycle3 pre-FF archive are required')
    archive = Path(archive)
    d = json.loads((archive.parent / 'boundary-diagnostic.json').read_text())
    assert d['instruction_admissions'] == 199066268 and d['device_clock_ticks'] == 366349061
    assert d['registers']['registers'][15] == 0x080D8EAA
    assert json.loads((archive.parent / 'execution-source-manifest.json').read_text())['source_changes'] == []
    return Path(firmware), archive, d


def restored_ff(actual_ff):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    firmware, archive, d = actual_ff
    return load_state(OT208Machine(firmware, OT208Profile(**d['settings'])), archive)


def test_actual_zero_proof_is_readonly_and_does_not_authorize_early_return_or_reply(actual_ff):
    from tests.ot208_state_comparison import compare, fingerprint
    m = restored_ff(actual_ff)
    owner, before = m.virtual_keytone_cycle, fingerprint(m)
    phase, baseline = owner._analog_phase()
    assert phase == 'queued-zero' and baseline['authored_configuration_word'] == 0x1C
    assert owner._predecessors(after_request=True)
    assert m.analog_audio_power_request.snapshot()['authored_configuration_word'] == 0
    with pytest.raises(Trap, match='intermediate provenance'):
        owner._register_queue('sleep-return')
    result = compare(before, m)
    assert result['equal'], result['differences']


def test_actual_ff_native_return_and_single_reply_keep_request_age_and_old_inputs(actual_ff):
    m = restored_ff(actual_ff)
    owner = m.virtual_keytone_cycle
    before = deepcopy(owner.snapshot())
    actual_zero = deepcopy(m.keytone_power_output_cycle.zero_snapshot())
    old_budgets = (m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        *(getattr(m, name).snapshot()['issued_notifications'] for name in
          ('virtual_wt_stop_service', 'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service')),
        m.virtual_keytone_start.snapshot()['issued_test_inputs'], m.virtual_second_keytone_start.snapshot()['issued_test_inputs'])
    def stop(uc, pc, width, user):
        if pc == POLL_PC+2 and owner._reply is not None and not (m.pending is not None and m.pending[0] == 'trap'):
            m.pending = ('stop', 'test_actual_cycle3_reply_consumed')
            uc.emu_stop()
    gate = m.cpu.native_hooks.pending_code_hook(m.uc, stop)
    gate.arm()
    try:
        for _ in range(100):
            result = m.run(1, quantum=10000)
            if result == 'test_actual_cycle3_reply_consumed': break
            assert result == 'budget_exhausted'
        else: pytest.fail('native first Sleep2 did not return to the finite reply consumer')
    finally:
        gate.close()
    state = owner.snapshot()
    assert state['issued_test_inputs'] == 2 and state['issued_start_replies'] == 1
    assert state['native_sleep_call'] == before['native_sleep_call']
    assert state['request'] == before['request'] and state['request']['write_ordinal'] == 55699
    assert state['native_sleep_return']['kernel_clock'] - state['native_sleep_call']['kernel_clock'] >= 2
    assert state['start_reply']['value'] == 2 and state['start_reply']['request_write_ordinal'] == 55699
    assert m.keytone_power_output_cycle.zero_snapshot() == actual_zero
    assert m.keytone_power_output_cycle.ff_snapshot()['mcu_ff_requests'] == 1
    assert owner._analog_phase()[0] == 'queued-ff'
    assert m.board.sherif._words[ADDRESS] == 1 and m.board.sherif.word_known_mask(ADDRESS) == 0xFFFF
    assert old_budgets == (1, 7, 7, 7, 2, 2)
    assert old_budgets == (m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        *(getattr(m, name).snapshot()['issued_notifications'] for name in
          ('virtual_wt_stop_service', 'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service')),
        m.virtual_keytone_start.snapshot()['issued_test_inputs'], m.virtual_second_keytone_start.snapshot()['issued_test_inputs'])
    with pytest.raises(Trap): owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('bad', ('request_sha', 'sleep_sha', 'source_sha', 'pred_sha', 'program_sha',
    'cycle', 'cursor', 'ordinal', 'tick', 'kernel', 'value', 'authority', 'old_record'))
def test_actual_zero_proof_corruption_cannot_select_a_later_input_phase(actual_ff, bad):
    m = restored_ff(actual_ff)
    owner, power, analog = m.virtual_keytone_cycle, m.keytone_power_output_cycle, m.analog_audio_power_request
    proof = power._zero['proof']
    if bad in ('request_sha', 'sleep_sha', 'source_sha', 'pred_sha', 'program_sha'):
        proof[dict(request_sha='keytone_request_sha256', sleep_sha='keytone_sleep_call_sha256',
            source_sha='source_analog_history_sha256', pred_sha='predecessor_history_sha256',
            program_sha='programming_history_sha256')[bad]] = '0'*64
    elif bad == 'cycle': proof['cycle_serial'] = True
    elif bad == 'cursor': proof['keytone_observed_write_count'] = owner._observed_total+1
    elif bad == 'ordinal': proof['keytone_request_write_ordinal'] += 1
    elif bad == 'tick': proof['device_tick'] = m.device_clock()+1
    elif bad == 'kernel': proof['kernel_clock'] = True
    elif bad == 'value': power._zero['value'] = False
    elif bad == 'authority': analog._keytone_cycle_outputs[0]['proof']['source_analog_history_sha256'] = '0'*64
    else: analog._second_keytone_ff['value'] = 0
    before = owner.snapshot()
    with pytest.raises(Trap): owner._analog_phase()
    assert owner.snapshot() == before and owner.snapshot()['issued_start_replies'] == 0
