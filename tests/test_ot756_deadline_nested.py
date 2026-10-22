"""Controlled nested IRQ inputs; original deadline collector executes.

The saved outer task/IRQ frame and native nesting byte are declared fixture
prerequisites. No nested vector delivery, callback or phone boot is claimed.
The original wrapper PUSH, collector17540, pair stores and POP all execute.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from ot756.deadline_timer import PROGRAM_KEYS, RECORD_KEYS, FRAME_KEYS
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_deadline18_active import (due, program, finish_source1, advance_all,
    first_status, retire, setup_data, NODE, CONTROL)
from test_ot756_flash_execute import until


HANDLER, COLLECTOR = 0x3C294, 0x3C25C
RETURN, HIGH_PC, LOW_PC = 0x16D0A, 0x17630, 0x1762E


def architecture(m):
    result = export_context(m.cpu.save())
    result['cp15'] = {name: m.uc.reg_read(UC_ARM_REG_CP_REG, register)
                      for name, register in CP15.items()}
    return result


def protected(m):
    fields = lambda obj: deepcopy({key: value for key, value in vars(obj).items()
                                  if key not in ('machine', 'firmware')})
    return (architecture(m), fields(m.board.deadline_timer), fields(m.board.source0_timer),
            m.board.interrupts.snapshot(), m.read(HANDLER-0x60, 0xA4),
            m.read(CONTROL, 0x12), m.read(NODE, 24), m.flash.snapshot(),
            m.board.timers.elapsed_ticks, m.board.timers.epochs, m.device_transaction)


def future_native(m):
    """Original insertion creates the next record, rather than planting it."""
    next_node = NODE+12
    assert m.read(next_node, 1) == b'\0'
    # The declared old list also contains an initialized unused slot. Native
    # append174A8/E2 links the former tail and retains this free-slot sentinel.
    m.write(next_node+1, b'\xFF')
    # Explicit old-list prerequisite: 17432 loads RECORD_BASE then subtracts4
    # for the selected head's cached target. Future node data is native-built.
    m.w32(0x03167C5C, m.u32(NODE+4))
    target = (m.board.frame_clock.frames+3) % 0x297000
    for register, value in ((0, 9), (1, target), (2, 0), (13, 0x3C200), (14, 0x50001)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x17385); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    until(m, 0x50000, budget=20, quantum=1000)
    assert m.cpu.reg(0) == 0 and m.board.interrupts.depth == 0
    assert m.read(next_node, 3) == b'\1\xFF\0'
    assert m.u32(next_node+4) == target and m.read(CONTROL+5, 1) == b'\2'


def nested_entry(m, *, future=False):
    if future:
        program(m)
        # Insert while the declared source1 native-cache input is still valid.
        # due() later poisons that cache intentionally until original source0
        # timestamp instructions replace it; insertion there is invalid.
        future_native(m)
        finish_source1(m)
        advance_all(m, m.board.deadline_timer.active['due_ticks']-m.board.timers.elapsed_ticks)
        first_status(m); retire(m)
        m.cpu.set_reg(0, 0x8000); m.cpu.branch(0x16E5D)
        m.board.queued_timer.observe_epoch(); m.board.deadline_timer.observe_epoch()
        m.board.source0_timer.observe_epoch(); setup_data(m)
        m.w32(0x03168854+8, 0)
    else:
        due(m)
    # Explicit saved ARM exception frame from the supported dispatcher ABI.
    # Source0 captures/validates these inputs; this fixture does not take an IRQ.
    m.write(HANDLER+0x10, bytes(0x34))
    m.w32(HANDLER+0x10, 0x13)
    m.w32(HANDLER+0x34, 0x3C2FC)
    m.w32(HANDLER+0x40, 0x123A8)
    m.write(0x2D35, b'\2')
    for register, value in ((4, 0x2D35), (5, 1), (7, 0x06002800),
            (8, 0x3C2FC), (10, 0x38000), (13, HANDLER+0x10), (14, 0x214)):
        m.cpu.set_reg(register, value)
    m.board.interrupts.depth = 0
    m.cpu.branch(0x16BD5); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return m


def collect(m, *, future=False, boundary=RETURN):
    nested_entry(m, future=future)
    until(m, boundary, budget=20, quantum=1000)
    assert m.read(NODE, 3) == b'\0\xFF\1'
    assert m.read(NODE+4, 8) == bytes(8)
    return m


def test_original_nested_collector_records_actual_push_and_preserves_source1_shape(controlled_library):
    m = collect(controlled_library); d = m.board.deadline_timer; s = m.board.source0_timer
    first, current = d.history
    assert set(first) == RECORD_KEYS | {'program'}
    assert set(first['program']) == PROGRAM_KEYS
    assert set(current) == RECORD_KEYS | FRAME_KEYS
    assert (current['sp'], current['handler_sp'], current['irq_depth'], current['gate']) == (COLLECTOR, HANDLER, 2, 0)
    assert (current['low'], current['high']) == (0, 0x8000)
    assert m.cpu.reg(13) == HANDLER-0x20
    assert m.u32(COLLECTOR+0x14) == 0x16D0B
    assert s.handler['handler_sp'] == HANDLER and s.handler['irq_depth'] == 2
    assert d.counter_event == s.counter_program and d.due is not None


@pytest.mark.parametrize('boundary', (HIGH_PC, HIGH_PC+2, RETURN))
def test_nested_native_pair_archives_preserve_returned_replacement(controlled_library, tmp_path, boundary):
    m = collect(controlled_library, future=True, boundary=boundary)
    d = m.board.deadline_timer
    assert (d.pending is not None) == (boundary == HIGH_PC)
    record = d.pending if d.pending is not None else d.completed
    assert (record['sp'], record['handler_sp'], record['irq_depth']) == (COLLECTOR, HANDLER, 2)
    before = protected(m)
    path = tmp_path/'nested-collector.ppst'
    save_state(m, path); replacement = load_state(m, path)
    try:
        assert replacement is not m and protected(replacement) == before
        until(replacement, RETURN, budget=20, quantum=1000)
        completed = replacement.board.deadline_timer.completed
        p = completed['program']
        assert set(p) == PROGRAM_KEYS | FRAME_KEYS
        assert (p['sp'], p['handler_sp'], p['irq_depth'], p['origin']) == (COLLECTOR, HANDLER, 2, 'source0')
        assert p['node'] == NODE+12 and p['absolute_fn'] == replacement.u32(NODE+16)
        assert completed['program'] == replacement.board.deadline_timer.active
        assert protected(m) == before
    finally:
        dispose(replacement)


@pytest.mark.parametrize('changed', ('missing-depth', 'bool-depth', 'depth-one', 'wrong-sp', 'outside'))
def test_retired_nested_geometry_is_typed_bounded_and_not_inferred_from_sp(controlled_library, changed):
    m = collect(controlled_library); d = m.board.deadline_timer
    m.cpu.branch(0x50001)
    for record in (d.history[-1], d.completed):
        if changed == 'missing-depth': record.pop('irq_depth')
        elif changed == 'bool-depth': record['irq_depth'] = True
        elif changed == 'depth-one': record['irq_depth'] = 1
        elif changed == 'wrong-sp': record['sp'] += 4
        else: record['handler_sp'] = 0x03006000
    before = protected(m)
    with pytest.raises(ValueError): d.validate_state()
    assert protected(m) == before


def test_nested_low_store_rechecks_original_saved_return_before_effect(controlled_library):
    m = collect(controlled_library, boundary=LOW_PC)
    m.w32(COLLECTOR+0x14, 0x16D0D)
    before = protected(m)
    with pytest.raises(Trap): m.board.write(0x06006014, 2, 0)
    assert protected(m) == before


def test_nested_pending_pair_rechecks_captured_geometry_before_high(controlled_library):
    m = collect(controlled_library, boundary=HIGH_PC)
    m.board.deadline_timer.pending['handler_sp'] -= 4
    before = protected(m)
    with pytest.raises(Trap): m.board.write(0x06006018, 2, 0x8000)
    assert protected(m) == before


def test_retired_nested_program_validation_never_reopens_collector_or_node(controlled_library, monkeypatch):
    m = collect(controlled_library, future=True); d = m.board.deadline_timer
    m.cpu.branch(0x50001)
    read = m.read
    def bounded(address, size):
        assert not any(address < end and start < address+size for start, end in
                       ((COLLECTOR, HANDLER+0x44), (NODE, NODE+24)))
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', bounded)
        d.validate_state()
    assert d.completed['program']['sp'] == COLLECTOR


def test_source1_program_still_requires_original_fixed_frame(controlled_library):
    m = program(controlled_library); d = m.board.deadline_timer
    p = deepcopy(d.active)
    assert set(p) == PROGRAM_KEYS and p['origin'] == 'source1'
    p['sp'] = COLLECTOR
    before = protected(m)
    with pytest.raises(Trap): d._program(p, m.board.frame_clock)
    assert protected(m) == before
