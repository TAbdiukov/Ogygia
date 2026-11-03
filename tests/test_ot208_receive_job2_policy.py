"""Prospective selected job2 inputs retain old budgets and actual request ages."""
from dataclasses import replace
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job2_policy_upgrade import select_job2_policy,fingerprint
from phoneemu import savestates
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_job_epoch_inputs import evidence


def load(evidence):return savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])


def test_intrinsic_and_legacy_profile_selection_remain_strict():
    assert OT208Profile().receive_job2_policy=='strict'
    with pytest.raises(ValueError,match='receive_job2_policy'):OT208Profile(receive_job2_policy='yes')
    with pytest.raises(ValueError,match='separately selected'):OT208Profile(receive_job2_policy='virtual-underflow-job2')


def test_prospective_selection_changes_no_guest_field_or_request_age_and_selected_archive_normal_loads(evidence,tmp_path):
    m=load(evidence);before=fingerprint(m);initial=deepcopy(m.dsp_runtime_request_epoch.initial_output_snapshot())
    proof=select_job2_policy(m)
    assert fingerprint(m)==before and proof['new_input_words']==0 and proof['guest_execution'] is False
    assert m.dsp_runtime_request_epoch.initial_output_snapshot()==initial
    assert m.profile.receive_job2_policy=='virtual-underflow-job2'
    target=tmp_path/'selected-job2.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    assert fingerprint(m)==fingerprint(restored)
    assert restored.dsp_runtime_request_epoch._input_timing.__self__ is restored.tdma_clock
    assert restored.dsp_runtime_request_epoch._input_marker.__self__ is restored.virtual_frame_marker
    old_tick=restored.device_clock()
    assert restored.run(1,quantum=1)=='budget_exhausted'
    assert restored.dsp_runtime_request_epoch._input_words==1
    assert restored.dsp_runtime_request_epoch._input_first_tick==old_tick+1
    assert restored.virtual_receive_job_underflow._words==480


def test_selected_policy_executes_native_first9_then_retains_complete_archive_before_fresh_command169(evidence,tmp_path):
    m=load(evidence);select_job2_policy(m)
    old=deepcopy((m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot(),m.dsp_runtime_request_epoch.initial_output_snapshot()))
    def stop(uc,pc,width,user):
        m.pending=('stop','actual_job2_first9_pre_command169');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE04E,end=0x080EE04E)
    try:assert m.run(1,quantum=10000)=='actual_job2_first9_pre_command169'
    finally:m.uc.hook_del(hook)
    assert m.dsp_runtime_request_epoch._input_words==9
    assert m.dsp_runtime_request_epoch._input_serial==4 and m.dsp_runtime_request_epoch._input_stage==0
    assert len(m.dsp_runtime_request_epoch._requests)==4
    assert (m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot(),m.dsp_runtime_request_epoch.initial_output_snapshot())==old
    target=tmp_path/'job2-first9-pre-command169.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    assert restored.dsp_runtime_request_epoch._input_words==9


@pytest.mark.parametrize('kind',['already-selected','words-issued','missing-commit','wrong-pc'])
def test_selection_cannot_repair_spent_missing_or_later_native_context(evidence,kind):
    m=load(evidence)
    if kind=='already-selected':select_job2_policy(m)
    elif kind=='words-issued':m.dsp_runtime_request_epoch._input_words=1
    elif kind=='missing-commit':m.dsp_runtime_request_epoch._commits.pop()
    else:m.cpu.set_reg(15,0x081835E6)
    before=(m.instruction_clock(),m.device_clock(),m.dsp_runtime_request_epoch._input_words)
    with pytest.raises(ValueError):select_job2_policy(m)
    assert (m.instruction_clock(),m.device_clock(),m.dsp_runtime_request_epoch._input_words)==before


def test_normal_old_archive_cannot_silently_enable_selected_new_inputs(evidence):
    selected=replace(evidence[2],receive_job2_policy='virtual-underflow-job2')
    with pytest.raises(ValueError,match='configuration|match|identity'):
        savestates.load_state(OT208Machine(evidence[0],selected),evidence[1])
