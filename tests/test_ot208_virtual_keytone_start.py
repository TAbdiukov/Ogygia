"""Disabled keytone proposal: actual prefix, synthetic future-wait guard tests.

Only the idle checkpoint is actual. Later helper states below are explicitly
synthetic component fixtures; they do not claim a live native wait occurred.
"""
from collections import deque
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.virtual_keytone_start import (VirtualKeytoneStart, ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC,
    SLEEP_CALL, SLEEP_RETURN, FRAME_SP, KERNEL_CLOCK, MED_TCB)


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def keytone_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_KEYTONE_START_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete keytone idle checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        {name: json.loads((root / filename).read_text()) for name, filename in (
            ('operation', 'second-operation-echo-snapshot.json'), ('second', 'second-native-fir-snapshot.json'),
            ('cycle', 'second-med-cycle-snapshot.json'), ('second_vbi', 'second-vbi-output-snapshot.json'))})


@pytest.fixture
def keytone_fixture(keytone_evidence):
    image, diagnostic, low, sram, sidecars = keytone_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:], afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        initial=copy.deepcopy(diagnostic['virtual_initial_playback_ack']), wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']),
        sherif=copy.deepcopy(diagnostic['known_mcu_sherif']), word=[3, 0xFFFF],
        clock={'now': diagnostic['device_clock_ticks']}, **copy.deepcopy(sidecars))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], authored_word=lambda: tuple(f.word),
        sherif_snapshot=lambda: f.sherif, second_vbi_snapshot=lambda: f.second_vbi, operation_snapshot=lambda: f.operation,
        med_cycle_snapshot=lambda: f.cycle, second_fir_snapshot=lambda: f.second, afe_start_snapshot=lambda: f.afe,
        initial_ack_snapshot=lambda: f.initial, wt_stop_snapshot=lambda: f.wt, device_clock=lambda: f.clock['now'])
    f.owner = VirtualKeytoneStart(image, **f.kwargs)
    return f


def idle(f):
    f.owner.enabled = True
    return f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP, r2=f.regs[2])


def accepted_write(f, address=ADDRESS, value=1, *, pc=REQUEST_PC):
    """Synthetic component equivalent of authoritative -> oldACK -> new observer."""
    f.sherif['counts']['writes'] += 1
    f.sherif['recent'] = (f.sherif['recent'] + [dict(operation='write', address=address, width=2, pc=pc)])[-64:]
    if address == ADDRESS:
        f.word[:] = [value, 0xFFFF]
        f.initial['invalidating_native_write'] = dict(address=address, width=2, value=value, pc=pc)
    return f.owner.observe_native_request(address, 2, value, pc=pc, sp=FRAME_SP)


def request(f):
    assert idle(f) == 0
    f.regs[0], f.regs[15] = 1, REQUEST_PC
    assert f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert accepted_write(f)


def initial_poll(f):
    request(f)
    f.regs[0], f.regs[4], f.regs[15] = 0x58000400, 0x2BD, POLL_PC
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 1


def synthetic_wait(f, *, ticks=2):
    """Explicit test-only future return, not a replay of observed live timing."""
    initial_poll(f)
    f.regs[0], f.regs[15] = 2, SLEEP_CALL
    f.owner.observe_native_instruction(SLEEP_CALL)
    f.clock['now'] += 100
    offset = KERNEL_CLOCK - 0x40000000
    kernel = struct.unpack_from('<I', f.sram, offset)[0]
    struct.pack_into('<I', f.sram, offset, (kernel + ticks) & 0xFFFFFFFF)
    # Deliberately different caller-clobbered return values prove the provider
    # captures this return, rather than copying old startup poll constants.
    f.regs[0:4] = [0xABC, 0xDEF, 0x123, 0x456]
    f.regs[12], f.regs[14], f.regs[15] = 0x789, 0x08101B23, SLEEP_RETURN
    f.owner.observe_native_instruction(SLEEP_RETURN)
    f.regs[0], f.regs[5], f.regs[15] = 0x58000400, 1, POLL_PC


def test_default_and_sourcecold_early_phases_delegate_without_guest_inspection(keytone_fixture):
    f = keytone_fixture
    f.owner._read = lambda *a: pytest.fail('disabled policy inspected RAM')
    f.owner._regs = lambda *a: pytest.fail('disabled policy inspected registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.second_vbi['pending_notification'] = False
    assert f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert not f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)


def test_idle0_is_one_explicit_test_input_and_does_not_change_authored3(keytone_fixture):
    f = keytone_fixture
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.afe, f.initial, f.wt, f.sherif))
    assert idle(f) == 0 and f.word == [3, 0xFFFF]
    assert f.owner.snapshot()['issued_idle_inputs'] == 1 and f.owner.snapshot()['issued_start_replies'] == 0
    assert (bytes(f.low), bytes(f.sram), (f.afe, f.initial, f.wt, f.sherif)) == before
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_test_inputs'] == 1


@pytest.mark.parametrize('change', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(pc=IDLE_PC + 2), dict(sp=FRAME_SP + 4), dict(r2=True), dict(r2=0)])
def test_exact_idle_read_width_and_context_are_required(keytone_fixture, change):
    f = keytone_fixture
    f.owner.enabled = True
    args = dict(address=ADDRESS, width=2, pc=IDLE_PC, sp=FRAME_SP, r2=1)
    args.update(change)
    with pytest.raises(Trap): f.owner.read_override(**args)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.word.__setitem__(0, 0), lambda f: f.word.__setitem__(1, 1),
    lambda f: f.regs.__setitem__(4, 0), lambda f: f.regs.__setitem__(5, 1),
    lambda f: f.operation['operation_partial_word'].update(known_mask=0xFFFF),
    lambda f: f.initial.update(issued_test_inputs=0),
    lambda f: f.initial['invalidating_native_write'].update(value=1),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.sherif['recent'].pop(),
    lambda f: f.low.__setitem__(0x45B80, 2), lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.low.__setitem__(FRAME_SP + 0x6C, 0),
    lambda f: f.sram.__setitem__(0x6594, 0),
])
def test_changed_actual_keytone_or_prior_history_cannot_supply_idle0(keytone_fixture, change):
    f = keytone_fixture
    change(f)
    with pytest.raises(Trap): idle(f)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('change', [dict(width=True), dict(width=4), dict(value=0), dict(value=2), dict(pc=REQUEST_PC + 2)])
def test_readonly_preflight_allows_only_the_fresh_native1_and_does_not_capture_it(keytone_fixture, change):
    f = keytone_fixture
    idle(f)
    f.regs[0], f.regs[15] = 1, REQUEST_PC
    before = f.owner.snapshot(), tuple(f.word), copy.deepcopy(f.sherif)
    args = dict(address=ADDRESS, width=2, value=1, pc=REQUEST_PC, sp=FRAME_SP)
    args.update(change)
    with pytest.raises(Trap): f.owner.preflight_native_request(**args)
    assert (f.owner.snapshot(), tuple(f.word), f.sherif) == before
    assert f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert (f.owner.snapshot(), tuple(f.word), f.sherif) == before


def test_only_actual_observed_store_creates_new_request_and_initial_poll_reads_authored1(keytone_fixture):
    f = keytone_fixture
    old = copy.deepcopy(f.initial)
    initial_poll(f)
    state = f.owner.snapshot()
    assert state['recorded_native_requests'] == state['initial_authored_polls'] == 1
    assert state['issued_test_inputs'] == 1 and state['issued_start_replies'] == 0
    assert state['request']['write_ordinal'] == state['idle_input']['write_baseline'] + 1
    assert f.initial['request'] == old['request'] and f.initial['latest_input'] == old['latest_input']
    assert f.initial['invalidating_native_write']['value'] == 1 and f.word == [1, 0xFFFF]
    f.regs[5] = 1
    with pytest.raises(Trap, match='Sleep2 return'): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('ticks', [2, 3, 7])
def test_synthetic_future_wait_returns2_only_once_and_preserves_authored1(keytone_fixture, ticks):
    f = keytone_fixture
    synthetic_wait(f, ticks=ticks)
    before = copy.deepcopy((f.afe, f.initial, f.wt, f.sherif))
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.word == [1, 0xFFFF] and (f.afe, f.initial, f.wt, f.sherif) == before
    assert f.owner.snapshot()['issued_test_inputs'] == 2
    f.owner.enabled = False
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('changed', [0, 1, 2, 3])
def test_any_later_control_rewrite_invalidates_even_same1_and_survives_rollover(keytone_fixture, changed):
    f = keytone_fixture
    synthetic_wait(f)
    accepted_write(f, value=changed, pc=0x08188108)
    for n in range(70): accepted_write(f, address=0x58000500, value=n, pc=0x08180000)
    assert not any(row.get('address') == ADDRESS for row in f.sherif['recent'])
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_genuine_request_ordinal_survives_bounded_history_rollover_without_new_credit(keytone_fixture):
    f = keytone_fixture
    synthetic_wait(f)
    ordinal = f.owner.snapshot()['request']['write_ordinal']
    for n in range(70): accepted_write(f, address=0x58000500, value=n, pc=0x08180000)
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.owner.snapshot()['request']['write_ordinal'] == ordinal


@pytest.mark.parametrize('stage', ['request', 'initial-poll', 'sleep-call', 'sleep-return', 'reply'])
def test_actual_stage_chronology_cannot_be_rolled_back(keytone_fixture, stage):
    f = keytone_fixture
    if stage == 'request':
        idle(f); f.regs[0], f.regs[15] = 1, REQUEST_PC
        f.clock['now'] -= 1
        with pytest.raises(Trap): f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    elif stage == 'initial-poll':
        request(f); f.regs[0], f.regs[4], f.regs[15] = 0x58000400, 0x2BD, POLL_PC
        f.clock['now'] -= 1
        with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    elif stage == 'sleep-call':
        initial_poll(f); f.regs[0], f.regs[15] = 2, SLEEP_CALL
        f.clock['now'] -= 1
        with pytest.raises(Trap): f.owner.observe_native_instruction(SLEEP_CALL)
    elif stage == 'sleep-return':
        initial_poll(f); f.regs[0], f.regs[15] = 2, SLEEP_CALL; f.owner.observe_native_instruction(SLEEP_CALL)
        f.regs[15] = SLEEP_RETURN
        with pytest.raises(Trap): f.owner.observe_native_instruction(SLEEP_RETURN)
    else:
        synthetic_wait(f); f.clock['now'] = f.owner._sleep_return['device_tick'] - 1
        with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.regs.__setitem__(5, 2), lambda f: f.regs.__setitem__(2, 0x20),
    lambda f: f.initial['latest_input'].update(value=3),
    lambda f: f.low.__setitem__(MED_TCB + 0x18, 7),
    lambda f: f.low.__setitem__(MED_TCB + 0x74, 1),
    lambda f: f.low.__setitem__(0x45B80, 2),
])
def test_synthetic_return_does_not_allow_changed_timer_register_parent_or_analog_queue(keytone_fixture, change):
    f = keytone_fixture
    synthetic_wait(f)
    change(f)
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_missing_callback_or_request_cannot_be_bootstrapped_from_a_future_poll(keytone_fixture):
    f = keytone_fixture
    f.owner.enabled = True
    f.regs[5], f.regs[15] = 1, POLL_PC
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert not hasattr(f.owner, 'capture_existing_request')
    f.regs[:] = f.diagnostic['registers']['registers']
    assert idle(f) == 0
    f.sherif['counts']['writes'] += 1  # Deliberately missed observer; never repaired.
    f.regs[0], f.regs[15] = 1, REQUEST_PC
    with pytest.raises(Trap): f.owner.preflight_native_request(ADDRESS, 2, 1, pc=REQUEST_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['recorded_native_requests'] == 0


def test_native_actual_idle_prefix_observes_new1_and_stops_before_future_sleep_execution(keytone_fixture):
    f = keytone_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image), (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size); cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = VirtualKeytoneStart(f.image, **dict(f.kwargs, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    accesses = []
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15]); value = owner.read_override(0x58000000 + offset, width, pc=pc, sp=FRAME_SP)
        assert value is not None
        accesses.append(('read', value, pc)); return value
    def write(cpu, offset, width, value, user):
        address, pc = 0x58000000 + offset, cpu.reg_read(REGS[15])
        assert owner.preflight_native_request(address, width, value, pc=pc, sp=FRAME_SP)
        f.sherif['counts']['writes'] += 1
        f.sherif['recent'] = (f.sherif['recent'] + [dict(operation='write', address=address, width=width, pc=pc)])[-64:]
        f.word[:] = [value, 0xFFFF]
        f.initial['invalidating_native_write'] = dict(address=address, width=width, value=value, pc=pc)
        assert owner.observe_native_request(address, width, value, pc=pc, sp=FRAME_SP)
        accesses.append(('write', value, pc))
    def code(cpu, pc, size, user):
        if pc in owner.hook_pcs: owner.observe_native_instruction(pc)
        if pc == SLEEP_CALL: cpu.emu_stop()
    cpu.mmio_map(0x58000000, 0x10000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(IDLE_PC | 1, 0, count=128)
    assert accesses == [('read', 0, IDLE_PC), ('write', 1, REQUEST_PC), ('read', 1, POLL_PC)]
    assert owner.snapshot()['recorded_native_requests'] == owner.snapshot()['initial_authored_polls'] == 1
    assert owner.snapshot()['issued_test_inputs'] == 1 and owner.snapshot()['issued_start_replies'] == 0
    assert owner.snapshot()['native_sleep_call'] is not None and owner.snapshot()['native_sleep_return'] is None
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(authored_word=None), dict(sherif_snapshot=None), dict(second_vbi_snapshot=None),
    dict(operation_snapshot=None), dict(med_cycle_snapshot=None), dict(second_fir_snapshot=None),
    dict(afe_start_snapshot=None), dict(initial_ack_snapshot=None), dict(wt_stop_snapshot=None), dict(device_clock=None)])
def test_constructor_requires_typed_and_complete_actual_callbacks(keytone_fixture, change):
    f = keytone_fixture
    with pytest.raises(ValueError): VirtualKeytoneStart(f.image, **(f.kwargs | change))


def test_other_ports_delegate_and_invalid_images_fail_closed(keytone_fixture):
    f = keytone_fixture
    assert f.owner.read_override(ADDRESS + 2, 2, pc=0) is None
    assert not f.owner.write_override(ADDRESS, 2, 0, pc=0)
    with pytest.raises(ValueError): VirtualKeytoneStart(b'not firmware', **f.kwargs)
