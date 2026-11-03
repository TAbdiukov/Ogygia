"""Unimported candidate: new job2 first nine underflow words, no policy wiring."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.dsp_runtime_request_epoch import DSPRuntimeRequestEpoch
from ot208.receive_job_epoch_inputs import read_initial_input,validate_initial_inputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_dsp_runtime_request_epoch import kwargs


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_FIRST_INPUT_STATE')
    if not firmware or not path:pytest.skip('external image and genuine first new-job input archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='5314a31e49c83846ef1e46dc11e90a79040c9e6b1064a5458afe169b9f884a6d'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51805875,100908884,0x081835CE)
    assert m.virtual_receive_job_underflow._words==480 and m.dsp_runtime_request_epoch._input_words==0
    return m


@pytest.fixture
def source(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],cpsr=m.cpu.cpsr,
        clock=m.device_clock(),timing=deepcopy(m.tdma_clock.snapshot()),marker=deepcopy(m.virtual_frame_marker.snapshot()),
        original=deepcopy(m.dsp_runtime_request.snapshot()),old=deepcopy(m.virtual_receive_job_underflow.snapshot()),
        cancel=deepcopy(m.native_receive_job_cancellation.snapshot()))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('new-job input guard inspected MMIO or unbounded ordinary memory')
    f.owner=DSPRuntimeRequestEpoch(f.image,**(kwargs(m)|dict(memory_read=read,registers=lambda n:f.regs[n],
        original_request_snapshot=lambda:f.original,original_receive_snapshot=lambda:f.old,
        cancellation_snapshot=lambda:f.cancel,device_clock=lambda:f.clock)),enabled=True,input_enabled=True,
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker)
    for name,value in vars(m.dsp_runtime_request_epoch).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request','_cancellation',
                '_input_enabled','_output_limit','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    return f


def issue(f,**changes):
    args=dict(address=0x500000B0,width=2,pc=0x081835CE,sp=f.regs[13],timing_snapshot=lambda:f.timing,
        marker_snapshot=lambda:f.marker,enabled=True)
    return read_initial_input(f.owner,**(args|changes))


def test_default_off_never_inspects_a_source_or_borrows_the_original_budget(source):
    f=source
    assert issue(f,enabled=False) is None
    assert f.owner._input_words==0 and f.old['issued_test_words']==480


def test_first_new_word_requires_its_own_real_command_and_preserves_all_old_and_pending_histories(source):
    f=source;before=deepcopy((f.original,f.old,f.cancel,f.owner.initial_output_snapshot(),f.marker)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0
    assert f.owner._input_words==1 and f.owner._input_context['tdma_frame']==630
    assert f.owner._input_latest['global_request_serial']==165 and f.owner._input_latest['job_logical_serial']==1
    assert (f.owner._input_latest['channel'],f.owner._input_latest['gain'])==(0,360)
    validate_initial_inputs(f.owner)
    assert (f.original,f.old,f.cancel,f.owner.initial_output_snapshot(),f.marker)==before[0]
    assert (bytes(f.low),bytes(f.sram))==before[1:]


@pytest.mark.parametrize('kind',['context','old-hash','policy-label','budget','latest-record','latest-gain'])
def test_stored_new_input_cannot_reconstruct_missing_source_or_change_spent_words(source,kind):
    f=source;assert issue(f)==0;validate_initial_inputs(f.owner)
    if kind=='context':f.owner._input_context=None
    elif kind=='old-hash':f.owner._input_context['original_completed_receive_sha256']='0'*64
    elif kind=='policy-label':f.owner._input_context['policy']='physical RF sample'
    elif kind=='budget':f.owner._input_words=9
    elif kind=='latest-record':f.owner._input_latest['global_request_serial']=164
    elif kind=='latest-gain':f.owner._input_latest['gain']+=1
    with pytest.raises(Trap):validate_initial_inputs(f.owner)


@pytest.mark.parametrize('kind',['request','commit','old-budget','old-receipt','job','old-tail','new-tail','result-fifo',
    'global-consumer','gain','channel','saved-old','job-generation','active-generation','caller','frame','code','timing-pair','timing-count','marker','clock'])
def test_stale_or_changed_new_job_token_native_state_or_timing_grants_no_word(source,kind):
    f=source
    if kind=='request':f.owner._requests[0]['command']=7
    elif kind=='commit':f.owner._commits=[]
    elif kind=='old-budget':f.old['issued_test_words']=477
    elif kind=='old-receipt':f.old['native_job_state']['following_output_epoch_sha256']='0'*64
    elif kind in('job','old-tail','new-tail','result-fifo','global-consumer','gain','channel','saved-old','job-generation','active-generation'):
        address={'job':0x445A4,'old-tail':0x45878,'new-tail':0x4587C,'result-fifo':0x458AC,'global-consumer':0xBB624,
            'gain':0xBB600,'channel':0xBB5F4,'saved-old':0xBB61C,'job-generation':0x44588,'active-generation':0x6ACBC}[kind];f.low[address]^=4
    elif kind=='caller':f.regs[5]=4
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x14]^=1
    elif kind=='code':f.image=f.image[:0x1835CE]+bytes(2)+f.image[0x1835D0:]
    elif kind=='timing-pair':
        [row for row in f.timing['timed_events']['recent'] if row.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='timing-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']-=1
    elif kind=='marker':f.marker['pending_request_eligible']=False
    elif kind=='clock':f.clock+=1
    with pytest.raises(Trap):issue(f)
    assert f.owner._input_words==0 and f.old['issued_test_words'] in(477,480)


def test_original_native_nine_reads_conversion_filters_and_publication_execute_from_genuine_source(source):
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE,UC_HOOK_MEM_READ
    from unicorn import arm_const as arm
    f=source;cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram),(0x50000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    ids=[getattr(arm,f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(ids,f.regs):cpu.reg_write(register,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(ids[n]);f.clock-=1
    before=deepcopy((f.original,f.old,f.cancel,f.owner.initial_output_snapshot(),f.marker));reads=[]
    def timing():
        f.timing['last_instruction']=f.clock;f.timing['counter']=(f.clock//32)%5000
        f.timing['timed_events']['total_qbits']=f.clock//32;return f.timing
    def code(cpu,pc,width,user):
        if pc==0x400018D0:cpu.emu_stop()
        else:f.clock+=1
    def read(cpu,access,address,width,value,user):
        result=read_initial_input(f.owner,address,width,pc=cpu.reg_read(ids[15]),sp=cpu.reg_read(ids[13]),
            timing_snapshot=timing,marker_snapshot=lambda:f.marker,enabled=True)
        assert result==0;reads.append((address,cpu.reg_read(ids[15]),width));cpu.mem_write(address,result.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x081835CF,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0
    assert len(reads)==9 and f.owner._input_words==9 and f.owner._input_serial==4 and f.owner._input_stage==0
    assert bytes(cpu.mem_read(0x458AC,4))==(167).to_bytes(4,'little')
    assert bytes(cpu.mem_read(0x458B4,24))==struct.pack('<3H',0,0,2)*4
    assert (f.original,f.old,f.cancel,f.owner.initial_output_snapshot(),f.marker)==before
    validate_initial_inputs(f.owner)
    with pytest.raises(Trap):issue(f)
    assert f.owner._input_words==9
