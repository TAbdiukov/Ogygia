"""Queued ACK grammar unit after real mixed timer retirements.

The final mailbox record/scalars below are explicitly synthetic expired
journal control input. They exercise only the queued validator's mixed-kind
selection, not Source0/mailbox validity, native TXready or save/restore.
No active/due program, accepted timer ACK or guest execution is fabricated.
"""
from copy import deepcopy

import pytest

from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_queued_timer_mixed_ack import mixed_retirements, protected


def test_synthetic_retired_mailbox_kind_cannot_replace_real_queued_ack(controlled_library):
    m = mixed_retirements(controlled_library)
    q, s = m.board.queued_timer, m.board.source0_timer
    assert q.acknowledged_generation == 2
    assert [(r['kind'], r['generation']) for r in s.history] == [
        ('queued25', 2), ('deadline18', 1)]
    genuine = deepcopy(list(s.history))
    program = deepcopy(q.active), deepcopy(q.due), deepcopy(list(q.history))

    # This is deliberately not a globally valid Source0/DspMailbox graph.
    # Only retired-journal grammar is under test; do not save it or call the
    # Source0 validator. Native timer programs/ACK records stay untouched.
    record = deepcopy(s.history[-1])
    record.update(kind='mailbox-tx', generation=1, deadline_generation=0,
                  status_first=1, status_final=0x8000)
    s.history.append(record)
    s.mailbox_generation = s.mailbox_serviced = s.mailbox_acknowledged_generation = 1
    before = protected(m)
    q._active_structure(m.board.frame_clock)
    q.validate_state()
    assert protected(m) == before and list(s.history)[:2] == genuine
    assert q.acknowledged_generation == 2
    assert (q.active, q.due, list(q.history)) == program

    q.acknowledged_generation = record['generation']  # Wrong other-kind ACK1.
    before = protected(m)
    with pytest.raises(ValueError) as error:
        q.validate_state()
    assert 'latest retired queued25 service' in str(error.value.__cause__)
    assert protected(m) == before
