"""Actual V9 idle boundary plus explicitly synthetic future wait/negative fixtures.

Only the native idle/store/initial-poll prefix runs in the isolated CPU. Later
register/clock fixtures exercise guards; they are not observed live DSP timing.
External firmware and a genuine complete archive are required, never embedded.
"""
import copy
from dataclasses import replace
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.virtual_second_keytone_start import (
    VirtualSecondKeytoneStart, ADDRESS, IDLE_PC, REQUEST_PC, REQUEST_COMMIT,
    POLL_PC, SLEEP_CALL, SLEEP_RETURN, FRAME_SP, MED_TCB, KERNEL_CLOCK, _digest)
from ot208.variant import UNLOCKED_IMAGE_SHA256


REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
NAMES = dict(vbi='vbi_third_audio_notification', op='opaque_third_afe_audio_operation_reassert',
    med='afe_third_med_configuration_cycle', fir='dsp_third_upsample_fir_copy',
    analog='analog_audio_power_request', low2='opaque_second_analog_audio_power_low2_clear',
    afe='afe_pending_audio_start', initial='virtual_initial_playback_ack',
    first='virtual_wt_stop_service', second='virtual_second_wt_stop_service',
    keytone='virtual_keytone_start')


@pytest.fixture(scope='module')
def second_keytone_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_SECOND_KEYTONE_START_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine complete second-keytone idle archive are required')
    profile = load_profile(Path(__file__).resolve().parents[1]/'profiles/ot208-unlocked.toml')
    if hasattr(profile, 'second_keytone_start_policy'):
        profile = replace(profile, second_keytone_start_policy='strict', third_wt_stop_policy='strict',
                          keytone_cycle_policy='strict')
    # Normal archive loader restores CPU/RAM/clocks and all complete histories.
    # No diagnostic export is used to construct a missing runtime request.
    machine = load_state(OT208Machine(firmware, profile), archive)
    registers = [machine.uc.reg_read(reg) for reg in REGS]
    assert registers[15] == IDLE_PC and registers[13] == FRAME_SP
    assert machine.device_clock() == 361711099
    return dict(image=machine.firmware.data, regs=registers,
        cpsr=machine.uc.reg_read(arm.UC_ARM_REG_CPSR),
        low=machine.diagnostic_memory_read(0, 0x100000),
        sram=machine.diagnostic_memory_read(0x40000000, 0xA000),
        clock=machine.device_clock(), sherif=machine.board.sherif.snapshot(),
        word=(machine.board.sherif.known_words.get(ADDRESS), machine.board.sherif.word_known_mask(ADDRESS)),
        **{name: getattr(machine, attr).snapshot() for name, attr in NAMES.items()})


@pytest.fixture
def fixture(second_keytone_evidence):
    f = SimpleNamespace(**copy.deepcopy(second_keytone_evidence))
    f.low, f.sram, f.word = bytearray(f.low), bytearray(f.sram), list(f.word)
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address-0x08000000:address-0x08000000+size]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], authored_word=lambda: tuple(f.word),
        sherif_snapshot=lambda: f.sherif, sherif_write_count=lambda: f.sherif['counts']['writes'],
        third_vbi_snapshot=lambda: f.vbi, third_operation_snapshot=lambda: f.op,
        third_med_snapshot=lambda: f.med, third_fir_snapshot=lambda: f.fir,
        analog_power_snapshot=lambda: f.analog, second_low2_snapshot=lambda: f.low2,
        afe_start_snapshot=lambda: f.afe, initial_ack_snapshot=lambda: f.initial,
        first_wt_snapshot=lambda: f.first, second_wt_snapshot=lambda: f.second,
        first_keytone_snapshot=lambda: f.keytone, device_clock=lambda: f.clock)
    f.owner = VirtualSecondKeytoneStart(f.image, **f.kwargs)
    return f


def idle(f):
    f.owner.enabled = True
    return f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP, r2=f.regs[2])


def pre(f):
    assert idle(f) == 0
    f.regs[0], f.regs[15] = 1, REQUEST_PC
    assert f.owner.observe_native_instruction(REQUEST_PC)
    before = f.owner.snapshot()
    assert f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert f.owner.snapshot() == before


def accepted(f, address=ADDRESS, value=1, pc=REQUEST_PC):
    """Explicit test-only equivalent of authority -> old owners -> new observer."""
    f.sherif['counts']['writes'] += 1
    f.sherif['recent'] = (f.sherif['recent']+[dict(operation='write', address=address, width=2, pc=pc)])[-64:]
    f.keytone['observed_absolute_writes'] = f.sherif['counts']['writes']
    if address == ADDRESS:
        f.word[:] = [value, 0xFFFF]
        rewrite = dict(address=address, width=2, value=value, pc=pc)
        f.initial['invalidating_native_write'] = copy.deepcopy(rewrite)
        f.keytone['invalidating_native_write'] = copy.deepcopy(rewrite)
    return f.owner.observe_native_request(address, 2, value, pc=pc, sp=FRAME_SP)


def request(f):
    pre(f)
    assert accepted(f)
    assert f.owner.snapshot()['recorded_native_requests'] == 0
    f.regs[15] = REQUEST_COMMIT
    assert f.owner.observe_native_instruction(REQUEST_COMMIT)
    assert f.owner.snapshot()['recorded_native_requests'] == 1


def poll(f):
    request(f)
    f.regs[0], f.regs[4], f.regs[15] = 0x58000400, 0x2BD, POLL_PC
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 1


def synthetic_zero(f):
    """Explicit future-output component proof, never an imported live request."""
    source = copy.deepcopy(f.analog)
    proof = dict(keytone_request_sha256=_digest(f.owner._request),
        keytone_sleep_call_sha256=_digest(f.owner._sleep_call),
        keytone_request_write_ordinal=f.owner._request['write_ordinal'],
        source_analog_history_sha256=_digest(source),
        predecessor_history_sha256=_digest((f.owner.snapshot(), f.low2, f.second,
            f.vbi, f.fir, f.med, f.op, f.afe)))
    record = dict(address=0x80500208, width=2, value=0, pc=0x080D8EAA)
    f.zero = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False,
        mcu_zero_requests=1, pending_power_request=True, representative=0, known_mask=0x1F, unknown_mask=0xFFE0,
        captured_request=record | dict(proof=proof))
    f.analog.update(authored_configuration_word=0, mcu_second_keytone_zero_requests=1,
        captured_second_keytone_zero=record,
        partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
    struct.pack_into('<I', f.low, 0x45B80, 3)
    f.owner.configure_queued_zero_snapshot(lambda: f.zero)


def synthetic_ff(f):
    """Future FF proof fixture includes its captured intervening write cursor."""
    for n in range(27): accepted(f, 0x58000500, n, 0x08180000)
    source = copy.deepcopy(f.analog)
    proof = dict(keytone_request_sha256=_digest(f.owner._request),
        keytone_sleep_call_sha256=_digest(f.owner._sleep_call),
        keytone_request_write_ordinal=f.owner._request['write_ordinal'],
        keytone_observed_write_count=f.owner._observed_total,
        zero_request_sha256=_digest(f.zero['captured_request']),
        source_analog_zero_history_sha256=_digest(source), known_gain_word=0x44,
        predecessor_history_sha256=_digest((f.zero, f.owner.snapshot(), f.low2, f.second,
            f.vbi, f.fir, f.med, f.op, f.afe)))
    record = dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)
    f.ff = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False,
        mcu_ff_requests=1, pending_power_request=True, representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0,
        authored_bus_word=0xFF, captured_request=record | dict(proof=proof))
    f.analog.update(authored_configuration_word=0xFF, mcu_second_keytone_ff_requests=1,
        captured_second_keytone_ff=record,
        partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
    f.low[0x45B74:0x45B7C] = bytes(8)
    struct.pack_into('<10I', f.low, 0x45B7C,
        4, 4, 0x80500208, 0xFF, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF)
    f.owner.configure_queued_ff_snapshot(lambda: f.ff)


def synthetic_wait(f, ticks=2, *, outputs='ff', observe_return=True):
    """Future timing/context fixture only; no claim that live cleanup completed."""
    poll(f)
    f.regs[0], f.regs[15] = 2, SLEEP_CALL
    f.owner.observe_native_instruction(SLEEP_CALL)
    if outputs in ('zero', 'ff'):
        synthetic_zero(f)
    if outputs == 'ff':
        synthetic_ff(f)
    f.clock += 100
    offset = KERNEL_CLOCK-0x40000000
    kernel = struct.unpack_from('<I', f.sram, offset)[0]
    struct.pack_into('<I', f.sram, offset, (kernel+ticks)&0xFFFFFFFF)
    f.low[MED_TCB+0x18] = 0
    for offset, value in ((0x74, 0), (0x7C, 0), (0x80, MED_TCB)):
        struct.pack_into('<I', f.low, MED_TCB+offset, value)
    f.regs[:4] = [0xABC, 0xDEF, 0x123, 0x456]
    f.regs[12], f.regs[14], f.regs[15] = 0x789, 0x08101B23, SLEEP_RETURN
    if observe_return:
        f.owner.observe_native_instruction(SLEEP_RETURN)
        f.regs[0], f.regs[5], f.regs[15] = 0x58000400, 1, POLL_PC


def test_strict_and_cold_start_delegate_without_guest_reads(fixture):
    f = fixture
    f.owner._read = lambda *args: pytest.fail('strict owner read guest RAM')
    f.owner._regs = lambda *args: pytest.fail('strict owner read registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.vbi['mcu_notification_requests'] = 0
    assert f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert not f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)


def test_actual_idle0_preserves_cpu_memory_authority_and_all_spent_budgets(fixture):
    f = fixture
    before = bytes(f.low), bytes(f.sram), f.regs[:], copy.deepcopy((f.sherif, *(getattr(f, n) for n in NAMES)))
    assert idle(f) == 0 and f.word == [3, 0xFFFF]
    assert (bytes(f.low), bytes(f.sram), f.regs, (f.sherif, *(getattr(f, n) for n in NAMES))) == before
    assert f.owner.snapshot()['issued_test_inputs'] == 1
    with pytest.raises(Trap): idle(f)


@pytest.mark.parametrize('change', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(pc=IDLE_PC+2), dict(sp=FRAME_SP+4), dict(r2=True), dict(r2=0)])
def test_exact_idle_access_and_native_context(fixture, change):
    f = fixture
    f.owner.enabled = True
    args = dict(address=ADDRESS, width=2, pc=IDLE_PC, sp=FRAME_SP, r2=1) | change
    with pytest.raises(Trap): f.owner.read_override(**args)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.word.__setitem__(0, 0), lambda f: f.word.__setitem__(1, 1),
    lambda f: f.regs.__setitem__(4, 0), lambda f: f.regs.__setitem__(5, 1),
    lambda f: f.first.update(issued_notifications=6), lambda f: f.second.update(issued_notifications=8),
    lambda f: f.keytone.update(issued_test_inputs=1), lambda f: f.initial.update(issued_test_inputs=0),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.op['operation_partial_word'].update(known_mask=0xFFFF),
    lambda f: f.op['operation_partial_word'].update(known_mask=True),
    lambda f: f.fir['captured_writes'][3].update(value=0),
    lambda f: f.med['captured_accesses'][2].update(value=0),
    lambda f: f.vbi['captured_request']['proof'].update(native_prefix_final_write_count=999999),
    lambda f: f.low.__setitem__(0x45B80, 3), lambda f: f.low.__setitem__(0x45BAC+8, 4),
    lambda f: f.low.__setitem__(0x1C54C+0x234, 1), lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.low.__setitem__(FRAME_SP+0x6C, 0), lambda f: f.sram.__setitem__(0x6594, 0),
    lambda f: f.sherif['recent'].pop(), lambda f: f.sherif.update(full_known_words_sha256='0'*64),
])
def test_changed_native_context_or_predecessor_cannot_supply_idle(fixture, change):
    f = fixture
    change(f)
    with pytest.raises(Trap): idle(f)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


def test_exact_pre_store_commit_and_authored_poll_are_separate(fixture):
    f = fixture
    initial, first, second, keytone = copy.deepcopy((f.initial, f.first, f.second, f.keytone))
    poll(f)
    state = f.owner.snapshot()
    assert state['native_request_pre'] and state['accepted_native_store'] and state['native_request_commit']
    assert state['request']['write_ordinal'] == state['idle_input']['write_baseline']+1
    assert state['initial_authored_polls'] == 1 and state['issued_test_inputs'] == 1
    assert f.first == first and f.second == second
    assert f.initial['request'] == initial['request'] and f.initial['latest_input'] == initial['latest_input']
    for key in ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply'):
        assert f.keytone[key] == keytone[key]
    f.regs[5] = 1
    with pytest.raises(Trap, match='Sleep2 return'): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('missing', ['pre', 'accepted-store', 'commit'])
def test_no_held_or_imported_word_can_reconstruct_missing_stage(fixture, missing):
    f = fixture
    if missing == 'pre':
        idle(f); f.regs[0], f.regs[15] = 1, REQUEST_PC
        with pytest.raises(Trap): f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    elif missing == 'accepted-store':
        pre(f); f.regs[15] = REQUEST_COMMIT
        with pytest.raises(Trap): f.owner.observe_native_instruction(REQUEST_COMMIT)
    else:
        pre(f); accepted(f)
        f.regs[0], f.regs[4], f.regs[15] = 0x58000400, 0x2BD, POLL_PC
        with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['recorded_native_requests'] == 0
    assert not hasattr(f.owner, 'capture_existing_request')


@pytest.mark.parametrize('ticks', [2, 3, 7])
def test_synthetic_future_wait_has_exactly_one_reply_and_keeps_mcu1(fixture, ticks):
    f = fixture
    synthetic_wait(f, ticks)
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.sherif, *(getattr(f, n) for n in NAMES)))
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.word == [1, 0xFFFF] and f.owner.snapshot()['issued_test_inputs'] == 2
    assert (bytes(f.low), bytes(f.sram), (f.sherif, *(getattr(f, n) for n in NAMES))) == before
    f.owner.enabled = False
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('ticks', [0, 1])
def test_synthetic_short_wait_is_not_a_return(fixture, ticks):
    with pytest.raises(Trap): synthetic_wait(fixture, ticks)
    assert fixture.owner.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('value', [0, 1, 2, 3])
def test_any_new_control_store_permanently_retires_token(fixture, value):
    f = fixture
    synthetic_wait(f)
    accepted(f, value=value)
    for n in range(70): accepted(f, 0x58000500, n, 0x08180000)
    assert not any(row['address'] == ADDRESS for row in f.sherif['recent'])
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_continuous_cursor_survives_bounded_recent_rollover(fixture):
    f = fixture
    synthetic_wait(f)
    ordinal = f.owner.snapshot()['request']['write_ordinal']
    for n in range(70): accepted(f, 0x58000500, n, 0x08180000)
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.owner.snapshot()['request']['write_ordinal'] == ordinal


def test_missed_write_cannot_rebase_existing_history(fixture):
    f = fixture
    pre(f)
    f.sherif['counts']['writes'] += 1
    f.keytone['observed_absolute_writes'] += 1
    with pytest.raises(Trap): f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['recorded_native_requests'] == 0


def test_changed_pending_queue_stays_diagnostic_during_wait(fixture):
    f = fixture
    poll(f)
    f.low[0x45B80] = 3  # Deliberately synthetic dequeue; no separate output proof.
    f.regs[0], f.regs[15] = 2, SLEEP_CALL
    with pytest.raises(Trap, match='queue3/2'): f.owner.observe_native_instruction(SLEEP_CALL)
    assert f.owner.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('stage', ['pre', 'store', 'commit', 'initial-poll', 'sleep-call', 'reply'])
def test_native_stage_device_chronology_cannot_roll_back(fixture, stage):
    f = fixture
    if stage == 'pre':
        idle(f)
        f.regs[0], f.regs[15], f.clock = 1, REQUEST_PC, f.clock-1
        action = lambda: f.owner.observe_native_instruction(REQUEST_PC)
    elif stage == 'store':
        pre(f)
        f.clock -= 1
        action = lambda: accepted(f)
    elif stage == 'commit':
        pre(f)
        accepted(f)
        f.clock -= 1
        f.regs[15] = REQUEST_COMMIT
        action = lambda: f.owner.observe_native_instruction(REQUEST_COMMIT)
    elif stage == 'initial-poll':
        request(f)
        f.clock -= 1
        f.regs[0], f.regs[4], f.regs[15] = 0x58000400, 0x2BD, POLL_PC
        action = lambda: f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    elif stage == 'sleep-call':
        poll(f)
        f.clock -= 1
        f.regs[0], f.regs[15] = 2, SLEEP_CALL
        action = lambda: f.owner.observe_native_instruction(SLEEP_CALL)
    else:
        synthetic_wait(f)
        f.clock -= 1
        action = lambda: f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    with pytest.raises(Trap): action()
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_changed_code_and_invalid_enable_cannot_issue_input(fixture):
    f = fixture
    f.image = f.image[:0x188106]+bytes([f.image[0x188106]^1])+f.image[0x188107:]
    with pytest.raises(Trap): idle(f)
    assert f.owner.snapshot()['issued_test_inputs'] == 0
    f.owner.enabled = 1
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP)


@pytest.mark.parametrize('outputs', ['none', 'zero'])
def test_observed_branch_requires_following_ff_before_first_sleep_return(fixture, outputs):
    f = fixture
    synthetic_wait(f, outputs=outputs, observe_return=False)
    before = copy.deepcopy((f.owner._idle, f.owner._pre, f.owner._request,
        f.owner._accepted_request, f.owner._request_commit, f.owner._initial_poll, f.owner._sleep_call))
    with pytest.raises(Trap, match='following FF'):
        f.owner.observe_native_instruction(SLEEP_RETURN)
    assert f.owner._sleep_return is None and f.owner._reply is None
    assert (f.owner._idle, f.owner._pre, f.owner._request, f.owner._accepted_request,
        f.owner._request_commit, f.owner._initial_poll, f.owner._sleep_call) == before


@pytest.mark.parametrize('change', [
    lambda f: setattr(f.owner, '_queued_zero', None),
    lambda f: setattr(f.owner, '_queued_ff', None),
    lambda f: setattr(f.owner, '_queued_zero', lambda: f.ff),
    lambda f: f.zero.update(enabled=False),
    lambda f: f.zero.update(mcu_zero_requests=True),
    lambda f: f.zero['captured_request'].update(width=True),
    lambda f: f.zero['captured_request']['proof'].update(keytone_request_sha256='0'*64),
    lambda f: f.zero['captured_request']['proof'].update(keytone_sleep_call_sha256='0'*64),
    lambda f: f.zero['captured_request']['proof'].update(source_analog_history_sha256='0'*64),
    lambda f: f.zero['captured_request']['proof'].update(predecessor_history_sha256='0'*64),
    lambda f: f.zero['captured_request']['proof'].update(keytone_request_write_ordinal=0),
    lambda f: f.ff.update(mcu_ff_requests=0),
    lambda f: f.ff.update(known_mask=0xFFFF),
    lambda f: f.ff.update(authored_bus_word=0),
    lambda f: f.ff['captured_request'].update(pc=0x080D8EAC),
    lambda f: f.ff['captured_request']['proof'].update(known_gain_word=0x43),
    lambda f: f.ff['captured_request']['proof'].update(zero_request_sha256='0'*64),
    lambda f: f.ff['captured_request']['proof'].update(keytone_request_sha256='0'*64),
    lambda f: f.ff['captured_request']['proof'].update(keytone_sleep_call_sha256='0'*64),
    lambda f: f.ff['captured_request']['proof'].update(source_analog_zero_history_sha256='0'*64),
    lambda f: f.ff['captured_request']['proof'].update(predecessor_history_sha256='0'*64),
    lambda f: f.ff['captured_request']['proof'].update(keytone_observed_write_count=True),
    lambda f: f.ff['captured_request']['proof'].update(keytone_observed_write_count=f.owner._request['write_ordinal']-1),
    lambda f: f.ff['captured_request']['proof'].update(keytone_observed_write_count=f.owner._observed_total+1),
    lambda f: f.analog.pop('captured_second_keytone_zero'),
    lambda f: f.analog.update(mcu_second_keytone_zero_requests=True),
    lambda f: f.analog.update(authored_configuration_word=0),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.analog['captured_request'].update(value=0),
    lambda f: f.low.__setitem__(0x45B80, 3),
    lambda f: f.low.__setitem__(0x45B7C, 3),
    lambda f: f.low.__setitem__(0x45B75, 1),
])
def test_missing_stale_partial_transposed_or_changed_output_proof_cannot_grant_return(fixture, change):
    f = fixture
    synthetic_wait(f, observe_return=False)
    change(f)
    before = copy.deepcopy((f.owner._idle, f.owner._pre, f.owner._request,
        f.owner._accepted_request, f.owner._request_commit, f.owner._initial_poll, f.owner._sleep_call))
    with pytest.raises(Trap): f.owner.observe_native_instruction(SLEEP_RETURN)
    assert f.owner._sleep_return is None and f.owner._reply is None
    assert f.owner.snapshot()['issued_test_inputs'] == 1
    assert (f.owner._idle, f.owner._pre, f.owner._request, f.owner._accepted_request,
        f.owner._request_commit, f.owner._initial_poll, f.owner._sleep_call) == before


def test_output_normalization_never_rolls_back_real_history_or_request_age(fixture):
    f = fixture
    synthetic_wait(f, observe_return=False)
    before = copy.deepcopy((f.owner.snapshot(), f.analog, f.zero, f.ff))
    assert f.owner._analog_phase()[0] == 'queued-ff'
    assert f.owner._predecessors(after_request=True) == f.owner._parents
    assert (f.owner.snapshot(), f.analog, f.zero, f.ff) == before
    assert f.owner._observed_total == f.owner._request['write_ordinal']+27
    f.owner.observe_native_instruction(SLEEP_RETURN)
    assert f.owner._analog_phase()[0] == 'queued-ff'
    assert f.owner._predecessors(after_request=True) == f.owner._parents
    assert f.owner._request == before[0]['request']
    assert f.owner._sleep_call == before[0]['native_sleep_call']


@pytest.mark.parametrize('variable,phase,clock', [
    ('OT208_SECOND_KEYTONE_WAIT_STATE', 'pending-zero', 361869068),
    ('OT208_SECOND_KEYTONE_AFTER_ZERO_STATE', 'queued-zero', 362029061),
])
def test_genuine_v10_v11_waits_load_and_join_proofs_without_execution_or_new_inputs(variable, phase, clock, monkeypatch):
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(variable)
    if not firmware or not archive:
        pytest.skip('external unlocked image and the configured genuine waiting archive are required')
    import json
    from ot208.profile import OT208Profile
    # Preserve the actual historical selection; future active TOML flags do
    # not grant this earlier waiting state new policies or rewrite its identity.
    settings = json.loads(Path(archive).with_name('boundary-diagnostic.json').read_text())['settings']
    profile = OT208Profile(**settings)
    assert profile.second_keytone_start_policy == 'virtual-second-keytone-start'
    monkeypatch.setattr(OT208Machine, 'run', lambda *args, **kwargs: pytest.fail('archive check executed firmware'))
    machine = load_state(OT208Machine(firmware, profile), archive)
    owner = machine.virtual_second_keytone_start
    before = copy.deepcopy((owner.snapshot(), machine.analog_audio_power_request.snapshot(),
        machine.board.sherif.snapshot(), machine.virtual_initial_playback_ack.snapshot(),
        machine.virtual_wt_stop_service.snapshot(), machine.virtual_keytone_start.snapshot(),
        machine.virtual_second_wt_stop_service.snapshot()))
    before_registers = tuple(machine.uc.reg_read(reg) for reg in REGS)
    assert machine.device_clock() == clock
    assert owner._analog_phase()[0] == phase
    assert owner._predecessors(after_request=True) == owner._parents
    assert (owner.snapshot(), machine.analog_audio_power_request.snapshot(),
        machine.board.sherif.snapshot(), machine.virtual_initial_playback_ack.snapshot(),
        machine.virtual_wt_stop_service.snapshot(), machine.virtual_keytone_start.snapshot(),
        machine.virtual_second_wt_stop_service.snapshot()) == before
    assert tuple(machine.uc.reg_read(reg) for reg in REGS) == before_registers
    assert machine.device_clock() == clock
    current = owner.snapshot()
    assert current['request']['write_ordinal'] == 55033
    assert current['native_sleep_call']['kernel_clock'] == 1868
    assert current['issued_idle_inputs'] == 1 and current['issued_start_replies'] == 0
    assert current['native_sleep_return'] is None and current['start_reply'] is None


def test_unrelated_accepted_writes_use_cheap_cursor_without_full_snapshot(fixture):
    f = fixture
    f.owner._sherif = lambda: pytest.fail('full SHERIF snapshot on unrelated cold write')
    f.sherif['counts']['writes'] += 1
    assert not f.owner.observe_native_request(0x58000500, 2, 1, pc=0x08180000)
    assert f.owner.snapshot()['observed_absolute_writes'] == f.sherif['counts']['writes']


def test_native_actual_prefix_executes_pre_store_commit_poll_and_stops_before_sleep(fixture):
    f = fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image), (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = VirtualSecondKeytoneStart(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    accesses = []
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15])
        value = owner.read_override(0x58000000+offset, width, pc=pc, sp=FRAME_SP)
        assert value is not None
        accesses.append(('read', value, pc))
        return value
    def write(cpu, offset, width, value, user):
        address, pc = 0x58000000+offset, cpu.reg_read(REGS[15])
        assert owner.preflight_native_request(address, width, value, pc=pc, sp=FRAME_SP)
        f.sherif['counts']['writes'] += 1
        f.sherif['recent'] = (f.sherif['recent']+[dict(operation='write', address=address, width=width, pc=pc)])[-64:]
        f.word[:] = [value, 0xFFFF]
        f.keytone['observed_absolute_writes'] = f.sherif['counts']['writes']
        f.initial['invalidating_native_write'] = dict(address=address, width=width, value=value, pc=pc)
        f.keytone['invalidating_native_write'] = copy.deepcopy(f.initial['invalidating_native_write'])
        assert owner.observe_native_request(address, width, value, pc=pc, sp=FRAME_SP)
        accesses.append(('write', value, pc))
    def code(cpu, pc, size, user):
        if pc in owner.hook_pcs: owner.observe_native_instruction(pc)
        if pc == SLEEP_CALL: cpu.emu_stop()
    cpu.mmio_map(0x58000000, 0x10000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(IDLE_PC|1, 0, count=128)
    assert accesses == [('read', 0, IDLE_PC), ('write', 1, REQUEST_PC), ('read', 1, POLL_PC)]
    state = owner.snapshot()
    assert state['native_request_commit'] and state['native_sleep_call'] and not state['native_sleep_return']
    assert state['issued_test_inputs'] == 1 and state['initial_authored_polls'] == 1
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


@pytest.mark.parametrize('name', [*('memory_read', 'registers', 'authored_word', 'sherif_snapshot',
    'third_vbi_snapshot', 'third_operation_snapshot', 'third_med_snapshot', 'third_fir_snapshot',
    'analog_power_snapshot', 'second_low2_snapshot', 'afe_start_snapshot', 'initial_ack_snapshot',
    'first_wt_snapshot', 'second_wt_snapshot', 'first_keytone_snapshot', 'device_clock'), 'sherif_write_count'])
def test_constructor_requires_actual_callbacks(fixture, name):
    with pytest.raises(ValueError):
        VirtualSecondKeytoneStart(fixture.image, **(fixture.kwargs | {name: 1}))


def test_snapshot_cursor_fallback_and_other_ports_delegate(fixture):
    f = fixture
    f.owner = VirtualSecondKeytoneStart(f.image, **(f.kwargs | dict(sherif_write_count=None)))
    assert idle(f) == 0
    assert f.owner.read_override(ADDRESS+2, 2, pc=0) is None
    assert not f.owner.write_override(ADDRESS, 2, 1, pc=REQUEST_PC)


def test_image_identity_and_enable_are_checked():
    with pytest.raises(ValueError):
        VirtualSecondKeytoneStart(b'not firmware', **dict.fromkeys((
            'memory_read', 'registers', 'authored_word', 'sherif_snapshot', 'third_vbi_snapshot',
            'third_operation_snapshot', 'third_med_snapshot', 'third_fir_snapshot', 'analog_power_snapshot',
            'second_low2_snapshot', 'afe_start_snapshot', 'initial_ack_snapshot', 'first_wt_snapshot',
            'second_wt_snapshot', 'first_keytone_snapshot', 'device_clock'), lambda: None))
