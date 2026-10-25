"""Original panic cancel/programmer fragments, separate from native boot.

The original Source1/public logger executes first. The error handler's gate and
thread-query results are declared prerequisites; its cancel-all entry then runs
the original empty-list branch, copied programmer, both STRHs and POPs.
"""
from copy import deepcopy

import pytest

from ot756 import queued_error_disable as driver
from ot756.queued_timer import LOW, HIGH, WRITE_LOW, WRITE_HIGH
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, save_state, load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_error_log_irq import seed, stop, END


def enter(m, grid='counter32768'):
    seed(m, grid)
    stop(m, END)
    assert m.cpu.reg(13) == driver.SP+28
    assert m.board.error_log_timestamp.calls == 2
    m.board.interrupts.depth = 1  # Declared original C00970 gate prerequisite.
    for r, v in ((4, 1), (5, 1), (6, 0x10), (7, 0xAC20), (14, 0x03B5CC61)):
        m.cpu.set_reg(r, v)
    m.w32(0x03169D44, 0)  # Declared empty queue; no native allocation claim.
    m.cpu.branch(0x03B7E139)
    return m


def protected(m):
    return (export_context(m.cpu.save(), m.cpu),
            deepcopy(m.board.queued_timer.summary()),
            deepcopy(m.board.error_log_timestamp.summary()),
            deepcopy(m.board.frame_clock.summary()), m.board.interrupts.snapshot(),
            m.read(driver.SP, driver.FRAME_SIZE), m.read(0x03169D40, 0x18),
            m.flash.snapshot(), m.quanta, m.instruction_entries, m.irq_entries,
            m.board.timers.elapsed_ticks, m.board.timers.epochs, m.device_transaction)


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_original_cancel_empty_list_disables_and_returns_without_ack(controlled_library, grid):
    m = enter(controlled_library, grid)
    before = m.board.interrupts.snapshot()
    stop(m, 0x03B5CC60)
    q = m.board.queued_timer
    assert q.writes == 1 and q.reads == 0 and q.pending is None and q.active is None
    assert q.completed[driver.FIELD] == driver.RETURN
    assert q.completed['sp'] == driver.SP and q.completed['operation'] == 'write'
    assert m.cpu.reg(13) == driver.SP+28
    assert m.board.interrupts.snapshot() == before
    assert q.acknowledged_generation == 0 and q.due is None
    q.validate_state()


@pytest.mark.parametrize('pc', (WRITE_HIGH, WRITE_HIGH+2))
def test_original_disable_half_and_retired_pair_restore_exactly(controlled_library, tmp_path, pc):
    m = enter(controlled_library)
    stop(m, pc)
    before = protected(m)
    path = tmp_path/f'CONTROLLED-error-disable-{pc:x}.ppst'
    save_state(m, path)
    new = load_state(m, path)
    assert new is not m and protected(new) == before and protected(m) == before
    stop(new, 0x03B5CC60)
    assert new.board.queued_timer.completed[driver.FIELD] == driver.RETURN


@pytest.mark.parametrize('changed', ('sp', 'lr', 'mode', 'r6', 'r7', 'r10', 'gate',
                                   'countdown', 'parent', 'return', 'caller-code',
                                   'log-code', 'log-generation', 'log-tag'))
def test_disable_rejects_changed_live_error_owner_before_staging(controlled_library, changed):
    m = enter(controlled_library)
    stop(m, WRITE_LOW)
    q = m.board.queued_timer
    q._code();q._source(write_address=LOW)
    if changed == 'sp':m.cpu.set_reg(13, driver.SP+4)
    elif changed == 'lr':m.cpu.set_reg(14, driver.RETURN+2)
    elif changed == 'mode':
        from unicorn.arm_const import UC_ARM_REG_CPSR
        m.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'r6':m.cpu.set_reg(6, 0x11)
    elif changed == 'r7':m.cpu.set_reg(7, 0xAC21)
    elif changed == 'r10':m.cpu.set_reg(10, m.cpu.reg(10)+4)
    elif changed == 'gate':m.board.interrupts.depth = 0
    elif changed == 'countdown':m.write(0x5020, b'\1\0')
    elif changed == 'parent':m.w32(driver.SOURCE_SP+12, 0x216)
    elif changed == 'return':m.w32(driver.SP+24, 0x03B5CC63)
    elif changed in ('caller-code', 'log-code'):
        a = 0x03B7E170 if changed == 'caller-code' else 0x03B5CC5C
        m.memory.write_code(a, bytes((m.read(a, 1)[0]^1,)))
    elif changed == 'log-generation':q.machine.board.error_log_timestamp.history[-1]['generation'] -= 1
    else:q.machine.board.error_log_timestamp.history[-1]['tag'] ^= 1
    before = protected(m)
    with pytest.raises((Trap, ValueError)):
        q.write(LOW, 2, 0)
    assert protected(m) == before and q.pending is None


def test_high_rechecks_frame_after_the_original_low_store(controlled_library):
    m = enter(controlled_library)
    stop(m, WRITE_HIGH)
    q = m.board.queued_timer
    assert q.pending[driver.FIELD] == driver.RETURN
    m.w32(driver.SP+12, driver.RETURN+2)
    before = protected(m)
    with pytest.raises((Trap, ValueError)):
        q.write(HIGH, 2, 0x8000)
    assert protected(m) == before and q.writes == 0


def test_retired_error_disable_keeps_scalar_provenance_only(controlled_library, monkeypatch):
    m = enter(controlled_library)
    stop(m, 0x03B5CC60)
    q = m.board.queued_timer
    before = deepcopy(q.summary())
    def forbidden(*a, **kw):
        pytest.fail('retired counter history reopened guest data')
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', forbidden)
        q._structure()
    assert q.summary() == before


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_nested_ordinary_programmer_can_share_the_error_callers_stack_address(controlled_library, grid):
    """Original nested PUSH/program/POPs, with declared helper/empty-list input."""
    from dataclasses import replace
    from test_ot756_source1_nested import build_nested_source1, SHADOW
    m = controlled_library
    m.profile = replace(m.profile, virtual_frame_timebase=grid)
    parent_sp = driver.SP+0x18
    build_nested_source1(m, handler_sp=parent_sp, irq_depth=2)
    m.cpu.run(2)  # Original literal load/STRH publishes source1 shadow1.
    parent = m.read(parent_sp, 0x44)
    m.w32(driver.SP+0x10, 0x06002800)
    m.w32(driver.SP+0x14, 0x16E57)
    m.write(0x03169D40, bytes(0x18))
    m.write(0x03169D42, b'\1\xA5')
    for r, v in ((4, 0x06004000), (5, SHADOW), (6, 0xA1B2C3D4),
                 (7, 0x06002800), (8, 0x3C2FC), (10, 0x38000),
                 (13, driver.SP+0x10), (14, 0x16EE7)):
        m.cpu.set_reg(r, v)
    m.board.interrupts.depth = 0
    m.cpu.branch(0x1BCDD)
    stop(m, 0x16EE6)
    q = m.board.queued_timer
    assert q.writes == 1 and q.completed['sp'] == driver.SP
    assert q.completed['irq_depth'] == 2 and driver.FIELD not in q.completed
    assert m.cpu.reg(13) == driver.SP+0x10
    assert m.read(parent_sp, 0x44) == parent
    q.validate_state()
