"""Post-shutdown first548 empty callback retains its real preceding547 source."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_credit import validate_credit_inputs
from ot208.receive_job_epoch_first_empty_context import SOURCE,capture_source,geometry
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_receive_job_epoch_credit import source,issue
from tests.test_ot208_receive_job_epoch_credit import (
    test_original_empty_deferred_three_reads_convert_and_publish_the_actual_final_credit_result as native_three,
    test_normal_machine_empty_partial_and_native_publication_roundtrip_without_releasing_credit as machine_three)


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_POST_SHUTDOWN_JOB2_FIRST_EMPTY_STATE')
    if not firmware or not value:pytest.skip('external image and genuine post-shutdown pre548 archive required')
    path=Path(value)
    assert sha256(path.read_bytes()).hexdigest()=='f8b5b317e510fbc9736d3553836adfc3a3aad2d3858fd86c03748cbf68706f8e'
    proof=json.loads((path.parent/'proof.json').read_text())
    assert proof['old_histories_unchanged'] is proof['first12_retained'] is True
    assert proof['checkpoints'][0]['path']=='checkpoint_own548.ppst'
    assert proof['checkpoints'][0]['words']==1641
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['source_changes_during_execution']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(73168740,122668555,0x0818365E)
    o=m.dsp_runtime_request_epoch
    assert o._input_words==1641 and len(o._requests)==len(o._commits)==548 and o._invalid is None
    return m


def test_retaining_the_actual_preceding_source_changes_no_clock_word_or_budget(actual):
    o=actual.dsp_runtime_request_epoch
    before=deepcopy((o.snapshot(),o._input_last_job,actual.instruction_clock(),actual.device_clock()))
    saved=capture_source(o)
    assert geometry(o,saved)==(766,767,179,1125,1124,765)
    assert saved['latest']['job_logical_serial']==547 and saved['batch']['epoch']==(765,766,179)
    assert (saved['job']['fifo_producer'],saved['job']['fifo_consumer'])==(1124,1121)
    assert (o.snapshot(),o._input_last_job,actual.instruction_clock(),actual.device_clock())==before
    with pytest.raises(Trap):geometry(o,None)


def test_new_empty_word_records_only_its_actual_source_and_preserves_disabled_timing(source):
    f=source;o=f.owner;old=deepcopy((f.timing,f.marker,o._requests,o._commits,o._input_context,o._native_end))
    assert issue(f)==0;validate_credit_inputs(o)
    assert o._input_words==1642 and o._input_last_job[SOURCE]['words']==1641
    assert o._input_last_job[SOURCE]['latest']['job_logical_serial']==547
    assert (o._input_last_job['tdma_frame'],o._input_last_job['fifo_producer'])==(766,1125)
    assert f.low[0x445AC:0x445B0]==(548).to_bytes(4,'little')
    assert (f.timing,f.marker,o._requests,o._commits,o._input_context,o._native_end)==old


@pytest.mark.parametrize('kind',['missing-source','words','serial','stage','latest','epoch','fifo-producer',
    'fifo-consumer','clock','marker','active-flag','missing-first12','recursive-credit','batch-type'])
def test_changed_or_absent_preceding_native_source_cannot_restore_an_empty_word(source,kind):
    f=source;o=f.owner;assert issue(f)==0
    saved=o._input_last_job[SOURCE]
    if kind=='missing-source':o._input_last_job.pop(SOURCE)
    elif kind=='words':saved['words']-=1
    elif kind=='serial':saved['serial']-=1
    elif kind=='stage':saved['stage']=1
    elif kind=='latest':saved['latest']['job_logical_serial']-=1
    elif kind=='epoch':saved['batch']['epoch']=(766,767,180)
    elif kind=='fifo-producer':saved['job']['fifo_producer']+=1
    elif kind=='fifo-consumer':saved['job']['fifo_consumer']+=1
    elif kind=='clock':saved['latest']['device_tick']+=160000
    elif kind=='marker':saved['job']['native_marker_observation']['marker_count']+=1
    elif kind=='active-flag':saved['triplet']['coexisting_active_audio_state']=True
    elif kind=='missing-first12':saved['job'].pop('first_deferred_receipt')
    elif kind=='recursive-credit':saved['job']['native_credit_release']={}
    elif kind=='batch-type':saved['batch']['epoch']=list(saved['batch']['epoch'])
    with pytest.raises(Trap):validate_credit_inputs(o)
    assert o._input_words==1642


def test_original_native_three_reads_conversion_filter_and_final_publication(source):
    native_three(source)
    assert source.owner._input_last_job[SOURCE]['latest']['job_logical_serial']==547
    assert source.owner._input_words==1644
    assert source.low[0x445AC:0x445B0]==(548).to_bytes(4,'little')


def test_normal_machine_partial_and_complete_empty_roundtrip_without_host_credit(evidence,tmp_path):
    machine_three(evidence,tmp_path)
