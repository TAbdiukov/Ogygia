"""Installed fourth-stop observer on the held native second-1 request."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WT_STOP_INITIAL_STATE')
    if not firmware or not value:
        pytest.skip('external image and genuine held-second1 pre-stop archive required')
    path = Path(value)
    assert sha256(path.read_bytes()).hexdigest() == 'b8b2403ff3e7c4f0a730a289d86f3267df691df37d8683c8e3195ba043e01b00'
    return firmware, OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text())['settings']), path


def old_records(m):
    stops = [getattr(m, name).snapshot() for name in ('virtual_wt_stop_service',
        'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service')]
    starts = [getattr(m, name).snapshot() for name in ('virtual_keytone_start',
        'virtual_second_keytone_start', 'virtual_keytone_cycle')]
    return deepcopy(dict(stops=[{k: row[k] for k in ('request', 'virtual_inputs',
        'issued_notifications', 'completed_native_tick_events')} for row in stops],
        starts=[{k: row[k] for k in ('request', 'native_sleep_call', 'native_sleep_return',
            'start_reply', 'issued_test_inputs')} for row in starts],
        initial=m.virtual_initial_playback_ack.snapshot()['latest_input'],
        card=m.virtual_sim_card.snapshot(), dma=m.sim_dma.snapshot(), keypad=m.keypad.snapshot()))


@pytest.fixture(scope='module')
def settled(evidence, tmp_path_factory):
    firmware, profile, path = evidence
    m = load_state(OT208Machine(firmware, profile), path)
    manager = m.audio_runtime_epochs
    row = manager.active
    assert len(manager.epochs) == 1 and row.serial == 4 and not manager.enabled
    assert row.stop._pre is row.stop._request is None and row.stop._event == 0 and row.stop._inputs == []
    assert m._wt_stop_cycle_stop_hook is None
    before = old_records(m)
    clocks = (m.instruction_clock(), m.device_clock())
    memory = tuple(sha256(m.diagnostic_memory_read(a, n)).hexdigest() for a, n in
        ((0, 0x100000), (0x40000000, 0xA000)))
    # Explicit prospective host policy selection; no guest state/request/input
    # is generated. The historical strict source archive stays unchanged.
    m.profile = replace(m.profile, audio_cycle_policy='virtual-request-cycles')
    manager.enabled = True
    row.stop.enabled = row.tone.enabled = True
    assert old_records(m) == before and (m.instruction_clock(), m.device_clock()) == clocks
    assert tuple(sha256(m.diagnostic_memory_read(a, n)).hexdigest() for a, n in
        ((0, 0x100000), (0x40000000, 0xA000))) == memory
    folder = tmp_path_factory.mktemp('registered-cycle')
    selected = folder / 'selected-before-native-stop.ppst'
    save_state(m, selected)
    restored = load_state(OT208Machine(firmware, m.profile), selected)
    result = compare(m, restored)
    assert result['equal'], result['differences']
    del restored
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'registered_fourth_before_unknown_clear')
            cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080D9856, end=0x080D9856)
    try:
        for _ in range(60):
            reason = m.run(1, quantum=10000)
            if reason != 'budget_exhausted':
                break
        assert reason == 'registered_fourth_before_unknown_clear'
    finally:
        m.uc.hook_del(hook)
    assert old_records(m) == before
    assert not m.deadline_gate.active
    archive = folder / 'actual-seven-before-opaque-clear.ppst'
    save_state(m, archive)
    return m, archive


def test_actual_seven_notifications_keep_old_budgets_and_observe_registered_store(settled):
    m, _ = settled
    stop = m.virtual_wt_stop_cycle
    assert stop._pre['registers'][4] == 0x127D8 and stop._request['address'] == 0x127D9
    assert stop._saw_store and stop._event == stop._completed == stop._stage == 7
    assert [row['control'] for row in stop._inputs] == [2] * 6 + [0]
    assert stop._shutdown_enqueue['cursor_before'] == 7 and stop._shutdown_dequeue['cursor'] == 8
    assert stop._vbi_stop == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert m._wt_stop_cycle_stop_hook[0] == 0x127D9
    assert m.keypad.pressed == {11} and m.keypad.snapshot()['edge_count'] == 9
    assert m.diagnostic_memory_read(0x42E38, 2) == b'\x07\x07'
    assert m.diagnostic_memory_read(0x735C, 4) == b'1\0\0\0'
    assert not stop._native_state2 and not m.opaque_audio_off_cycle._issued


def test_normal_whole_graph_reload_rebinds_only_the_actual_registered_watch(evidence, settled):
    m, path = settled
    r = load_state(OT208Machine(evidence[0], m.profile), path)
    result = compare(m, r)
    assert result['equal'], result['differences']
    assert r._wt_stop_cycle_stop_hook[0] == 0x127D9
    previous = r._wt_stop_cycle_stop_hook
    r.rebind_wt_stop_cycle_write_hook()
    r.rebind_wt_stop_cycle_write_hook()
    assert r._wt_stop_cycle_stop_hook == previous
    assert r.virtual_wt_stop_cycle is r.audio_runtime_epochs.active.stop
    assert r.virtual_wt_stop_cycle._programming.__self__ is r.native_audio_programming_cycle
    assert r.virtual_wt_stop_cycle._regs(15) == r.cpu.reg(15)


@pytest.mark.parametrize('bad', ['pre-r4', 'request-address'])
def test_current_complete_archive_cannot_rebase_observed_stop(evidence, settled, tmp_path, bad):
    m, source = settled
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        attrs = nodes[root['virtual_wt_stop_cycle']['ref']]['attrs']
        def item(ref, name):
            return next(value for key, value in nodes[ref['ref']]['items'] if key == name)
        if bad == 'pre-r4':
            nodes[item(attrs['_pre'], 'registers')['ref']]['items'][4] = 0x12748
        else:
            next(row for row in nodes[attrs['_request']['ref']]['items'] if row[0] == 'address')[1] = 0x12749
    target = tmp_path / (bad + '.ppst')
    rewrite(source, target, change)
    with pytest.raises(ValueError):
        load_state(OT208Machine(evidence[0], m.profile), target)
