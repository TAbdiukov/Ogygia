"""The second job's next native output batch cannot borrow input/completion credit."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.dsp_runtime_request_epoch import COMMIT_PC
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_outputs import second_batch_job_proof,second_batch_sources
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_SECOND_BATCH_STATE')
    if not firmware or not path:pytest.skip('external image and genuine post-first9/pre-command169 archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='77da0a7a19b79f7841fe1464beb5ac3f9467d742c5cc0632419a5061fefc81fc'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


def load(evidence):return savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])


@pytest.fixture(scope='module')
def actual(evidence):
    m=load(evidence)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51807277,100910286,0x080EE04E)
    assert m.dsp_runtime_request_epoch._input_words==9 and len(m.dsp_runtime_request_epoch._commits)==4
    return m


@pytest.fixture
def source(actual):
    m=actual
    f=SimpleNamespace(low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),image=m.firmware.data)
    f.owner=copy(m.dsp_runtime_request_epoch)
    for name,value in vars(f.owner).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request',
                '_cancellation','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    # Only immutable captured native memory is copied into this isolated guard fixture.
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('output guard inspected unknown MMIO or unbounded memory')
    f.owner._read=read
    return f


def test_actual_second_batch_native_guard_is_read_only_and_retains_first_receipts(source):
    f=source;before=deepcopy(f.owner.snapshot()),bytes(f.low),bytes(f.sram)
    proof=second_batch_job_proof(f.owner,168,172)
    assert proof['job_logical_serial']==5 and proof['own_published_test_words']==9
    assert (f.owner.snapshot(),bytes(f.low),bytes(f.sram))==before
    assert len(f.owner.initial_output_snapshot()['requests'])==4


@pytest.mark.parametrize('kind',['disabled','output-limit','missing-first-input','wrong-order','later-batch',
    'native-end','parents','context','old-target','new-issued','global-producer','result-producer',
    'old-tail','new-tail','generation','active-generation','timer','code'])
def test_changed_or_future_source_cannot_create_a_second_batch_request(source,kind):
    f=source;o=f.owner
    if kind=='disabled':o._input_enabled=False
    elif kind=='output-limit':o._output_limit=4
    elif kind=='missing-first-input':o._input_context=None
    elif kind=='wrong-order':o._input_serial=3
    elif kind=='later-batch':o._requests.extend(deepcopy(o._requests))
    elif kind=='native-end':o._native_end={}
    elif kind=='parents':o._parents['source_old_input_words']=480
    elif kind=='context':o._input_context['initial_output_batch_sha256']='0'*64
    elif kind=='code':f.image=f.image[:0x19A7F4]+bytes(2)+f.image[0x19A7F6:]
    else:
        address={'old-target':0x444DC,'new-issued':0x445A4,'global-producer':0x45864,
            'result-producer':0x458AC,'old-tail':0x45878,'new-tail':0x4587C,
            'generation':0x44588,'active-generation':0x6ACBC,'timer':0x6AE5C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):second_batch_job_proof(o,168,172)
    assert len(o._commits)==4 and o._input_words==9


def complete(m):
    def stop(uc,pc,width,user):
        if len(m.dsp_runtime_request_epoch._commits)==8:
            m.pending=('stop','actual_job2_second_output_batch');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=COMMIT_PC,end=COMMIT_PC)
    try:assert m.run(1,quantum=10000)=='actual_job2_second_output_batch'
    finally:m.uc.hook_del(hook)
    return m


def test_eight_native_store_commit_receipts_normal_roundtrip_without_any_new_input(evidence,tmp_path):
    m=load(evidence);o=m.dsp_runtime_request_epoch
    old=deepcopy((m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot(),o.initial_output_snapshot(),o._input_context,o._input_latest))
    complete(m);o.validate_state()
    assert len(o._requests)==len(o._commits)==8 and o._input_words==9
    assert [r['logical_serial'] for r in o._requests]==list(range(165,173))
    assert [r['queue_producer'] for r in o._requests]==[168]*4+[172]*4
    assert [r['bpi_prefix_proof']['data_writes'] for r in o._requests]==list(range(829,865,5))
    assert (m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot(),o.initial_output_snapshot(),o._input_context,o._input_latest)==old
    target=tmp_path/'actual-job2-eight-native-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    assert restored.dsp_runtime_request_epoch.snapshot()==o.snapshot()
    for _ in range(256):assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal']


@pytest.mark.parametrize('kind',['store','commit','input-context','input-count','rebased-parents'])
def test_stored_second_batch_cannot_omit_its_own_chain_or_rebase_the_original_batch(evidence,kind):
    o=complete(load(evidence)).dsp_runtime_request_epoch
    if kind=='store':o._pre_stores[4]['request_sha256']='0'*64
    elif kind=='commit':o._commits.pop()
    elif kind=='input-context':o._requests[4]['native_job']['own_first_input_context_sha256']='0'*64
    elif kind=='input-count':o._input_words=6
    else:o._parents['source_old_input_words']=480
    with pytest.raises(Trap):o.validate_state()
