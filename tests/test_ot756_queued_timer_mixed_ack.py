"""Controlled mixed ACK regression with accepted programs and real final LDRHs.

The deadline/source1 setup and untouched tail prerequisites are controlled.
No active/due dictionary or ACK journal entry is fabricated. Original source0
inputs/collector and final POLL execute; no callback/task wake is claimed.
"""
from copy import deepcopy

import pytest

from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline18_active import (program, queued_program_on_same_handler,
    finish_source1, advance_all, collect_original, protocol_final_poll)
from test_ot756_frame_clock import first_status, retire
from test_ot756_source0_timer import setup_data, original_entry, POLL
from test_ot756_flash_execute import until


def settle_source1(m):
    # Coincident source1 uses the established controlled protocol, not a
    # fabricated original IRQ epilogue or a rearmed/reseeded hardware clock.
    first_status(m); retire(m)
    m.cpu.set_reg(0, 0x8000); m.cpu.branch(0x16E5D)
    m.board.queued_timer.observe_epoch(); m.board.deadline_timer.observe_epoch()
    m.board.source0_timer.observe_epoch()


def final_poll(m):
    # The uninitialized notification/tail is an explicit protocol prerequisite;
    # the original final LDRH itself is executed, including the accepted ACK.
    protocol_final_poll(m)
    if m.board.source0_timer.phase == 'ack-pending': advance_all(m, 1)
    until(m, POLL+2, quantum=1000)
    assert m.cpu.reg(0) == 0x8000 and m.board.source0_timer.phase == 'idle'


def mixed_retirements(m):
    program(m)  # Actual source1 deadline18 generation1, target407.
    # Two accepted queued programs create generation2 independently from
    # deadline generation1. The first is replaced before its future expiry.
    queued_program_on_same_handler(m, 9)
    queued_program_on_same_handler(m, 0)
    q, d, s = m.board.queued_timer, m.board.deadline_timer, m.board.source0_timer
    assert q.active['generation'] == 2 and q.active['due_frame'] == 406
    assert d.active['generation'] == 1 and d.active['due_frame'] == 407
    finish_source1(m)
    advance_all(m, q.active['due_ticks']-m.board.timers.elapsed_ticks)
    settle_source1(m); setup_data(m)
    original_entry(m); until(m, 0x16DA6, quantum=1000)
    assert s.kind == 'queued25'
    final_poll(m)
    assert q.acknowledged_generation == 2 and s.history[-1]['kind'] == 'queued25'
    advance_all(m, d.active['due_ticks']-m.board.timers.elapsed_ticks)
    settle_source1(m); setup_data(m)
    m.w32(0x03168854+8, 0)  # Existing due() fixture: initialized deadFF-record input.
    collect_original(m)  # Original17540 clears/disabled-writes before final ACK.
    final_poll(m)
    assert [(r['kind'], r['generation']) for r in s.history] == [('queued25', 2), ('deadline18', 1)]
    assert q.due is d.due is d.counter_event is None
    assert q.acknowledged_generation == 2 and s.counter_acknowledged_generation == 1
    return m


def protected(m):
    return (export_context(m.cpu.save(), m.cpu), deepcopy(m.board.queued_timer.summary()),
            deepcopy(m.board.source0_timer.summary()), m.board.interrupts.snapshot())


def test_later_deadline_ack_preserves_queued_ack_and_standard_archive(controlled_library, tmp_path):
    m = mixed_retirements(controlled_library)
    m.board.queued_timer.validate_state(); m.board.source0_timer.validate_state()
    before = protected(m)
    path = tmp_path/'CONTROLLED-queued-then-deadline-ack.ppst'
    save_state(m, path); restored = load_state(m, path)
    assert restored is not m and protected(restored) == before
    restored.board.queued_timer.validate_state()
    assert protected(m) == before


def test_deadline_generation_cannot_be_used_as_queued_ack(controlled_library):
    m = mixed_retirements(controlled_library)
    m.board.queued_timer.acknowledged_generation = 1  # The other timer's latest ACK.
    before = protected(m)
    with pytest.raises(ValueError) as error: m.board.queued_timer.validate_state()
    assert 'latest retired queued25 service' in str(error.value.__cause__)
    assert protected(m) == before
