"""A genuine nested keypad IRQ suspends an already-owned Source0 service.

The library copies, prior Source0 dispatcher/task frame, keypad vector and
deferred queue are controlled prerequisites. Original low ARM exception entry,
keypad handler/status/enqueue/delay, and architectural return execute. This does
not establish phone startup, deferred worker delivery or application behavior.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_keypad_irq2 import wire
from test_ot756_mailbox_demand import architecture, fields
from test_ot756_mailbox_source0_generic import seed, request, enter, finish, POLL
from test_ot756_source0_nested import build_nested_source0, protected


DELAY = 0x03B5E6C6


def suspended(m, depth=1):
    """Execute a new physical-contact IRQ through the original delay loop."""
    wire(m)
    q = m.board.interrupts
    q.mask |= (1 << 2) | (1 << 19)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    m.cpu.set_reg(13, 0x50000); m.cpu.set_reg(14, 0x50001)
    m.cpu.branch(0x03B76B55)
    until(m, 0x50000, budget=20, quantum=1000)
    # Declare the IRQ bank established by the kernel; all exception entry and
    # return instructions below execute against this native workspace.
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xD2)
    m.cpu.set_reg(13, 0x3C2FC)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    if depth == 1:
        seed(m); request(m); enter(m)
    else:
        build_nested_source0(m, irq_depth=depth)
    s = m.board.source0_timer
    owner = deepcopy(s.handler)
    # Installed dispatcher inputs: ARM1E0..1F4 masks the selected source before
    # ARM200 re-enables IRQs; ARM224..254 restores this parent service mask.
    m.w32(0x3C2FC + 0x80, q.mask)
    m.w32(0x3C2FC + 0x84 + 2 * 4, 1 << 2)
    before = architecture(m)
    entries = m.irq_entries
    q.mask &= ~(1 << 2)
    # Script-owned physical matrix contact is saved state, unlike a held host
    # key. It emits the same native edge without requiring an archive release.
    m.board.keypad.set_contact(2, 3, True)
    assert q.eligible_irq(m.cpu.cpsr) and m.cpu.cpsr & 0x3F == 0x33
    until(m, DELAY, budget=20, quantum=64)
    assert m.irq_entries == entries + 1 and m.read(0x2D35, 1) == bytes((depth + 1,))
    assert s.handler == owner and m.board.keypad.irq_latch == 0
    assert q.causes & (1 << 19) and not q.causes & (1 << 2)
    assert s.phase == 'ack-ready' and not s.history
    assert m.board.dsp_mailbox.ready_serviced == 0
    return before, owner


def return_to_source0(m, before, owner):
    until(m, POLL, budget=20, quantum=64)
    after = architecture(m)
    # ARM040..05C leaves IRQ LR at the incoming flags/control with I set and
    # SVC mode selected. ARM2B4 restores the interrupted CPSR through SVC SPSR.
    # Every other register/bank and CP15 value restores exactly.
    expected = deepcopy(before)
    expected['banks']['18']['registers'][-1] = (before['cpsr'] & ~0x3F) | 0x93
    expected['banks']['18']['spsr'] = before['cpsr']
    expected['banks']['19']['spsr'] = before['cpsr']
    assert after == expected
    assert m.read(0x2D35, 1) == bytes((owner.get('irq_depth', 1),))
    assert m.board.source0_timer.handler == owner
    finish(m)
    assert m.board.source0_timer.history[-1]['kind'] == 'mailbox-tx'


@pytest.mark.parametrize('depth', (1, 2))
def test_native_nested_keypad_delay_preserves_outer_owner_and_returns_before_ack(controlled_library, depth):
    m = controlled_library
    before, owner = suspended(m, depth)
    return_to_source0(m, before, owner)


@pytest.mark.parametrize('depth', (1, 2))
def test_suspended_owner_archive_restores_without_advancing_or_replaying_input(controlled_library, tmp_path, depth):
    m = controlled_library
    before, owner = suspended(m, depth)
    frozen = protected(m), fields(m.board.keypad), m.irq_entries
    path = tmp_path / 'source0-suspended-by-native-keypad.ppst'
    save_state(m, path)
    clone = load_state(m, path)
    try:
        assert clone is not m
        assert (protected(clone), fields(clone.board.keypad), clone.irq_entries) == frozen
        assert not getattr(clone.board.keypad, '_host_contacts', {})
        return_to_source0(clone, before, owner)
        assert (protected(m), fields(m.board.keypad), m.irq_entries) == frozen
    finally:
        dispose(clone)


@pytest.mark.parametrize('depth', (1, 2))
def test_deeper_depth_cannot_consume_an_outer_source0_service_input(controlled_library, depth):
    m = controlled_library
    if depth == 1:
        seed(m); request(m); enter(m)
    else:
        build_nested_source0(m)
    # Deliberately malformed service context: the CPU claims the outer POLL
    # while native depth says a child still owns execution.
    m.write(0x2D35, bytes((depth + 1,)))
    before = protected(m)
    with pytest.raises(Trap, match='exact native Thumb/SVC source0 context'):
        m.board.read(0x0600400C, 2)
    assert protected(m) == before


@pytest.mark.parametrize('changed', ('depth-below-owner', 'push-frame', 'root-frame', 'current-tcb'))
def test_suspended_owner_rejects_changed_original_ownership_without_validation_effect(controlled_library, changed):
    m = controlled_library
    _, owner = suspended(m)
    if changed == 'depth-below-owner':
        m.write(0x2D35, b'\0')
    elif changed == 'push-frame':
        m.w32(0x3C2E8, m.u32(0x3C2E8) ^ 1)
    elif changed == 'root-frame':
        address = owner['interrupted_sp'] + 4
        m.w32(address, m.u32(address) ^ 1)
    else:
        m.w32(0x2D30, m.u32(0x2D30) + 0x40)
    before = protected(m)
    with pytest.raises(ValueError, match='Invalid OT756 owned source0 timer IRQ state'):
        m.board.source0_timer.validate_state()
    assert protected(m) == before
