"""Original task-switch prefixes interrupted by the real Source1 IRQ.

Task/context records and scheduler-inhibit are declared kernel prerequisites.
The switch prefix, exception/dispatcher/PUSH/FIRST/POLL/POP and architectural
return execute. Application housekeeping is explicitly skipped through the
existing fragment helper; these cases are not a complete scheduler/boot test.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import (seed, due, TCB, STACK, SIZE, DISPATCH,
    BOOT_TCB, BOOT_BASE, BOOT_SIZE)
from test_ot756_source1_nested import FIRST, POLL, post_housekeeping, native_pop
from test_ot756_flash_execute import until
from test_ot756_mailbox_demand import architecture, fields


NEW, NEW_BASE, NEW_SIZE = 0x1BBC, 0x40000, 0x1000
NEW_SP = NEW_BASE + NEW_SIZE - 0x50
PREFIX, AFTER_SWITCH = 0x03B80F0C, 0x03B80F26
WINDOWS = (*range(0x03B80F14, 0x03B80F24, 2),
    0x03B69FC0, 0x03B69FC2, 0x03B69FC4, 0x03B69FC8, 0x03B69FCC)


def prefix(m, pc=0x03B80F1A, *, bootstrap=False):
    seed(m)
    old, base, size = (BOOT_TCB, BOOT_BASE, BOOT_SIZE) if bootstrap else (TCB, STACK, SIZE)
    if bootstrap:
        m.write(old, bytes(0x40)); m.w32(old+0x1C, BOOT_SIZE)
    m.w32(0x2D30, old)
    m.write(0x2D34, b'\1\0')  # Declared scheduler-inhibit, no active native IRQ.
    m.write(NEW, bytes(0x40))
    for a, v in ((NEW+0x14, NEW_SP), (NEW+0x18, NEW_BASE), (NEW+0x1C, NEW_SIZE)):
        m.w32(a, v)
    # A declared real-format incoming ARM context. Stop before the subsequent
    # native scheduler-release helper; no task constructor/dispatch is claimed.
    for i in range(9):
        m.w32(NEW_SP+4*i, 0x7000+i)
    m.w32(NEW_SP+36, AFTER_SWITCH | 1)
    m.write(DISPATCH, bytes(0x104))
    for a, v in ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
            (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85)):
        m.w32(a, v)
    m.w32(DISPATCH+0x84+4, 2)
    m.board.interrupts.mask = (1 << 28)-1
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xD2); m.cpu.set_reg(13, DISPATCH)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x73)
    for r, v in ((0, NEW), (7, 0xA55A77FF), (10, base),
            (13, base+size-0x20), (14, 0x03B81297)):
        m.cpu.set_reg(r, v)
    m.cpu.branch(PREFIX | 1)
    for _ in range(32):
        if m.cpu.reg(15) == pc:
            break
        m.cpu.run(1)
    assert m.cpu.reg(15) == pc and m.u32(0x2D30) == NEW
    assert m.read(0x2D34, 2) == b'\1\0'
    return old, base, size


def enter(m, pc=0x03B80F1A, *, bootstrap=False, stop=FIRST+2):
    old, base, size = prefix(m, pc, bootstrap=bootstrap)
    due(m)
    m.board.interrupts.mask &= ~2
    before, entries = architecture(m), m.irq_entries
    assert m.board.interrupts.eligible_irq(m.cpu.cpsr)
    until(m, stop, budget=30, quantum=64)
    assert m.irq_entries == entries+1 and m.read(0x2D35, 1) == b'\1'
    root = m.u32(0x3C3F8)
    assert base <= root < root+0x34 <= base+size
    assert not NEW_BASE <= root < root+0x34 <= NEW_BASE+NEW_SIZE
    if stop == FIRST+2:
        owner = m.board.frame_clock.handler
        assert owner['tcb'] == NEW
        assert (owner['stack_base'], owner['stack_size']) == (base, size)
        assert owner['stack_kind'] == ('bootstrap' if bootstrap else 'task')
        assert m.cpu.reg(1) == 1 and m.board.frame_clock.phase == 'ack-ready'
    return before, root


def return_irq(m, before, root):
    frozen_root = m.read(root, 0x34)
    post_housekeeping(m)  # Explicit application-helper return; actual status load follows.
    m.cpu.run(1)
    assert m.cpu.reg(15) == POLL+2 and m.cpu.reg(0) == 0x8000
    native_pop(m)
    until(m, before['pc'], budget=20, quantum=64)
    expected = deepcopy(before)
    expected['banks']['18']['registers'][-1] = (before['cpsr'] & ~0x3F) | 0x93
    expected['banks']['18']['spsr'] = before['cpsr']
    expected['banks']['19']['spsr'] = before['cpsr']
    assert architecture(m) == expected
    assert m.read(root, 0x34) == frozen_root and m.u32(0x2D30) == NEW
    assert m.read(0x2D34, 2) == b'\1\0'
    # The remaining original save/swap/restore instructions now execute. Their
    # legitimate old-stack writes may overwrite the retired IRQ frame.
    for _ in range(32):
        if m.cpu.reg(15) == AFTER_SWITCH:
            break
        m.cpu.run(1)
    assert m.cpu.reg(15) == AFTER_SWITCH and m.cpu.reg(13) == NEW_SP+40
    m.board.frame_clock.validate_state()


def protected(m):
    return (architecture(m), fields(m.board.frame_clock), m.board.interrupts.snapshot(),
        m.read(0x2D30, 8), m.read(TCB, 0x80), m.read(BOOT_TCB, 0x40),
        m.read(STACK, SIZE), m.read(BOOT_BASE, BOOT_SIZE), m.read(NEW_BASE, NEW_SIZE),
        m.read(0x3BEFC, 0x500), m.board.timers.elapsed_ticks, m.board.timers.epochs,
        m.device_transaction, m.pending)


@pytest.mark.parametrize('pc', WINDOWS)
def test_original_prefix_irq_status_and_architectural_return_keep_both_tasks(controlled_library, pc):
    m = controlled_library
    before, root = enter(m, pc)
    return_irq(m, before, root)


@pytest.mark.parametrize('pc', (0x03B80F1A, 0x03B69FCC))
def test_original_bootstrap_prefix_irq_and_retired_current_task_role(controlled_library, pc):
    m = controlled_library
    before, root = enter(m, pc, bootstrap=True)
    return_irq(m, before, root)
    row = m.board.frame_clock.history[-1]
    assert (row['tcb'], row['stack_kind'], row['stack_base'], row['stack_size']) == (
        NEW, 'bootstrap', BOOT_BASE, BOOT_SIZE)


@pytest.mark.parametrize('pc,bootstrap', ((0x03B80F1A, False), (0x03B69FCC, False),
    (0x03B80F1A, True), (0x03B69FCC, True)))
def test_active_native_transition_roundtrip_preserves_context_and_resumes_original_code(
        controlled_library, tmp_path, monkeypatch, pc, bootstrap):
    m = controlled_library
    before, root = enter(m, pc, bootstrap=bootstrap)
    frozen = protected(m); path = tmp_path/'controlled-source1-switch.ppst'
    save_state(m, path)
    original_run, loading = type(m.cpu).run, True

    def guarded_run(cpu, count):
        if loading:
            pytest.fail('load ran guest code')
        return original_run(cpu, count)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(type(m.board.timers), 'advance', lambda *a: pytest.fail('load advanced time'))
            # Construction retains this host delegate for later native execution.
            patch.setattr(type(m.cpu), 'run', guarded_run)
            patch.setattr(type(m.board.frame_clock), 'observe_epoch', lambda *a: pytest.fail('load replayed IRQ'))
            clone = load_state(m, path)
            assert clone is not m and protected(clone) == frozen == protected(m)
            save_state(clone, tmp_path/'resaved-source1-switch.ppst')
    finally:
        loading = False
    try:
        return_irq(clone, before, root)
        assert protected(m) == frozen
    finally:
        dispose(clone)


@pytest.mark.parametrize('change', ('inhibit', 'current-tcb', 'old-equals-current',
    'old-not-pool', 'r0', 'r2', 'outside-pc', 'wrong-isa', 'masked-interrupted',
    'old-base', 'old-size', 'incoming-sp', 'caller-r7', 'caller-lr', 'switch-code'))
def test_first_native_switch_frame_rejects_malformed_ownership_atomically(controlled_library, change):
    m = controlled_library
    _, root = enter(m, stop=FIRST)
    if change == 'inhibit': m.write(0x2D34, b'\0')
    elif change == 'current-tcb': m.w32(0x2D30, NEW+1)
    elif change == 'old-equals-current': m.w32(root+8, NEW)
    elif change == 'old-not-pool': m.w32(root+8, TCB+1)
    elif change == 'r0': m.w32(root+4, NEW+0x40)
    elif change == 'r2': m.w32(root+12, 1)
    elif change == 'outside-pc': m.w32(root+0x30, AFTER_SWITCH)
    elif change == 'wrong-isa': m.w32(root, m.u32(root) & ~0x20)
    elif change == 'masked-interrupted': m.w32(root, m.u32(root) | 0x80)
    elif change == 'old-base': m.w32(TCB+0x18, 0x04001000)
    elif change == 'old-size': m.w32(TCB+0x1C, 4)
    elif change == 'incoming-sp': m.w32(NEW+0x14, NEW_BASE+NEW_SIZE)
    elif change == 'caller-r7': m.w32(root+0x34, m.u32(root+0x34) ^ 1)
    elif change == 'caller-lr': m.w32(root+0x38, m.u32(root+0x38) ^ 1)
    else: m.memory.write_code(PREFIX, bytes((m.read(PREFIX, 1)[0] ^ 1,)))
    frozen = protected(m)
    with pytest.raises(Trap): m.board.read(0x06004010, 2)
    assert protected(m) == frozen


@pytest.mark.parametrize('change', ('base', 'size', 'current-pool'))
def test_retired_bootstrap_extent_and_current_pool_remain_strict(controlled_library, change):
    m = controlled_library
    before, root = enter(m, bootstrap=True)
    return_irq(m, before, root)
    row = m.board.frame_clock.history[-1]
    if change == 'base': row['stack_base'] += 4
    elif change == 'size': row['stack_size'] += 4
    else: row['tcb'] += 1
    frozen = protected(m)
    with pytest.raises(ValueError): m.board.frame_clock.validate_state()
    assert protected(m) == frozen


def test_normal_current_stack_does_not_read_transition_context(controlled_library, monkeypatch):
    m = seed(controlled_library)
    monkeypatch.setattr(type(m.board.frame_clock), '_switch_stack',
        lambda *a: pytest.fail('ordinary task used transition fallback'))
    assert m.board.frame_clock._stack(TCB, STACK+0x800) == ('task', STACK, SIZE)
