"""Original IRQ entry/Source1 FIRST suspends a retained Source0 owner.

The Source0 demand/body, task/root-frame and dispatcher masks are controlled
inputs. ARM exception entry, nested dispatch, Source1 PUSH/FIRST and subsequent
architectural return execute. The Source1 application-housekeeping return is
explicitly declared using the existing fragment helper; no complete phone IRQ,
timer callback, IrDA expiry or application behavior is claimed here.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_mailbox_demand import architecture, fields
from test_ot756_mailbox_source0_generic import seed, request, enter, finish, POLL
from test_ot756_source0_nested import build_nested_source0
from test_ot756_source0_timer import original_entry
from test_ot756_deadline18_active import due, advance_all
from test_ot756_source1_nested import FIRST, post_housekeeping, native_pop


def protected(m):
    return (architecture(m), fields(m.board.source0_timer),
        fields(m.board.frame_clock), fields(m.board.queued_timer),
        fields(m.board.deadline_timer), fields(m.board.frame_snapshot),
        fields(m.board.free_counter_alarm), fields(m.board.dsp_mailbox),
        m.board.interrupts.snapshot(), m.read(0x3BEFC, 0x400),
        m.read(0x2D30, 8), m.board.timers.elapsed_ticks,
        m.board.timers.epochs, m.device_transaction)


def suspended(m, kind='mailbox-tx', depth=1):
    # The IRQ bank's workspace is an explicit initialized-kernel prerequisite.
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xD2)
    m.cpu.set_reg(13, 0x3C2FC)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    if kind == 'deadline18':
        assert depth == 1
        due(m)
        m.profile = replace(m.profile, counter_ticks_per_opportunity=1)
        original_entry(m)
        until(m, 0x16D0A, budget=20, quantum=1000)
        assert not m.board.source0_timer.inputs['last30']
    elif depth == 1:
        seed(m); request(m); enter(m)
    else:
        build_nested_source0(m, irq_depth=depth)
    s, clock, irq = m.board.source0_timer, m.board.frame_clock, m.board.interrupts
    owner = deepcopy(s.handler)
    # Original ARM1E0..200 masks the selected source before re-enabling IRQs;
    # ARM224..254 restores the parent's mask. No native cause is fabricated.
    irq.mask |= (1 << 28) - 1
    irq.mask &= ~2
    m.w32(0x3C2FC + 0x80, irq.mask)
    m.w32(0x3C2FC + 0x84 + 4, 2)
    advance_all(m, clock.next_due - m.board.timers.elapsed_ticks)
    assert clock.phase == 'due' and irq.eligible_irq(m.cpu.cpsr)
    before, entries = architecture(m), m.irq_entries
    until(m, FIRST + 2, budget=30, quantum=64)
    assert m.irq_entries == entries + 1
    assert m.read(0x2D35, 1) == bytes((depth + 1,))
    assert clock.handler['irq_depth'] == depth + 1
    assert clock.phase == 'ack-ready' and m.cpu.reg(1) == 1
    assert clock.handler['sp'] + 0x44 <= s._frame_sp(0x3C2E8)
    assert s.handler == owner and s.phase == 'ack-ready'
    assert s.kind == kind and not s.history
    assert all(x is None for x in (m.board.frame_snapshot.pending,
        m.board.queued_timer.pending, m.board.deadline_timer.pending,
        m.board.free_counter_alarm.handler))
    return before, owner


def native_return(m, before, owner):
    post_housekeeping(m)  # Declared application-helper return, not a fake LDRH.
    m.cpu.run(1)  # Original final Source1 POLL consumes its own ready status.
    assert m.cpu.reg(0) == 0x8000 and m.board.frame_clock.handler is None
    native_pop(m)
    until(m, before['pc'], budget=20, quantum=64)
    expected = deepcopy(before)
    expected['banks']['18']['registers'][-1] = (before['cpsr'] & ~0x3F) | 0x93
    expected['banks']['18']['spsr'] = before['cpsr']
    expected['banks']['19']['spsr'] = before['cpsr']
    assert architecture(m) == expected
    assert m.read(0x2D35, 1) == bytes((owner.get('irq_depth', 1),))
    assert m.board.source0_timer.handler == owner
    if before['pc'] == POLL:
        finish(m)


@pytest.mark.parametrize('kind,depth', (('mailbox-tx', 1), ('mailbox-tx', 2), ('deadline18', 1)))
def test_real_source1_exception_keeps_outer_owner_and_returns_its_cpu_context(controlled_library, kind, depth):
    m = controlled_library
    before, owner = suspended(m, kind, depth)
    frozen = protected(m)
    m.board.source0_timer.validate_state()
    assert protected(m) == frozen
    native_return(m, before, owner)


@pytest.mark.parametrize('kind', ('mailbox-tx', 'deadline18'))
def test_active_both_owner_archive_replacement_reproves_frames_without_load_work(controlled_library, tmp_path, kind):
    m = controlled_library
    before, owner = suspended(m, kind)
    frozen = protected(m)
    path = tmp_path / 'source0-suspended-by-original-source1.ppst'
    save_state(m, path)
    clone = load_state(m, path)
    try:
        assert clone is not m and protected(clone) == frozen
        native_return(clone, before, owner)
        assert protected(m) == frozen
    finally:
        dispose(clone)


def test_descendant_cannot_consume_source0_input_or_ack(controlled_library):
    m = controlled_library
    suspended(m)
    frozen = protected(m)
    with pytest.raises(Trap, match='overlapping IRQ or partial'):
        m.board.source0_timer.read(0x0600400C, 2)
    assert protected(m) == frozen


@pytest.mark.parametrize('change', ('child-push', 'child-arm', 'outer-push',
    'root-frame', 'current-tcb', 'child-depth', 'same-depth', 'overlap',
    'snapshot-lease', 'queued-lease', 'deadline-lease', 'alarm-lease'))
def test_passive_admission_keeps_original_ownership_and_partial_lease_guards_atomic(controlled_library, change):
    m = controlled_library
    _, owner = suspended(m)
    child = m.board.frame_clock.handler
    if change == 'child-push':
        m.w32(child['sp'], m.u32(child['sp']) ^ 1)
    elif change == 'child-arm':
        m.w32(child['sp'] + 0x18, m.u32(child['sp'] + 0x18) ^ 1)
    elif change == 'outer-push':
        m.w32(0x3C2E8, m.u32(0x3C2E8) ^ 1)
    elif change == 'root-frame':
        m.w32(owner['interrupted_sp'] + 4, m.u32(owner['interrupted_sp'] + 4) ^ 1)
    elif change == 'current-tcb':
        m.w32(0x2D30, m.u32(0x2D30) + 0x40)
    elif change == 'child-depth':
        child['irq_depth'] = True
    elif change == 'same-depth':
        m.write(0x2D35, b'\1')
    elif change == 'overlap':
        child['sp'] = 0x3C2E8
    elif change == 'snapshot-lease':
        m.board.frame_snapshot.pending = {}
    elif change == 'queued-lease':
        m.board.queued_timer.pending = {}
    elif change == 'deadline-lease':
        m.board.deadline_timer.pending = {}
    else:
        m.board.free_counter_alarm.handler = {}
    frozen = protected(m)
    with pytest.raises(ValueError, match='Invalid OT756 owned source0 timer IRQ state'):
        m.board.source0_timer.validate_state()
    assert protected(m) == frozen
