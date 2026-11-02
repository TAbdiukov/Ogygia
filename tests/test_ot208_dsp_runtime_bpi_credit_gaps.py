"""Actual second credit gap and explicitly synthetic later prefix predicates."""
from copy import copy, deepcopy
import struct

import pytest

from ot208 import dsp_runtime_request as runtime
from phoneemu.errors import Trap
from tests.test_ot208_dsp_runtime_bpi_credit_gap import captured, history_digest


pytestmark = pytest.mark.parametrize('captured', ['OT208_RUNTIME_BPI_SECOND_GAP_CHECKPOINT'], indirect=True)


def admit_native(c):
    c['cpu'].emu_start(runtime.REQUEST_PC | 1, runtime.REQUEST_PC + 2, count=1)


def test_actual_native_1097_extends_real_cursor_and_preserves_all_1096_records(captured):
    c, model = captured, captured['model']
    original = deepcopy(model.snapshot()['requests'])
    assert len(original) == 1096
    digest, baseline, binding = history_digest(original), model._mode_baseline, model._mode_binding_at_request
    previous_bpi = deepcopy(c['bpi'].snapshot())
    admit_native(c)
    state = model.snapshot()
    assert state['request_count'] == state['pending_request_count'] == 1097
    assert state['requests'][:1096] == original and history_digest(state['requests'][:1096]) == digest
    assert model._mode_baseline == baseline and model._mode_binding_at_request is binding
    assert model._first_four_request_digest == c['diagnostic']['virtual_receive_underflow']['pending_request_digest']
    proof = state['requests'][-1]['bpi_prefix_proof']
    assert proof['previous_data_writes'] == 5486 and proof['data_writes'] == 5492
    assert proof['intervening_data_writes'] == 1 and proof['accounted_intervening_data_writes'] == 2
    assert proof['gap_after_logical_serial'] == 1096
    assert proof['anchor_request_sha256'] == history_digest(original[-1])
    assert c['bpi'].snapshot() == previous_bpi
    assert c['writes'] == [(runtime.REQUEST_PC, runtime.COMMAND_SLOTS[0], 2, 3)] and not c['reads']
    assert bytes(c['cpu'].mem_read(0x08000000, len(c['image']))) == c['image']
    query = model.request_snapshot_for(1097)
    query['request']['bpi_prefix_proof']['accounted_intervening_data_writes'] = 0
    assert model.request_snapshot_for(1097)['request']['bpi_prefix_proof']['accounted_intervening_data_writes'] == 2
    with pytest.raises(Trap, match='pending without an implemented DSP response'):
        model.read_override(0x500000B0, 2)


@pytest.mark.parametrize('failure', ['missing_gap_count', 'extra_count', 'lost_cursor', 'bool_gap_count',
    'bad_gap_boundary', 'wrong_prior_credit', 'wrong_new_credit', 'changed_gap',
    'latest_width', 'control_count', 'credit_code'])
def test_second_gap_requires_actual_cursor_exact_event_and_fresh_credit(captured, failure):
    c, model, bpi = captured, captured['model'], captured['bpi']
    if failure == 'missing_gap_count': bpi.data_writes -= 1
    elif failure == 'extra_count': bpi.data_writes += 1
    elif failure == 'lost_cursor': del model._requests[-1]['bpi_prefix_proof']
    elif failure == 'bool_gap_count': model._requests[-1]['bpi_prefix_proof']['accounted_intervening_data_writes'] = True
    elif failure == 'bad_gap_boundary': model._requests[-1]['bpi_prefix_proof']['gap_after_logical_serial'] = 547
    elif failure == 'wrong_prior_credit': model._requests[-1]['native_job']['issue_limit'] = 1644
    elif failure == 'wrong_new_credit': c['cpu'].mem_write(runtime.JOB + 0x1C, struct.pack('<I', 1096))
    elif failure == 'changed_gap': bpi.recent_writes[-10]['value'] = 1
    elif failure == 'latest_width': bpi.recent_writes[-1]['width'] = 1
    elif failure == 'control_count': bpi.control_writes += 1
    else: c['cpu'].mem_write(0x0819A74C, b'\x00\x00')
    before = deepcopy(model.snapshot())
    with pytest.raises(Trap):
        admit_native(c)
    assert model.snapshot() == before


def synthetic_prefix(c, boundary, accounted, previous_gap):
    """Pure predicate fixture, not captured future history or native execution.

    Only the final synthetic record is inspected by this predicate. Earlier
    placeholders do not establish native admissions, and write_override is
    deliberately not invoked for these unvisited future contexts.
    """
    model = copy(c['model'])
    previous = deepcopy(model._requests[-1])
    previous.update(sequence=boundary, logical_serial=boundary, batch=boundary // 4,
        queue_producer=boundary, queue_consumer=boundary)
    previous['native_job'].update(issued=boundary, issue_limit=boundary, issue_index=0)
    cursor = previous['bpi_prefix_proof']
    cursor.update(logical_serial=boundary, data_writes=5 * (boundary + 1) + accounted,
        accounted_intervening_data_writes=accounted, gap_after_logical_serial=previous_gap)
    model._requests = [None] * (boundary - 1) + [previous]
    state = deepcopy(c['bpi'].snapshot())
    words = {0x80230004 + 4 * slot: state['write_slots'][slot] for slot in (0, 1, 2, 3, 35)}
    state.update(data_writes=cursor['data_writes'] + 6, control_writes=12 + 3 * (accounted + 1),
        event_enable_writes=27 + 6 * (accounted + 1), opaque_enable_writes=9 + 2 * (accounted + 1))
    state['recent_writes'] = model._bpi_store_rows(previous['bpi_data_words']) + [
        dict(address=address, width=width, value=value) for address, width, value in runtime.BPI_CREDIT_GAP
    ] + model._bpi_store_rows(words)
    job = dict(address=runtime.JOB, issued=boundary + 4, consumed=boundary,
        issue_limit=boundary + runtime.JOB_WRAP, issue_index=4, consume_index=0)
    return model, state, words, job


@pytest.mark.parametrize('boundary,accounted,previous_gap', [(1644, 2, 1096), (2192, 3, 1644), (2192, 1, 548)])
def test_unvisited_bounded_recurrence_and_skipped_empty_pauses_are_synthetic_only(
        captured, boundary, accounted, previous_gap):
    model, state, words, job = synthetic_prefix(captured, boundary, accounted, previous_gap)
    proof = model._bpi_prefix_proof(state, words, boundary, job)
    assert proof['data_writes'] == proof['previous_data_writes'] + 6
    assert proof['accounted_intervening_data_writes'] == accounted + 1
    assert proof['gap_after_logical_serial'] == boundary


def test_no_extra_store_at_a_credit_boundary_keeps_actual_gap_count(captured):
    model, state, words, job = synthetic_prefix(captured, 1644, 1, 548)
    state['data_writes'] -= 1
    state['recent_writes'] = model._bpi_store_rows(words)
    proof = model._bpi_prefix_proof(state, words, 1644, job)
    assert proof['accounted_intervening_data_writes'] == 1
    assert proof['gap_after_logical_serial'] == 548 and proof['intervening_data_writes'] == 0


@pytest.mark.parametrize('failure', ['terminal', 'not_credit_boundary', 'next_job', 'repeated_boundary', 'new_credit'])
def test_future_out_of_scope_gap_predicates_remain_diagnostic(captured, failure):
    boundary = 2740 if failure == 'terminal' else 1650 if failure == 'not_credit_boundary' else 1644
    model, state, words, job = synthetic_prefix(captured, boundary, 2, 1096)
    if failure == 'next_job': job['address'] += 4
    elif failure == 'repeated_boundary': model._requests[-1]['bpi_prefix_proof']['gap_after_logical_serial'] = boundary
    elif failure == 'new_credit': job['issue_limit'] += runtime.JOB_WRAP
    with pytest.raises(Trap):
        model._bpi_prefix_proof(state, words, boundary, job)
