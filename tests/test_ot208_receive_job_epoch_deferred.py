"""First job2 deferred triplet uses its saved earlier request, not current slots."""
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
from ot208.receive_job_epoch_deferred import read_deferred_input,validate_deferred_inputs,validate_retained_first9
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_DEFERRED_STATE')
    if not firmware or not path:pytest.skip('external image and genuine first job2 deferred archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='7db9a8a53c392709b9f606c63ce5f438062064147a7db87b8214874db35d8334'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51965577,101068586,0x0818365E)
    assert m.dsp_runtime_request_epoch._native_end['returned'] is not None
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
        pytest.fail('new deferred guard inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._clock=lambda:f.clock
    return f


def issue(f,**changes):
    return read_deferred_input(f.owner,**(dict(address=0x50000110,width=2,pc=0x0818365E,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_default_off_keeps_every_prior_and_new_input_budget(source):
    f=source;before=deepcopy(f.owner.snapshot())
    assert issue(f,enabled=False) is None and f.owner.snapshot()==before


def test_actual_saved_channel3_is_distinct_from_current_channels4_to7(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._input_context,o._native_end)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0;validate_deferred_inputs(o)
    assert o._input_words==10 and o._input_latest['channel']==3 and o._input_latest['gain']==360
    assert struct.unpack_from('<4H',f.low,0xBB5F4)==(4,5,6,7)
    assert ((o._requests,o._commits,o._input_context,o._native_end),bytes(f.low),bytes(f.sram))==before
    assert validate_retained_first9(o)[0]['job_logical_serial']==3


@pytest.mark.parametrize('kind',['old-end','end-return','words','serial','request','commit','saved-channel',
    'saved-gain','current-channel','current-gain','job','job-generation','global-consumer','result-producer',
    'pending-tail','mcu-consumer','fifo','caller','frame','timing-count','timing-pair','marker','code','width','address'])
def test_fresh_deferred_word_rejects_changed_source_native_queue_saved_parameters_or_timing(source,kind):
    f=source;o=f.owner;changes={}
    if kind=='old-end':o._native_end=None
    elif kind=='end-return':o._native_end['returned']=None
    elif kind=='words':o._input_words=6
    elif kind=='serial':o._input_serial=5
    elif kind=='request':o._requests[3]['command']=7
    elif kind=='commit':o._commits.pop()
    elif kind=='caller':f.regs[0]+=32
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x10]^=2
    elif kind=='timing-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']-=1
    elif kind=='timing-pair':
        [row for row in f.timing['timed_events']['recent'] if row.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='marker':f.marker['pending_request_eligible']=False
    elif kind=='code':f.image=f.image[:0x183654]+bytes(2)+f.image[0x183656:]
    elif kind=='width':changes['width']=4
    elif kind=='address':changes['address']=0x500000B0
    else:
        address={'saved-channel':0xBB61C,'saved-gain':0xBB61E,'current-channel':0xBB5F4,'current-gain':0xBB600,
            'job':0x445A8,'job-generation':0x44588,'global-consumer':0x45868,'result-producer':0x458AC,
            'pending-tail':0x45888,'mcu-consumer':0xBB624,'fifo':0xB9E3C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):issue(f,**changes)
    assert o._input_words in(6,9)


def test_original_deferred_three_reads_conversion_filter_and_result_publication_execute(source):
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
        f.owner.initial_output_snapshot()));reads=[]
    def timing():
        f.timing['last_instruction']=f.clock;f.timing['counter']=(f.clock//32)%5000
        f.timing['timed_events']['total_qbits']=f.clock//32;return f.timing
    def code(cpu,pc,width,user):
        if pc==0x400018D0:cpu.emu_stop()
        else:f.clock+=1
    def read(cpu,access,address,width,value,user):
        result=read_deferred_input(f.owner,address,width,pc=cpu.reg_read(ids[15]),sp=cpu.reg_read(ids[13]),
            timing_snapshot=timing,marker_snapshot=lambda:f.marker,enabled=True)
        assert result==0;reads.append((address,cpu.reg_read(ids[15]),width));cpu.mem_write(address,result.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x0818365F,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0 and len(reads)==3
    assert f.owner._input_words==12 and f.owner._input_serial==5 and f.owner._input_stage==0
    validate_deferred_inputs(f.owner)
    assert struct.unpack('<I',cpu.mem_read(0x458AC,4))[0]==168
    assert cpu.mem_read(0x458B4+6*3,6)==struct.pack('<3H',0,0,2)
    assert (f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot())==before


@pytest.mark.parametrize('kind',['source','old-end','request','budget','gain','order','fifo'])
def test_stored_deferred_receipt_cannot_create_or_rebase_missing_history(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_deferred_inputs(o)
    if kind=='source':o._input_last_job['source_initial_context_sha256']='0'*64
    elif kind=='old-end':o._input_last_job['native_old_job_end_sha256']='0'*64
    elif kind=='request':o._input_triplet['request_sha256']='0'*64
    elif kind=='budget':o._input_words=13
    elif kind=='gain':o._input_latest['gain']+=1
    elif kind=='order':o._input_latest['stage']=1
    else:o._input_last_job['fifo_consumer']-=1
    with pytest.raises(Trap):validate_deferred_inputs(o)


@pytest.mark.parametrize('kind',['missing-first9','first9-time','first9-request','first9-word','initial-source','initial-clock'])
def test_later_input_does_not_reconstruct_or_rebase_the_first_nine_actual_words(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_retained_first9(o)
    s=o._native_end['source']
    if kind=='missing-first9':s.pop('own_first9_latest_virtual_input')
    elif kind=='first9-time':s['own_first9_latest_virtual_input']['device_tick']=f.clock
    elif kind=='first9-request':s['own_first9_triplet']['request_sha256']='0'*64
    elif kind=='first9-word':s['own_first9_latest_virtual_input']['value']=1
    elif kind=='initial-source':o._input_context['initial_output_batch_sha256']='0'*64
    else:o._input_first_tick=f.clock
    with pytest.raises(Trap):validate_retained_first9(o)


def test_normal_machine_partial_and_complete_deferred_roundtrip_keep_actual_end_and_initial_receipts(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    before=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot(),
        o._native_end,o._input_context,o.initial_output_snapshot(),o._requests,o._commits))
    old_tick=m.device_clock()
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert o._input_words==10 and o._input_last_tick==old_tick+1
    o.validate_state()
    target=tmp_path/'actual-first-deferred-word.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if machine.dsp_runtime_request_epoch._input_words==12:
                machine.pending=('stop','actual_next_immediate5_consumer');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x081835CE,end=0x081835CE)
        try:
            result=machine.run(1,quantum=10000)
            assert result=='actual_next_immediate5_consumer'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==12 and o._input_serial==5 and o._input_stage==0
    assert m.diagnostic_memory_read(0x458AC,4)==(168).to_bytes(4,'little')
    assert m.diagnostic_memory_read(0x458B4+6*3,6)==struct.pack('<3H',0,0,2)
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot(),
        o._native_end,o._input_context,o.initial_output_snapshot(),o._requests,o._commits)==before
    target=tmp_path/'actual-deferred-complete-pre-immediate5.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    assert restored.dsp_runtime_request_epoch._native_end==before[4]
    assert restored.dsp_runtime_request_epoch._input_context==before[5]
    # The following policy phase still needs this distinct actual native read.
    assert restored.dsp_runtime_request_epoch._input_words==12
