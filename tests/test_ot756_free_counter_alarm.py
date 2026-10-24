"""Owned virtual comparator contracts; controlled fragments are not phone boot.

Task/installation records in these fixtures are synthetic preconditions. The
programmer and IRQ tests execute the original instructions, including the real
BL, exception vector, dispatcher, handler and exception return.
"""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import free_counter_alarm as alarm_module
from ot756 import state as state_module
from ot756.free_counter_alarm import CONTROL, PARTS, STATUS, SOURCE, OWNER, LOG_MASK, RAW_MASK
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import until


TCB, STACK_BASE, STACK_SIZE, S = 0x1B7C, 0x38000, 0x1000, 0x38F00
HANDLER_SP, DISPATCH_BASE, INTERRUPTED = 0x3C2E8, 0x3C2FC, 0x38E80
BIT, COUNTER_BASE = 1 << SOURCE, 0x0600D000
SITES = (0x03B5E38E, 0x03B5E392, 0x03B5E398, 0x03B5E39E, 0x03B5E3A2)


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def seed(machine):
    """Explicit synthetic valid task/controller ownership, not native creation."""
    for address, value in ((0x660, 0x1A3C), (0x664, 50), (0x668, 0x40),
                           (0x2D30, TCB), (0x2D34, 1), (0x3C324, 0x16F85)):
        machine.w32(address, value)
    machine.write(TCB, bytes(0x40))
    machine.w32(TCB + 0x18, STACK_BASE)
    machine.w32(TCB + 0x1C, STACK_SIZE)
    machine.write(S, bytes(16))
    machine.w32(S + 4, 0x6026)  # Opaque saved r5, as in the actual026 frame.
    machine.w32(S + 12, 0x03B5E433)
    irq = machine.board.interrupts
    irq.initialization_control = 0
    irq.configuration[SOURCE] = 0x12
    irq.depth = 1
    at(machine, 0, target=3, interval=3)
    return machine


@pytest.fixture
def setup(controlled_library):
    return seed(controlled_library)


def component(machine):
    return machine.board.free_counter_alarm


def advance(machine, ticks):
    machine.board.timers.advance(ticks)
    component(machine).observe_epoch()
    machine.board.frame_clock.observe_epoch()
    machine.board.card_channel_transport.advance(
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs)
    machine.board.uart.advance(machine.board.timers.elapsed_ticks,machine.board.timers.epochs)


def at(machine, step, *, target=None, interval=None):
    alarm = component(machine)
    if target is None:
        target = alarm.staging['full_target']
    if interval is None:
        interval = alarm.staging['owner']['interval']
    registers = {0: target, 1: COUNTER_BASE, 2: 1, 4: machine.board.interrupts.depth,
                 5: interval, 10: STACK_BASE, 13: S, 14: 0x03B5E389}
    if step == 1: registers[3] = (target << 15) & 0xFFFFFFFF
    elif step == 2: registers[3] = ((target << 15) & 0xFFFFFFFF) >> 16
    elif step == 3: registers[0] = ((target << 7) & 0xFFFFFFFF) >> 24
    elif step == 4: registers[0] = 0
    for register, value in registers.items(): machine.cpu.set_reg(register, value)
    machine.cpu.branch(SITES[step] | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)


def store(machine, step):
    at(machine, step)
    alarm = component(machine)
    address = CONTROL if step in (0, 4) else PARTS[step - 1]
    value = (1 if step == 0 else 0) if address == CONTROL else alarm.packing(alarm.staging['target'])[step - 1]
    machine.board.write(address, 2, value)


def arm(machine, *, interval=3, target=None):
    if target is None: target = ((machine.board.timers.counter >> 15) + interval) & 0xFFFFFFFF
    at(machine, 0, target=target, interval=interval)
    machine.board.write(CONTROL, 2, 1)
    for step in range(1, 5): store(machine, step)
    return component(machine).committed['deadline']


def handler(machine, *, first=True):
    """Synthetic already-pushed dispatcher frame for protocol-only tests."""
    if first:
        machine.write(HANDLER_SP, bytes(16))
        machine.w32(HANDLER_SP + 12, 0x214)
        machine.write(INTERRUPTED, bytes(0x34))
        machine.w32(INTERRUPTED, 0x53)
        machine.w32(INTERRUPTED + 0x30, 0x03B5E5E8)
        machine.w32(DISPATCH_BASE + 0xFC, INTERRUPTED)
    machine.write(0x2D35, b'\1')
    machine.board.interrupts.depth = 0
    for reg, value in ((4, 0x03166ADC), (5, 0x06004020), (8, DISPATCH_BASE),
                       (10, STACK_BASE), (13, HANDLER_SP), (14, 0x214)):
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch((0x16F88 if first else 0x16FA4) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)


def due(machine):
    deadline = arm(machine)
    advance(machine, deadline - machine.board.timers.elapsed_ticks)
    assert component(machine).phase == 'due'


def first_status(machine):
    handler(machine)
    assert machine.board.read(STATUS, 2) == 1


def protected(machine):
    return (architecture(machine), deepcopy({key: value for key, value in vars(component(machine)).items()
            if key not in ('machine', 'firmware')}), machine.board.interrupts.snapshot(),
            deepcopy({key: value for key, value in vars(machine.board.timers).items() if key not in ('trace','_machine')}),
            machine.read(S, 16), machine.read(HANDLER_SP, 16), machine.read(INTERRUPTED, 0x34),
            machine.read(0x6026, 2), machine.flash.snapshot(), machine.device_transaction)


def test_virtual_idle_has_no_deadline_cause_or_clock_work(setup):
    machine = setup
    alarm = component(machine)
    assert alarm.phase == 'idle' and alarm.generation == 0
    assert alarm.committed is alarm.staging is alarm.handler is alarm.ack is None
    assert machine.board.interrupts.owners[SOURCE] == OWNER
    before = protected(machine)
    alarm.observe_epoch()
    assert protected(machine) == before
    json.dumps(alarm.summary())
    alarm.validate_state()


@pytest.mark.parametrize('interval', (1, 0x0116E3AB, LOG_MASK))
def test_full_native_interval_including_above_half_range_has_exact_packed_deadline(setup, interval):
    machine = setup
    before = machine.read(0x6026, 2), architecture(machine), machine.flash.snapshot()
    deadline = arm(machine, interval=interval)
    alarm = component(machine)
    assert alarm.phase == 'armed' and alarm.generation == 1
    assert deadline == interval << 15
    assert alarm.committed['parts'] == [(interval << 15) & 0xFFFF, (interval >> 1) & 0xFFFF, (interval >> 17) & 0xFF]
    assert machine.read(0x6026, 2) == before[0] and machine.flash.snapshot() == before[2]
    assert machine.board.interrupts.causes == 0
    alarm.validate_state()


@pytest.mark.parametrize('start,interval', ((RAW_MASK - 0x17FFF, 4), ((1 << 48) - 0x17FFF, 4)))
def test_deadline_wrap_uses_absolute_elapsed_time_and_exact_one_source7_cause(setup, start, interval):
    machine = setup
    advance(machine, start)
    deadline = arm(machine, interval=interval)
    advance(machine, deadline - machine.board.timers.elapsed_ticks - 1)
    assert component(machine).phase == 'armed' and machine.board.interrupts.causes == 0
    advance(machine, 1)
    assert component(machine).phase == 'due' and machine.board.interrupts.causes == BIT
    expected_counter = deadline & machine.board.timers.COUNTER_MASK
    assert machine.board.timers.counter == expected_counter
    advance(machine, 100)
    assert machine.board.interrupts.causes == BIT and component(machine).generation == 1


def test_pending_cause_survives_masks_gates_and_cpsr_masks_with_fiq_independent(setup):
    machine = setup
    due(machine)
    irq = machine.board.interrupts
    before = architecture(machine)
    assert irq.causes == BIT and not irq.pending_irq
    irq.mask &= ~BIT
    assert irq.causes == BIT and not irq.eligible_irq(0x53)  # Gate is still held.
    irq.depth = 0
    assert irq.eligible_irq(0x53) and not irq.eligible_irq(0x93)
    irq.mask |= BIT
    assert not irq.eligible_irq(0x53) and irq.causes == BIT
    assert architecture(machine) == before


def test_staging_preserves_prior_deadline_and_cannot_acknowledge_its_expiry(setup):
    machine = setup
    old = arm(machine, interval=2)
    committed = deepcopy(component(machine).committed)
    at(machine, 0, target=4, interval=4)
    machine.board.write(CONTROL, 2, 1)
    store(machine, 1)
    assert component(machine).committed == committed and component(machine).generation == 1
    advance(machine, old)
    assert component(machine).phase == 'due' and machine.board.interrupts.causes == BIT
    store(machine, 2); store(machine, 3); at(machine, 4)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(CONTROL, 2, 0)
    assert protected(machine) == before
    assert component(machine).committed == committed


def test_future_reprogram_commits_only_after_all_original_halfwords(setup):
    machine = setup
    arm(machine, interval=3)
    first = deepcopy(component(machine).committed)
    at(machine, 0, target=5, interval=5); machine.board.write(CONTROL, 2, 1)
    for step in (1, 2, 3):
        store(machine, step)
        assert component(machine).committed == first
    store(machine, 4)
    assert component(machine).generation == 2
    assert component(machine).committed['deadline'] == 5 << 15


@pytest.mark.parametrize('changed', ('pc', 'lr', 'mode', 'state', 'saved-return', 'stack', 'tcb',
                                    'r10', 'gate', 'source', 'slot', 'image', 'copied-code', 'lifetime'))
def test_programmer_requires_image_code_real_frame_and_task_gate_ownership(setup, changed):
    machine = setup
    if changed == 'pc': machine.cpu.branch(0x03B5E391)
    elif changed == 'lr': machine.cpu.set_reg(14, 0x03B5E38B)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'saved-return': machine.w32(S + 12, 0x03B5E45D)
    elif changed == 'stack': machine.w32(TCB + 0x1C, S - STACK_BASE + 12)
    elif changed == 'tcb': machine.w32(0x2D30, TCB + 2)
    elif changed == 'r10': machine.cpu.set_reg(10, STACK_BASE + 4)
    elif changed == 'gate': machine.board.interrupts.depth = 0
    elif changed == 'source': machine.cpu.set_reg(1, COUNTER_BASE + 4)
    elif changed == 'slot': machine.w32(0x3C324, 0x16F87)
    elif changed == 'image':
        image = machine.firmware
        raw = image.file_data[:-1] + bytes([image.file_data[-1] ^ 1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=image.sha256)
    elif changed == 'copied-code': machine.memory.write_code(0x16F84, b'\0\0')
    elif changed == 'lifetime': machine.remapped = False
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(CONTROL, 2, 1)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('out-of-order', 'width', 'source-upper', 'frame-toctou', 'same-pc-cancel'))
def test_partial_transaction_rechecks_order_width_full_register_and_captured_frame(setup, changed):
    machine = setup
    machine.board.write(CONTROL, 2, 1)
    at(machine, 1)
    address, width, value = PARTS[0], 2, 0x8000
    if changed == 'out-of-order': address = PARTS[1]
    elif changed == 'width': width = 4
    elif changed == 'source-upper': machine.cpu.set_reg(3, machine.cpu.reg(3) ^ 0x10000)
    elif changed == 'frame-toctou': machine.w32(S, 7)
    elif changed == 'same-pc-cancel': address, value = CONTROL, 0
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(address, width, value)
    assert protected(machine) == before


@pytest.mark.parametrize('target,interval', ((0, 1), (2, 1), (1, 0), (1, LOG_MASK + 1)))
def test_equal_past_ambiguous_or_unbounded_target_does_not_arm(setup, target, interval):
    machine = setup
    at(machine, 0, target=target, interval=interval)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(CONTROL, 2, 1)
    assert protected(machine) == before


@pytest.mark.parametrize('shape', ('foreign', 'wrong-address', 'wide', 'float', 'list'))
def test_no_approximate_board_write_lease_or_foreign_transaction_is_borrowed(setup, shape):
    machine = setup
    transaction = {'foreign': (object(), CONTROL, CONTROL + 2),
        'wrong-address': (machine.board, CONTROL - 2, CONTROL),
        'wide': (machine.board, CONTROL, CONTROL + 4),
        'float': (machine.board, float(CONTROL), float(CONTROL + 2)),
        'list': [machine.board, CONTROL, CONTROL + 2]}[shape]
    machine.device_transaction = transaction
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(CONTROL, 2, 1)
    assert protected(machine) == before and machine.device_transaction is transaction


def test_exact_board_write_transaction_is_owned_only_for_its_live_store(setup):
    machine = setup
    transaction = (machine.board, CONTROL, CONTROL + 2)
    machine.device_transaction = transaction
    machine.board.write(CONTROL, 2, 1)
    assert component(machine).staging is not None and machine.device_transaction is transaction
    with pytest.raises(ValueError): component(machine).validate_state()
    machine.device_transaction = None
    component(machine).validate_state()


def test_completed_readback_excludes_partial_halves_and_reads_do_not_advance_time(setup):
    machine = setup
    arm(machine)
    committed = deepcopy(component(machine).committed)
    at(machine, 0, target=5, interval=5); machine.board.write(CONTROL, 2, 1)
    store(machine, 1)
    before = machine.board.timers.counter, machine.board.timers.epochs
    for index, address in enumerate(PARTS):
        machine.cpu.set_reg(0, COUNTER_BASE); machine.cpu.set_reg(14, 0x03B5E4B7)
        machine.cpu.set_reg(5, 0); machine.cpu.set_reg(6, 0x6026)
        machine.cpu.branch(alarm_module.READ_SITES[index] | 1)
        assert machine.board.read(address, 2) == committed['parts'][index]
    assert (machine.board.timers.counter, machine.board.timers.epochs) == before
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(CONTROL, 2)
    assert protected(machine) == before


def test_owned_status_is_delayed_generation_specific_and_does_not_write_native_shadow(setup):
    machine = setup
    due(machine)
    machine.board.interrupts.set_source(19, True, owner='deferred-work')
    machine.write(0x03166AE6, b'\xA5\x5A')
    first_status(machine)
    assert machine.read(0x03166AE6, 2) == b'\xA5\x5A'
    assert machine.board.interrupts.causes == BIT | (1 << 19)
    handler(machine, first=False)
    clock = machine.board.timers.counter, machine.board.timers.epochs
    for _ in range(3): assert machine.board.read(STATUS, 2) == 1
    assert (machine.board.timers.counter, machine.board.timers.epochs) == clock
    # A nested CPU context does not invalidate the captured native handler.
    machine.cpu.set_reg(13, S); machine.cpu.branch(0x03B5E5E9)
    advance(machine, 1)
    assert component(machine).phase == 'ack-ready'
    assert machine.board.interrupts.causes == 1 << 19
    handler(machine, first=False)
    assert machine.board.read(STATUS, 2) == 0x8000
    assert component(machine).phase == 'retired' and component(machine).handler is None
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(STATUS, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('saved-return', 'frame-reuse', 'wrong-poll', 'foreign-read-lease'))
def test_status_owner_and_poll_lifetime_are_not_generic_ready_bits(setup, changed):
    machine = setup
    due(machine); first_status(machine); handler(machine, first=False)
    if changed == 'saved-return': machine.w32(HANDLER_SP + 12, 0x216)
    elif changed == 'frame-reuse': machine.w32(INTERRUPTED, 0x93)
    elif changed == 'wrong-poll': machine.cpu.branch(0x16FA7)
    else: machine.device_transaction = (machine.board, STATUS, STATUS + 2)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(STATUS, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('counter', 'skipped-epoch', 'owner'))
def test_event_observation_rejects_clock_or_interrupt_ownership_corruption(setup, changed):
    machine = setup
    arm(machine)
    if changed == 'counter': machine.board.timers.counter += 1
    elif changed == 'skipped-epoch':
        machine.board.timers.advance(1); machine.board.timers.advance(1)
    else: machine.board.interrupts.owners[SOURCE] = 'foreign'
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    assert protected(machine) == before


@pytest.mark.parametrize('phase', ('idle', 'staging', 'armed', 'due', 'ack-pending', 'ack-ready', 'retired'))
def test_state_roundtrip_preserves_active_and_stopped_causal_phases(setup, tmp_path, phase):
    machine = setup
    if phase == 'staging': machine.board.write(CONTROL, 2, 1); store(machine, 1)
    elif phase != 'idle':
        arm(machine)
        if phase != 'armed':
            advance(machine, component(machine).committed['deadline'])
            if phase != 'due':
                first_status(machine)
                if phase in ('ack-ready', 'retired'):
                    advance(machine, 1)
                    if phase == 'retired':
                        handler(machine, first=False); assert machine.board.read(STATUS, 2) == 0x8000
                        machine.write(HANDLER_SP, b'R' * 16)
                        machine.write(INTERRUPTED, b'R' * 0x34)
                        machine.w32(0x2D30, 0)  # No expired frame/TCB lease remains.
    alarm = component(machine)
    assert alarm.phase == ('idle' if phase == 'staging' else phase)
    before = protected(machine)
    path = tmp_path / (phase + '.ppst'); save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before
    assert component(restored).machine is restored
    json.dumps(restored.summary())
    component(restored).validate_state()
    if phase == 'armed':
        advance(restored, component(restored).committed['deadline'] - restored.board.timers.elapsed_ticks)
        assert component(restored).phase == 'due'
    elif phase == 'ack-pending':
        advance(restored, 1); handler(restored, first=False)
        assert restored.board.read(STATUS, 2) == 0x8000


@pytest.mark.parametrize('changed', ('generation-bool', 'packed-float', 'deadline', 'stage-owner', 'cause'))
def test_saved_state_rejects_typed_or_causal_forgery_without_repairing_it(setup, changed):
    machine = setup
    arm(machine)
    alarm = component(machine)
    if changed == 'generation-bool': alarm.generation = True
    elif changed == 'packed-float': alarm.committed['parts'][0] = float(alarm.committed['parts'][0])
    elif changed == 'deadline': alarm.committed['deadline'] += 1
    elif changed == 'stage-owner':
        at(machine, 0, target=5, interval=5); machine.board.write(CONTROL, 2, 1)
        alarm.staging['owner']['frame'] = bytearray(alarm.staging['owner']['frame'])
    else: machine.board.interrupts.set_source(SOURCE, True, owner=OWNER)
    before = protected(machine)
    with pytest.raises(ValueError): alarm.validate_state()
    assert protected(machine) == before


def test_old_comparator_policy_fails_before_state_replacement_construction(setup, tmp_path, monkeypatch):
    machine = setup
    arm(machine)
    path = tmp_path / 'obsolete-comparator.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(alarm_module, 'POLICY', 'ot756-obsolete-comparator-policy')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old comparator policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_reset_cancels_staging_and_committed_interrupt_transactions(setup):
    machine = setup
    due(machine); first_status(machine)
    reset = machine.reset()
    assert component(reset).phase == 'idle' and component(reset).generation == 0
    assert component(reset).staging is component(reset).committed is component(reset).ack is None
    assert not reset.board.interrupts.causes & BIT


def test_original_bl_programmer_stages_and_publishes_flag_through_native_instructions(setup):
    """Original BL/PUSH/gate/stable read/five STRHs/6026 STRB/release/POP."""
    machine = setup
    machine.board.interrupts.depth = 0
    machine.cpu.set_reg(0, 3)
    machine.cpu.set_reg(13, S + 16)
    machine.cpu.branch(0x03B5E42F)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    observed = []
    def capture(uc, address, width, data):
        if address in SITES:
            observed.append((address, machine.cpu.reg(13), machine.cpu.reg(14)))
    hook = machine.uc.hook_add(UC_HOOK_CODE, capture)
    before_flash = machine.flash.snapshot()
    try: until(machine, 0x03B5E432, budget=100, quantum=32)
    finally: machine.uc.hook_del(hook)
    assert observed == [(pc, S, 0x03B5E389) for pc in SITES]
    assert component(machine).generation == 1 and component(machine).phase == 'armed'
    assert machine.read(0x6026, 1) == b'\1' and machine.board.interrupts.depth == 0
    assert machine.cpu.reg(13) == S + 16
    after_flash = machine.flash.snapshot()
    assert {k: v for k, v in after_flash.items() if k != 'elapsed_ticks'} == {
        k: v for k, v in before_flash.items() if k != 'elapsed_ticks'}


def test_original_source7_vector_handler_and_exception_return_with_fiq_masked(setup):
    """Controlled no-work guest state; no task wake or original-reset claim."""
    machine = setup
    due(machine)
    irq = machine.board.interrupts
    irq.depth = 0; irq.mask &= ~BIT
    machine.write(0x6026, b'\0')  # Explicit synthetic native callback no-work branch.
    # Synthetic native dispatcher installation/priorities, distinct from a boot.
    machine.write(DISPATCH_BASE, bytes(0x104))
    machine.w32(0x3C324, 0x16F85)
    machine.w32(DISPATCH_BASE + 0x84 + SOURCE * 4, BIT)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xD2)
    machine.cpu.set_reg(13, DISPATCH_BASE)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x53)
    machine.cpu.set_reg(10, STACK_BASE); machine.cpu.set_reg(13, S)
    machine.cpu.branch(0x03B5E5E9)
    before = architecture(machine)
    seen, captured = [], {}
    def observe(uc, address, width, data):
        if address in (0x18, 0x16F84, 0x16F88, 0x16F8C, 0x03B5E4F6, 0x16FA4, 0x214, 0x2B8):
            seen.append(address)
        if address == 0x16F88:
            assert machine.cpu.reg(13) == HANDLER_SP
            assert machine.u32(HANDLER_SP + 12) == 0x214
            captured['handler_sp'] = machine.cpu.reg(13)
        if address == 0x16F8C:
            # A positive board epoch may retire the virtual ACK between the
            # read and this original store; r0 still holds its returned1.
            assert machine.cpu.reg(0) == 1 and component(machine).phase in ('ack-pending', 'ack-ready')
        if address == 0x03B5E5E8 and machine.irq_entries == 1 and 0x2B8 in seen:
            captured['returned'] = architecture(machine)
            machine.pending = ('stop', 'CONTROLLED_SOURCE7_NATIVE_IRQ_RETURN')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try: assert machine.run(300, quantum=32) == 'CONTROLLED_SOURCE7_NATIVE_IRQ_RETURN'
    finally: machine.uc.hook_del(hook)
    assert captured['handler_sp'] == HANDLER_SP
    assert all(pc in seen for pc in (0x18, 0x16F84, 0x16F88, 0x16F8C, 0x03B5E4F6, 0x16FA4, 0x214, 0x2B8))
    assert machine.read(0x03166AE6, 2) == b'\1\0'  # Actual original STRH, not endpoint injection.
    assert component(machine).phase == 'retired' and irq.causes == 0 and irq.depth == 0
    assert machine.irq_entries == 1 and captured['returned']['cpsr'] == before['cpsr']
    assert machine.cpu.reg(13) == S
    assert captured['returned']['shared'] == before['shared']
    assert captured['returned']['banks'][str(0x11)] == before['banks'][str(0x11)]
