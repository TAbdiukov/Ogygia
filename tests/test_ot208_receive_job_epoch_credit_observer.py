"""Only actual native add/store/return can establish the next job2 credit."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_credit_observer import ENTRY,STORE,COMMIT,EXIT,RETURN,PCS,KEY,observe_credit_instruction,validate_credit_release
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_CREDIT_CALL_STATE')
    if not firmware or not path:pytest.skip('external image and actual native credit pre-call archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='0bccbcee730a50c051770aaa9243487df8fc897f2a08cb378267beff7582191e'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(73936914,123151027,ENTRY)
    return m


@pytest.fixture
def source(actual):
    m=actual;f=SimpleNamespace(low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),image=m.firmware.data,
        regs=[m.cpu.reg(n) for n in range(16)],clock=m.device_clock(),cpsr=m.cpu.cpsr,bpi=deepcopy(m.bpi.snapshot()))
    f.owner=copy(m.dsp_runtime_request_epoch)
    for name,value in vars(f.owner).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request',
                '_cancellation','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('credit observer inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._clock=lambda:f.clock;f.owner._bpi=lambda:f.bpi
    return f


def test_actual_entry_is_observational_and_does_not_grant_a_new_limit(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._input_context,o._native_end)),bytes(f.low),bytes(f.sram)
    assert observe_credit_instruction(o,ENTRY);validate_credit_release(o)
    receipt=o._input_last_job[KEY]
    assert receipt['pre']['requested_increment']==548 and receipt['commit'] is receipt['returned'] is None
    assert struct.unpack_from('<I',f.low,0x445AC)[0]==548 and o._input_words==1644
    assert ((o._requests,o._commits,o._input_context,o._native_end),bytes(f.low),bytes(f.sram))==before
    assert observe_credit_instruction(o,ENTRY) is False


@pytest.mark.parametrize('kind',['index','increment','caller','stack','caller-object','job-pointer','old-limit',
    'consumed','global-consumer','mcu-consumer','bpi-count','bpi-order','input-source','request-prefix','code'])
def test_changed_or_unobserved_native_credit_context_cannot_create_receipt(source,kind):
    f=source;o=f.owner
    if kind=='index':f.regs[0]=3
    elif kind=='increment':f.regs[1]=1096
    elif kind=='caller':f.regs[14]+=2
    elif kind=='stack':f.regs[13]=0x4000A000
    elif kind=='caller-object':f.regs[4]+=4
    elif kind=='bpi-count':f.bpi['data_writes']+=1
    elif kind=='bpi-order':f.bpi['recent_writes'][-1]['value']^=1
    elif kind=='input-source':o._input_context['original_completed_receive_sha256']='0'*64
    elif kind=='request-prefix':o._requests[100]['command']=7
    elif kind=='code':f.image=f.image[:ENTRY-0x08000000]+bytes(2)+f.image[ENTRY-0x08000000+2:]
    else:
        address={'job-pointer':0x6ACA0+0x1BC,'old-limit':0x445AC,'consumed':0x445A8,
            'global-consumer':0x45868,'mcu-consumer':0xBB624}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):observe_credit_instruction(o,ENTRY)
    assert KEY not in o._input_last_job and o._input_words==1644


def execute(f):
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE
    from unicorn import arm_const as arm
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    ids=[getattr(arm,f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(ids,f.regs):cpu.reg_write(register,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(ids[n]);f.clock-=1;seen=[]
    def code(cpu,pc,width,user):
        f.clock+=1
        if pc in PCS:
            assert observe_credit_instruction(f.owner,pc);seen.append(pc)
            if pc==RETURN:cpu.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code);cpu.emu_start(ENTRY+1,0,count=100)
    assert cpu.reg_read(ids[15])==RETURN
    return cpu,seen


def test_original_native_add_store_commit_and_bx_return_write_the_observed_new_limit(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._input_context,o._native_end,o._input_latest,o._input_triplet))
    cpu,seen=execute(f);validate_credit_release(o)
    assert seen==[ENTRY,STORE,COMMIT,EXIT,RETURN]
    actual=int.from_bytes(cpu.mem_read(0x445AC,4),'little')
    assert actual==o._input_last_job[KEY]['returned']['value']==1096
    assert struct.unpack_from('<I',f.low,0x445AC)[0]==548  # Only original CPU execution wrote its mapped RAM.
    assert o._input_words==1644 and len(o._requests)==548
    assert (o._requests,o._commits,o._input_context,o._native_end,o._input_latest,o._input_triplet)==before


@pytest.mark.parametrize('kind',['missing-pre','pre-source','missing-gap','missing-job','missing-store',
    'missing-commit','store-regs','returned-value','returned-time'])
def test_stored_new_limit_cannot_reconstruct_missing_native_credit_stages(source,kind):
    f=source;o=f.owner;execute(f);validate_credit_release(o);s=o._input_last_job[KEY]
    if kind=='missing-pre':s.pop('pre')
    elif kind=='pre-source':s['pre']['source']['owned_request_history_sha256']='0'*64
    elif kind=='missing-gap':s['pre'].pop('bpi_gap')
    elif kind=='missing-job':s['pre'].pop('native_job_words')
    elif kind=='missing-store':s['store']=None
    elif kind=='missing-commit':s['commit']=None
    elif kind=='store-regs':s['store']['registers'][2]+=1
    elif kind=='returned-value':s['returned']['value']+=1
    else:s['returned']['device_tick']=s['pre']['device_tick']
    with pytest.raises(Trap):validate_credit_release(o)


def test_retired_observer_preserves_receipt_and_does_not_inspect_later_jobs(source):
    f=source;o=f.owner;execute(f);before=deepcopy(o._input_last_job)
    def forbidden(*args):pytest.fail('retired credit observer inspected a later context')
    o._read=o._bpi=o._original_requests=forbidden
    assert all(observe_credit_instruction(o,pc) is False for pc in PCS)
    assert o._input_last_job==before


def test_normal_machine_partial_entry_and_actual_native_credit_return_full_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot()))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    # The code observer sees the current clock before the instruction meter;
    # unlike an accepted memory read, it has not executed this instruction yet.
    assert o._input_last_job[KEY]['pre']['device_tick']==tick
    assert m.diagnostic_memory_read(0x445AC,4)==(548).to_bytes(4,'little')
    target=tmp_path/'actual-credit-entry-partial.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            receipt=machine.dsp_runtime_request_epoch._input_last_job.get(KEY,{})
            if receipt.get('returned') is not None:
                machine.pending=('stop','actual_native_credit_return');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=RETURN,end=RETURN)
        try:assert machine.run(1,quantum=10000)=='actual_native_credit_return'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal']
    receipt=o._input_last_job[KEY]
    assert receipt['returned']['value']==int.from_bytes(m.diagnostic_memory_read(0x445AC,4),'little')==1096
    assert o._input_words==1644 and len(o._requests)==548
    assert (o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot())==old
    target=tmp_path/'actual-credit-return.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    # A completed historical BPI gap remains valid as later native prefix writes advance.
    old_bpi=restored.dsp_runtime_request_epoch._bpi
    def advanced_bpi():
        state=deepcopy(old_bpi());state['data_writes']+=5;return state
    restored.dsp_runtime_request_epoch._bpi=advanced_bpi
    validate_credit_release(restored.dsp_runtime_request_epoch)
