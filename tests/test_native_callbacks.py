"""Focused validation of callback gates and optional original native execution."""
import os
import json
from pathlib import Path
import pytest
from w5200.callbacks import NativeCallbacks
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace


def test_callback_input_validation_and_tick_coalescing():
    callbacks = NativeCallbacks.__new__(NativeCallbacks)
    callbacks.queue = []
    callbacks.matrix_sources = []
    callbacks.matrix_selected = None
    callbacks.queue_tick()
    callbacks.queue_tick(2)
    callbacks.queue_key(6, 1, 'Numpad7')
    callbacks.queue_tick()
    assert callbacks.queue == [dict(kind='tick', delta=3), dict(kind='key', code=6, action=1, physical='Numpad7'), dict(kind='tick', delta=1)]
    with pytest.raises(ValueError): callbacks.queue_key(6, 2)
    with pytest.raises(ValueError): callbacks.queue_key(0x10000, 1)
    with pytest.raises(ValueError): callbacks.queue_tick(0)


def test_overlapping_matrix_contacts_release_before_each_new_selection():
    callbacks = NativeCallbacks.__new__(NativeCallbacks)
    callbacks.queue = []
    callbacks.matrix_sources = []
    callbacks.matrix_selected = None
    for event in [(16, 1, 'Numpad9'), (6, 1, 'Numpad7'), (11, 1, 'Numpad8'),
                  (6, 0, 'Numpad7'), (16, 0, 'Numpad9'), (11, 0, 'Numpad8')]:
        callbacks.queue_key(*event)
    # The native scanner repeats UP/DOWN for a changed bitmap, including a
    # change to a nonselected contact. No consumer ever sees two held keys.
    assert [(key['code'], key['action']) for key in callbacks.queue] == [
        (16, 1), (16, 0), (6, 1), (6, 0), (6, 1),
        (6, 0), (11, 1), (11, 0), (11, 1), (11, 0)]
    assert callbacks.matrix_sources == []
    assert callbacks.matrix_selected is None


def test_duplicate_host_sources_share_one_contact_and_accessories_stay_independent():
    callbacks = NativeCallbacks.__new__(NativeCallbacks)
    callbacks.queue = []
    callbacks.matrix_sources = []
    callbacks.matrix_selected = None
    for event in [(24, 0, 'Enter'), (24, 1, 'Enter'), (24, 1, 'Enter'),
                  (24, 1, 'NumpadEnter'), (24, 0, 'Enter'),
                  (252, 1, 'F5'), (252, 0, 'F5'), (24, 0, 'NumpadEnter')]:
        callbacks.queue_key(*event)
    assert [(key['code'], key['action']) for key in callbacks.queue] == [
        (24, 1), (252, 1), (252, 0), (24, 0)]
    assert callbacks.matrix_sources == []


@pytest.mark.skipif(not os.environ.get('W5200_FIRMWARE'), reason='Pass runtime image through W5200_FIRMWARE')
def test_original_callbacks_yield_resume_restore_and_send_documented_keys(tmp_path):
    config = load_config()
    config['timer']['enabled'] = False  # Manual callback regression owns virtual ticks.
    trace = Trace(tmp_path / 'callback-trace', 'task,queue,timer,key')
    machine = Machine(os.environ['W5200_FIRMWARE'], config, trace)
    callbacks = getattr(machine, 'callbacks', None) or NativeCallbacks(machine)
    try:
        # Bootstrap requires roughly 12 quanta. Wait for an ordinary native
        # task context; never inject while the copied kernel is nested.
        for _ in range(40):
            machine.run(max_quanta=1)
            if callbacks._safe_context() is not None:
                break
        assert callbacks._safe_context() is not None
        before_ticks = machine.u32(0x08007784)
        callbacks.queue_tick()
        callbacks.queue_key(6, 1, 'Numpad7')
        callbacks.queue_key(6, 0, 'Numpad7')
        callbacks.queue_tick(2)
        completed = []
        for _ in range(40):
            callbacks.maybe_start()
            if not callbacks.active and not callbacks.queue:
                break
            machine.pending = None
            machine.cpu.run(100000)
            if machine.pending and machine.pending[0] == 'callback_return':
                work = callbacks.active
                assert machine.native.current()['tcb'] == work['origin_tcb']
                assert machine.cpu.reg(13) == work['origin_sp']
                saved_cpu = work['saved_cpu']
                completed.append(callbacks.on_return())
                assert machine.cpu.snapshot() == saved_cpu
            elif machine.pending:
                pytest.fail(f'Unexpected callback stop: {machine.pending}')
        assert not callbacks.active and not callbacks.queue
        assert callbacks.ticks == 3
        assert callbacks.completed_keys >= 2
        assert machine.u32(0x08007784) == before_ticks + 3
        assert [event['kind'] for event in completed] == ['tick', 'key', 'tick', 'key']
        trace.close()
        rows = [json.loads(line) for line in (tmp_path / 'callback-trace' / 'trace.jsonl').read_text().splitlines()]
        keys = [row['message'] for row in rows if row.get('event') == 'native_send_complete'
                and row.get('message') and row['message']['event'] == 0x1a01]
        assert len(keys) >= 2
        assert [message['destination'] for message in keys[-2:]] == [64, 64]
        assert [message['payload_prefix'][:6] for message in keys[-2:]] == ['060001', '060000']
        assert all(message['payload_length'] == 4 for message in keys[-2:])
    finally:
        if not trace.file.closed:
            trace.close()
