"""Actual second exhausted interval; no host edit to native credit or timing."""
from copy import deepcopy
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.receive_job_epoch_empty_credit import read_empty_credit_input,validate_empty_credit_inputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_job_epoch_second_credit_boundary import evidence
from tests.test_ot208_receive_job_epoch_resume import source as make_source


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(84068045,145388586,0x0818365E)
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def issue(f,**changes):
    return read_empty_credit_input(f.owner,**(dict(address=0x50000110,width=2,pc=0x0818365E,
        sp=f.regs[13],timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_intrinsic_default_does_not_create_an_empty_word(source):
    f=source;before=deepcopy(f.owner.snapshot())
    assert issue(f,enabled=False) is None and f.owner.snapshot()==before


def test_actual_empty_second_interval_keeps_first_credit_audio_and_request_histories(source):
    f=source;o=f.owner
    before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_batch,
        o.initial_output_snapshot(),o._input_last_job['native_credit_release'],f.timing,f.marker)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0;validate_empty_credit_inputs(o)
    assert o._input_words==3286 and o._input_latest['global_request_serial']==1260
    assert o._input_last_job['empty_credit_boundary'] is True
    assert o._input_last_job['exhausted_interval_source']['latest']['job_logical_serial']==1095
    assert ((o._requests,o._commits,o._native_end,o._input_context,o._input_batch,
        o.initial_output_snapshot(),o._input_last_job['native_credit_release'],f.timing,f.marker),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['limit','issued','consumed','global-consumer','result-producer','mcu-consumer',
    'channel','gain','saved','fifo','audio-flag','shadow','request-enabled','request-count','previous-pair',
    'clock','marker','batch-epoch','missing-credit','missing-request','missing-commit','caller','frame','width','address'])
def test_empty_interval_needs_actual_credit_native_consumer_audio_and_retained_timing(source,kind):
    f=source;o=f.owner;changes={}
    if kind=='request-enabled':f.timing['timed_events']['dsp_interrupt_request']['enabled']=True
    elif kind=='request-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']+=1
    elif kind=='previous-pair':
        [row for row in f.timing['timed_events']['recent'] if row.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='clock':f.clock+=1
    elif kind=='marker':f.marker['pending_request_eligible']=False
    elif kind=='batch-epoch':o._input_batch['epoch']=(908,909,317)
    elif kind=='missing-credit':o._input_last_job.pop('native_credit_release')
    elif kind=='missing-request':o._requests.pop()
    elif kind=='missing-commit':o._commits.pop()
    elif kind=='caller':f.regs[0]+=32
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x10]^=2
    elif kind=='width':changes['width']=4
    elif kind=='address':changes['address']=0x500000B0
    else:
        address={'limit':0x445AC,'issued':0x445A4,'consumed':0x445A8,'global-consumer':0x45868,
            'result-producer':0x458AC,'mcu-consumer':0xBB624,'channel':0xBB5F4,'gain':0xBB600,
            'saved':0xBB61C,'fifo':0xB9E3C,'audio-flag':0xBB546,'shadow':0xBB57C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):issue(f,**changes)
    assert o._input_words==3285


@pytest.mark.parametrize('kind',['budget','source','request','epoch','value','timing','gain','audio','marker','first-deferred'])
def test_stored_empty_input_cannot_reconstruct_its_actual_preceding_interval(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_empty_credit_inputs(o)
    if kind=='budget':o._input_words=3289
    elif kind=='source':o._input_last_job['exhausted_interval_source']['latest']['value']=1
    elif kind=='request':o._input_triplet['request_sha256']='0'*64
    elif kind=='epoch':o._input_triplet['epoch']=(909,910,317)
    elif kind=='value':o._input_latest['value']=1
    elif kind=='timing':o._input_last_job['dtirq_requests']+=1
    elif kind=='gain':o._input_latest['gain']+=1
    elif kind=='audio':o._input_triplet['active_audio_proof']=None
    elif kind=='first-deferred':o._input_last_job['first_deferred_receipt']={}
    else:o._input_last_job['native_marker_observation']['marker_count']+=1
    with pytest.raises(Trap):validate_empty_credit_inputs(o)


def test_original_native_empty_three_reads_convert_and_publish_result1260(source):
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
        result=read_empty_credit_input(f.owner,address,width,pc=cpu.reg_read(ids[15]),sp=cpu.reg_read(ids[13]),
            timing_snapshot=timing,marker_snapshot=lambda:f.marker,enabled=True)
        assert result==0;reads.append((address,cpu.reg_read(ids[15]),width));cpu.mem_write(address,result.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x0818365F,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0 and len(reads)==3
    assert (f.owner._input_words,f.owner._input_serial,f.owner._input_stage)==(3288,1097,0)
    validate_empty_credit_inputs(f.owner)
    assert struct.unpack('<I',cpu.mem_read(0x458AC,4))[0]==1260
    assert cpu.mem_read(0x458B4+6*(1259%4),6)==struct.pack('<3H',0,0,2)
    assert struct.unpack('<I',cpu.mem_read(0x445AC,4))[0]==1096
    assert (f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot(),f.owner._input_last_job['native_credit_release'])==before


def test_actual_machine_second_empty_partial_and_native_publication_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    before=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o._requests,o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),o._input_batch,
        o._input_last_job['native_credit_release']))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    assert o._input_words==3286 and o._input_last_tick==tick+1;o.validate_state()
    target=tmp_path/'actual1096-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if machine.dsp_runtime_request_epoch._input_words==3288:
                machine.pending=('stop','actual1096_native_publication');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
        try:assert machine.run(1,quantum=10000)=='actual1096_native_publication'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and (o._input_words,o._input_serial,o._input_stage)==(3288,1097,0)
    assert m.diagnostic_memory_read(0x458AC,4)==(1260).to_bytes(4,'little')
    assert m.diagnostic_memory_read(0x445AC,4)==(1096).to_bytes(4,'little')
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),o._requests,
        o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),o._input_batch,
        o._input_last_job['native_credit_release'])==before
    target=tmp_path/'actual1096-native-publication.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,restored)['equal']
