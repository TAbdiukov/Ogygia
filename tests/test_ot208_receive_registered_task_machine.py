"""Installed first-nine NVRAM caller path from the genuine pre-read state.

Firmware, CPU, RAM, device clocks and histories are never patched. The selected
existing input owner supplies its finite approved words; this test adds none.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_registered_task_context import TAG
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def source():
    firmware, archive = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_INITIAL_NVRAM_RX_STATE'))
    if not firmware or not archive:
        pytest.skip('external image and genuine NVRAM-interrupted first-read archive required')
    path = Path(archive)
    settings = json.loads(path.with_name('next-boundary-diagnostic.json').read_text())['settings']
    return firmware, path, OT208Profile(**settings)


def phone(source):
    return load_state(OT208Machine(source[0], source[2]), source[1])


def histories(m):
    return deepcopy(dict(requests=m.dsp_runtime_request.snapshot(), card=m.virtual_sim_card.snapshot(),
        fm=m.virtual_fm_no_ack.snapshot(), irq=m.fm_irq_spill.snapshot()))


def until_return(m):
    def stop(cpu, pc, size, user):
        if m.virtual_receive_underflow._next == 9 and m.pending is None:
            m.pending = ('stop', 'native_registered_first9_return'); cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x400018D0, end=0x400018D0)
    try:
        for _ in range(20):
            result = m.run(1, quantum=2000)
            if result != 'budget_exhausted': break
        assert result == 'native_registered_first9_return'
    finally:
        m.uc.hook_del(hook)


def test_genuine_pre_read_still_has_all_four_pending_commands_and_no_issued_word(source):
    m = phone(source)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (101063558, 112588640, 0x081835CE)
    state = m.virtual_receive_underflow.snapshot()
    assert state['issued_test_words'] == 0 and 'native_cold_receive_context' not in state
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 4
    assert m.virtual_sim_card.snapshot()['t0_commands'] == 64
    assert m.virtual_fm_no_ack.snapshot()['completed_masks'] == 896
    assert m.native_key_event_count == 0 and m.display.frame_count == 1


@pytest.fixture(scope='module')
def partial(source, tmp_path_factory):
    m = phone(source); retained = histories(m)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.virtual_receive_underflow._next == 1 and m.cpu.reg(15) == 0x081835D0
    assert histories(m) == retained
    path = tmp_path_factory.mktemp('registered-rx-partial') / 'one-word.ppst'
    save_state(m, path)
    return m, path, retained


def test_actual_first_word_seals_disjoint_registered_tag_and_full_partial_state(source, partial):
    m, path, retained = partial
    state = m.virtual_receive_underflow.snapshot(); descriptor = state['native_cold_receive_context']
    assert descriptor['context_kind'] == TAG and 'native_initial_history_sha256' not in descriptor
    assert descriptor['callee_saved_registers'] == [0xE, 0x67208, 0x21F24]
    assert (descriptor['fifo_producer'], descriptor['fifo_consumer'], descriptor['tdma_frame']) == (318, 315, 703)
    restored = load_state(OT208Machine(source[0], source[2]), path)
    proof = compare(m, restored); assert proof['equal'], proof['differences']
    assert histories(restored) == retained
    assert restored.virtual_receive_underflow._request.__self__ is restored.dsp_runtime_request


@pytest.fixture(scope='module')
def finished(source, partial, tmp_path_factory):
    _, path, retained = partial
    m = load_state(OT208Machine(source[0], source[2]), path)
    until_return(m)
    assert histories(m) == retained
    target = tmp_path_factory.mktemp('registered-rx-finished') / 'native-nine.ppst'
    save_state(m, target)
    return m, target, retained


def test_native_original_callbacks_execute_all_nine_reads_and_only_their_three_results(finished):
    m, _, retained = finished
    state = m.virtual_receive_underflow.snapshot()
    assert state['issued_test_words'] == 9 and state['delivered_test_triplets'] == 3
    assert state['native_cold_receive_context']['context_kind'] == TAG
    assert m.cpu.reg(15) == 0x400018D0
    assert m.diagnostic_memory_read(0x458AC, 8) == struct.pack('<2I', 3, 0)
    assert m.diagnostic_memory_read(0x458B4, 18) == struct.pack('<3H', 0, 0, 2) * 3
    assert m.diagnostic_memory_read(0xBAA2C, 8) == struct.pack('<4h', -887, -887, -887, -608)
    assert m.virtual_deferred_receive_underflow.snapshot()['issued_test_words'] == 0
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 0
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 4
    assert histories(m) == retained
    assert m.native_key_event_count == 0 and m.display.frame_count == 1


def test_complete_first9_graph_roundtrip_and_resumed_native_path_are_identical(source, finished):
    m, path, retained = finished
    restored = load_state(OT208Machine(source[0], source[2]), path)
    proof = compare(m, restored); assert proof['equal'], proof['differences']
    assert histories(restored) == retained
    # Short unchanged native continuation from two normal clones. No new raw
    # words or synthetic callback/message/IRQ is provided by the test.
    left = load_state(OT208Machine(source[0], source[2]), path)
    right = load_state(OT208Machine(source[0], source[2]), path)
    assert left.run(1, quantum=64) == right.run(1, quantum=64) == 'budget_exhausted'
    proof = compare(left, right); assert proof['equal'], proof['differences']


@pytest.mark.parametrize('stage', ['partial', 'finished'])
@pytest.mark.parametrize('bad', ['drop', 'source'])
def test_current_703_frame_cannot_drop_its_tag_or_replace_its_pending_source(
        source, partial, finished, tmp_path, stage, bad):
    m, path = (partial[:2] if stage == 'partial' else finished[:2])
    def change(manifest):
        nodes = manifest['graph']['nodes']; root = nodes[manifest['graph']['root']['ref']]['attrs']
        owner = nodes[root['virtual_receive_underflow']['ref']]['attrs']
        if bad == 'drop': owner['_cold_context'] = None
        else:
            descriptor = nodes[owner['_cold_context']['ref']]['items']
            next(pair for pair in descriptor if pair[0] == 'request_digest')[1] = '0' * 64
    target = tmp_path / (stage + '-' + bad + '.ppst')
    rewrite(path, target, change)
    with pytest.raises(ValueError): load_state(OT208Machine(source[0], m.profile), target)
