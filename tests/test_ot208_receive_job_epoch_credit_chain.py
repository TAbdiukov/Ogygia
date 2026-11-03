"""Only actual native CPU stages establish the observed second credit receipt."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_credit_chain import KEY,observe_credit_instruction,validate_credit_chain
from ot208.receive_job_epoch_credit_observer import ENTRY,STORE,COMMIT,EXIT,RETURN,PCS
from ot208.receive_job_epoch_resume import normal_limit
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_job_epoch_credit_observer import source as make_source


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');path=os.environ.get('OT208_JOB2_SECOND_CREDIT_CALL_STATE')
    if not firmware or not path:pytest.skip('external image and actual second native credit-call boundary required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='d0c08a1a35d6e2d9ca4aaa7eb6a7d8c9f76308454f618cd7c584e6cb14b630ee'
    m=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert m['source_changes_during_copy']==m['frozen_source_changes']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(84390523,145711064,ENTRY)
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def test_actual_second_entry_only_appends_observation_and_keeps_first_receipt(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o._input_latest,o._input_triplet,o._input_last_job['native_credit_release'])),bytes(f.low),bytes(f.sram)
    assert observe_credit_instruction(o,ENTRY);validate_credit_chain(o)
    rows=o._input_last_job[KEY]
    assert type(rows) is tuple and len(rows)==1 and rows[0]['pre']['old_limit']==1096
    assert rows[0]['pre']['requested_increment']==548 and rows[0]['commit'] is rows[0]['returned'] is None
    assert normal_limit(o)==1096 and struct.unpack_from('<I',f.low,0x445AC)[0]==1096
    assert observe_credit_instruction(o,ENTRY) is False
    assert ((o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o._input_last_job['native_credit_release']),bytes(f.low),bytes(f.sram))==before


def test_public_snapshot_separates_actual_tail_and_reports_only_the_tested_input_prefix(source):
    f=source;o=f.owner;before=o.snapshot()
    assert 'native_credit_releases' not in before and before['supported_virtual_input_prefix']==3288
    first=deepcopy(before['native_credit_release'])
    assert observe_credit_instruction(o,ENTRY)
    state=o.snapshot()
    assert state['native_credit_release']==first
    assert state['native_credit_releases']==o._input_last_job[KEY]
    assert state['supported_virtual_input_prefix']==3288 and state['supported_native_output_prefix']==1096
    state['native_credit_releases'][0]['pre']['registers'][0]=-1
    assert o._input_last_job[KEY][0]['pre']['registers'][0]==4


@pytest.mark.parametrize('kind',['index','increment','caller','stack','caller-object','job-pointer','old-limit',
    'consumed','global-consumer','mcu-consumer','bpi-count','bpi-order','input-source','request-prefix','code'])
def test_changed_or_missing_native_second_credit_context_cannot_append_receipt(source,kind):
    f=source;o=f.owner
    if kind=='index':f.regs[0]=3
    elif kind=='increment':f.regs[1]=1096
    elif kind=='caller':f.regs[14]+=2
    elif kind=='stack':f.regs[13]=0x4000A000
    elif kind=='caller-object':f.regs[4]+=4
    elif kind=='bpi-count':f.bpi['data_writes']+=1
    elif kind=='bpi-order':f.bpi['recent_writes'][-1]['value']^=1
    elif kind=='input-source':o._input_last_job['exhausted_interval_source']['latest']['value']=1
    elif kind=='request-prefix':o._requests[1000]['command']=7
    elif kind=='code':f.image=f.image[:ENTRY-0x08000000]+bytes(2)+f.image[ENTRY-0x08000000+2:]
    else:
        address={'job-pointer':0x6ACA0+0x1BC,'old-limit':0x445AC,'consumed':0x445A8,
            'global-consumer':0x45868,'mcu-consumer':0xBB624}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):observe_credit_instruction(o,ENTRY)
    assert KEY not in o._input_last_job and o._input_words==3288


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


def test_original_native_second_add_store_commit_and_return_write_the_actual_limit(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o._input_latest,o._input_triplet,o._input_last_job['native_credit_release']))
    cpu,seen=execute(f);validate_credit_chain(o)
    assert seen==[ENTRY,STORE,COMMIT,EXIT,RETURN]
    actual=int.from_bytes(cpu.mem_read(0x445AC,4),'little')
    assert actual==o._input_last_job[KEY][0]['returned']['value']==1644
    assert struct.unpack_from('<I',f.low,0x445AC)[0]==1096  # The original CPU alone changed its mapped RAM.
    assert normal_limit(o)==1644  # Each input still needs its own fresh accepted command and consumer proof.
    assert o._input_words==3288 and len(o._requests)==1096
    assert (o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o._input_last_job['native_credit_release'])==before


@pytest.mark.parametrize('kind',['missing-pre','pre-source','missing-gap','missing-job','missing-store',
    'missing-commit','store-regs','returned-value','returned-time','first-credit','unobserved-third','native-queue',
    'budget-rewind','tick-rewind'])
def test_stored_second_limit_cannot_reconstruct_missing_or_replaced_native_credit_stages(source,kind):
    f=source;o=f.owner;execute(f);validate_credit_chain(o);s=o._input_last_job[KEY][0]
    if kind=='missing-pre':s.pop('pre')
    elif kind=='pre-source':s['pre']['source']['owned_request_history_sha256']='0'*64
    elif kind=='missing-gap':s['pre'].pop('bpi_gap')
    elif kind=='missing-job':s['pre'].pop('native_job_words')
    elif kind=='missing-store':s['store']=None
    elif kind=='missing-commit':s['commit']=None
    elif kind=='store-regs':s['store']['registers'][2]+=1
    elif kind=='returned-value':s['returned']['value']+=1
    elif kind=='returned-time':s['returned']['device_tick']=s['pre']['device_tick']
    elif kind=='first-credit':o._input_last_job['native_credit_release']['store']['value']+=1
    elif kind=='native-queue':s['pre']['native_queue_words'][5]+=1
    elif kind=='budget-rewind':o._input_words=3285
    elif kind=='tick-rewind':o._input_last_tick-=1
    else:o._input_last_job[KEY]=(*o._input_last_job[KEY],deepcopy(s))
    with pytest.raises(Trap):validate_credit_chain(o)


def test_retired_second_credit_observer_does_not_inspect_a_later_job(source):
    f=source;o=f.owner;execute(f);before=deepcopy(o._input_last_job)
    def forbidden(*args):pytest.fail('retired second credit observer inspected a later context')
    o._read=o._bpi=o._original_requests=forbidden
    assert all(observe_credit_instruction(o,pc) is False for pc in PCS)
    assert o._input_last_job==before


def test_a_later_ram_limit_cannot_replace_a_missing_second_credit_descriptor(source):
    f=source;struct.pack_into('<I',f.low,0x445AC,1644)
    with pytest.raises(Trap):validate_credit_chain(f.owner)


def test_normal_machine_partial_second_entry_and_original_return_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),o._input_last_job['native_credit_release'],m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot()))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    assert o._input_last_job[KEY][0]['pre']['device_tick']==tick
    assert m.diagnostic_memory_read(0x445AC,4)==(1096).to_bytes(4,'little')
    target=tmp_path/'actual-second-credit-entry.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            rows=machine.dsp_runtime_request_epoch._input_last_job.get(KEY,())
            if rows and rows[-1]['returned'] is not None:
                machine.pending=('stop','actual_second_native_credit_return');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=RETURN,end=RETURN)
        try:assert machine.run(1,quantum=10000)=='actual_second_native_credit_return'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone);assert compare(m,clone)['equal']
    state=o._input_last_job[KEY][0]
    assert state['returned']['value']==int.from_bytes(m.diagnostic_memory_read(0x445AC,4),'little')==1644
    assert normal_limit(o)==1644 and o._input_words==3288 and len(o._requests)==1096
    assert (o._requests,o._commits,o._native_end,o._input_context,o._input_latest,o._input_triplet,
        o.initial_output_snapshot(),o._input_last_job['native_credit_release'],m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot())==old
    target=tmp_path/'actual-second-credit-return.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,restored)['equal']
    original=restored.dsp_runtime_request_epoch._bpi
    def advanced_bpi():
        state=deepcopy(original());state['data_writes']+=5;return state
    restored.dsp_runtime_request_epoch._bpi=advanced_bpi
    validate_credit_chain(restored.dsp_runtime_request_epoch)


def test_genuine_post_return_archive_retains_spent_budget_and_disabled_owner_stays_strict(evidence,tmp_path):
    path=os.environ.get('OT208_JOB2_SECOND_CREDIT_OUTPUT_STATE')
    if not path:pytest.skip('actual post-return next-command complete archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='3bcc3f851566f62f94591a1ca30977932fa7eb41e027ac1cd825d96631a5f7b3'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['source_changes_during_copy']==manifest['frozen_source_changes']==[]
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),path);o=m.dsp_runtime_request_epoch
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(84548779,145869320,0x080EE04E)
    assert (o._input_words,o._input_serial,o._input_stage)==(3288,1097,0)
    assert len(o._requests)==len(o._commits)==1096 and normal_limit(o)==1644
    assert o._input_last_job[KEY][0]['returned']['value']==1644
    assert m.diagnostic_memory_read(0x445AC,4)==(1644).to_bytes(4,'little')
    target=tmp_path/'actual-post-second-credit-next-command.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,clone)['equal']
    before=deepcopy((o._requests,o._pre_stores,o._commits,o._input_latest,o._input_triplet,
        o._input_last_job,o._native_end,o._input_context))
    o.enabled=False
    assert o.write_override(0x5000008A,2,3,pc=0x080EE04E,sp=m.cpu.reg(13)) is False
    assert o._input_words==3288 and (o._requests,o._pre_stores,o._commits,o._input_latest,o._input_triplet,
        o._input_last_job,o._native_end,o._input_context)==before
