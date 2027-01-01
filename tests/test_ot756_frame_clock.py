"""Virtual source1 contracts; controlled fragments are not phone boot.

Installer/task/IRQ records below are explicit synthetic prerequisites. Only the
last fixture executes the original vector and first source1 LDRH, and it stops
before native shadow publication or the unsupported timer-counter services.
"""
from collections import deque
from copy import deepcopy
from dataclasses import replace
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import frame_clock as clock_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_interrupt_setup import at as setup_at, first, complete as complete_initializer
from test_ot756_mailbox_control import seed as seed_mailbox, read_gate, write_gate, native_pending
from test_ot756_free_counter_alarm import arm as arm_alarm


# Independent copied-handler and dispatcher facts; period is explicit policy.
STATUS, SOURCE, BIT, PERIOD = 0x06004010, 1, 2, 1024
FIRST, POLL, SHADOW = 0x16E3A, 0x16E5A, 0x03166B1E
TCB, STACK, SIZE, INTERRUPTED = 0x1B7C, 0x38000, 0x1000, 0x38E80
HANDLER_SP, DISPATCH = 0x3C2E8, 0x3C2FC
SETUP_SP, BOOT_TCB, BOOT_BASE, BOOT_SIZE = 0x2A3C, 0x1A3C, 0x26CC, 0x400


def component(machine):
    return machine.board.frame_clock


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def seed(machine, *, completed=True, enabled=True):
    """Explicit installation/ordinary task ownership; no RTOS creation claim."""
    machine.profile = replace(machine.profile, virtual_periodic_clock=enabled)
    irq = machine.board.interrupts
    irq.initialization_control = 0
    for source, value in {0: 11, 1: 19, 3: 14, 6: 17, 7: 18}.items():
        irq.configuration[source] = value
        irq.mask &= ~(1 << source)
    irq.depth = irq.causes = 0
    machine.write(SETUP_SP, bytes(8)); machine.w32(SETUP_SP+4, 0x03B48DA1)
    for address, pointer in ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
            (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85)):
        machine.w32(address, pointer)
    if completed: complete_initializer(machine)
    else: first(machine)
    for address, value in ((0x660, 0x1A3C), (0x664, 50), (0x668, 0x40),
                           (0x2D30, TCB), (0x2D34, 1)):
        machine.w32(address, value)
    machine.write(TCB, bytes(0x40))
    machine.w32(TCB+0x18, STACK); machine.w32(TCB+0x1C, SIZE)
    machine.write(HANDLER_SP, bytes(16)); machine.write(INTERRUPTED, bytes(0x34))
    machine.write(SHADOW, b'\xA5\x5A')
    return machine


def seed_mailbox_clock(machine):
    machine.profile = replace(machine.profile, virtual_periodic_clock=True)
    return seed_mailbox(machine)


@pytest.fixture
def clock(controlled_library):
    return seed(controlled_library)


def advance(machine, ticks):
    """One explicit shared epoch; no read, gate or host wall-clock creates it."""
    machine.board.timers.advance(ticks)
    machine.board.free_counter_alarm.observe_epoch()
    component(machine).observe_epoch()
    machine.board.sound.observe_epoch()
    machine.board.source0_sample.observe_epoch()
    machine.board.card_channel_transport.advance(
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs)
    machine.board.uart.advance(machine.board.timers.elapsed_ticks,machine.board.timers.epochs)


def arm(machine, *, first_ticks=1):
    advance(machine, first_ticks)
    assert component(machine).phase == 'armed'
    return component(machine).next_due


def due(machine):
    if component(machine).arm is None: arm(machine)
    advance(machine, component(machine).next_due-machine.board.timers.elapsed_ticks)
    assert component(machine).phase == 'due'


def handler(machine, *, poll=False, bootstrap=False, reset_frame=True):
    """Protocol-only already-pushed native frame, explicitly synthetic."""
    task = BOOT_TCB if bootstrap else TCB
    interrupted = 0x2A80 if bootstrap else INTERRUPTED
    if bootstrap:
        machine.write(task, bytes(0x40)); machine.w32(task+0x1C, BOOT_SIZE)
    if reset_frame:
        machine.write(HANDLER_SP, bytes(16)); machine.w32(HANDLER_SP+12, 0x214)
        machine.write(interrupted, bytes(0x34)); machine.w32(interrupted, 0x53)
        machine.w32(interrupted+0x30, 0x03B5E5E8)
        machine.w32(DISPATCH+0xFC, interrupted)
    machine.w32(0x2D30, task); machine.write(0x2D35, b'\1')
    machine.board.interrupts.depth = 0
    for register, value in ((0, 0), (4, 0x06004000),
            (5, SHADOW if poll else 0x12345678), (8, DISPATCH),
            (10, BOOT_BASE if bootstrap else STACK), (13, HANDLER_SP),
            (14, 0x16E5B if poll else 0x214)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch((POLL if poll else FIRST) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    if poll: machine.write(SHADOW, b'\1\0')  # Explicit native-store prerequisite.


def first_status(machine, *, bootstrap=False):
    """Component read plus explicit synthetic post-LDRH CPU precondition.

    The native-vector fixture below proves actual instruction retirement;
    these protocol tests do not claim their direct host read executed a LDRH.
    """
    handler(machine, bootstrap=bootstrap)
    assert machine.board.read(STATUS, 2) == 1
    cpsr = machine.context()['cpsr']
    machine.cpu.set_reg(1, 1)
    machine.cpu.branch((FIRST+2) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)


def retire(machine, *, bootstrap=False):
    advance(machine, 1)
    handler(machine, poll=True, bootstrap=bootstrap, reset_frame=False)
    assert machine.board.read(STATUS, 2) == 0x8000
    assert component(machine).phase == 'armed'


def protected(machine):
    c = component(machine)
    return (architecture(machine), deepcopy({k: v for k, v in vars(c).items()
            if k not in ('machine', 'firmware')}), machine.board.interrupts.snapshot(),
            deepcopy({k: v for k, v in vars(machine.board.timers).items() if k not in ('trace','_machine')}),
            machine.read(SETUP_SP, 8), machine.read(HANDLER_SP, 16),
            machine.read(INTERRUPTED, 0x34), machine.read(SHADOW, 2),
            machine.flash.snapshot(), machine.device_transaction)


def test_no_time_or_cause_without_a_positive_epoch_after_the_native_pair(clock):
    machine = clock; c = component(machine)
    assert clock_module.PERIOD == PERIOD and c.phase == 'unarmed'
    assert c.arm is c.next_due is None and not machine.board.interrupts.causes & BIT
    before = protected(machine)
    c.observe_epoch(); advance(machine, 0)
    assert protected(machine) == before
    json.dumps(c.summary()); c.validate_state()


def test_default_disabled_policy_only_observes_epochs_without_arming_or_status(controlled_library):
    assert controlled_library.profile.virtual_periodic_clock is False
    machine = seed(controlled_library, enabled=False); c = component(machine)
    before = architecture(machine), machine.read(SHADOW, 2), machine.flash.snapshot()
    advance(machine, PERIOD*4)
    assert c.phase == 'unarmed' and c.arm is c.next_due is c.handler is c.ack is None
    assert c.frames == c.generation == c.coalesced == c.serviced == 0 and not c.history
    assert (c.last_ticks, c.last_epoch) == (PERIOD*4, 1)
    assert not machine.board.interrupts.causes & BIT
    assert (architecture(machine), machine.read(SHADOW, 2), machine.flash.snapshot()) == before
    assert state_module.configuration(machine)['profile']['virtual_periodic_clock'] is False
    handler(machine); before = protected(machine)
    with pytest.raises(Trap, match='disabled|unavailable'): machine.board.read(STATUS, 2)
    assert protected(machine) == before
    c.validate_state(); json.dumps(c.summary())


@pytest.mark.parametrize('value', (0, 1, 'true', None))
def test_periodic_clock_profile_requires_an_explicit_boolean(clock, value):
    with pytest.raises(ValueError): replace(clock.profile, virtual_periodic_clock=value)


def test_runtime_profile_type_cannot_enable_the_clock_by_integer_truthiness(clock):
    machine = clock
    object.__setattr__(machine.profile, 'virtual_periodic_clock', 1)
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    with pytest.raises(ValueError): component(machine).validate_state()
    assert protected(machine) == before


def test_partial_pair_unmask_and_gate_release_are_not_arming_events(controlled_library):
    machine = seed(controlled_library, completed=False); c = component(machine)
    advance(machine, 20)
    assert c.phase == 'unarmed' and c.arm is None
    machine.board.interrupts.mask &= ~BIT; machine.board.interrupts.depth = 0
    c.observe_epoch()
    assert c.phase == 'unarmed'
    setup_at(machine, 1); machine.board.write(0x06004008, 2, 1)
    c.observe_epoch(); assert c.phase == 'unarmed'
    advance(machine, 1)
    assert c.arm == {'retired_sp': SETUP_SP, 'control': 0x60, 'gate': 1, 'ticks': 21, 'epoch': 2}
    assert c.next_due == 21+PERIOD


def test_absolute_deadline_is_exact_and_expired_initializer_frame_is_not_reused(clock):
    machine = clock; arm(machine)
    machine.write(SETUP_SP, b'R'*8)
    before = architecture(machine), machine.flash.snapshot(), machine.read(SHADOW, 2)
    advance(machine, PERIOD-1)
    assert component(machine).phase == 'armed' and not machine.board.interrupts.causes & BIT
    advance(machine, 1)
    assert component(machine).phase == 'due' and component(machine).frames == 1
    assert machine.board.interrupts.causes == BIT
    assert (architecture(machine), machine.flash.snapshot(), machine.read(SHADOW, 2)) == before
    component(machine).validate_state()


@pytest.mark.parametrize('start', ((1 << 40)-512, (1 << 48)-512))
def test_absolute_period_crosses_counter_wrap_without_losing_a_frame(clock, start):
    machine = clock; arm(machine, first_ticks=start)
    advance(machine, PERIOD)
    c = component(machine)
    assert c.frames == c.generation == 1 and c.next_due == start+2*PERIOD
    assert machine.board.timers.counter == (start+PERIOD) & ((1 << 48)-1)
    assert c.phase == 'due' and machine.board.interrupts.causes == BIT


def test_pending_source_survives_controller_gate_masks_and_fiq_mask(clock):
    machine = clock; due(machine); irq = machine.board.interrupts
    before = architecture(machine)
    irq.mask |= BIT; irq.depth = 7
    advance(machine, PERIOD)
    assert irq.causes == BIT and not irq.eligible_irq(0x53)
    irq.mask &= ~BIT
    assert not irq.eligible_irq(0x53)
    irq.depth = 0
    assert irq.eligible_irq(0x53) and not irq.eligible_irq(0x93)
    assert irq.causes == BIT and architecture(machine) == before


@pytest.mark.parametrize('phase', ('due', 'ack-pending', 'ack-ready'))
def test_multiple_deadlines_coalesce_into_the_current_generation_without_backlog(clock, phase):
    machine = clock; due(machine)
    if phase != 'due':
        first_status(machine)
        if phase == 'ack-ready': advance(machine, 1)
    advance(machine, PERIOD*3)
    c = component(machine)
    assert c.frames == 4 and c.generation == 1 and c.coalesced == 3
    assert c.next_due == c.arm['ticks']+5*PERIOD and c.serviced == 0
    assert c.phase == ('due' if phase == 'due' else 'ack-ready')
    assert bool(machine.board.interrupts.causes & BIT) == (phase == 'due')
    c.validate_state()


def test_status_reads_do_not_tick_or_publish_shadow_and_ack_preserves_other_sources(clock):
    machine = clock; due(machine)
    machine.board.interrupts.set_source(19, True, owner='deferred-work')
    handler(machine)
    before = architecture(machine), machine.read(SHADOW, 2), machine.board.timers.counter, machine.board.timers.epochs
    assert machine.board.read(STATUS, 2) == 1
    assert (architecture(machine), machine.read(SHADOW, 2), machine.board.timers.counter, machine.board.timers.epochs) == before
    handler(machine, poll=True, reset_frame=False)
    for _ in range(3): assert machine.board.read(STATUS, 2) == 1
    advance(machine, 0)
    assert component(machine).phase == 'ack-pending'
    # Captured ownership remains valid inside a different nested native context.
    machine.cpu.set_reg(13, STACK+0x80); machine.cpu.branch(0x03B5E5E9)
    advance(machine, 1)
    assert machine.board.interrupts.causes == 1 << 19
    handler(machine, poll=True, reset_frame=False)
    assert machine.board.read(STATUS, 2) == 0x8000
    assert component(machine).serviced == 1 and component(machine).handler is None
    assert machine.board.interrupts.causes == 1 << 19
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(STATUS, 2)
    assert protected(machine) == before


def test_acknowledging_source1_preserves_an_independently_due_source7_alarm(clock):
    machine = clock; due(machine)
    machine.write(0x38F00, bytes(16)); machine.w32(0x38F0C, 0x03B5E433)
    machine.board.interrupts.depth = 1
    deadline = arm_alarm(machine, interval=1)
    advance(machine, deadline-machine.board.timers.elapsed_ticks)
    assert machine.board.free_counter_alarm.phase == 'due'
    first_status(machine); retire(machine)
    assert machine.board.interrupts.causes == 1 << 7
    assert machine.board.free_counter_alarm.phase == 'due'


@pytest.mark.parametrize('phase', ('unarmed', 'armed'))
def test_first_status_is_not_a_generic_ready_read_before_a_due_generation(clock, phase):
    machine = clock
    if phase == 'armed': arm(machine)
    handler(machine); before = protected(machine)
    with pytest.raises(Trap): machine.board.read(STATUS, 2)
    assert protected(machine) == before


def test_unconsumed_first_r0_is_opaque_and_the_status_endpoint_preserves_it(clock):
    machine = clock; due(machine); handler(machine)
    machine.cpu.set_reg(0, 0x87654321)
    before = architecture(machine)
    assert machine.board.read(STATUS, 2) == 1
    assert architecture(machine) == before


@pytest.mark.parametrize('mailbox_before_epoch', (False, True))
def test_pair_arming_is_independent_of_whether_mailbox_clear_precedes_the_first_epoch(controlled_library, mailbox_before_epoch):
    machine = seed_mailbox_clock(controlled_library)
    if mailbox_before_epoch: read_gate(machine); write_gate(machine)
    arm(machine)
    if not mailbox_before_epoch: read_gate(machine); write_gate(machine)
    setup = machine.board.interrupt_setup
    # General demand storage is independent of the immutable setup-pair proof.
    assert machine.board.dsp_mailbox.demand_word == 0
    assert setup.configuration == {0x06006010: 0x60, 0x06004008: 1}
    assert setup.mailbox_phase == 'idle'
    assert setup.mailbox_owner is None and setup.mailbox_record is None
    assert component(machine).arm == {
        'retired_sp': SETUP_SP, 'control': 0x60, 'gate': 1, 'ticks': 1, 'epoch': 1}
    due(machine)
    assert component(machine).phase == 'due' and machine.board.interrupts.causes & BIT
    component(machine).validate_state()


def test_first_epoch_after_the_actual_mailbox_ldrh_arms_from_its_valid_pending_pair(controlled_library):
    machine = seed_mailbox_clock(controlled_library)
    assert component(machine).phase == 'unarmed'
    # Original LDRH retires before the positive epoch. The general demand
    # read creates no lease and leaves the original completed setup pair intact.
    native_pending(machine)
    c = component(machine)
    assert machine.cpu.reg(15) == 0x03B726C8
    setup = machine.board.interrupt_setup
    assert setup.mailbox_phase == 'idle'
    assert setup.mailbox_owner is None and setup.mailbox_record is None
    assert setup.configuration == {0x06006010: 0x60, 0x06004008: 1}
    assert machine.board.dsp_mailbox.demand_word is None
    assert machine.cpu.reg(2) == 1
    assert c.phase == 'armed' and c.arm['gate'] == 1
    assert c.arm['ticks'] == c.last_ticks == machine.board.timers.elapsed_ticks
    assert c.arm['epoch'] == c.last_epoch == machine.board.timers.epochs
    c.validate_state()


@pytest.mark.parametrize('changed', ('control-value', 'gate-value', 'control-type'))
def test_later_shared_control_does_not_launder_a_malformed_pair_witness(controlled_library, changed):
    machine = seed_mailbox_clock(controlled_library)
    read_gate(machine); write_gate(machine)
    setup = machine.board.interrupt_setup
    assert machine.board.dsp_mailbox.demand_word == 0
    assert setup.mailbox_phase == 'idle'
    assert setup.mailbox_owner is None and setup.mailbox_record is None
    # Demand storage cannot authorize a malformed original setup-pair witness.
    if changed == 'control-value': setup.configuration[0x06006010] = 0x61
    elif changed == 'gate-value': setup.configuration[0x06004008] = 0
    else: setup.configuration[0x06006010] = float(0x60)
    machine.board.timers.advance(1); machine.board.free_counter_alarm.observe_epoch()
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    assert protected(machine) == before and component(machine).phase == 'unarmed'


@pytest.mark.parametrize('changed', ('pc', 'mode', 'arm-state', 'saved-return', 'handler-frame',
    'interrupted-frame', 'stack-size', 'current-tcb', 'r4', 'r8', 'nesting', 'gate',
    'slot', 'configuration', 'copied-code', 'lifetime', 'image'))
def test_status_requires_original_native_context_and_current_owned_frame(clock, changed):
    machine = clock; due(machine); handler(machine)
    if changed == 'pc': machine.cpu.branch((FIRST+2) | 1)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'arm-state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'saved-return': machine.w32(HANDLER_SP+12, 0x216)
    elif changed == 'handler-frame': machine.cpu.set_reg(13, HANDLER_SP+4)
    elif changed == 'interrupted-frame': machine.w32(INTERRUPTED, 0x12)
    elif changed == 'stack-size': machine.w32(TCB+0x1C, 0xE90)
    elif changed == 'current-tcb': machine.w32(0x2D30, TCB+2)
    elif changed == 'r4': machine.cpu.set_reg(4, 0x06004004)
    elif changed == 'r8': machine.cpu.set_reg(8, DISPATCH+4)
    elif changed == 'nesting': machine.write(0x2D35, b'\0')
    elif changed == 'gate': machine.board.interrupts.depth = 1
    elif changed == 'slot': machine.w32(0x3C30C, 0x16E37)
    elif changed == 'configuration': machine.board.interrupts.configuration[SOURCE] ^= 1
    elif changed == 'copied-code': machine.memory.write_code(FIRST, b'\0\0')
    elif changed == 'lifetime': machine.remapped = False
    else:
        image = machine.firmware; raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        object.__setattr__(image, 'data', raw); object.__setattr__(image, 'file_data', raw)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(STATUS, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('kind', ('byte', 'word', 'other-register', 'foreign-read', 'board-read'))
def test_no_status_aperture_width_alias_or_live_bus_lease_is_borrowed(clock, kind):
    machine = clock; due(machine); handler(machine)
    address, width = STATUS, 2
    if kind == 'byte': width = 1
    elif kind == 'word': width = 4
    elif kind == 'other-register': address = 0x0600601C
    elif kind == 'foreign-read': machine.device_transaction = (object(), STATUS, STATUS+2)
    else: machine.device_transaction = (machine.board, STATUS, STATUS+2)
    before = protected(machine)
    with pytest.raises(Trap): component(machine).read(address, width)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('counter', 'skipped-epoch', 'owner'))
def test_clock_epoch_and_cause_ownership_cannot_be_rewritten(clock, changed):
    machine = clock; arm(machine)
    if changed == 'counter': machine.board.timers.counter ^= 1
    elif changed == 'skipped-epoch':
        machine.board.timers.advance(1); machine.board.timers.advance(1)
    else: machine.board.interrupts.owners[SOURCE] = 'foreign'
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    assert protected(machine) == before


def test_event_and_restore_validation_reject_a_foreign_live_bus_transaction(clock):
    machine = clock; arm(machine)
    transaction = (machine.board, STATUS, STATUS+2)
    machine.device_transaction = transaction
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    with pytest.raises(ValueError): component(machine).validate_state()
    # The native bus transport exposes this lease through a fresh tuple.
    actual = machine.device_transaction
    assert type(actual) is tuple and actual[0] is transaction[0] and actual[1:] == transaction[1:]
    assert all(type(value) is int for value in actual[1:])
    assert protected(machine) == before


def test_unretired_host_status_read_cannot_be_restored_to_repeat_the_first_ldrh(clock, tmp_path):
    machine = clock; due(machine); handler(machine)
    assert machine.board.read(STATUS, 2) == 1
    assert machine.cpu.reg(15) == FIRST
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / 'unretired-first-read.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_post_ldrh_resume_requires_the_actual_loaded_r1_value(clock, tmp_path):
    machine = clock; due(machine); first_status(machine)
    assert machine.cpu.reg(15) == FIRST+2
    machine.cpu.set_reg(1, 2)
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / 'bad-retired-status-value.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_active_irq_marker_cannot_expire_before_ack_or_be_revived_by_restore(clock, tmp_path):
    machine = clock; due(machine); first_status(machine)
    machine.write(0x2D35, b'\0')
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / 'ended-handler.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before
    machine.board.timers.advance(1); machine.board.free_counter_alarm.observe_epoch()
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    assert protected(machine) == before


def test_active_handler_cannot_move_to_another_valid_task_before_native_return(clock, tmp_path):
    machine = clock; due(machine); first_status(machine)
    alternate = TCB+0x40  # A different valid pool slot, not a malformed pointer.
    machine.write(alternate, bytes(0x40))
    machine.w32(alternate+0x18, 0x39000); machine.w32(alternate+0x1C, SIZE)
    machine.w32(0x2D30, alternate)
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / 'switched-active-handler.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before
    machine.board.timers.advance(1); machine.board.free_counter_alarm.observe_epoch()
    before = protected(machine)
    with pytest.raises(Trap): component(machine).observe_epoch()
    assert protected(machine) == before


def test_proved_bootstrap_stack_uses_the_original_extent_not_the_zero_tcb_field(clock):
    machine = clock; due(machine)
    machine.w32(BOOT_BASE, 0xCAFEBABE)  # Historical initial zero need not survive.
    first_status(machine, bootstrap=True)
    owner = component(machine).handler
    assert (owner['stack_kind'], owner['tcb'], owner['stack_base'], owner['stack_size']) == (
        'bootstrap', BOOT_TCB, BOOT_BASE, BOOT_SIZE)
    assert machine.u32(BOOT_TCB+0x18) == 0
    retire(machine, bootstrap=True)


@pytest.mark.parametrize('changed', ('other-zero-tcb', 'size', 'frame-outside', 'size-cell', 'sp-initializer'))
def test_bootstrap_exception_is_limited_to_the_binary_proved_stack(clock, changed):
    machine = clock; due(machine); handler(machine, bootstrap=True)
    if changed == 'other-zero-tcb':
        machine.write(TCB, bytes(0x40)); machine.w32(TCB+0x1C, BOOT_SIZE); machine.w32(0x2D30, TCB)
    elif changed == 'size': machine.w32(BOOT_TCB+0x1C, BOOT_SIZE+4)
    elif changed == 'frame-outside': machine.w32(DISPATCH+0xFC, 0x2AB0)
    elif changed == 'size-cell': machine.w32(0x3260, BOOT_SIZE+4)
    else: machine.memory.write_code(0x03B69FE4, b'\0\0\0\0')
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(STATUS, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('phase', ('unarmed', 'armed', 'due', 'ack-pending', 'ack-ready', 'retired'))
def test_state_roundtrip_preserves_clock_phase_and_captured_owner_not_current_cpu_site(clock, tmp_path, phase):
    machine = clock
    if phase != 'unarmed': arm(machine)
    if phase in ('due', 'ack-pending', 'ack-ready', 'retired'):
        due(machine)
        if phase != 'due':
            first_status(machine)
            if phase in ('ack-ready', 'retired'): advance(machine, 1)
            if phase == 'retired':
                handler(machine, poll=True, reset_frame=False); assert machine.board.read(STATUS, 2) == 0x8000
                machine.write(HANDLER_SP, b'R'*16); machine.write(INTERRUPTED, b'R'*0x34)
                machine.w32(0x2D30, 0)
            else:
                machine.cpu.set_reg(13, STACK+0x80); machine.cpu.branch(0x03B5E5E9)
    before = protected(machine)
    path = tmp_path / (phase+'.ppst'); save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and component(restored).machine is restored
    component(restored).validate_state(); json.dumps(restored.summary())
    if phase == 'ack-pending':
        advance(restored, 1); handler(restored, poll=True, reset_frame=False)
        assert restored.board.read(STATUS, 2) == 0x8000


@pytest.mark.parametrize('changed', ('count-bool', 'deadline', 'arm-boolean', 'ack-float',
    'frame-bytearray', 'owned-cause', 'retired-status-float'))
def test_typed_causal_state_forgery_is_rejected_without_mutating_it(clock, changed):
    machine = clock; due(machine); first_status(machine); c = component(machine)
    if changed == 'count-bool': c.frames = True
    elif changed == 'deadline': c.next_due += 1
    elif changed == 'arm-boolean': c.arm['gate'] = True
    elif changed == 'ack-float': c.ack['due_ticks'] = float(c.ack['due_ticks'])
    elif changed == 'frame-bytearray': c.handler['frame'] = bytearray(c.handler['frame'])
    elif changed == 'owned-cause': machine.board.interrupts.set_source(SOURCE, False, owner=clock_module.OWNER)
    else:
        retire(machine); c.history[-1]['status_final'] = float(0x8000)
    before = protected(machine)
    with pytest.raises(ValueError): c.validate_state()
    assert protected(machine) == before


def test_retired_history_is_bounded_and_does_not_reread_old_task_or_irq_frames(clock, monkeypatch):
    machine = clock
    for _ in range(35): due(machine); first_status(machine); retire(machine)
    c = component(machine)
    assert c.serviced == 35 and len(c.history) == 32
    assert (c.history[0]['generation'], c.history[-1]['generation']) == (4, 35)
    machine.write(HANDLER_SP, b'R'*16); machine.write(INTERRUPTED, b'R'*0x34)
    machine.write(TCB, b'R'*0x40); machine.w32(0x2D30, 0)
    original_read = machine.read
    def no_expired(address, size):
        assert not any(address < end and begin < address+size for begin, end in (
            (HANDLER_SP, HANDLER_SP+16), (INTERRUPTED, INTERRUPTED+0x34), (TCB, TCB+0x40)))
        return original_read(address, size)
    monkeypatch.setattr(machine, 'read', no_expired)
    c.validate_state(); json.dumps(c.summary())


def test_old_clock_policy_is_rejected_before_state_replacement(clock, tmp_path, monkeypatch):
    machine = clock; arm(machine)
    path = tmp_path / 'obsolete-frame-clock.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(clock_module, 'POLICY', 'ot756-obsolete-source1-clock')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('obsolete clock policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_enabled_clock_archive_is_incompatible_with_a_disabled_profile_before_adoption(clock, tmp_path, monkeypatch):
    machine = clock; due(machine); first_status(machine)
    path = tmp_path / 'enabled-clock.ppst'; save_state(machine, path)
    machine.profile = replace(machine.profile, virtual_periodic_clock=False)
    def forbidden(*args): pytest.fail('different clock opt-in policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_disabled_profile_cannot_restore_an_active_clock_graph_with_matching_false_configuration(clock, tmp_path):
    machine = clock; due(machine); first_status(machine)
    machine.profile = replace(machine.profile, virtual_periodic_clock=False)
    c = component(machine); before = protected(machine)
    with pytest.raises(ValueError): c.validate_state()
    with pytest.raises(Trap): c.observe_epoch()
    path = tmp_path / 'disabled-active-clock.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_reset_removes_periodic_generation_and_waits_for_a_new_native_pair(clock):
    machine = clock; due(machine); first_status(machine)
    reset = machine.reset(); c = component(reset)
    assert c.phase == 'unarmed' and c.arm is c.next_due is c.handler is c.ack is None
    assert c.frames == c.generation == c.serviced == 0 and not c.history
    assert reset.profile.virtual_periodic_clock is True
    assert not reset.board.interrupts.causes & BIT
    assert reset.board.interrupts.owners[SOURCE] == clock_module.OWNER


def test_original_vector_and_first_status_load_only_with_fiq_masked(clock, tmp_path):
    """No whole handler, timer programming, task wake or original-reset claim."""
    machine = clock; due(machine); irq = machine.board.interrupts
    irq.depth = 0; irq.mask |= (1 << 28)-1; irq.mask &= ~BIT
    machine.write(DISPATCH, bytes(0x104))
    for address, pointer in ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
            (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85)):
        machine.w32(address, pointer)
    machine.w32(DISPATCH+0x84+SOURCE*4, BIT)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xD2); machine.cpu.set_reg(13, DISPATCH)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x53)
    machine.cpu.set_reg(10, STACK); machine.cpu.set_reg(13, STACK+SIZE-0x80)
    machine.cpu.branch(0x03B5E5E9)
    before_shadow = machine.read(SHADOW, 2)
    seen, captured = [], {}
    # Independent direct-backend state oracle. It observes the same admitted
    # instructions as model history, including the real ARM IRQ vector and
    # native ARM-to-Thumb dispatcher; it does not infer state from width.
    history_reference = deque(machine.recent_instructions, maxlen=32)
    history_seen = []
    def observe(uc, address, width, data):
        if machine.pending is None:
            cpsr = uc.reg_read(UC_ARM_REG_CPSR)
            entry = dict(address=address, width=width,
                         state='Thumb' if cpsr & 32 else 'ARM')
            history_reference.append(entry); history_seen.append(entry)
            assert list(machine.recent_instructions) == list(history_reference)
            assert width != 2 or cpsr & 32
        if address in (0x18, 0x16E34, FIRST, FIRST+2): seen.append(address)
        if address == FIRST:
            assert machine.cpu.reg(13) == HANDLER_SP and machine.u32(HANDLER_SP+12) == 0x214
        if address == FIRST+2:
            captured.update(r1=machine.cpu.reg(1), r0=machine.cpu.reg(0), sp=machine.cpu.reg(13))
            machine.pending = ('stop', 'CONTROLLED_SOURCE1_FIRST_NATIVE_LDRH')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try: assert machine.run(80, quantum=32) == 'CONTROLLED_SOURCE1_FIRST_NATIVE_LDRH'
    finally: machine.uc.hook_del(hook)
    assert seen == [0x18, 0x16E34, FIRST, FIRST+2]
    assert dict(address=0x18, width=4, state='ARM') in history_seen
    assert dict(address=0x16E34, width=2, state='Thumb') in history_seen
    assert dict(address=FIRST, width=2, state='Thumb') in history_seen
    assert dict(address=FIRST+2, width=2, state='Thumb') in history_seen
    assert list(machine.recent_instructions) == list(history_reference)
    assert captured == {'r1': 1, 'r0': 0, 'sp': HANDLER_SP}
    assert component(machine).phase in ('ack-pending', 'ack-ready')
    assert machine.read(SHADOW, 2) == before_shadow and machine.irq_entries == 1
    # Resume exactly after the native load, without changing any CPU field to
    # make the archive admissible. The original next instruction is still due.
    before = architecture(machine), deepcopy(component(machine).summary())
    path = tmp_path / 'native-first-load.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert (architecture(restored), component(restored).summary()) == before
    assert restored.cpu.reg(15) == FIRST+2 and restored.cpu.reg(1) == 1
    assert restored.read(SHADOW, 2) == before_shadow
    component(restored).validate_state()
