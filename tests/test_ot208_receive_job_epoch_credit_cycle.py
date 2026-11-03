"""Fresh native CPU commands require the captured second credit and gap."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_credit_cycle import returned,capture_limit,job_proof,bpi_prefix
from ot208.receive_job_epoch_resume import normal_limit
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_job_epoch_credit_observer import source as make_source


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');path=os.environ.get('OT208_JOB2_SECOND_CREDIT_OUTPUT_STATE')
    if not firmware or not path:pytest.skip('external image and actual post-second-credit next native command required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='3bcc3f851566f62f94591a1ca30977932fa7eb41e027ac1cd825d96631a5f7b3'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(84548779,145869320,0x080EE04E)
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def test_actual_new_packet_joins_returned_credit_and_two_distinct_absolute_bpi_gaps(source):
    f=source;o=f.owner;before=deepcopy((o.snapshot(),o._input_last_job)),bytes(f.low),bytes(f.sram)
    state=returned(o);proof=job_proof(o,1260,1264)
    assert state['pre']['old_limit']==1096 and state['returned']['value']==1644
    assert capture_limit(o)==1100 and normal_limit(o)==1644
    words={0x80230004+4*n:f.bpi['write_slots'][n] for n in(0,1,2,3,35)}
    bpi=bpi_prefix(o,f.bpi,words,1260,proof)
    assert bpi['previous_data_writes']==6305 and bpi['data_writes']==6311
    assert bpi['intervening_data_writes']==1 and bpi['accounted_intervening_data_writes']==2
    assert bpi['gap_after_logical_serial']==1260
    assert proof['native_credit_release_sha256']==bpi['native_credit_release_sha256']
    assert ((o.snapshot(),o._input_last_job),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['missing-tail','missing-pre','missing-store','missing-commit','missing-return',
    'old-first-receipt','source','empty-word','clock','limit','issued','consumed','global-producer',
    'global-consumer','result-producer','pending-tail','generation','timer','code','disabled'])
def test_actual_limit1644_alone_cannot_create_the_next_native_packet(source,kind):
    f=source;o=f.owner;state=o._input_last_job['native_credit_releases'][0]
    if kind=='missing-tail':o._input_last_job.pop('native_credit_releases')
    elif kind=='missing-pre':state['pre']=None
    elif kind=='missing-store':state['store']=None
    elif kind=='missing-commit':state['commit']=None
    elif kind=='missing-return':state['returned']=None
    elif kind=='old-first-receipt':o._input_last_job['native_credit_release']['store']['value']+=1
    elif kind=='source':state['pre']['source']['owned_request_history_sha256']='0'*64
    elif kind=='empty-word':state['pre']['empty_input_progress']['latest']['value']=1
    elif kind=='clock':f.clock=state['returned']['device_tick']
    elif kind=='code':f.image=f.image[:0x19A740]+bytes(2)+f.image[0x19A742:]
    elif kind=='disabled':o.enabled=False
    else:
        address={'limit':0x445AC,'issued':0x445A4,'consumed':0x445A8,'global-producer':0x45864,
            'global-consumer':0x45868,'result-producer':0x458AC,'pending-tail':0x4589C,
            'generation':0x44588,'timer':0x6AE5C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):job_proof(o,1260,1264)
    assert o._input_words==3288 and len(o._requests)==1096


@pytest.mark.parametrize('kind',['absolute','control','order','duplicate-gap','wrong-first'])
def test_next_five_store_prefix_cannot_rebase_or_repeat_the_actual_second_gap(source,kind):
    f=source;o=f.owner;proof=job_proof(o,1260,1264)
    words={0x80230004+4*n:f.bpi['write_slots'][n] for n in(0,1,2,3,35)}
    serial=1260
    if kind=='absolute':f.bpi['data_writes']=5
    elif kind=='control':f.bpi['control_writes']+=1
    elif kind=='order':f.bpi['recent_writes'][-1]['value']^=1
    elif kind=='duplicate-gap':f.bpi['data_writes']+=1
    else:serial=1261
    with pytest.raises(Trap):bpi_prefix(o,f.bpi,words,serial,proof)


def test_real_first_next_store_and_four_commits_roundtrip_preserve_all_spent_inputs(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),o._input_last_job,m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot()))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    assert len(o._requests)==1097 and len(o._commits)==1096 and o._pending_commit==1096
    assert o._requests[-1]['accepted_device_tick']==tick+1 and o._input_words==3288
    target=tmp_path/'actual-command1097-partial.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==1100:
                machine.pending=('stop','actual_four_second_credit_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_four_second_credit_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and len(o._requests)==len(o._commits)==1100 and o._pending_commit is None
    assert o._input_words==3288 and normal_limit(o)==1644
    assert (o._requests[:1096],o._commits[:1096],o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),o._input_last_job,m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot())==old
    assert [r['bpi_prefix_proof']['data_writes'] for r in o._requests[-4:]]==[6311,6316,6321,6326]
    target=tmp_path/'actual1100-native-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,restored)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch._input_words==3288
