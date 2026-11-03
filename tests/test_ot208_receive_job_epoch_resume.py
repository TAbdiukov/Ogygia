"""Resume job2 only at its observed fresh post-credit native consumer."""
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
from ot208.receive_job_epoch_pipeline import read_pipeline_input,validate_pipeline_inputs
from ot208.receive_job_epoch_resume import normal_limit
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_RESUME_STATE')
    if not firmware or not path:pytest.skip('external image and actual first resumed own549 consumer required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='0ed9ab65f7c8045da651172e815be4b3cdb7f8590626fda3855be5a0ed507ee6'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(74254496,123468609,0x081835CE)
    return m


@pytest.fixture
def source(actual):
    m=actual;f=SimpleNamespace(low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),image=m.firmware.data,
        regs=[m.cpu.reg(n) for n in range(16)],clock=m.device_clock(),cpsr=m.cpu.cpsr,
        timing=deepcopy(m.tdma_clock.snapshot()),marker=deepcopy(m.virtual_frame_marker.snapshot()))
    f.owner=copy(m.dsp_runtime_request_epoch)
    for name,value in vars(f.owner).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request',
                '_cancellation','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('resumed consumer inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._clock=lambda:f.clock
    return f


def issue(f,**changes):
    return read_pipeline_input(f.owner,**(dict(address=0x500000B0,width=2,pc=0x081835CE,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_first_actual_resumed_word_keeps_credit_and_empty_source_and_consumes_only_own549(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o._input_last_job['native_credit_release'],o.initial_output_snapshot())),bytes(f.low),bytes(f.sram)
    assert normal_limit(o)==1096 and issue(f)==0;validate_pipeline_inputs(o)
    assert o._input_words==1645 and o._input_latest['job_logical_serial']==549
    assert o._input_last_job['dtirq_requests']==180 and o._input_last_job['native_marker_observation']['marker_count']==179
    assert ((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot()),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['missing-credit','missing-store','missing-return','source-credit','request-credit',
    'request','commit','marker-count','superseded','marker-ordinal','marker-barrier','marker-token',
    'request-pair','request-count','old-epoch','clock','limit','consumed','queue','gain','saved','frame','width'])
def test_later_ram_counter_or_unmatched_fresh_epoch_cannot_create_resumed_input(source,kind):
    f=source;o=f.owner;changes={};state=o._input_last_job['native_credit_release']
    if kind=='missing-credit':o._input_last_job.pop('native_credit_release')
    elif kind=='missing-store':state['store']=None
    elif kind=='missing-return':state['returned']=None
    elif kind=='source-credit':state['returned']['value']=1644
    elif kind=='request-credit':o._requests[548]['native_job']['native_credit_release_sha256']='0'*64
    elif kind=='request':o._requests[548]['command']=7
    elif kind=='commit':o._commits.pop()
    elif kind=='marker-count':f.marker['issued_test_inputs']+=1
    elif kind=='superseded':f.marker['superseded_unconsumed_requests']-=1
    elif kind=='marker-ordinal':f.marker['pending_request']['owner_write_count']=16480
    elif kind=='marker-barrier':f.marker['accepted_write_barrier']+=1
    elif kind=='marker-token':f.marker['pending_request_eligible']=False
    elif kind=='request-pair':
        [r for r in f.timing['timed_events']['recent'] if r.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='request-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']-=1
    elif kind=='old-epoch':f.timing['timed_events']['total_qbits']-=5000
    elif kind=='clock':f.clock+=1
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x2C]^=2
    elif kind=='width':changes['width']=4
    else:
        address={'limit':0x445AC,'consumed':0x445A8,'queue':0x45868,'gain':0xBB600,'saved':0xBB61C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):issue(f,**changes)
    assert o._input_words==1644


def test_original_first_resumed_nine_reads_and_result_publications_execute(source):
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE,UC_HOOK_MEM_READ
    from unicorn import arm_const as arm
    f=source;cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram),(0x50000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    ids=[getattr(arm,f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(ids,f.regs):cpu.reg_write(register,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(ids[n]);f.clock-=1
    before=deepcopy((f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot(),f.owner._input_last_job['native_credit_release']));reads=[]
    def timing():
        f.timing['last_instruction']=f.clock;f.timing['counter']=(f.clock//32)%5000
        f.timing['timed_events']['total_qbits']=f.clock//32;return f.timing
    def code(cpu,pc,width,user):
        if pc==0x400018D0:cpu.emu_stop()
        else:f.clock+=1
    def read(cpu,access,address,width,value,user):
        result=read_pipeline_input(f.owner,address,width,pc=cpu.reg_read(ids[15]),sp=cpu.reg_read(ids[13]),
            timing_snapshot=timing,marker_snapshot=lambda:f.marker,enabled=True)
        assert result==0;reads.append((address,cpu.reg_read(ids[15]),width));cpu.mem_write(address,result.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x081835CF,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0 and len(reads)==9
    assert f.owner._input_words==1653 and f.owner._input_serial==552 and f.owner._input_stage==0
    validate_pipeline_inputs(f.owner)
    assert struct.unpack('<I',cpu.mem_read(0x458AC,4))[0]==715
    assert (f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot(),f.owner._input_last_job['native_credit_release'])==before


def test_normal_machine_resumed_partial_word_and_following_four_cpu_outputs_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),
        o._input_last_job['native_credit_release'],m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot()))
    assert m.run(1,quantum=1)=='budget_exhausted' and o._input_words==1645
    target=tmp_path/'actual-own549-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==556:
                machine.pending=('stop','actual_resumed556_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_resumed556_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==1653 and len(o._commits)==556
    assert (o._requests[:552],o._commits[:552],o._native_end,o._input_context,o.initial_output_snapshot(),
        o._input_last_job['native_credit_release'],m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot())==old
    target=tmp_path/'actual556-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch._input_words==1653
