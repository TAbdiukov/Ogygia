"""Exact scalar admission and controlled source1 history use; no boot claim.

The retained fixture declares dispatcher/task frames and the return from
application housekeeping. Original PUSH/FIRST, shadow STRH, final POLL and POP
execute; no callback, architectural IRQ return or synthetic history is added.
"""
from copy import deepcopy

import pytest

from ot756 import frame_clock as clock_module
from ot756.scalar_checks import nonnegative_integer_fields
from ot756.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_frame_clock import advance
from test_ot756_frame_poll_yield import guest_state
from test_ot756_source1_nested import (
    ACTUAL_H, DISPATCH, FIRST, POLL, build_nested_source1, enter_nested,
    finish, native_pop, post_housekeeping,
)


class IntegerSubclass(int):
    def __lt__(self, other):
        pytest.fail('integer subclass ordering was invoked')

    def __ge__(self, other):
        pytest.fail('integer subclass ordering was invoked')


class ForeignOrdering:
    def __lt__(self, other):
        pytest.fail('foreign ordering was invoked')

    def __ge__(self, other):
        pytest.fail('foreign ordering was invoked')


@pytest.mark.parametrize('values', ((), (0,), (1,), (1 << 32,), (1 << 100,)))
def test_exact_natural_integers_keep_zero_and_unbounded_positive_values(values):
    record = dict(enumerate(values))
    before = dict(record)
    assert nonnegative_integer_fields(record, tuple(record)) is True
    assert record == before


@pytest.mark.parametrize('value', (False, True, -1, 0.0, None, '1', IntegerSubclass(1), ForeignOrdering()))
def test_boolean_subclass_and_foreign_values_are_rejected_without_ordering(value):
    record = {'first': 0, 'selected': value, 'last': 1}
    assert nonnegative_integer_fields(record, ('first', 'selected', 'last')) is False
    assert record['selected'] is value


def test_rejection_does_not_touch_a_missing_later_field():
    assert nonnegative_integer_fields({'first': False}, ('first', 'absent')) is False


def test_a_selected_missing_field_is_not_silently_accepted():
    with pytest.raises(KeyError, match='absent'):
        nonnegative_integer_fields({'first': 0}, ('first', 'absent'))


def next_original_first(m):
    """One real retired generation, then original PUSH for its next generation."""
    build_nested_source1(m, POLL)
    finish(m)
    native_pop(m)
    c = m.board.frame_clock
    assert c.serviced == 1 and c.history[-1]['generation'] == 1
    advance(m, c.next_due - m.board.timers.elapsed_ticks)
    assert c.phase == 'due' and c.generation == 2
    enter_nested(m, r10=0xDEADBEEF)
    assert m.cpu.reg(15) == FIRST and m.cpu.reg(13) == ACTUAL_H
    return m


def protected(m):
    """Do not deepcopy a deliberately foreign history value or invoke ordering."""
    c = m.board.frame_clock
    root = m.u32(DISPATCH + 0xFC)
    return (
        architectural_state(m), m.read(ACTUAL_H, 0x44), m.read(root, 0x34),
        m.board.interrupts.snapshot(), tuple(dict(row) for row in c.history),
        (c.phase, c.generation, c.frames, c.serviced, c.last_ticks, c.last_epoch,
         c.next_due, c.handler, c.ack),
        m.board.timers.elapsed_ticks, m.board.timers.epochs,
        m.instruction_entries, m.quanta, m.requested_instructions,
        m.pending, m.device_transaction,
    )


def test_original_next_first_poll_and_pop_revalidate_retained_history(controlled_library):
    m = next_original_first(controlled_library)
    c = m.board.frame_clock
    prior = deepcopy(c.history[-1])
    m.cpu.run(1)
    assert m.cpu.reg(15) == FIRST + 2 and m.cpu.reg(1) == 1
    post_housekeeping(m)
    finish(m)
    native_pop(m)
    assert c.serviced == 2 and c.history[0] == prior
    assert c.history[-1]['generation'] == 2 and c.history[-1]['irq_depth'] == 2
    assert m.cpu.reg(10) == 0xDEADBEEF and m.cpu.reg(13) == ACTUAL_H + 0x10


@pytest.mark.parametrize('value', (True, -1, 1.0, IntegerSubclass(1), ForeignOrdering()))
def test_live_retired_row_mutation_is_rejected_before_a_new_first_effect(controlled_library, value):
    m = next_original_first(controlled_library)
    c = m.board.frame_clock
    c.history[-1]['generation'] = value
    before = protected(m)
    with pytest.raises(Trap, match='invalid retired scalar generation/history'):
        c.read(0x06004010, 2)
    assert protected(m) == before and c.history[-1]['generation'] is value


@pytest.mark.parametrize('change', ('extra-field', 'dict-subclass'))
def test_record_schema_rejects_before_the_scalar_helper(controlled_library, monkeypatch, change):
    m = next_original_first(controlled_library)
    c = m.board.frame_clock
    if change == 'extra-field':
        c.history[-1]['unknown'] = 0
    else:
        class ForeignRecord(dict):
            pass
        c.history[-1] = ForeignRecord(c.history[-1])
    def forbidden(*args):
        pytest.fail('scalar helper ran before exact row schema rejection')
    monkeypatch.setattr(clock_module, 'nonnegative_integer_fields', forbidden)
    before = protected(m)
    with pytest.raises(Trap, match='invalid retired scalar generation/history'):
        c.read(0x06004010, 2)
    assert protected(m) == before


@pytest.mark.parametrize('boundary', ('before-first', 'after-first', 'after-ack'))
def test_current_archives_keep_native_history_and_continue_without_defaults(
        controlled_library, tmp_path, boundary):
    m = next_original_first(controlled_library)
    if boundary != 'before-first':
        m.cpu.run(1)
    if boundary == 'after-ack':
        post_housekeeping(m)
        finish(m)
    before = guest_state(m)
    path = tmp_path / 'CONTROLLED-scalar-history.ppst'
    save_state(m, path)
    clone = load_state(m, path)
    try:
        assert clone is not m and guest_state(clone) == guest_state(m) == before
        save_state(clone, tmp_path / 'current-resave.ppst')
        assert guest_state(clone) == before
        if boundary == 'before-first':
            clone.cpu.run(1)
        if boundary != 'after-ack':
            post_housekeeping(clone)
            finish(clone)
        native_pop(clone)
        assert clone.board.frame_clock.serviced == 2
        assert [r['generation'] for r in clone.board.frame_clock.history] == [1, 2]
        assert clone.cpu.reg(10) == 0xDEADBEEF and clone.cpu.reg(13) == ACTUAL_H + 0x10
        assert guest_state(m) == before
    finally:
        dispose(clone)
