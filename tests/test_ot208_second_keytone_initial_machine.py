"""Genuine initial-order second-tone native prefix and complete state coverage.

No contact, retained-request bootstrap, queued power publication or start2 is
supplied here. The native E6-to-dequeued-zero interval is executed unchanged.
"""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_second_keytone_start import INITIAL_PHASE
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_THIRD_TONE_VBI_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine initial-order preE6 archive required')
    root = Path(value)
    path = root / 'pre_second_tone.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '176a992067b379e9c1eed52eebd2bc29c0e9e4fe49f83c4740d3cf3088625dab'
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    return firmware, OT208Profile(**diagnostic['settings']), path


def phone(evidence, path=None):
    return load_state(OT208Machine(evidence[0], evidence[1]), path or evidence[2])


@pytest.fixture(scope='module')
def waiting(evidence, tmp_path_factory):
    machine = phone(evidence)

    def before_zero(uc, pc, size, unused):
        if machine.pending is None:
            machine.pending = ('stop', 'before-queued-zero')
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, before_zero, begin=0x080D8EAA, end=0x080D8EAA)
    try:
        # One host run may end at an ordinary scheduler/device boundary before
        # consuming its quantum. Continue only unchanged budget boundaries.
        for _ in range(100):
            result = machine.run(1, quantum=10000)
            if result != 'budget_exhausted':
                break
    finally:
        machine.uc.hook_del(hook)
    assert result == 'before-queued-zero'
    path = tmp_path_factory.mktemp('second-tone-a-wait') / 'native-wait.ppst'
    save_state(machine, path)
    return machine, path


def test_normal_native_prefix_records_only_idle_and_fresh_cpu_request(waiting):
    machine, _ = waiting
    assert (machine.instruction_clock(), machine.device_clock(), machine.cpu.reg(15)) == (
        208250700, 347469068, 0x080D8EAA)
    state = machine.virtual_second_keytone_start.snapshot()
    assert state['phase'] == INITIAL_PHASE
    assert (state['issued_idle_inputs'], state['issued_start_replies'], state['issued_test_inputs']) == (1, 0, 1)
    assert state['request'] == state['accepted_native_store']
    assert state['request']['write_ordinal'] == 53059
    assert state['native_request_pre']['write_baseline'] == 53058
    assert state['native_request_commit']['pc'] == 0x0818810A
    assert state['initial_authored_poll']['value'] == 1
    assert state['native_sleep_call']['kernel_clock'] == 1778
    assert state['native_sleep_return'] is state['start_reply'] is None
    assert state['initial_followup_request'] == machine.dsp_third_upsample_fir_copy.snapshot()['initial_followup_request']
    assert machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'] == 1
    assert machine.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    for owner in (machine.virtual_wt_stop_service, machine.virtual_second_wt_stop_service):
        assert owner.snapshot()['issued_notifications'] == 7
        assert len(owner.snapshot()['virtual_inputs']) == 7
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 139
    assert machine.analog_second_keytone_queued_zero.snapshot()['mcu_zero_requests'] == 0
    assert not machine.keypad.pressed and machine.keypad.snapshot()['edge_count'] == 6
    assert machine.diagnostic_memory_read(0x42E38, 2) == bytes.fromhex('0304')
    assert machine.diagnostic_memory_read(0x735C, 4) == bytes.fromhex('2a000000')


def test_actual_wait_full_graph_roundtrip_and_fresh_owner_bindings(evidence, waiting):
    machine, path = waiting
    restored = phone(evidence, path)
    result = compare(machine, restored)
    assert result['equal'], result['differences']
    assert restored.virtual_second_keytone_start._fir.__self__ is restored.dsp_third_upsample_fir_copy
    assert restored.virtual_second_keytone_start._wt.__self__ is restored.virtual_second_wt_stop_service
    assert restored.virtual_second_keytone_start._analog.__self__ is restored.analog_audio_power_request


@pytest.mark.parametrize('field', ['_pre', '_accepted_request', '_sleep_call'])
def test_current_wait_cannot_omit_an_actual_pre_store_or_sleep_stage(evidence, waiting, tmp_path, field):
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        owner = nodes[root['virtual_second_keytone_start']['ref']]['attrs']
        if field == '_sleep_call':
            del owner[field]  # Current complete archives require every declared field.
        else:
            owner[field] = None  # A later stage cannot reconstruct an earlier one.
    path = tmp_path / (field + '.ppst')
    rewrite(waiting[1], path, change)
    with pytest.raises(ValueError):
        phone(evidence, path)
