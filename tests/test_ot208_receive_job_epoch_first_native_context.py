"""Same fresh job2 consumer after a genuine post-shutdown persisted reset."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_inputs import preflight_first_input,validate_initial_inputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_job_epoch_inputs import source,issue
from tests.test_ot208_receive_job_epoch_inputs import (
    test_original_native_nine_reads_conversion_filters_and_publication_execute_from_genuine_source as native_nine)


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_POST_SHUTDOWN_JOB2_FIRST_STATE')
    if not firmware or not value:pytest.skip('external image and genuine post-shutdown first job2 consumer required')
    path=Path(value)
    assert sha256(path.read_bytes()).hexdigest()=='481f73db7f539cc4039af7e9409478f6dda33d9542630203829d01773f60c7d1'
    proof=json.loads((path.parent/'proof.json').read_text())
    assert proof['result']=='first_own_input_before_read' and proof['error'] is None
    assert proof['old164_and_first4_unchanged'] is True and proof['old_words']==480
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['source_changes_during_execution']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51345143,100748884,0x081835CE)
    assert m.dsp_runtime_request_epoch._input_words==0
    return m


def test_actual_first_context_is_preflighted_without_spending_a_word(actual):
    o=actual.dsp_runtime_request_epoch;before=deepcopy((o.snapshot(),actual.instruction_clock(),actual.device_clock()))
    result=preflight_first_input(o,pc=actual.cpu.reg(15),sp=actual.cpu.reg(13),
        timing_snapshot=o._input_timing,marker_snapshot=o._input_marker)
    context=result['context']
    assert (context['tdma_frame'],context['validation_count'])==(629,630)
    assert (context['fifo_producer'],context['fifo_consumer'])==(580,577)
    assert context['native_marker_observation']['marker_count']==42
    assert (o.snapshot(),actual.instruction_clock(),actual.device_clock())==before


def test_actual_first_word_retains_its_captured_clock_fifo_and_original_histories(source):
    f=source;old=deepcopy((f.original,f.old,f.cancel,f.owner.initial_output_snapshot()))
    assert issue(f)==0
    validate_initial_inputs(f.owner)
    assert f.owner._input_words==1 and f.owner._input_context['tdma_frame']==629
    assert (f.original,f.old,f.cancel,f.owner.initial_output_snapshot())==old


@pytest.mark.parametrize('kind',['frame','validation','first-tick','fifo-span','fifo-order','fifo-bool',
    'frame-bool','missing-clock','latest-frame','source-hash','marker'])
def test_changed_first_read_geometry_or_source_cannot_be_restored(source,kind):
    f=source;assert issue(f)==0
    c=f.owner._input_context
    if kind=='frame':c['tdma_frame']+=1
    elif kind=='validation':c['validation_count']+=1
    elif kind=='first-tick':c['first_device_tick']-=1
    elif kind=='fifo-span':c['fifo_producer']+=1
    elif kind=='fifo-order':c['fifo_consumer']=c['fifo_producer']+3
    elif kind=='fifo-bool':c['fifo_consumer']=True
    elif kind=='frame-bool':c['tdma_frame']=True
    elif kind=='missing-clock':f.owner._input_first_tick=None
    elif kind=='latest-frame':f.owner._input_last_tick+=160000
    elif kind=='source-hash':c['original_completed_receive_sha256']='0'*64
    elif kind=='marker':c['native_marker_observation']['marker_count']+=1
    with pytest.raises(Trap):validate_initial_inputs(f.owner)
    assert f.owner._input_words==1 and f.old['issued_test_words']==480


def test_original_native_nine_reads_conversion_and_publication_with_actual_new_context(source):
    native_nine(source)
    assert source.owner._input_context['tdma_frame']==629
    assert source.owner._input_context['fifo_producer']==580


def test_real_partial_first_word_roundtrip_and_256_native_steps(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    original=deepcopy((m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot()))
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.dsp_runtime_request_epoch._input_words==1
    target=tmp_path/'actual-first-word.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==clone.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,clone)['equal']
    assert (m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot())==original


def test_real_first_nine_old_end_and_following_four_commands_stop_before_own_deferred(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),o.initial_output_snapshot()))
    def arrive(uc,pc,width,user):
        if o._input_words==9:
            m.pending=('stop','actual_own_deferred_before_read');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,arrive,begin=0x0818365E,end=0x0818365E)
    start=m.instruction_clock()
    try:
        while m.instruction_clock()-start<1000000:
            result=m.run(1,quantum=10000)
            if result!='budget_exhausted':break
        assert result=='actual_own_deferred_before_read'
    finally:m.uc.hook_del(hook)
    assert o._input_words==9 and len(o._requests)==len(o._commits)==8
    assert o._native_end['returned'] is not None and o._input_context['tdma_frame']==629
    original=m.dsp_runtime_request.snapshot()
    assert original['request_count']==original['pending_request_count']==164
    assert (original['requests'],m.virtual_receive_job_underflow.snapshot(),o.initial_output_snapshot())==old
    target=tmp_path/'actual-first-nine-before-deferred.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
