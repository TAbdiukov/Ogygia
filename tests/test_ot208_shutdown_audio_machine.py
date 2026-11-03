"""Separate shutdown asset routing, native known outputs and full archives."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def actual():
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SHUTDOWN_FIR_STATE')
    if not firmware or not filename:
        pytest.skip('external firmware and genuine Feeling_Off pre-FIR state required')
    path = Path(filename)
    settings = json.loads(path.with_name('diagnostic.json').read_text())['settings']
    return firmware, path, OT208Profile(**settings)


def test_strict_profile_has_no_shutdown_asset_provider(actual):
    m = OT208Machine(actual[0], replace(actual[2], shutdown_policy='strict'))
    assert m.shutdown_audio_programming is None


def test_legacy_selected_archive_gains_only_fresh_dynamically_bound_output_observer(actual):
    m = load_state(OT208Machine(actual[0], actual[2]), actual[1])
    p = m.shutdown_audio_programming
    assert p.snapshot()['phase'] == 'unissued' and p.snapshot()['shutdown_asset'] is None
    assert p.backing is p._operation.backing is m.board.afe.backing and p._operation._program is p
    assert p._previous() == m.native_audio_programming_epoch._previous()
    assert p._wt() == m.audio_runtime_epochs.active.stop.snapshot()
    assert p._virtual_off.__self__ is m.virtual_commanded_off
    assert p._afe_clear.__self__ is m.opaque_afe_shutdown_clear
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs'] == 1
    assert m.native_audio_programming_epoch.snapshot()['phase'] == 'unissued'


@pytest.fixture(scope='module')
def actual_leaf(actual, tmp_path_factory):
    m = load_state(OT208Machine(actual[0], actual[2]), actual[1])
    p = m.shutdown_audio_programming
    before = deepcopy((m.analog_audio_power_request.snapshot(), m.audio_runtime_epochs.snapshot(),
        m.virtual_commanded_off.snapshot(), m.opaque_afe_shutdown_clear.snapshot()))
    low = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(cpu, pc, width, user):
        if pc == 0x080D97D2 and m.pending is None:
            m.pending = ('stop', 'shutdown_fir_med_complete')
            cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080D97D2, end=0x080D97D2)
    try:
        assert m.run(1, quantum=1000) == 'shutdown_fir_med_complete'
    finally:
        m.uc.hook_del(hook)
    assert p.snapshot()['phase'] == 'await-enqueue'
    assert p.snapshot()['fir']['captured_halfwords'] == 16 and p.snapshot()['med']['completed'] is True
    assert p.snapshot()['shutdown_asset']['resource_name'] == 'Feeling_Off_mid'
    assert m.board.afe.backing[0x80400020] == m.board.afe.backing[0x80500208] == 0
    assert m.diagnostic_memory_read(0, 0x100000) == low
    assert m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    assert (m.analog_audio_power_request.snapshot(), m.audio_runtime_epochs.snapshot(),
        m.virtual_commanded_off.snapshot(), m.opaque_afe_shutdown_clear.snapshot()) == before
    target = tmp_path_factory.mktemp('shutdown-leaf') / 'native-leaf.ppst'
    save_state(m, target)
    return m, target


def test_real_board_routes_native16_and4_without_resetting_wood_history_or_new_inputs(actual, actual_leaf):
    m, target = actual_leaf
    restored = load_state(OT208Machine(actual[0], actual[2]), target)
    result = compare(m, restored)
    assert result['equal'], result['differences']
    assert restored.shutdown_audio_programming._operation._program is restored.shutdown_audio_programming
    with pytest.raises(Trap, match='new known-bit0=0'):
        m.board.read(0x80400020, 2)


@pytest.mark.parametrize('field', ['root', '_shutdown_descriptor', '_native_am_before', '_request'])
def test_complete_state_requires_separate_asset_and_original_queue_evidence(actual, actual_leaf, tmp_path, field):
    m, source = actual_leaf
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        if field == 'root':
            root.pop('shutdown_audio_programming')
        else:
            nodes[root['shutdown_audio_programming']['ref']]['attrs'].pop(field)
    target = tmp_path / (field + '.ppst')
    rewrite(source, target, change)
    before = (m.instruction_clock(), m.device_clock(), deepcopy(m.shutdown_audio_programming.snapshot()))
    with pytest.raises(ValueError): load_state(m, target)
    assert (m.instruction_clock(), m.device_clock(), m.shutdown_audio_programming.snapshot()) == before


def test_actual_fresh_am25_receipts_and_unexecuted_operation_roundtrip(tmp_path):
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SHUTDOWN_AUDIO_STATE')
    if not firmware or not filename:
        pytest.skip('genuine post-FIR/MED/AM25 pre-operation archive required')
    source = Path(filename)
    diagnostic = json.loads(source.with_name('diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    proof = json.loads(source.with_name('proof.json').read_text())
    assert proof['runtime_source_changes'] == [] and proof['contacts'] == []
    m = load_state(OT208Machine(firmware, profile), source)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (210597966, 518829146, 0x0818459C)
    state = m.shutdown_audio_programming.snapshot()
    assert state['phase'] == 'operation' and state['fir']['captured_halfwords'] == 16
    assert state['med']['completed'] and state['operation']['issued'] is False
    assert state['captured_am_enqueue']['producer_before'] == 24
    assert state['captured_am_enqueue']['producer_after'] == 25
    assert len(state['native_am_store_history']) == 3
    assert state['captured_am_enqueue']['stores'] == state['native_am_store_history']
    assert state['captured_am_dequeue']['consumer_after'] == 25
    assert state['captured_am_dequeue']['store'] == state['captured_am_dequeue_store']
    assert state['captured_notification'] is None and state['prefix_stores'] == []
    assert m.audio_runtime_epochs.active.program.snapshot()['phase'] == 'unissued'
    assert m.audio_runtime_epochs.active.tone.snapshot()['issued_test_inputs'] == 0
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs'] == 1
    assert m.board.afe.backing[0x80500208] == m.board.afe.backing[0x80400020] == 0
    assert m.board.sherif.known_words[0x5800041C] == 3
    target = tmp_path / 'actual-native-am25.ppst'
    save_state(m, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    result = compare(m, restored)
    assert result['equal'], result['differences']
