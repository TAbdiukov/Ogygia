"""Post-voice same-register upper15 confinement; no further virtual input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_voice_afe_off_clear import (OpaqueVoiceAFEOffClear,ADDRESS,READ_PC,STORE_PC,FLAG_PC,GATE_PC,
    PATH,checked_clear_publication)
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_AFE_OFF_RUN')
    if not firmware or not value:pytest.skip('external image and actual post-virtual0 pre-AFE archive required')
    root=Path(value);seed=root/'pre-native-afe-operation-read.ppst'
    assert sha256(seed.read_bytes()).hexdigest()=='9bed0eeeff46fbdbbe6fddbbc5288709ca3887f0dcaec0f9251e2cb7544e008b'
    p=json.loads((root/'proof.json').read_text(encoding='utf-8'));assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**p['selected_profile'])
    return load_state(OT208Machine(firmware,profile),seed),firmware,profile,seed


@pytest.fixture
def f(actual):
    m=actual[0];f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,tick=m.device_clock(),word=(1,1),published=[],sources=dict(input=deepcopy(m.virtual_voice_audio_off_zero._request),
        queued_output=m.opaque_vapdn_route_update.validate_queued_output(),afe_start_request=deepcopy(m.afe_pending_audio_start._start)))
    def read(a,n):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('proof attempted another functional peripheral read')
    def publish(*,request):
        assert not f.published
        f.published.append(checked_clear_publication(f.word[0],request));f.word=(0,1)
    f.owner=OpaqueVoiceAFEOffClear(f.image,memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        source_snapshot=lambda:deepcopy(f.sources),authored_word=lambda:f.word,record_clear=publish,device_clock=lambda:f.tick,enabled=True)
    return f


def admit(f,**kw):
    args=dict(pc=READ_PC,sp=f.regs[13],r2=f.regs[2]);args.update(kw)
    return f.owner.read_override(ADDRESS,2,**args)


def cpu_for(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for a,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80400000,bytes(0x1000))):
        cpu.mem_map(a,len(data));cpu.mem_write(a,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
    for r,v in zip(REGS,f.regs):cpu.reg_write(r,v)
    return cpu


def execute(f,order='board-first',omit=None):
    cpu=cpu_for(f);f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    count=[0];initial=f.tick
    def code(uc,pc,w,u):
        count[0]+=1;f.tick=initial+count[0]
        if pc in PATH:f.owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),r2=uc.reg_read(REGS[2]),sp=uc.reg_read(REGS[13]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR))
        if pc==GATE_PC:uc.emu_stop()
    def read(uc,k,a,w,v,u):
        assert(a,w,uc.reg_read(REGS[15]))==(ADDRESS,2,READ_PC)
        assert admit(f)==1;uc.mem_write(a,(1).to_bytes(w,'little'))
    def write(uc,k,a,w,v,u):
        pc=uc.reg_read(REGS[15]);glob=lambda:f.owner.observe_guest_write(a,w,v,pc=pc)
        if a==ADDRESS:
            board=lambda:f.owner.write_override(a,w,v,pc=pc,sp=uc.reg_read(REGS[13]))
            if omit=='global':board()
            else:
                first,last=(board,glob)if order=='board-first'else(glob,board);first();last()
        elif omit!='flag':glob()
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x80000000,end=0x8FFFFFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.emu_start(READ_PC|1,0,count=64)
    assert cpu.reg_read(REGS[15])==GATE_PC;f.owner.validate_state()
    return cpu


@pytest.mark.parametrize('order',['board-first','global-first'])
def test_native_dual_echo_and_flag_clear_publish_only_bit0_then_clobber(f,order):
    before=deepcopy(f.sources);cpu=execute(f,order)
    assert f.sources==before and f.word==(0,1)and len(f.published)==1
    assert f.owner._receipt==f.published[0]and f.owner._flag_tick==f.owner._read_tick+4
    assert cpu.mem_read(0x45B78,1)==b'\0'and cpu.reg_read(REGS[1])==2 and cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    assert f.owner.snapshot()['unknown_mask']==0xFFFE and f.owner._parents['input_sha256']==sha256(json.dumps(before['input'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    f.owner._read=lambda *a:pytest.fail('retained clear reread expired native frame')
    f.owner.validate_state()


def test_all32768_odd_inputs_echo_only_to_same_word_and_converge_before_branch(f):
    cpu=cpu_for(f);value=[1];writes=[];path=[];reference=None
    def code(uc,pc,w,u):
        path.append(pc)
        if pc==GATE_PC:uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda uc,k,a,w,v,u:uc.mem_write(a,value[0].to_bytes(w,'little')),begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v,uc.reg_read(REGS[15]))))
    for upper in range(32768):
        value[0]=(upper<<1)|1;path.clear();writes.clear();cpu.mem_write(0x45B78,b'\1')
        cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,v in zip(REGS,f.regs):cpu.reg_write(reg,v)
        cpu.emu_start(READ_PC|1,0,count=64)
        assert writes==[(ADDRESS,2,value[0]&0xFFFE,STORE_PC),(0x45B78,1,0,FLAG_PC)]
        row=(list(path),[cpu.reg_read(r)for r in REGS],cpu.reg_read(arm.UC_ARM_REG_CPSR))
        if reference is None:reference=row
        else:assert row==reference
    assert reference[0]==[READ_PC,*PATH]and f.owner._receipt is None and f.published==[]


def test_intrinsic_disabled_and_earlier_contexts_supply_no_unknown_afe_word(f):
    disabled=OpaqueVoiceAFEOffClear(f.image,memory_read=f.owner._read,registers=f.owner._regs,cpsr=f.owner._cpsr,
        source_snapshot=lambda:pytest.fail('disabled actor queried source history'),authored_word=f.owner._word,
        record_clear=f.owner._record,device_clock=f.owner._clock)
    assert disabled.enabled is False and disabled.read_override(ADDRESS,2,pc=READ_PC)is None
    assert f.owner.read_override(0x80500208,2,pc=READ_PC)is None and admit(f,pc=READ_PC+2)is None
    f.sources['input']=None
    assert admit(f)is None and f.owner._receipt is None and f.published==[]


@pytest.mark.parametrize('omit',['global','flag'])
def test_missing_independent_store_or_native_flag_observation_cannot_finish(f,omit):
    with pytest.raises(Trap):execute(f,omit=omit)
    assert not f.owner._completed and f.owner.sequence_pending
    assert len(f.published)==(0 if omit=='global'else 1)
    with pytest.raises(ValueError):f.owner.validate_state()


def test_pending_unknown_value_cannot_read_again_or_escape_to_another_store(f):
    assert admit(f)==1
    with pytest.raises(Trap):admit(f)
    with pytest.raises(Trap):f.owner.observe_guest_write(0x713C,4,0,pc=READ_PC)
    assert f.owner._receipt is None and f.published==[]


@pytest.mark.parametrize('kind',['width','register','flags','SP','frame','queue','AM','software-flag','task','code','copy',
    'word','mask','input','queued','input-hash','start'])
def test_changed_actual_source_never_adopts_read_or_publishes(f,kind):
    width=2;sp=f.regs[13]
    if kind=='width':width=4
    elif kind=='register':f.regs[1]=0
    elif kind=='flags':f.flags=0x33
    elif kind=='SP':sp-=4
    elif kind=='frame':f.sram[0x5C14]^=1
    elif kind=='queue':f.low[0x45B94]^=1
    elif kind=='AM':f.low[0x45BAC]^=1
    elif kind=='software-flag':f.low[0x45B78]=0
    elif kind=='task':f.sram[0x6594]^=4
    elif kind=='code':f.image=f.image[:0xD8EF8]+bytes([f.image[0xD8EF8]^1])+f.image[0xD8EF9:]
    elif kind=='copy':f.sram[0x3200]^=1
    elif kind=='word':f.word=(0,1)
    elif kind=='mask':f.word=(1,65535)
    elif kind=='input':f.sources['input']['value']=1
    elif kind=='queued':f.sources['queued_output']['value']=0
    elif kind=='input-hash':f.sources['input']['queued_output_sha256']='0'*64
    else:f.sources['afe_start_request']['value']=0
    old=f.owner.snapshot()
    with pytest.raises((Trap,ValueError)):f.owner.read_override(ADDRESS,width,pc=READ_PC,sp=sp,r2=f.regs[2])
    assert f.owner.snapshot()==old and f.published==[]


@pytest.mark.parametrize('kind',['input','source','frame','entry','flag','board','clock','task-float'])
def test_completed_history_keeps_real_input_and_dual_store_provenance(f,kind):
    execute(f);f.owner._read=lambda *a:pytest.fail('retained validator reread native RAM')
    if kind=='input':f.sources['input']=None
    elif kind=='source':f.owner._parents['input_sha256']='0'*64
    elif kind=='frame':f.owner._frame=bytes(72)
    elif kind=='entry':r=list(f.owner._entry);r[8]^=1;f.owner._entry=tuple(r)
    elif kind=='flag':f.owner._flag_store=False
    elif kind=='board':f.owner._board_store=False
    elif kind=='clock':f.owner._flag_tick-=1
    else:f.owner._parents['task']['entry']=float(f.owner._parents['task']['entry'])
    with pytest.raises(ValueError):f.owner.validate_state()
