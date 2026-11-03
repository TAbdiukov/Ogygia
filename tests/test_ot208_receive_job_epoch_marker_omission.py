"""One actual active-audio omitted epoch does not reset marker history."""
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
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_MARKER_OMISSION_STATE')
    if not firmware or not path:pytest.skip('external image and actual normal callback after omitted epoch required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='590a5fa1b0b7f89352701d94149aaf091929abf42921b153197e1ed40ca9c221'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(76654473,125868586,0x0818365E)
    assert m.dsp_runtime_request_epoch._input_words==1821
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def issue(f,**changes):
    return read_pipeline_input(f.owner,**(dict(address=0x50000110,width=2,pc=0x0818365E,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_actual_608_callback_joins_completed_omitted_epoch_and_real_unconsumed_replacement(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o._input_last_job['native_credit_release'],o.initial_output_snapshot(),f.marker)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0;validate_pipeline_inputs(o)
    assert o._input_words==1822 and o._input_latest['job_logical_serial']==608
    history=o._input_triplet['audio_transition']
    assert history['normal_after_omission']['completed_omitted_latest']['job_logical_serial']==607
    assert history['normal_after_omission']['native_marker_observation']['marker_count']==193
    assert o._input_latest['native_marker_omitted_in_transition'] is False
    assert ((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),f.marker),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['missing-anchor','wrong-pending','wrong-last','not-omitted','marker-count',
    'marker-token','superseded','barrier','old-epoch','repeat-omission','fifo'])
def test_gap_requires_exact_actual_predecessor_and_never_edits_marker_counters(source,kind):
    f=source;o=f.owner;before=f.marker['issued_test_inputs']
    if kind=='missing-anchor':o._input_triplet.pop('audio_transition')
    elif kind=='wrong-pending':o._input_triplet['audio_transition']['first_active_serial']=600
    elif kind=='wrong-last':o._input_latest['job_logical_serial']=603
    elif kind=='not-omitted':o._input_latest['native_marker_omitted_in_transition']=False
    elif kind=='marker-count':f.marker['issued_test_inputs']+=1
    elif kind=='marker-token':f.marker['pending_request_eligible']=False
    elif kind=='superseded':f.marker['superseded_unconsumed_requests']-=1
    elif kind=='barrier':f.marker['accepted_write_barrier']+=1
    elif kind=='old-epoch':f.timing['timed_events']['total_qbits']-=5000
    elif kind=='repeat-omission':o._input_triplet['audio_transition']['normal_after_omission']={}
    else:f.low[0xB9E3C]^=1
    with pytest.raises(Trap):issue(f)
    assert o._input_words==1821 and f.marker['issued_test_inputs']==before+(1 if kind=='marker-count' else 0)


@pytest.mark.parametrize('kind',['normal-source','completed-request','completed-stage','marker-history'])
def test_stored_normal_return_does_not_reconstruct_omitted_source(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_pipeline_inputs(o)
    h=o._input_triplet['audio_transition']['normal_after_omission']
    if kind=='normal-source':o._input_triplet['audio_transition']['normal_after_omission']=None
    elif kind=='completed-request':h['completed_omitted_request_sha256']='0'*64
    elif kind=='completed-stage':h['completed_omitted_latest']['stage']=1
    else:h['native_marker_observation']['superseded']-=1
    with pytest.raises(Trap):validate_pipeline_inputs(o)


def test_normal_machine_actual_gap_join_and_next_native_group_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),m.afe_pending_audio_start.snapshot(),m.vbi_pending_audio_notification.snapshot()))
    assert m.run(1,quantum=1)=='budget_exhausted' and o._input_words==1822
    target=tmp_path/'actual-gap-join-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==616:
                machine.pending=('stop','actual_gap616_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_gap616_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone);assert compare(m,clone)['equal']
    assert o._input_words==1833 and len(o._commits)==616
    assert (o._requests[:612],o._commits[:612],o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),m.afe_pending_audio_start.snapshot(),m.vbi_pending_audio_notification.snapshot())==old
    target=tmp_path/'actual-gap616-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,restored)['equal']
