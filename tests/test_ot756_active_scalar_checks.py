"""Retired timer guards after original controlled native programming.

The existing fixtures declare task/controller prerequisites. Original updater
instructions create the records; these checks neither boot a phone nor grant
new transaction, clock or interrupt ownership.
"""
from copy import deepcopy

import pytest

from ot756 import deadline_timer
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_deadline18_active import program as deadline_program


class ForeignInteger(int):
    def __lt__(self, other):
        pytest.fail('foreign integer ordering invoked')


@pytest.fixture
def programmed(controlled_library):
    m = controlled_library
    deadline_program(m)
    component = m.board.deadline_timer
    record = deepcopy(component.active)
    integers = deadline_timer._PROGRAM_INTEGERS
    validate = lambda row: component._program(row, m.board.frame_clock)
    module = deadline_timer
    return m, component, record, integers, validate, module


def protected(m, component):
    return (architectural_state(m), deepcopy(component.summary()),
            m.board.interrupts.snapshot(), m.quanta, m.instruction_entries,
            m.board.timers.elapsed_ticks, m.board.timers.epochs,
            m.pending, m.device_transaction)


@pytest.mark.parametrize('value', (False, -1, 1.0, ForeignInteger(1)))
def test_every_retained_integer_rejects_foreign_values_without_effects(programmed, value):
    m, component, record, integers, validate, _ = programmed
    before = protected(m, component)
    validate(record)
    for key in integers:
        bad = dict(record); bad[key] = value
        with pytest.raises(Trap):
            validate(bad)
        assert bad[key] is value
        assert protected(m, component) == before


@pytest.mark.parametrize('shape', ('extra', 'missing', 'subclass'))
def test_schema_rejects_before_scalar_validation(programmed, monkeypatch, shape):
    m, component, record, integers, validate, module = programmed
    bad = dict(record)
    if shape == 'extra':
        bad['unknown'] = 0
    elif shape == 'missing':
        del bad[integers[0]]
    else:
        class ForeignRecord(dict):
            pass
        bad = ForeignRecord(record)
    def forbidden(*args):
        pytest.fail('scalar validation preceded exact schema admission')
    monkeypatch.setattr(module, 'nonnegative_integer_fields', forbidden)
    before = protected(m, component)
    with pytest.raises(Trap):
        validate(bad)
    assert protected(m, component) == before


def test_revalidation_keeps_live_chronology_and_never_reopens_retired_guest_data(programmed, monkeypatch):
    m, component, record, _, validate, _ = programmed
    before = protected(m, component)
    def forbidden(*args, **kwargs):
        pytest.fail('retired scalar check accessed guest memory')
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', forbidden)
        patch.setattr(m, 'write', forbidden)
        validate(record)
        key = 'retired_ticks' if 'retired_ticks' in record else 'commit_ticks'
        prior = record[key]
        record[key] = m.board.frame_clock.last_ticks + 1
        with pytest.raises(Trap):
            validate(record)
        record[key] = prior
        validate(record)
    assert protected(m, component) == before
