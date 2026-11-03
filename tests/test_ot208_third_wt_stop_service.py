"""Genuine third-stop pre-store archive and labelled isolated virtual fixtures.

The original STRB and IRQ/HISR/task/ring instructions execute unchanged. The
seven IRQ pulses and42 H16 values are deliberate test conventions. No physical
DSP, cleanup completion, Home transition or desktop-key acceptance is inferred.
"""
import copy
from dataclasses import replace
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.interrupts import InterruptController
from ot208.sherif import DATA_SLICES
from ot208.virtual_third_wt_stop_service import VirtualThirdWTStopService
from ot208.virtual_wt_stop_service import (
    STOP_PC, STOP_COMMIT_PC, STOP_BYTE, OBJECT, CONTROL, MAILBOX, STATUS,
    FRAME_SP, END_COMMIT, TICK_END, TASK_END, HISR_END)
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


REGISTERS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def actual_third_stop():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_THIRD_WT_STOP_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked firmware and genuine third-stop pre-store archive are required')
    profile = load_profile(ROOT/'profiles/ot208-unlocked.toml')
    if hasattr(profile, 'third_wt_stop_policy'):
        profile = replace(profile, third_wt_stop_policy='strict', keytone_cycle_policy='strict')
    m = load_state(OT208Machine(firmware, profile), archive)
    # The final diagnostic's RAM is after a later assertion. Only this genuine
    # coherent pre-instruction archive supplies the actual original stop0.
    assert m.cpu.reg(15) == STOP_PC and m.diagnostic_memory_read(OBJECT, 2) == b'\x03\0'
    assert m.device_clock() == 365621888 and m.instruction_clock() == 199031752
    assert m.keypad.snapshot()['pressed'] == [] and m.keypad.snapshot()['edge_count'] == 8
    return m


@pytest.fixture
def fixture(actual_third_stop):
    m = actual_third_stop
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    low, sram, image = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000), m.firmware.data
    for address, size, data in ((0, len(low), low), (0x08000000, len(image), image), (0x40000000, len(sram), sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, m.cpu.cpsr)
    for n, reg in enumerate(REGISTERS): cpu.reg_write(reg, m.cpu.reg(n))
    first, second = copy.copy(m.virtual_wt_stop_service), copy.copy(m.virtual_second_wt_stop_service)
    for owner in (first, second):
        owner._read, owner._regs = cpu.mem_read, lambda n: cpu.reg_read(REGISTERS[n])
    tone1, tone2 = copy.deepcopy((m.virtual_keytone_start.snapshot(), m.virtual_second_keytone_start.snapshot()))
    parents = {name: copy.deepcopy(getattr(m, name).snapshot()) for name in (
        'virtual_initial_playback_ack', 'afe_pending_audio_start',
        'vbi_pending_audio_notification', 'analog_audio_power_request')}
    words, authority = copy.deepcopy(m.board.sherif.known_words), copy.deepcopy(m.board.sherif.snapshot())
    clock, pulses = {'now': m.device_clock()}, []
    kwargs = dict(memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGISTERS[n]),
        first_wt_snapshot=first.snapshot, second_wt_snapshot=second.snapshot,
        first_keytone_snapshot=lambda: tone1, second_keytone_snapshot=lambda: tone2,
        initial_ack_snapshot=lambda: parents['virtual_initial_playback_ack'],
        afe_start_snapshot=lambda: parents['afe_pending_audio_start'],
        vbi_snapshot=lambda: parents['vbi_pending_audio_notification'],
        analog_power_snapshot=lambda: parents['analog_audio_power_request'], sherif_snapshot=lambda: authority,
        authored_word=lambda address: (words[address], 0xFFFF), device_clock=lambda: clock['now'],
        on_irq=lambda: pulses.append(clock['now']))
    owner = VirtualThirdWTStopService(image, **kwargs)
    return SimpleNamespace(cpu=cpu, low=low, sram=sram, image=image, first=first, second=second,
        tone1=tone1, tone2=tone2, parents=parents, words=words, authority=authority,
        clock=clock, pulses=pulses, kwargs=kwargs, owner=owner, machine=m)


def observe_request(f):
    writes = []
    def code(cpu, pc, width, user):
        if pc == STOP_PC:
            f.first.observe_native_instruction(pc)
            f.second.observe_native_instruction(pc)
            assert f.owner.observe_native_instruction(pc)
        elif pc == STOP_COMMIT_PC:
            f.clock['now'] += 1
            assert f.owner.observe_native_instruction(pc)
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_SP)
        writes.append((address, width, value, pc))
        f.first.observe_native_store(address, width, value, pc=pc, sp=sp)
        f.second.observe_native_store(address, width, value, pc=pc, sp=sp)
        f.owner.observe_native_store(address, width, value, pc=pc, sp=sp)
    hooks = (f.cpu.hook_add(UC_HOOK_CODE, code, begin=STOP_PC, end=STOP_COMMIT_PC),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE))
    try:
        f.cpu.emu_start(STOP_PC|1, 0, count=2)
    finally:
        for hook in hooks: f.cpu.hook_del(hook)
    return writes


def test_genuine_native_third_strb_creates_only_a_disabled_fresh_token(fixture):
    f = fixture
    old = copy.deepcopy((f.first.snapshot(), f.second.snapshot(), f.tone1, f.tone2, f.parents))
    assert observe_request(f) == [(STOP_BYTE, 1, 1, STOP_PC)]
    expected = bytearray(f.low)
    expected[STOP_BYTE] = 1  # Expected actual STRB difference, not a guest edit.
    assert bytes(f.cpu.mem_read(0, len(f.low))) == expected
    assert bytes(f.cpu.mem_read(0x40000000, len(f.sram))) == f.sram
    state = f.owner.snapshot()
    assert state['request']['source'] == 'continuously-observed-third-native-store'
    assert state['recorded_native_stop_requests'] == 1 and state['enabled'] is False
    assert state['virtual_inputs'] == [] and state['issued_notifications'] == 0
    f.clock['now'] += 1000000
    assert not f.owner.advance() and f.owner.next_deadline() is None and not f.pulses
    assert f.owner.read_override(CONTROL, 2, pc=0x080DCBB6) is None
    assert f.first.snapshot()['request'] == old[0]['request']
    assert f.first.snapshot()['virtual_inputs'] == old[0]['virtual_inputs']
    assert f.second.snapshot()['request'] == old[1]['request']
    assert f.second.snapshot()['virtual_inputs'] == old[1]['virtual_inputs']
    assert (f.tone1, f.tone2, f.parents) == old[2:]


def test_old_cycles_delegate_without_guest_memory_inspection(fixture):
    f = fixture
    f.tone2['issued_test_inputs'] = 0
    f.owner._read = lambda *args: pytest.fail('older cycle inspected third End context')
    assert not f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.read_override(CONTROL, 2, pc=0x08188112) is None
    assert not f.owner.advance() and not f.pulses


def test_missing_pre_or_store_history_cannot_be_imported_from_committed_flag(fixture):
    f = fixture
    f.cpu.mem_write(STOP_BYTE, b'\1')  # Explicit malformed unit future, not runtime evidence.
    f.cpu.reg_write(arm.UC_ARM_REG_PC, STOP_COMMIT_PC)
    assert not f.owner.observe_native_instruction(STOP_COMMIT_PC)
    assert f.owner.snapshot()['request'] is None and not f.owner.advance()
    assert not hasattr(f.owner, 'capture_existing_request')


@pytest.mark.parametrize('address,data', [
    (0x1C9EC, struct.pack('<I', 0x0828AFE4)), (0x1C9F0, struct.pack('<I', 0x85)),
    (0x1C54C+0x234, b'\1'), (0x45BB4, struct.pack('<I', 4)),
    (0x45B7C, struct.pack('<I', 3)), (0x45B80, struct.pack('<I', 3)),
    (0x735C, b'1\0*\0\0\0'), (0x735E, b'2\0'), (0x42DF0, b'\0'),
    (0x42E38, b'\4'), (0x42E39, b'\7'), (0x42E00, b'\0\x16'),
    (0x293E8, bytes(4)), (0x46510, bytes(4)), (0xFC90, b'\x12\0'),
    (0x6B63C, b'\1'), (0x08030E20, b'\0\0'),
])
def test_other_key_editor_asset_channels_queue_registration_or_code_reject_capture(fixture, address, data):
    f = fixture
    f.cpu.mem_write(address, data)
    with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['request'] is None and not f.pulses


@pytest.mark.parametrize('change', [
    lambda f: f.tone1.update(issued_test_inputs=1),
    lambda f: f.tone2['request'].update(source='held-request'),
    lambda f: f.tone2.update(accepted_native_store=None),
    lambda f: f.tone2['native_request_commit'].update(pc=0x08188108),
    lambda f: f.tone2['native_sleep_return'].update(kernel_clock=1868),
    lambda f: f.tone2['start_reply'].update(iteration=2),
    lambda f: f.tone2.update(invalidating_native_write={'value': 3}),
    lambda f: f.tone1.update(observed_absolute_writes=0),
    lambda f: f.parents['virtual_initial_playback_ack'].update(issued_test_inputs=0),
    lambda f: f.parents['afe_pending_audio_start'].update(pending_engine_request=False),
    lambda f: f.parents['analog_audio_power_request']['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.parents['analog_audio_power_request']['captured_second_keytone_zero'].update(value=1),
    lambda f: f.authority['counts'].update(writes=0),
])
def test_changed_old_spent_budget_or_native_request_history_cannot_create_credit(fixture, change):
    f = fixture
    change(f)
    with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['request'] is None and not f.pulses


@pytest.mark.parametrize('owner_name,change', [
    ('first', dict(issued_notifications=6)), ('second', dict(issued_notifications=8)),
    ('first', dict(invalidating_stop_write={'value': 1})),
    ('second', dict(invalidating_stop_write={'pc': STOP_PC, 'reason': 'repeated playing stop'})),
])
def test_exact_old_stop_retirement_and_budgets_are_required(fixture, owner_name, change):
    f = fixture
    state = getattr(f, owner_name).snapshot() | change
    setattr(f.owner, '_first_wt' if owner_name == 'first' else '_second_wt', lambda: state)
    if 'issued_notifications' in change:
        assert not f.owner.observe_native_instruction(STOP_PC)
    else:
        with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['request'] is None


@pytest.mark.parametrize('kind', ['width', 'pc', 'value', 'sp', 'replay'])
def test_exact_native_store_shape_and_single_observation(fixture, kind):
    f = fixture
    assert f.owner.observe_native_instruction(STOP_PC)
    args = dict(address=STOP_BYTE, width=1, value=1, pc=STOP_PC, sp=FRAME_SP)
    if kind == 'replay':
        assert f.owner.observe_native_store(**args)
        with pytest.raises(Trap): f.owner.observe_native_store(**args)
    else:
        args[kind] += 1
        with pytest.raises(Trap): f.owner.observe_native_store(**args)
    assert f.owner.snapshot()['request'] is None and not f.pulses


def test_unchanged_paused_preinstruction_is_idempotent_but_changed_time_retires_it(fixture):
    f = fixture
    assert f.owner.observe_native_instruction(STOP_PC)
    before = f.owner.snapshot()
    assert f.owner.observe_native_instruction(STOP_PC) and f.owner.snapshot() == before
    f.clock['now'] += 1
    assert not f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['invalidating_stop_write']['reason'] == 'repeated third playing stop'
    assert not f.owner.advance() and not f.pulses


@pytest.mark.parametrize('kind', ['missing-request', 'wrong-event', 'wrong-stage'])
def test_control3_preflight_does_not_capture_or_relax_unproved_output(fixture, kind):
    f = fixture
    if kind == 'missing-request':
        assert not f.owner.preflight_native_control_output(CONTROL, 2, 3, pc=0x080DCCA8)
    else:
        observe_request(f)
        f.owner.enabled = True
        f.owner._event, f.owner._stage = (5, 7) if kind == 'wrong-event' else (6, 6)
        f.cpu.reg_write(arm.UC_ARM_REG_PC, 0x080DCCA8)
        with pytest.raises(Trap): f.owner.preflight_native_control_output(CONTROL, 2, 3, pc=0x080DCCA8)
    assert f.owner.snapshot()['captured_native_control3'] is None and not f.pulses


@pytest.mark.parametrize('queue', [2, 4, 5, 7])
def test_third_end_commit_cannot_borrow_an_older_or_future_queue(fixture, queue):
    f = fixture
    observe_request(f)
    # Explicit guard fixture only: no claim a native completion happened.
    f.owner._event = f.owner._stage = 7
    f.owner._completed = 7
    f.owner._inputs = [dict(ordinal=n+1) for n in range(7)]  # Labelled unit guard scaffolding.
    f.owner._tick_done = f.owner._hisr_done = True
    f.owner._end_store = True
    f.owner._vbi_stop = dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    f.cpu.mem_write(OBJECT, b'\2\0')
    f.cpu.mem_write(0x45BAC, struct.pack('<4I', 0, 0, queue, queue))
    f.cpu.reg_write(arm.UC_ARM_REG_PC, END_COMMIT)
    with pytest.raises(Trap): f.owner.observe_native_instruction(END_COMMIT)
    assert not f.owner.snapshot()['native_state2_observed']


def synthetic_dequeued_shutdown(f):
    """Guard fixture only: future MCU output context, never live completion."""
    observe_request(f)
    f.owner.enabled = True
    f.owner._event = f.owner._stage = f.owner._completed = 7
    f.owner._tick_done = f.owner._hisr_done = True
    f.owner._inputs = [dict(ordinal=n+1, logical_source=31, mailbox=MAILBOX,
        notification=19, control=2 if n < 6 else 0, device_tick=f.clock['now']+n+1) for n in range(7)]
    clear = dict(address=STOP_BYTE, width=1, value=0, pc=0x0813D390)
    f.owner._native_clear = copy.deepcopy(clear)
    f.first._invalid = copy.deepcopy(clear)
    f.second._invalid = copy.deepcopy(clear)
    control = dict(address=CONTROL, width=2, value=3, pc=0x080DCCA8)
    f.owner._control_stop = control
    f.words[CONTROL] = 3
    f.authority['counts']['writes'] += 1
    f.parents['virtual_initial_playback_ack']['invalidating_native_write'] = copy.deepcopy(control)
    for tone in (f.tone1, f.tone2):
        tone['observed_absolute_writes'] += 1
        tone['invalidating_native_write'] = copy.deepcopy(control)
    f.cpu.mem_write(OBJECT, b'\x05\0')
    f.cpu.mem_write(0x45BAC, struct.pack('<4I', 0, 0, 6, 6))
    f.cpu.mem_write(0x45B78, b'\1')
    f.cpu.mem_write(0x45BE4, struct.pack('<2I', 0x080D97F5, 0))
    sp = 0x40005BE8
    for n, value in {0: 0, 1: 0x839, 2: 0x80320000, 4: 0x45BAC, 13: sp, 15: 0x080D9844}.items():
        f.cpu.reg_write(REGISTERS[n], value)
    f.cpu.mem_write(sp, struct.pack('<2I', 0x45BAC, 0x080D977F))
    f.cpu.mem_write(sp+36, struct.pack('<I', 0x40003255))
    return sp


def test_exact_third839_guard_captures_pending_output_without_claiming_state2(fixture):
    f = fixture
    sp = synthetic_dequeued_shutdown(f)
    before = bytes(f.cpu.mem_read(0, len(f.low))), bytes(f.cpu.mem_read(0x40000000, len(f.sram)))
    assert f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)
    assert f.owner.snapshot()['captured_pending_vbi839'] == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert f.owner.snapshot()['native_state2_observed'] is False
    assert (bytes(f.cpu.mem_read(0, len(f.low))), bytes(f.cpu.mem_read(0x40000000, len(f.sram)))) == before
    with pytest.raises(Trap): f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)


@pytest.mark.parametrize('kind', ['producer', 'consumer', 'old-slot-only', 'argument', 'clock-request',
    'missing-tick', 'missing-hisr', 'missing-input', 'width', 'value', 'pc', 'frame'])
def test_839_guard_requires_this_sixth_dequeue_and_completed_seven_input_history(fixture, kind):
    f = fixture
    sp = synthetic_dequeued_shutdown(f)
    args = dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844, sp=sp)
    if kind == 'producer': f.cpu.mem_write(0x45BB4, struct.pack('<I', 5))
    elif kind == 'consumer': f.cpu.mem_write(0x45BB8, struct.pack('<I', 5))
    elif kind == 'old-slot-only': f.cpu.mem_write(0x45BE4, bytes(8))
    elif kind == 'argument': f.cpu.mem_write(0x45BE8, struct.pack('<I', 1))
    elif kind == 'clock-request': f.cpu.mem_write(0x45B78, b'\0')
    elif kind == 'missing-tick': f.owner._tick_done = False
    elif kind == 'missing-hisr': f.owner._hisr_done = False
    elif kind == 'missing-input': f.owner._inputs.pop()
    elif kind == 'frame': f.cpu.mem_write(sp+36, bytes(4))
    else: args[kind] += 1
    with pytest.raises(Trap): f.owner.write_override(**args)
    assert f.owner.snapshot()['captured_pending_vbi839'] is None
    assert not f.owner.snapshot()['native_state2_observed']


def test_original_end_strb_must_execute_before_third_native_state2_is_observed(fixture):
    """Isolated original STRB with explicit future software guard scaffolding."""
    f = fixture
    sp = synthetic_dequeued_shutdown(f)
    assert f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)
    f.cpu.reg_write(arm.UC_ARM_REG_R4, OBJECT)
    f.cpu.reg_write(arm.UC_ARM_REG_R6, 2)
    f.cpu.reg_write(arm.UC_ARM_REG_LR, 0x081CA423)
    seen = []
    def code(cpu, pc, size, user):
        if pc in (0x0813D328, END_COMMIT):
            seen.append(pc)
            assert f.owner.observe_native_instruction(pc)
        if pc == END_COMMIT: cpu.emu_stop()
    f.cpu.hook_add(UC_HOOK_CODE, code)
    f.cpu.emu_start(0x0813D328|1, 0, count=2)
    assert seen == [0x0813D328, END_COMMIT]
    assert bytes(f.cpu.mem_read(OBJECT, 2)) == b'\2\0'
    assert f.owner.snapshot()['native_state2_observed'] is True


def test_retired_third_owner_never_inspects_a_later_end_commit(fixture):
    f = fixture
    f.owner._end_store = True
    f.owner._invalid = dict(pc=STOP_PC, reason='repeated third playing stop')
    f.cpu.reg_write(arm.UC_ARM_REG_PC, END_COMMIT)
    f.owner._read = lambda *args: pytest.fail('retired third owner inspected later native queue')
    assert not f.owner.observe_native_instruction(END_COMMIT)


@pytest.mark.parametrize('name', [
    'memory_read', 'registers', 'first_wt_snapshot', 'second_wt_snapshot', 'first_keytone_snapshot',
    'second_keytone_snapshot', 'initial_ack_snapshot', 'afe_start_snapshot', 'vbi_snapshot',
    'analog_power_snapshot', 'sherif_snapshot', 'authored_word', 'device_clock', 'on_irq'])
def test_constructor_requires_actual_typed_provenance_callbacks(fixture, name):
    with pytest.raises(ValueError): VirtualThirdWTStopService(fixture.image, **(fixture.kwargs | {name: None}))


def test_seven_finite_inputs_execute_original_third_irq_hisr_task_and_enqueue_shutdown(fixture):
    """Chosen IRQ-bank/timing fixture; original producer and software paths."""
    f, cpu, m = fixture, fixture.cpu, fixture.machine
    controller = InterruptController(reset_mask=m.interrupts.mask, reset_mode=m.interrupts.mode)
    controller.config = dict(m.interrupts.config)
    pulses = []
    def irq():
        pulses.append(f.clock['now'])
        controller.request(31)
    f.owner = VirtualThirdWTStopService(f.image, **(f.kwargs | dict(on_irq=irq)))
    observe_request(f)
    f.owner.enabled = True  # Isolated explicitly virtual fixture; no live profile execution.
    backing, accesses, hits = dict(m.board.config), [], []
    run = {'predicate': lambda: False, 'interrupted': False, 'stopped': False}
    def read(cpu, offset, width, base):
        address, pc = base+offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        value = f.owner.read_override(address, width, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP))
        if value is None:
            if base == 0x80020000: value = controller.read(address, width)
            elif (address, width) == (0x80000114, 2): value = backing[address]
            elif (address, width) == (0x80200000, 2): value = m.tdma_clock.counter
            else: raise AssertionError(f'Unowned isolated read {address:08X}/{width} at {pc:08X}')
        accesses.append(('read', address, width, value, pc))
        return value
    def write(cpu, offset, width, value, base):
        address, pc = base+offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        accesses.append(('write', address, width, value, pc))
        if f.owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP)): return
        if base == 0x80020000: controller.write(address, width, value)
        elif (address, width, value) == (0x80000114, 2, 0): backing[address] = value
        elif (address, width, value) == (0x80040008, 2, 0x1971): pass  # Existing native watchdog output.
        elif width == 2 and any(begin <= address < end for begin, end in DATA_SLICES):
            f.words[address] = value  # Actual MCU stores alone update this fixture authority.
            f.authority['counts']['writes'] += 1
            for tone in (f.tone1, f.tone2): tone['observed_absolute_writes'] += 1
            if address == CONTROL:
                record = dict(address=address, width=width, value=value, pc=pc)
                f.parents['virtual_initial_playback_ack']['invalidating_native_write'] = record
                f.tone1['invalidating_native_write'] = copy.deepcopy(record)
                f.tone2['invalidating_native_write'] = copy.deepcopy(record)
        else: raise AssertionError(f'Unowned isolated write {address:08X}/{width}={value:X} at {pc:08X}')
    for base in (0x80000000, 0x80020000, 0x80040000, 0x80200000, 0x80320000, 0x50000000, 0x58000000):
        cpu.mmio_map(base, 0x1000, read, base, write, base)
    def observer(cpu, pc, width, user):
        f.clock['now'] += 1
        if pc in f.owner.hook_pcs:
            f.first.observe_native_instruction(pc)
            f.second.observe_native_instruction(pc)
            f.owner.observe_native_instruction(pc)
        if pc in (0x080E9BAC, 0x080F1090, 0x080DCBB0, 0x080DCD14, 0x0813D36C): hits.append(pc)
        if run['predicate']():
            run['stopped'] = True
            cpu.emu_stop()
        elif controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x80:
            run['interrupted'] = True
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_SP)
        for owner in (f.first, f.second, f.owner): owner.observe_native_store(address, width, value, pc=pc, sp=sp)
    cpu.hook_add(UC_HOOK_CODE, observer)
    cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE)
    cpsr = cpu.reg_read(arm.UC_ARM_REG_CPSR)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x92)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0x400053AC)  # Explicit isolated IRQ-stack choice.
    cpu.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
    def execute_until(predicate):
        run.update(predicate=predicate, stopped=False)
        for _ in range(64):
            if controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x80:
                saved, pc = cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC)
                cpu.reg_write(arm.UC_ARM_REG_CPSR, (saved & ~0x3F)|0x92)
                cpu.reg_write(arm.UC_ARM_REG_SPSR, saved)
                cpu.reg_write(arm.UC_ARM_REG_LR, pc+4)
                cpu.reg_write(arm.UC_ARM_REG_PC, 0x40000D78)
            run['interrupted'] = False
            pc, cpsr = cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_CPSR)
            cpu.emu_start(pc | (1 if cpsr & 0x20 else 0), 0, count=100000)
            if run['stopped']: return
            assert run['interrupted'], 'unexpected isolated native boundary'
        pytest.fail('third-stop isolated fixture exceeded its finite software boundary')
    progress = []
    for event in range(1, 8):
        f.clock['now'] = max(f.clock['now']+1, f.owner.next_deadline())
        assert f.owner.advance()
        execute_until(lambda event=event: f.owner._completed == event)
        progress.append((bytes(cpu.mem_read(OBJECT, 2)), bytes(cpu.mem_read(0x6B63C, 2))))
    execute_until(lambda: cpu.reg_read(arm.UC_ARM_REG_PC) == 0x080D9FE8
        and bytes(cpu.mem_read(0x45BB4, 8)) == struct.pack('<2I', 6, 5))
    assert len(pulses) == 7
    assert progress == [(b'\x05\0', bytes((head, 4))) for head in (0, 1, 2, 3, 4, 4, 4)]
    assert hits.count(0x080E9BAC) == hits.count(0x080F1090) == hits.count(0x080DCBB0) == 7
    assert hits.count(0x080DCD14) == 2 and 0x0813D36C in hits
    assert [row[3] for row in accesses if row[0] == 'read' and row[1] == CONTROL] == [2]*6+[0]
    assert [row[3] for row in accesses if row[0] == 'read' and row[1] == MAILBOX] == [19]*7
    owned = {STATUS, 0x58000004, MAILBOX, 0x5800000A, 0x5800000C, CONTROL}
    assert len([row for row in accesses if row[0] == 'read' and row[1] in owned]) == 42
    assert all(row[2] == 2 for row in accesses if row[0] == 'read' and row[1] in owned)
    assert f.words[CONTROL] == 3
    assert bytes(cpu.mem_read(0x45BE4, 8)) == struct.pack('<2I', 0x080D97F5, 0)
    assert f.owner.snapshot()['native_state2_observed'] is False
    assert f.owner.snapshot()['captured_pending_vbi839'] is None
    assert f.owner.next_deadline() is None
    assert f.first.snapshot()['issued_notifications'] == f.second.snapshot()['issued_notifications'] == 7
    assert f.tone1['issued_test_inputs'] == f.tone2['issued_test_inputs'] == 2
    assert f.parents['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    # No frame pulse, queue-consumer change, audio-off callback or native state2
    # is supplied by this test. Later unknown cleanup remains diagnostic.
