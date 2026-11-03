"""Structured diagnostics stay data while their rate-limit keys are immutable."""
import json

from phoneemu.trace import Trace, _counter_field


def test_real_ot208_queue_task_metadata_can_be_logged_and_rate_limited(tmp_path):
    trace = Trace(tmp_path)
    try:
        for serial in range(101):
            task = ({'tcb': 154612, 'name': 'L4', 'entry': 135497653} if serial % 2
                    else {'entry': 135497653, 'name': 'L4', 'tcb': 154612})
            trace('boot', 'native_queue_boundary', operation='send', sequence=1,
                pc=0x40003E30, queue=164188, sp=154332, lr=135249755,
                task=task, kind='native_mmi_queue_attempt')
        assert trace.seq == 101 and list(trace.counts.values()) == [101]
        assert sum(trace.suppressed.values()) == 1
        assert trace.recent[-1]['task'] == task
    finally:
        trace.close()
    rows = [json.loads(line) for line in (tmp_path / 'trace.jsonl').read_text().splitlines()]
    assert len(rows) == 100
    assert rows[0]['task'] == task and rows[-1]['seq'] == 100


def test_scalar_metadata_keeps_the_existing_counter_key_and_event(tmp_path):
    trace = Trace(tmp_path)
    try:
        trace('boot', 'scalar', target='x', address=0x80000000, task=154612)
        assert trace.counts[('boot', 'scalar', 'x', 0x80000000, 154612)] == 1
        assert trace.recent[-1] == dict(seq=1, category='boot', event='scalar',
            target='x', address=0x80000000, task=154612)
    finally:
        trace.close()


def test_nested_metadata_and_lists_have_stable_detached_distinct_key_types():
    source = {'items': [{'name': 'L4'}], 'args': (1, 2)}
    first = _counter_field(source)
    assert first == _counter_field({'args': (1, 2), 'items': [{'name': 'L4'}]})
    assert hash(first) == hash(_counter_field(source))
    source['items'][0]['name'] = 'MMI'
    assert first != _counter_field(source)
    assert _counter_field([{'id': 1}]) != _counter_field(({'id': 1},))
    assert _counter_field({'id': 1}) != ('builtins.dict', '{"id":1}')


def test_filtered_events_still_keep_structured_recent_counts_and_sequences(tmp_path):
    trace = Trace(tmp_path, categories='lcd')
    try:
        for _ in range(3):
            trace('boot', 'structured', target=['local'], address={'base': 1}, task={'id': 2})
        assert trace.seq == 3 and len(trace.recent) == 3
        assert list(trace.counts.values()) == [3]
        assert trace.recent[-1]['task'] == {'id': 2}
    finally:
        trace.close()
    assert (tmp_path / 'trace.jsonl').read_bytes() == b''
