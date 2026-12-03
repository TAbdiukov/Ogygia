"""Trace projection cost and aliasing must not grow with retired history."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot208.receive_job_epoch_trace import trace_snapshot


class LatestOnly(list):
    def __iter__(self):
        pytest.fail('event trace traversed the complete native history')

    def __getitem__(self, key):
        assert key == -1, 'event trace requested an earlier record or history slice'
        return super().__getitem__(key)


def epoch(count=548, inputs=True):
    record = {'serial': count, 'native': {'words': [1, 2, 3]}}
    return SimpleNamespace(
        _metadata=lambda: {'request_count': count, 'pending_request_count': count},
        _requests=LatestOnly([None] * (count - 1) + [deepcopy(record)]) if count else LatestOnly(),
        _pre_stores=LatestOnly([None] * (count - 1) + [deepcopy(record)]) if count else LatestOnly(),
        _commits=LatestOnly([None] * (count - 1) + [deepcopy(record)]) if count else LatestOnly(),
        _normal_restart=False,
        _input_enabled=inputs, _input_serial=549, _input_stage=0,
        _input_latest={'value': 0, 'provenance': {'request': 712}},
        _input_first_tick=100, _input_last_tick=200, _native_end={'completed': True},
        _input_last_job={'native_credit_release': {'returned': {'value': 1096, 'registers': [4, 548]}}},
    )


@pytest.mark.parametrize('count', [0, 1, 548, 2740])
def test_projection_reads_only_latest_records_at_every_history_size(count):
    owner = epoch(count)
    result = trace_snapshot(owner)
    for key in ('record_count', 'native_pre_store_count', 'native_commit_count'):
        assert result[key] == count
    for key in ('latest_request', 'latest_native_pre_store', 'latest_native_commit'):
        assert result[key] == ({'serial': count, 'native': {'words': [1, 2, 3]}} if count else None)
    assert not {'requests', 'native_pre_stores', 'native_commits', 'native_first_input_context'} & result.keys()


def test_event_payload_cannot_mutate_live_receipts_or_authorize_another_input():
    owner = epoch()
    before = deepcopy(owner._input_latest), deepcopy(owner._input_last_job)
    result = trace_snapshot(owner)
    result['latest_request']['native']['words'][0] = -1
    result['latest_native_pre_store']['native']['words'][1] = -1
    result['latest_native_commit']['native']['words'][2] = -1
    result['latest_virtual_input']['provenance']['request'] = -1
    result['latest_native_credit_return']['registers'][0] = -1
    assert all(history[-1]['native']['words'] == [1, 2, 3]
               for history in (owner._requests, owner._pre_stores, owner._commits))
    assert (owner._input_latest, owner._input_last_job) == before
    assert (owner._input_serial, owner._input_stage, owner._input_last_tick) == (549, 0, 200)


def test_each_event_uses_fresh_progress_and_a_missing_return_stays_missing():
    owner = epoch()
    first = trace_snapshot(owner)
    owner._input_serial, owner._input_stage, owner._input_last_tick = 550, 1, 201
    owner._input_latest['provenance']['request'] = 713
    owner._input_last_job['native_credit_release']['returned'] = None
    second = trace_snapshot(owner)
    assert second['next_job_logical_serial'] == 550 and second['next_word_index'] == 1
    assert second['last_virtual_input_device_tick'] == 201
    assert second['latest_virtual_input']['provenance']['request'] == 713
    assert second['latest_native_credit_return'] is None
    assert first['latest_virtual_input']['provenance']['request'] == 712
    assert first['latest_native_credit_return']['value'] == 1096


def test_strict_epoch_trace_does_not_query_input_state():
    owner = epoch(inputs=False)
    for key in list(vars(owner)):
        if key.startswith('_input_') and key != '_input_enabled':
            delattr(owner, key)
    result = trace_snapshot(owner)
    assert result['record_count'] == 548 and 'latest_virtual_input' not in result


def test_pending_next_credit_cannot_be_reported_as_a_completed_return():
    owner = epoch()
    owner._input_last_job['native_credit_releases'] = (
        {'pre': {'old_limit': 1096, 'requested_increment': 548}, 'store': None, 'returned': None},)
    result = trace_snapshot(owner)
    assert result['latest_native_credit_return']['value'] == 1096
    assert owner._input_serial == 549


def test_latest_completed_credit_is_detached_without_copying_the_chain():
    owner = epoch()
    # Explicit trace fixtures, not new firmware input or runtime credit.
    tail = {'value': 1644, 'registers': [1, 2, 3]}
    owner._input_last_job['native_credit_releases'] = ({'returned': tail}, {'returned': None})
    result = trace_snapshot(owner)
    assert result['latest_native_credit_return'] == tail
    assert 'native_credit_releases' not in result
    result['latest_native_credit_return']['registers'][0] = -1
    assert tail['registers'] == [1, 2, 3]


def test_unobserved_credit_returns_are_never_derived_from_arithmetic():
    owner = epoch()
    owner._input_last_job['native_credit_release']['returned'] = None
    owner._input_last_job['native_credit_releases'] = (
        {'pre': {'old_limit': 1096, 'requested_increment': 548}, 'returned': None},)
    assert trace_snapshot(owner)['latest_native_credit_return'] is None
