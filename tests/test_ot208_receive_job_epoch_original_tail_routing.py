"""Actual selected-from-reset policy must leave old164 with its original owner."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.dsp_runtime_request_epoch import DSPRuntimeRequestEpoch
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_deferred_receive_underflow import READS
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ORIGINAL_TAIL_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine selected-from-reset original164 pre-read archive required')
    directory = Path(directory); path = directory / 'pre-original-final.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'b15b7f33006d57eface73550671ccec76ba4ce5cadc185da527a4783370a10ce'
    proof = json.loads((directory / 'proof.json').read_text())
    assert proof['result'] == 'original_final_pre_read' and proof['error'] is None
    assert proof['source_changes'] == [] and not proof['history_reconstruction']
    return firmware, path, OT208Profile(**json.loads((directory / 'selected-profile.json').read_text()))


def load(evidence):
    m = savestates.load_state(OT208Machine(evidence[0], evidence[2]), evidence[1])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (51344845, 100748586, 0x0818365E)
    assert m.profile.receive_job2_policy == 'virtual-underflow-job2'
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 477
    assert m.dsp_runtime_request_epoch.snapshot()['issued_test_words'] == 0
    return m


def parents(m):
    return deepcopy((m.dsp_runtime_request.snapshot(), m.dsp_runtime_request_epoch.snapshot(),
        m.virtual_receive_underflow.snapshot(), m.virtual_deferred_receive_underflow.snapshot(),
        m.virtual_frame_marker.snapshot(), m.native_receive_job_cancellation.snapshot(),
        m.keypad.snapshot()))


def test_installed_first_original164_read_does_not_enter_the_unissued_job2_consumer(evidence):
    m = load(evidence); before = parents(m)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 478
    assert parents(m) == before
    assert m.dsp_runtime_request_epoch._native_end is None


def test_installed_original_three_reads_publish_native_result_and_roundtrip(evidence, tmp_path):
    from unicorn import UC_HOOK_CODE
    m = load(evidence); before = parents(m)
    def done(uc, pc, width, user):
        if m.pending is None:
            m.pending = ('stop', 'original_tail_return'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, done, begin=0x400018D0, end=0x400018D0)
    try:
        assert m.run(1, quantum=10000) == 'original_tail_return'
    finally:
        m.uc.hook_del(hook)
    state = m.virtual_receive_job_underflow.snapshot()
    assert (state['issued_test_words'], state['next_logical_serial'], state['next_word_index']) == (480, 165, 0)
    assert parents(m) == before
    assert int.from_bytes(m.diagnostic_memory_read(0x458AC, 4), 'little') == 164
    assert m.dsp_runtime_request_epoch._native_end is None
    target = tmp_path / 'actual-old164-native-return.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(evidence[0], evidence[2]), target)
    assert compare(m, restored)['equal']


def test_original_owner_still_rejects_wrong_width_before_any_credit(evidence):
    m = load(evidence); before = parents(m)
    old = deepcopy(m.virtual_receive_job_underflow.snapshot())
    assert m.dsp_runtime_request_epoch.read_override(0x50000110, 1, pc=0x0818365E, sp=0x40005C38) is None
    with pytest.raises(Trap):
        m.virtual_receive_job_underflow.read_override(0x50000110, 1, pc=0x0818365E, sp=0x40005C38)
    assert parents(m) == before and m.virtual_receive_job_underflow.snapshot() == old


@pytest.fixture
def synthetic_owner():
    # Explicit synthetic dispatch fixture: no firmware input or acceptance claim.
    owner = object.__new__(DSPRuntimeRequestEpoch)
    owner._normal_restart = False
    owner.global_output_base = 164
    owner._input_enabled = True
    owner._requests = [object()]
    owner._input_timing = owner._input_marker = None
    return owner


@pytest.mark.parametrize('words', range(9))
@pytest.mark.parametrize('address,pc,_value', READS)
def test_synthetic_routing_only_before_own_first9_never_calls_own_deferred(
        monkeypatch, synthetic_owner, words, address, pc, _value):
    owner = synthetic_owner
    owner._input_words = words; owner._input_serial = 1 + words // 3
    def unexpected(*args, **kwargs):
        pytest.fail('unissued job2 deferred handler stole the original consumer')
    monkeypatch.setattr('ot208.receive_job_epoch_deferred.read_deferred_input', unexpected)
    assert owner.read_override(address, 2, pc=pc, sp=0x40005C38) is None


@pytest.mark.parametrize('address,pc,_value', READS)
def test_synthetic_routing_only_after_own_first9_keeps_own_strict_handler(
        monkeypatch, synthetic_owner, address, pc, _value):
    owner = synthetic_owner
    owner._input_words = 9; owner._input_serial = 4
    calls = []
    def own(actual, *args, **kwargs):
        calls.append((actual, args, kwargs)); return 'synthetic-dispatch-sentinel'
    monkeypatch.setattr('ot208.receive_job_epoch_deferred.read_deferred_input', own)
    assert owner.read_override(address, 2, pc=pc, sp=0x40005C38) == 'synthetic-dispatch-sentinel'
    assert len(calls) == 1 and calls[0][0] is owner


def test_cold_168_drain_keeps_old_and_replacement_commands_separate(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    state = os.environ.get('OT208_PERSISTED_JOB2_168_STATE')
    if not firmware or not state:
        pytest.skip('external unlocked firmware and the native pre-handoff 168 state required')
    path = Path(state)
    settings = json.loads((path.parent / 'pre-handoff' / 'diagnostic.json').read_text())['settings']
    profile = OT208Profile(**settings)
    machine = savestates.load_state(OT208Machine(firmware, profile), path)
    original = machine.dsp_runtime_request
    replacement = machine.dsp_runtime_request_epoch
    inputs = machine.virtual_receive_job_underflow
    assert machine.cpu.reg(15) == 0x080EE04E
    assert machine.native_receive_job_cancellation.snapshot()['effective_target'] == 168
    assert struct.unpack('<2I', machine.diagnostic_memory_read(0xBB620, 8)) == (168, 165)
    assert len(original._requests) == 164
    assert not replacement._requests

    def before_first_input(uc, pc, width, user):
        if inputs._serial == 169 and len(replacement._commits) == 4:
            machine.pending = ('stop', 'before_first_replacement_input')
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, before_first_input, begin=0x081835CE, end=0x081835CE)
    try:
        assert machine.run(1600, quantum=512) == 'before_first_replacement_input'
    finally:
        machine.uc.hook_del(hook)

    assert [(row['logical_serial'], row['native_job']['address']) for row in original._requests[-4:]] == [
        (serial, 0x444CC) for serial in range(165, 169)]
    assert [(row['logical_serial'], row['native_job']['address']) for row in replacement._requests] == [
        (serial, 0x44590) for serial in range(169, 173)]
    assert (inputs._words, replacement._input_words) == (492, 0)
    assert inputs.snapshot()['native_job_state']['global_output_consumer'] == 172

    saved = tmp_path / 'before-first-replacement-input.ppst'
    savestates.save_state(machine, saved)
    restored = savestates.load_state(OT208Machine(firmware, profile), saved)
    assert compare(machine, restored)['equal']

    owner = restored.dsp_runtime_request_epoch
    with pytest.raises(Trap, match='width'):
        owner.read_override(0x500000B0, 1, pc=0x081835CE, sp=restored.cpu.reg(13))
    assert owner._input_words == 0
    assert restored.run(1, quantum=1) == 'budget_exhausted'
    assert restored.virtual_receive_job_underflow._words == 492
    assert owner._input_words == 1
    assert owner._input_latest['native_command_sha256'] == owner._commits[0]['request_sha256']
