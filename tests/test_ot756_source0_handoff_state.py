"""Archive the native final ACK while another existing cause remains latched.

Controlled timer/dispatcher prerequisites execute both original timer bodies.
Only the original final LDRH retires the first service. Saving and restoration
must preserve the idle/unselected boundary, never observe or select on load.
The next original Source0 prologue is a controlled dispatcher fragment, not a
claim of a complete hardware exception return/re-entry.
"""
from copy import deepcopy

import pytest

from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture, object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_source0_handoff import post_ack_handoff
from test_ot756_source0_timer import original_entry, FIRST, POLL

SOURCE = 'ot756.source0_timer.Source0TimerIRQ'


def boundary(m, stage='post-ack'):
    post_ack_handoff(m)
    assert m.cpu.reg(15) == POLL+2
    s = m.board.source0_timer
    assert s.phase == 'idle' and s.kind is s.event is s.handler is None
    assert s.receipt['pc'] == POLL and s.receipt['value'] == 0x8000
    assert s.history[-1]['kind'] == 'deadline18'
    assert m.board.deadline_timer.due is None
    assert m.board.queued_timer.due is not None
    assert m.board.interrupts.causes & 1
    if stage != 'post-ack':
        m.cpu.run(3)
        assert m.cpu.reg(15) == 0x214
        if stage == 'next-first':
            original_entry(m)
            m.cpu.run(2)
            assert m.cpu.reg(15) == FIRST
        else:
            assert stage == 'returned'
    return m


def next_first(m):
    if m.cpu.reg(15) == POLL+2:
        m.cpu.run(3)
    if m.cpu.reg(15) != FIRST:
        assert m.cpu.reg(15) == 0x214
        original_entry(m)
        m.cpu.run(2)
    assert m.cpu.reg(15) == FIRST
    m.cpu.run(1)
    assert m.cpu.reg(15) == FIRST+2 and m.cpu.reg(0) == 8


@pytest.mark.parametrize('stage', ('post-ack', 'returned', 'next-first'))
def test_real_ack_held_peer_roundtrip_does_not_select_or_observe_on_load(
        controlled_library, tmp_path, monkeypatch, stage):
    m = boundary(controlled_library, stage)
    s = m.board.source0_timer
    held = deepcopy(m.board.queued_timer.due)
    clocks = (m.board.timers.elapsed_ticks, m.board.timers.epochs,
              s.last_ticks, s.last_epoch)
    before = protected(m)
    path = tmp_path/'CONTROLLED-native-post-ACK.ppst'
    save_state(m, path)

    def forbidden(*args, **kwargs):
        pytest.fail('archive save/load selected or observed an interrupt')

    with monkeypatch.context() as patch:
        patch.setattr(type(s), 'observe_epoch', forbidden)
        patch.setattr(type(s), '_commit_contender', forbidden)
        patch.setattr(type(m.board.queued_timer), 'observe_epoch', forbidden)
        patch.setattr(type(m.board.deadline_timer), 'observe_epoch', forbidden)
        clone = load_state(m, path)
        assert clone is not m and protected(clone) == before == protected(m)
        assert clone.board.source0_timer.phase == 'idle'
        assert clone.board.source0_timer.event is None
        clone.board.source0_timer.validate_state()
        again = tmp_path/'current-resave.ppst'
        save_state(clone, again)
        resumed = load_state(clone, again)
        assert protected(resumed) == before

    next_first(resumed)
    r = resumed.board.source0_timer
    assert r.kind == 'queued25' and r.phase == 'ack-pending'
    assert r.event == held == resumed.board.queued_timer.due
    assert resumed.board.queued_timer.acknowledged_generation == 0
    assert resumed.board.deadline_timer.acknowledged_generation == s.counter_acknowledged_generation
    assert (resumed.board.timers.elapsed_ticks, resumed.board.timers.epochs,
            r.last_ticks, r.last_epoch) == clocks
    assert protected(m) == before


@pytest.mark.parametrize('changed', ('missing-receipt', 'not-final', 'stale-receipt',
    'retirement-time', 'stable-ACK', 'held-cause', 'clock-grid', 'due-time'))
def test_post_ack_archive_validator_rejects_unproven_boundary_without_effects(
        controlled_library, changed):
    m = boundary(controlled_library)
    s = m.board.source0_timer
    if changed == 'missing-receipt': s.receipt = None
    elif changed == 'not-final': s.receipt['value'] = 4
    elif changed == 'stale-receipt': s.receipt['epoch'] -= 1
    elif changed == 'retirement-time': s.history[-1]['retired_ticks'] -= 1
    elif changed == 'stable-ACK': s.counter_acknowledged_generation = 0
    elif changed == 'held-cause': m.board.interrupts.causes &= ~1
    elif changed == 'clock-grid': s.last_epoch -= 1
    else: m.board.queued_timer.due['due_ticks'] += 1
    before = protected(m)
    with pytest.raises(ValueError): s.validate_state()
    assert protected(m) == before


def dict_value(graph, token, key, value):
    node = graph['nodes'][token['ref']]
    assert node['kind'] == 'dict'
    found = [item for item in node['items'] if item[0] == key]
    assert len(found) == 1
    found[0][1] = value


@pytest.mark.parametrize('changed', ('missing-receipt', 'stale-receipt', 'stable-ACK'))
def test_forged_post_ack_archive_is_not_adopted_into_live_machine(
        controlled_library, tmp_path, changed):
    m = boundary(controlled_library)
    manifest, blobs = capture(m, tmp_path/'valid.ppst')
    source = object_node(manifest['graph'], SOURCE)['attrs']
    if changed == 'missing-receipt': source['receipt'] = None
    elif changed == 'stale-receipt':
        dict_value(manifest['graph'], source['receipt'], 'epoch',
                   m.board.source0_timer.receipt['epoch']-1)
    else: source['counter_acknowledged_generation'] = 0
    path = tmp_path/'CONTROLLED-forged-post-ACK.ppst'
    write_fixture(path, manifest, blobs)
    before = protected(m)
    with pytest.raises(ValueError): load_state(m, path)
    assert protected(m) == before


def test_immediately_post_ack_archive_retains_original_LDRH_cpu_result_guard(
        controlled_library, tmp_path):
    m = boundary(controlled_library)
    m.cpu.set_reg(0, 0)
    before = protected(m)
    with pytest.raises(ValueError): m.board.source0_timer.validate_state()
    path = tmp_path/'invalid-result.ppst'
    save_state(m, path)
    assert path.exists()
    with pytest.raises(ValueError): load_state(m, path)
    assert protected(m) == before
