"""Genuine resource99 final cleanup capture; no CPU input is supplied here."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    firmware,path=(os.environ.get(k)for k in('OT208_UNLOCKED_FIRMWARE','OT208_SHUTDOWN_FINAL_CLEANUP_STATE'))
    if not firmware or not path:
        pytest.skip('external firmware and genuine resource99 final clobber archive required')
    path=Path(path)
    diagnostic=json.loads(path.with_name('diagnostic.json').read_text())
    profile=OT208Profile(**diagnostic['settings'])
    machine=load_state(OT208Machine(firmware,profile),path)
    return firmware,machine


def test_real_single_input_and_native_clear_preserve_all_prior_spent_budgets(actual):
    _,m=actual
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(217028221,541389053,0x080D978A)
    assert m.profile.shutdown_final_policy=='virtual-resource99-final-off'
    final=m.virtual_shutdown_final_off.snapshot()
    assert final['issued_test_inputs']==1
    assert final['input']['pc']==0x080D8EE8 and final['input']['value']==0
    assert final['captured_native_power_output']['pc']==0x080D8EF2
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs']==1
    stop=m.virtual_shutdown_wt_stop.snapshot()
    assert(stop['issued_notifications'],stop['completed_native_tick_events'],stop['native_state2_observed'])==(7,7,True)
    assert m.virtual_shutdown_audio_start.snapshot()['issued_test_inputs']==2
    assert m.native_shutdown_lifecycle.snapshot()['calls']==[]
    assert m.keypad.pressed==set()


def test_actual_partial_controls_and_retained_sources_do_not_claim_physical_readback(actual):
    _,m=actual
    clear=m.opaque_afe_final_shutdown_clear
    assert clear.snapshot()['completed'] and not clear.sequence_pending
    assert clear.snapshot()['operation_partial_word']==dict(representative=0,known_mask=1,unknown_mask=0xFFFE)
    assert m.analog_audio_power_request.snapshot()['partial_control_word']==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
    assert m.board.config[0x80400020]==m.board.config[0x80500208]==0
    assert m.diagnostic_memory_read(0x45B78,1)==b'\0'
    assert m.afe_pending_audio_start.snapshot()['shared_operation_bus_word']==0
    assert m.shutdown_audio_programming.snapshot()['med']['shared_pending_operation_word']==1
    before=deepcopy((m.virtual_shutdown_final_off.snapshot(),clear.snapshot()))
    for address in(0x80400020,0x80500208):
        with pytest.raises(Trap):m.board.read(address,2)
    assert before==(m.virtual_shutdown_final_off.snapshot(),clear.snapshot())


def test_real_complete_cleanup_state_roundtrip_retains_every_node_and_fresh_callbacks(actual,tmp_path):
    firmware,m=actual
    target=tmp_path/'complete-final-cleanup.ppst'
    save_state(m,target)
    clone=load_state(OT208Machine(firmware,m.profile),target)
    proof=compare(m,clone)
    assert proof['equal'],proof['differences']
    for owner in(clone.virtual_shutdown_final_off,clone.opaque_afe_final_shutdown_clear,
            clone.opaque_shutdown_analog_low2,clone.opaque_shutdown_analog_power,
            clone.analog_shutdown_audio_ff,clone.virtual_commanded_off,
            clone.shutdown_audio_programming,clone.virtual_shutdown_audio_start):
        owner.validate_state()
    callback=clone.shutdown_audio_programming._final_afe
    assert callback.__self__ is clone.opaque_afe_final_shutdown_clear
    receipt=callback()
    assert receipt['source_afe']['shared_operation_bus_word']==1
    assert clone.board.config[0x80400020]==0


def test_later_real_sim_boundary_preserves_sealed_sources_after_unrelated_sherif_outputs(tmp_path):
    firmware,path=(os.environ.get(k)for k in('OT208_UNLOCKED_FIRMWARE','OT208_SHUTDOWN_FINAL_SIM_READ_STATE'))
    if not firmware or not path:
        pytest.skip('external image and actual later final-shutdown SIM pre-read archive required')
    path=Path(path);profile=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(221963901,546324733,0x0817EE8A)
    owner=m.virtual_shutdown_final_off
    captured=owner._sources['operation']['observed_absolute_writes']
    current=m.shutdown_audio_programming.snapshot()['observed_absolute_writes']
    assert(captured,current)==(80482,81164)
    before=deepcopy((owner._sources,m.opaque_afe_final_shutdown_clear._source_afe))
    owner.validate_state();m.opaque_afe_final_shutdown_clear.validate_state()
    assert before==(owner._sources,m.opaque_afe_final_shutdown_clear._source_afe)
    target=tmp_path/'later-sim-boundary.ppst';save_state(m,target)
    clone=load_state(OT208Machine(firmware,profile),target)
    proof=compare(m,clone)
    assert proof['equal'],proof['differences']
    assert clone.native_shutdown_lifecycle.snapshot()['calls']==[]
    assert clone.virtual_shutdown_final_off.snapshot()['issued_test_inputs']==1
