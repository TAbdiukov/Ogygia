"""Retained Source0 owner while a genuine child executes paired timer inputs.

Source1 exception/PUSH/FIRST use the prior genuine-preemption fixture. Entry
into each original helper is a controlled prerequisite, as are its empty or
allocated native timer records. Original helper instructions create/complete
each partial lease. No complete housekeeping, timer callback or IrDA timeout
is claimed. Temporary helper-entry staging is restored before execution, so
both original exception frames and all outer Source0 stack bytes stay intact.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_source0_source1_preempted import suspended, protected
import test_ot756_frame_snapshot as snapshot
import test_ot756_deadline_timer as deadline
import test_ot756_deadline18_active as active18
import test_ot756_queued_timer as queued
import test_ot756_queued_timer_active as active25


KINDS = ('snapshot', 'deadline', 'active18', 'queued', 'active25',
         'queued-read', 'active25-read')
CANONICAL = dict(snapshot=snapshot.S, deadline=deadline.S, active18=deadline.S,
    queued=queued.S, active25=queued.S, **{'queued-read': queued.S, 'active25-read': queued.S})
BOUNDARY = dict(snapshot=snapshot.LOW_PC, deadline=deadline.HIGH_PC,
    active18=deadline.HIGH_PC, queued=queued.WRITE_HIGH, active25=active25.HI_PC,
    **{'queued-read': queued.READ_HIGH, 'active25-read': queued.READ_HIGH})
END = dict(snapshot=0x16ED2, deadline=0x16EE2, active18=0x16EE2,
    queued=0x16EE6, active25=0x16EE6,
    **{'queued-read': 0x16EE6, 'active25-read': 0x16EE6})


def peer(m, kind):
    name = 'frame_snapshot' if kind == 'snapshot' else (
        'deadline_timer' if kind in ('deadline', 'active18') else 'queued_timer')
    return getattr(m.board, name)


def enter_helper(m, kind):
    child = m.board.frame_clock.handler
    delta = child['sp'] - 0x3C2E8
    canonical = CANONICAL[kind]
    saved = m.read(canonical, 0x3C2E8 - canonical)
    if kind == 'snapshot':
        m.write(snapshot.FLAG, b'\2\0')
        snapshot.enter_original_helper(m)
    elif kind in ('deadline', 'active18'):
        deadline.enter_original(m)
        if kind == 'active18':
            native = (m.board.frame_clock.frames - 1) % 0x297000
            m.write(active18.CONTROL + 4, b'\x08\1')
            m.write(active18.CONTROL + 8, b'\2\0')
            m.w32(active18.CONTROL + 12, native)
            m.write(active18.NODE, b'\1\xFF\0\xA5')
            m.w32(active18.NODE + 4, (native + 3) % 0x297000)
            m.w32(active18.NODE + 8, 3)
            m.board.configuration[active18.CONFIG] = 0x270
    elif kind.startswith('active25'):
        active25.enter_original(m, dirty=kind == 'active25')
    else:
        queued.enter_original(m, dirty=kind == 'queued')
    staged = m.read(canonical, len(saved))
    m.write(canonical, saved)
    m.write(canonical + delta, staged)
    m.cpu.set_reg(13, m.cpu.reg(13) + delta)


def partial(m, kind, outer='mailbox-tx'):
    suspended(m, outer)
    m.cpu.run(2)  # Original literal load/STRH publish the actual first status.
    child = m.board.frame_clock.handler
    saved_frames = m.read(child['sp'], 0x44), deepcopy(m.board.source0_timer.handler)
    if kind.endswith('-read'):
        write_kind = 'active25' if kind.startswith('active25') else 'queued'
        enter_helper(m, write_kind)
        until(m, END[write_kind], budget=200, quantum=8)
    enter_helper(m, kind)
    until(m, BOUNDARY[kind], budget=200, quantum=8)
    p = peer(m, kind).pending
    assert p is not None and p['tcb'] == child['tcb']
    assert p['generation'] == child['generation'] and p['irq_depth'] == child['irq_depth']
    assert (m.read(child['sp'], 0x44), m.board.source0_timer.handler) == saved_frames
    return saved_frames


def complete(m, kind, saved_frames):
    p = deepcopy(peer(m, kind).pending)
    until(m, END[kind], budget=200, quantum=8)
    assert peer(m, kind).pending is None
    row = peer(m, kind).history[-1]
    assert (row['tcb'], row['sp'], row['generation'], row['irq_depth']) == (
        p['tcb'], p['sp'], p['generation'], p['irq_depth'])
    child = m.board.frame_clock.handler
    assert (m.read(child['sp'], 0x44), m.board.source0_timer.handler) == saved_frames
    assert not m.board.source0_timer.history


@pytest.mark.parametrize('kind', KINDS)
def test_original_child_partial_pair_advances_without_retiring_outer_source0(controlled_library, kind):
    m = controlled_library
    saved = partial(m, kind)
    before = protected(m)
    m.board.source0_timer.validate_state()
    assert protected(m) == before
    complete(m, kind, saved)


@pytest.mark.parametrize('kind', ('deadline', 'active18'))
def test_original_source1_partial_preserves_already_due_outer_deadline_generation(controlled_library, kind):
    m = controlled_library
    saved = partial(m, kind, 'deadline18')
    old = deepcopy(m.board.source0_timer.counter_program)
    complete(m, kind, saved)
    assert m.board.source0_timer.counter_program == old
    assert m.board.deadline_timer.counter_event == old
    assert not m.board.source0_timer.inputs['last30']


@pytest.mark.parametrize('kind', ('snapshot', 'deadline', 'active18', 'queued', 'active25'))
def test_actual_partial_lease_archive_reproves_child_then_completes_original_pair(controlled_library, tmp_path, kind):
    m = controlled_library
    saved = partial(m, kind)
    before = protected(m)
    path = tmp_path / ('source0-child-' + kind + '.ppst')
    save_state(m, path)
    clone = load_state(m, path)
    try:
        assert clone is not m and protected(clone) == before
        complete(clone, kind, saved)
        assert protected(m) == before
    finally:
        dispose(clone)


@pytest.mark.parametrize('kind', ('snapshot', 'deadline', 'active18', 'queued', 'active25'))
def test_child_partial_cannot_relax_live_source0_bus_service(controlled_library, kind):
    m = controlled_library
    partial(m, kind)
    before = protected(m)
    with pytest.raises(Trap, match='overlapping IRQ or partial'):
        m.board.source0_timer.read(0x0600400C, 2)
    assert protected(m) == before


@pytest.mark.parametrize('kind', ('snapshot', 'deadline', 'queued'))
@pytest.mark.parametrize('change', ('tcb', 'generation', 'sp', 'code', 'parent'))
def test_foreign_or_unproved_child_partial_still_rejects_without_validation_effect(controlled_library, kind, change):
    m = controlled_library
    partial(m, kind)
    p = peer(m, kind).pending
    if change in ('tcb', 'generation', 'sp'):
        p[change] += 4 if change == 'sp' else 1
    elif change == 'code':
        address = {'snapshot': 0x03B72060, 'deadline': 0x17658, 'queued': 0x1BCDC}[kind]
        m.memory.write_code(address, bytes(2))
    else:
        m.w32(0x3C2E8, m.u32(0x3C2E8) ^ 1)
    before = protected(m)
    with pytest.raises(ValueError, match='Invalid OT756 owned source0 timer IRQ state'):
        m.board.source0_timer.validate_state()
    assert protected(m) == before
