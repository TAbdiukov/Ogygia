"""The next native CPU output cannot infer credit from the current limit alone."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_after_credit import returned_credit,job_proof,bpi_prefix
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_AFTER_CREDIT_STATE')
    if not firmware or not path:pytest.skip('external image and genuine pre-own549 command archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='bb77ce610aa7b728cd3eebf0be58c7d86427ba7c21626a9552f53612d4e8e906'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(74095176,123309289,0x080EE04E)
    return m


@pytest.fixture
def source(actual):
    m=actual;f=SimpleNamespace(low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),image=m.firmware.data,
        clock=m.device_clock(),bpi=deepcopy(m.bpi.snapshot()))
    f.owner=copy(m.dsp_runtime_request_epoch)
    for name,value in vars(f.owner).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request',
                '_cancellation','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('after-credit output guard inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._clock=lambda:f.clock
    return f


def test_actual_returned_native_credit_and_one_data_gap_bind_the_next_read_only_cpu_request(source):
    f=source;o=f.owner;before=deepcopy(o.snapshot()),bytes(f.low),bytes(f.sram)
    receipt=returned_credit(o);proof=job_proof(o,712,716)
    assert receipt['returned']['value']==1096 and proof['job_logical_serial']==549
    words={0x80230004+4*n:f.bpi['write_slots'][n] for n in(0,1,2,3,35)}
    bpi=bpi_prefix(o,f.bpi,words,712,proof)
    assert bpi['previous_data_writes']==3564 and bpi['data_writes']==3570
    assert bpi['intervening_data_writes']==bpi['accounted_intervening_data_writes']==1
    assert (o.snapshot(),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['missing-credit','missing-pre','missing-store','missing-commit','missing-return',
    'source','empty-word','old-request','new-request','clock','limit','issued','consumed','global-producer',
    'global-consumer','result-producer','pending-tail','generation','timer','code'])
def test_actual_ram_limit_alone_or_changed_native_context_cannot_authorize_an_output(source,kind):
    f=source;o=f.owner;release=o._input_last_job['native_credit_release']
    if kind=='missing-credit':o._input_last_job.pop('native_credit_release')
    elif kind=='missing-pre':release['pre']=None
    elif kind=='missing-store':release['store']=None
    elif kind=='missing-commit':release['commit']=None
    elif kind=='missing-return':release['returned']=None
    elif kind=='source':release['pre']['source']['initial_output_sha256']='0'*64
    elif kind=='empty-word':release['pre']['empty_input_progress']['latest']['value']=1
    elif kind=='old-request':o._parents['original_request_history_sha256']='0'*64
    elif kind=='new-request':o._requests[100]['command']=7
    elif kind=='clock':f.clock=release['returned']['device_tick']
    elif kind=='code':f.image=f.image[:0x19A740]+bytes(2)+f.image[0x19A742:]
    else:
        address={'limit':0x445AC,'issued':0x445A4,'consumed':0x445A8,'global-producer':0x45864,
            'global-consumer':0x45868,'result-producer':0x458AC,'pending-tail':0x4588C,
            'generation':0x44588,'timer':0x6AE5C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):job_proof(o,712,716)
    assert o._input_words==1644 and len(o._requests)==548


@pytest.mark.parametrize('kind',['absolute','control','ordering','duplicate-gap'])
def test_fresh_bpi_prefix_cannot_rebase_or_repeat_a_native_credit_gap(source,kind):
    f=source;o=f.owner;proof=job_proof(o,712,716)
    words={0x80230004+4*n:f.bpi['write_slots'][n] for n in(0,1,2,3,35)}
    if kind=='absolute':f.bpi['data_writes']=5
    elif kind=='control':f.bpi['control_writes']+=1
    elif kind=='ordering':f.bpi['recent_writes'][-1]['value']^=1
    else:f.bpi['data_writes']+=1
    with pytest.raises(Trap):bpi_prefix(o,f.bpi,words,712,proof)


def test_native_first_after_credit_store_partial_and_four_commits_roundtrip_keep_prior_receipts(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),o._input_last_job,m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot()))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    assert len(o._requests)==549 and len(o._commits)==548 and o._pending_commit==548
    assert o._requests[-1]['accepted_device_tick']==tick+1 and o._input_words==1644
    target=tmp_path/'actual-command549-partial.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==552:
                machine.pending=('stop','actual_four_after_credit_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_four_after_credit_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and len(o._requests)==len(o._commits)==552 and o._pending_commit is None
    assert o._input_words==1644
    assert (o._requests[:548],o._commits[:548],o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),o._input_last_job,m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot())==old
    assert [r['bpi_prefix_proof']['data_writes'] for r in o._requests[-4:]]==[3570,3575,3580,3585]
    target=tmp_path/'actual552-native-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch._input_words==1644
