"""First deferred job2 receipt joins its own captured first native context."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_deferred import validate_deferred_inputs,validate_retained_first9
from ot208.receive_job_epoch_inputs import deferred_geometry
from ot208.receive_job_epoch_pipeline import first_deferred
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_receive_job_epoch_deferred import source,issue
from tests.test_ot208_receive_job_epoch_deferred import (
    test_original_deferred_three_reads_conversion_filter_and_result_publication_execute as native_three,
    test_normal_machine_partial_and_complete_deferred_roundtrip_keep_actual_end_and_initial_receipts as machine_three)


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_POST_SHUTDOWN_JOB2_DEFERRED_STATE')
    if not firmware or not value:pytest.skip('external image and genuine post-shutdown first deferred job2 consumer required')
    path=Path(value)
    assert sha256(path.read_bytes()).hexdigest()=='72019514adc108c07a0408033a38fad8d793134bd15b31045637977f3aeb1a39'
    proof=json.loads((path.parent/'proof.json').read_text())
    assert proof['result']=='own_first_deferred_before_read' and proof['error'] is None
    assert proof['old164_and_first4_unchanged'] is True
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['source_changes_during_execution']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51504845,100908586,0x0818365E)
    assert m.dsp_runtime_request_epoch._input_words==9
    return m


def test_actual_deferred_clock_and_fifo_follow_only_the_recorded_first_context(actual):
    o=actual.dsp_runtime_request_epoch
    assert deferred_geometry(o)==(630,583,580)
    assert (o._input_context['tdma_frame'],o._input_context['fifo_producer'],o._input_context['fifo_consumer'])==(629,580,577)
    assert struct.unpack('<2I',actual.read(0xB9E3C,8))==(583,580)
    assert o._native_end['returned'] is not None and len(o._requests)==len(o._commits)==8


def test_one_new_deferred_word_keeps_the_real_first_nine_and_pending_outputs(source):
    f=source;o=f.owner
    old=deepcopy((o._input_context,o._native_end,o._requests,o._commits))
    assert issue(f)==0
    validate_deferred_inputs(o);validate_retained_first9(o)
    assert (o._input_last_job['tdma_frame'],o._input_last_job['validation_count'])==(630,631)
    assert (o._input_last_job['fifo_producer'],o._input_last_job['fifo_consumer'])==(583,580)
    assert (o._input_context,o._native_end,o._requests,o._commits)==old and o._input_words==10


@pytest.mark.parametrize('kind',['initial-frame','initial-fifo','initial-tick','first9-source','old-return',
    'current-fifo','current-row','timing-count','marker','clock-frame'])
def test_changed_relative_context_current_fifo_or_fresh_event_gives_no_word(source,kind):
    f=source;o=f.owner
    if kind=='initial-frame':o._input_context['tdma_frame']+=1
    elif kind=='initial-fifo':o._input_context['fifo_producer']+=1;o._input_context['fifo_consumer']+=1
    elif kind=='initial-tick':o._input_first_tick+=1
    elif kind=='first9-source':o._native_end['source'].pop('own_first9_latest_virtual_input')
    elif kind=='old-return':o._native_end['returned']=None
    elif kind=='current-fifo':struct.pack_into('<2I',f.low,0xB9E3C,584,581)
    elif kind=='current-row':f.low[0xB9E44+8*((580-1)%16)]^=2
    elif kind=='timing-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']-=1
    elif kind=='marker':f.marker['pending_request_eligible']=False
    elif kind=='clock-frame':
        f.clock+=160000;f.timing['last_instruction']=f.clock
        f.timing['timed_events']['total_qbits']+=5000;f.timing['timed_events']['validation_count']+=1
    with pytest.raises(Trap):issue(f)
    assert o._input_words==9


@pytest.mark.parametrize('kind',['frame','validation','producer','consumer','timestamp'])
def test_stored_deferred_receipt_cannot_shift_to_an_unvisited_context(source,kind):
    f=source;o=f.owner;assert issue(f)==0
    if kind=='frame':o._input_last_job['tdma_frame']+=1
    elif kind=='validation':o._input_last_job['validation_count']+=1
    elif kind=='producer':o._input_last_job['fifo_producer']+=3
    elif kind=='consumer':o._input_last_job['fifo_consumer']+=3
    else:o._input_last_tick+=160000;o._input_latest['device_tick']+=160000
    with pytest.raises(Trap):validate_deferred_inputs(o)
    assert o._input_words==10


def test_original_native_three_reads_conversion_filter_and_publication(source):
    native_three(source)
    receipt=first_deferred(source.owner,capture=True)
    assert receipt['job']['tdma_frame']==630 and receipt['job']['fifo_producer']==583
    assert source.owner._input_context['tdma_frame']==629


def test_retained_last_immediate_word_cannot_predate_first_read_within_the_same_frame(source):
    assert issue(source)==0
    o=source.owner;validate_retained_first9(o)
    earlier=o._input_first_tick-1
    assert earlier//32//5000==o._input_context['tdma_frame']
    o._native_end['source']['own_first9_latest_virtual_input']['device_tick']=earlier
    with pytest.raises(Trap):validate_retained_first9(o)


def test_real_partial_and_complete_deferred_normal_roundtrips(evidence,tmp_path):
    machine_three(evidence,tmp_path)
