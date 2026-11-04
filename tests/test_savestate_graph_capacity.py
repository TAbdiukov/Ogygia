"""Trusted graph capacity grows without dropping state or archive safeguards."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import pytest

from phoneemu import savestates as states
from tests.test_savestates import _toy, _modify, toy_adapter


def test_default_and_trusted_graph_limits_leave_other_bounds_unchanged(toy_adapter):
    assert states.MAX_NODES == 100000
    assert states.HARD_MAX_GRAPH_NODES == 500000
    assert states.MAX_ARCHIVE_BYTES == 256 * 1024 * 1024
    assert states.StateGraph(toy_adapter).max_nodes == 100000
    toy_adapter.MAX_GRAPH_NODES = 500000
    assert states.StateGraph(toy_adapter).max_nodes == 500000
    from ot208 import state as ot208_adapter
    assert ot208_adapter.MAX_GRAPH_NODES == 500000
    assert states.StateGraph(ot208_adapter).max_nodes == 500000


@pytest.mark.parametrize('limit', [None, True, False, 0, -1, 1.0, 500000.0, '200000', '500000', 500001])
def test_invalid_trusted_limits_fail_before_capture_or_archive_io(toy_adapter, tmp_path, limit):
    toy_adapter.MAX_GRAPH_NODES = limit
    with pytest.raises(ValueError, match='adapter state graph node limit'):
        states.StateGraph(toy_adapter)
    with pytest.raises(ValueError, match='adapter state graph node limit'):
        states._read_archive(_toy(tmp_path), tmp_path / 'does-not-exist.ppst', toy_adapter)


@pytest.mark.parametrize('limit', [1, 2, 100000, 200000, 500000])
def test_exact_typed_boundary_and_aliases_consume_only_distinct_nodes(toy_adapter, limit):
    toy_adapter.MAX_GRAPH_NODES = limit
    graph = states.StateGraph(toy_adapter)
    shared = {}
    value = [shared, shared]
    if limit == 1:
        with pytest.raises(ValueError, match='graph exceeds supported size'):
            graph.encode(value)
    else:
        graph.encode(value)
        assert len(graph.nodes) == 2
        assert graph.nodes[0]['items'] == [{'ref': 1}, {'ref': 1}]


def test_direct_restore_cannot_bypass_trusted_node_limit(toy_adapter, tmp_path):
    toy_adapter.MAX_GRAPH_NODES = 1
    graph = states.StateGraph(toy_adapter)
    with pytest.raises(ValueError, match='Invalid state graph size'):
        graph.restore(_toy(tmp_path), dict(root={'ref': 0}, nodes=[{}, {}]), {})


@pytest.mark.parametrize('node_count', [100001, 200001])
def test_real_large_archive_retains_every_node_alias_and_default_rejection(toy_adapter, tmp_path, node_count):
    def fresh(_=None):
        machine = _toy(tmp_path)
        machine.history = []
        machine.history_alias = machine.history
        machine.history_tail = None
        return machine
    toy_adapter.construct = fresh
    toy_adapter.MAX_GRAPH_NODES = 500000
    machine = fresh()
    baseline = len(states.StateGraph(toy_adapter).capture(machine)['nodes'])
    machine.history.extend({'ordinal': index} for index in range(node_count - baseline))
    machine.history_tail = machine.history[-1]
    path = tmp_path / 'large.ppst'
    saved = states.save_state(machine, path)
    assert len(saved['graph']['nodes']) == node_count
    clone = states.load_state(machine, path)
    assert clone.history_alias is clone.history
    assert clone.history_tail is clone.history[-1]
    assert len(clone.history) == len(machine.history) == node_count - baseline
    assert len({id(row) for row in clone.history}) == len(clone.history)
    assert [row['ordinal'] for row in clone.history] == list(range(node_count - baseline))
    clone.history[0]['next'] = 'detached'
    assert machine.history[0] == {'ordinal': 0}
    if node_count > 200000:
        # This real archive crosses the previous trusted host ceiling.
        toy_adapter.MAX_GRAPH_NODES = 200000
        with pytest.raises(ValueError, match='Invalid state graph size'):
            states.load_state(machine, path)
        with pytest.raises(ValueError, match='graph exceeds supported size'):
            states.StateGraph(toy_adapter).capture(machine)
        assert machine.history_alias is machine.history and machine.history_tail is machine.history[-1]
        assert machine.history[0] == {'ordinal': 0}
    # The archive never grants a higher budget to an ordinary adapter.
    del toy_adapter.MAX_GRAPH_NODES
    _modify(path, lambda manifest, entries: manifest.update(MAX_GRAPH_NODES=500000))
    before = machine.cpu.snapshot(), machine.read(0x1000, 0x1000)
    with pytest.raises(ValueError, match='Invalid state graph size'):
        states.load_state(machine, path)
    assert (machine.cpu.snapshot(), machine.read(0x1000, 0x1000)) == before
    with pytest.raises(ValueError, match='graph exceeds supported size'):
        states.StateGraph(toy_adapter).capture(machine)


@pytest.mark.parametrize('bound', ['members', 'bytes'])
def test_trusted_graph_budget_does_not_raise_zip_or_byte_bounds(toy_adapter, tmp_path, monkeypatch, bound):
    machine = _toy(tmp_path)
    toy_adapter.MAX_GRAPH_NODES = 500000
    path = tmp_path / 'bounded.ppst'
    states.save_state(machine, path)
    monkeypatch.setattr(states, 'MAX_NODES' if bound == 'members' else 'MAX_ARCHIVE_BYTES', 2)
    before = machine.cpu.snapshot(), machine.read(0x1000, 0x1000)
    with pytest.raises(ValueError, match='archive exceeds safe bounds'):
        states.load_state(machine, path)
    assert (machine.cpu.snapshot(), machine.read(0x1000, 0x1000)) == before


def test_actual_native_sim_141m_full_graph_and_continuation_roundtrip(tmp_path):
    directory = os.environ.get('OT208_GRAPH_CAPACITY_RUN')
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not directory or not firmware:
        pytest.skip('external image and genuine 140M native SIM checkpoint required')
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from tests.ot208_state_comparison import compare
    root = Path(directory)
    path = root / 'checkpoint-140491790.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'e7a8084cb1f3b9645be8b71e8904c8999c11f371931371231ce392060f56d70f'
    settings = json.loads((root / 'checkpoint-140491790-diagnostic.json').read_text())['settings']
    machine = states.load_state(OT208Machine(firmware, OT208Profile(**settings)), path)
    assert states.StateGraph(states.adapter_for(machine)).max_nodes == 500000
    while machine.instruction_clock() < 141691790:
        assert machine.run(1, quantum=min(100000, 141691790 - machine.instruction_clock())) == 'budget_exhausted'
    assert (machine.instruction_clock(), machine.device_clock()) == (141691790, 155674336)
    histories = deepcopy((machine.sim_dma.snapshot(), machine.virtual_sim_card.snapshot(),
        machine.virtual_receive_job_underflow.snapshot(), machine.keypad.snapshot()))
    output = tmp_path / 'native-141m.ppst'
    manifest = states.save_state(machine, output)
    assert 100000 < len(manifest['graph']['nodes']) <= 500000
    clone = states.load_state(OT208Machine(firmware, machine.profile), output)
    assert compare(machine, clone)['equal']
    assert (machine.sim_dma.snapshot(), machine.virtual_sim_card.snapshot(),
        machine.virtual_receive_job_underflow.snapshot(), machine.keypad.snapshot()) == histories
    for current in (machine, clone):
        assert current.run(1, quantum=2000) == 'budget_exhausted'
    assert compare(machine, clone)['equal']
