"""Actual pending-to-active CPU audio output joins one observed omitted epoch."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_pipeline import read_pipeline_input,validate_pipeline_inputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_receive_job_epoch_resume import source as make_source
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_ACTIVE_AUDIO_STATE')
    if not firmware or not path:pytest.skip('external image and actual pre-own604 active audio callback required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='ca8ea5d605ff8b5a5a4f0b71ff087d0ff686d7484a5fb37a2d7391a9dad7ac67'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(76494473,125708586,0x0818365E)
    assert m.dsp_runtime_request_epoch._input_words==1809
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def issue(f,**changes):
    return read_pipeline_input(f.owner,**(dict(address=0x50000110,width=2,pc=0x0818365E,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_actual_cpu_afe_vbi_pending_and_preceding_pending_triplet_authorize_only_receive_word604(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o._input_last_job['native_credit_release'],o.initial_output_snapshot())),bytes(f.low),bytes(f.sram)
    assert issue(f)==0;validate_pipeline_inputs(o)
    assert o._input_words==1810 and o._input_latest['job_logical_serial']==604
    assert o._input_latest['coexisting_mcu_audio_state10'] is True
    assert o._input_latest['native_marker_omitted_in_transition'] is True
    assert o._input_triplet['audio_transition']['pending_latest']['job_logical_serial']==603
    assert ((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot()),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['source-callback','packet','consumed','marker-byte','pending-proof','pending-serial',
    'pending-epoch','request','frame','marker-token','active-code'])
def test_unobserved_or_stale_active_audio_cannot_create_receive_or_audio_response(source,kind):
    f=source;o=f.owner
    if kind=='source-callback':o._original_receive=lambda:{}
    elif kind=='pending-proof':o._input_triplet['coexisting_audio_request']=False
    elif kind=='pending-serial':o._input_latest['job_logical_serial']=599
    elif kind=='pending-epoch':o._input_triplet['epoch']=(782,783,191)
    elif kind=='request':o._requests[603]['command']=7
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x10]^=2
    elif kind=='marker-token':f.marker['pending_request_eligible']=False
    elif kind=='active-code':f.image=f.image[:0xD9650]+bytes(2)+f.image[0xD9652:]
    else:
        address={'packet':0x45BC0,'consumed':0x45BB8,'marker-byte':0xBB4C0}[kind];f.low[address]^=1
    with pytest.raises(Trap):issue(f)
    assert o._input_words==1809


@pytest.mark.parametrize('kind',['transition','active-source','pending-source','omission-epoch','active-flag'])
def test_stored_active_epoch_cannot_reconstruct_older_pending_or_audio_provenance(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_pipeline_inputs(o)
    if kind=='transition':o._input_triplet.pop('audio_transition')
    elif kind=='active-source':o._input_triplet['active_audio_proof']['afe_sha256']='0'*64
    elif kind=='pending-source':o._input_triplet['audio_transition']['pending_triplet'].pop('pending_audio_proof')
    elif kind=='omission-epoch':o._input_triplet['audio_transition']['first_active_epoch']=(0,1,0)
    else:o._input_latest['coexisting_mcu_audio_state10']=False
    with pytest.raises(Trap):validate_pipeline_inputs(o)


def test_normal_machine_first_active_omission_epoch_partial_and_native_outputs_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),m.afe_pending_audio_start.snapshot(),m.vbi_pending_audio_notification.snapshot()))
    assert m.run(1,quantum=1)=='budget_exhausted' and o._input_words==1810
    target=tmp_path/'actual-active-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==612:
                machine.pending=('stop','actual_active612_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_active612_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==1821 and len(o._commits)==612
    assert (o._requests[:608],o._commits[:608],o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),m.afe_pending_audio_start.snapshot(),m.vbi_pending_audio_notification.snapshot())==old
    target=tmp_path/'actual-active612.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
