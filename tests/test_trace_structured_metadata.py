"""Structured diagnostics stay data while their rate-limit keys are immutable."""
import json

from phoneemu.trace import Trace, _counter_field


def test_console_formats_addresses_and_registers_without_changing_trace_data(tmp_path, capsys):
    fields = dict(name='MILESTONE_FIRST_TASK_CREATED', passed=True, pc=0x03C008A4,
                  task=0x15A0, entry=0x03C42511, mode=19, emulated_time=233,
                  context={'return_pc': 0x03C4311F, 'sp': 0x41520, 'lr': None},
                  registers=[0, 0x1234], width=4)
    trace = Trace(tmp_path)
    try:
        trace('assertion', 'milestone', **fields)
        row = dict(seq=1, category='assertion', event='milestone', **fields)
        assert trace.recent[-1] == row
    finally:
        trace.close()
    assert json.loads((tmp_path / 'trace.jsonl').read_text()) == row

    line = capsys.readouterr().out
    assert line.startswith('[assertion] milestone ')
    assert json.loads(line.removeprefix('[assertion] milestone ')) == dict(
        fields, pc='0x03c008a4', task='0x000015a0', entry='0x03c42511', mode='0x13',
        context={'return_pc': '0x03c4311f', 'sp': '0x00041520', 'lr': None},
        registers=['0x00000000', '0x00001234'])


def test_input_milestone_success_stays_in_trace_but_skips_console(tmp_path, capsys):
    hidden = ('key_event', 'key_received', 'frame_after_key',
              'MILESTONE_FIRST_KEYPAD_IRQ', 'MILESTONE_FIRST_UI_KEY_EVENT')
    other_name = 'MILESTONE_FIRST_TIMER_IRQ'
    trace = Trace(tmp_path)
    try:
        for name in (*hidden, other_name):
            trace('assertion', 'milestone', name=name, passed=True)
        trace('assertion', 'milestone', name=hidden[0], passed=False)
    finally:
        trace.close()
    rows = [json.loads(line) for line in (tmp_path / 'trace.jsonl').read_text().splitlines()]
    assert [row['name'] for row in rows] == [*hidden, other_name, hidden[0]]
    prefix = '[assertion] milestone '
    console = [json.loads(line.removeprefix(prefix)) for line in capsys.readouterr().out.splitlines()]
    assert console == [dict(name=other_name, passed=True), dict(name=hidden[0], passed=False)]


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
