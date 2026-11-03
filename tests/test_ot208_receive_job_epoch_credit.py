"""Observed own548 empty callback preserves absent DTIRQ and prior receipts."""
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
from ot208.receive_job_epoch_credit import read_credit_input,validate_credit_inputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_CREDIT_STATE')
    if not firmware or not path:pytest.skip('external image and actual first548 empty callback archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='f8a3e6d5e14a35e70b603fe069755834795e3ce1ced7a7a2662de11f69734a3d'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(73614442,122828555,0x0818365E)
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
        pytest.fail('empty callback guard inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._clock=lambda:f.clock
    return f


def issue(f,**changes):
    return read_credit_input(f.owner,**(dict(address=0x50000110,width=2,pc=0x0818365E,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_default_off_cannot_mint_timing_credit_or_use_any_word(source):
    f=source;before=deepcopy(f.owner.snapshot())
    assert issue(f,enabled=False) is None and f.owner.snapshot()==before


def test_actual_empty_first_word_keeps_disabled_timing_and_all_immutable_sources(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o.initial_output_snapshot(),o._input_batch,f.timing,f.marker)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0;validate_credit_inputs(o)
    assert o._input_words==1642 and o._input_latest['global_request_serial']==712
    assert o._input_last_job['empty_credit_boundary'] is True
    assert ((o._requests,o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),
        o._input_batch,f.timing,f.marker),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['job','issued','limit','consumed','global-consumer','result-producer',
    'mcu-consumer','channel','gain','saved','fifo','shadow-event','request-enabled','request-count',
    'previous-pair','clock','marker','batch-epoch','missing-request','missing-commit','caller','frame','width','address'])
def test_empty_callback_rejects_unproven_credit_state_native_frame_or_fresh_timing_fiction(source,kind):
    f=source;o=f.owner;changes={}
    if kind=='request-enabled':f.timing['timed_events']['dsp_interrupt_request']['enabled']=True
    elif kind=='request-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']+=1
    elif kind=='previous-pair':
        [r for r in f.timing['timed_events']['recent'] if r.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='clock':f.clock+=1
    elif kind=='marker':f.marker['pending_request_eligible']=False
    elif kind=='batch-epoch':o._input_batch['epoch']=(767,768,180)
    elif kind=='missing-request':o._requests.pop()
    elif kind=='missing-commit':o._commits.pop()
    elif kind=='caller':f.regs[0]+=32
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x10]^=2
    elif kind=='width':changes['width']=4
    elif kind=='address':changes['address']=0x500000B0
    else:
        address={'job':0x44590,'issued':0x445A4,'limit':0x445AC,'consumed':0x445A8,
            'global-consumer':0x45868,'result-producer':0x458AC,'mcu-consumer':0xBB624,
            'channel':0xBB5F4,'gain':0xBB600,'saved':0xBB61C,'fifo':0xB9E3C,'shadow-event':0xBB57C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):issue(f,**changes)
    assert o._input_words==1641


def test_original_empty_deferred_three_reads_convert_and_publish_the_actual_final_credit_result(source):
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
        f.owner.initial_output_snapshot(),f.owner._input_batch));reads=[]
    def timing():
        f.timing['last_instruction']=f.clock;f.timing['counter']=(f.clock//32)%5000
        f.timing['timed_events']['total_qbits']=f.clock//32;return f.timing
    def code(cpu,pc,width,user):
        if pc==0x400018D0:cpu.emu_stop()
        else:f.clock+=1
    def read(cpu,access,address,width,value,user):
        result=read_credit_input(f.owner,address,width,pc=cpu.reg_read(ids[15]),sp=cpu.reg_read(ids[13]),
            timing_snapshot=timing,marker_snapshot=lambda:f.marker,enabled=True)
        assert result==0;reads.append((address,cpu.reg_read(ids[15]),width));cpu.mem_write(address,result.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x0818365F,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0 and len(reads)==3
    assert f.owner._input_words==1644 and f.owner._input_serial==549 and f.owner._input_stage==0
    validate_credit_inputs(f.owner)
    assert struct.unpack('<I',cpu.mem_read(0x458AC,4))[0]==712
    assert cpu.mem_read(0x458B4+6*(711%4),6)==struct.pack('<3H',0,0,2)
    assert (f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot(),f.owner._input_batch)==before


@pytest.mark.parametrize('kind',['budget','source','request','epoch','value','timing','gain'])
def test_stored_empty_triplet_cannot_reconstruct_or_widen_an_actual_credit_receipt(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_credit_inputs(o)
    if kind=='budget':o._input_words=1645
    elif kind=='source':o._input_last_job['source_initial_context_sha256']='0'*64
    elif kind=='request':o._input_triplet['request_sha256']='0'*64
    elif kind=='epoch':o._input_triplet['epoch']=(768,769,180)
    elif kind=='value':o._input_latest['value']=1
    elif kind=='timing':o._input_last_job['dtirq_requests']+=1
    else:o._input_latest['gain']+=1
    with pytest.raises(Trap):validate_credit_inputs(o)


def test_normal_machine_empty_partial_and_native_publication_roundtrip_without_releasing_credit(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    before=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o._requests,o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),o._input_batch))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    assert o._input_words==1642 and o._input_last_tick==tick+1;o.validate_state()
    target=tmp_path/'actual548-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if machine.dsp_runtime_request_epoch._input_words==1644:
                machine.pending=('stop','actual548_native_publication');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
        try:assert machine.run(1,quantum=10000)=='actual548_native_publication'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==1644 and o._input_serial==549 and o._input_stage==0
    assert m.diagnostic_memory_read(0x458AC,4)==(712).to_bytes(4,'little')
    assert m.diagnostic_memory_read(0x445AC,4)==(548).to_bytes(4,'little')
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),o._requests,
        o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),o._input_batch)==before
    target=tmp_path/'actual548-native-publication.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch._input_words==1644
