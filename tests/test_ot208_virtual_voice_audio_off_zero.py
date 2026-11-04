"""Finite virtual input tests; the physical fullword stays unknown."""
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
from ot208.virtual_voice_audio_off_zero import VirtualVoiceAudioOffZero,ADDRESS,READ_PC,NEXT_AFE_READ_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_AUDIO_OFF_ZERO_RUN')
    if not firmware or not value:pytest.skip('external image and actual post-queued25 pre-read archive required')
    root=Path(value);path=root/'pre-native-analog-low2.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='2752d2776178504e55b6368b94c5a1b3d14c7454e1c0be70bb452f332256a1cc'
    proof=json.loads((root/'proof.json').read_text(encoding='utf-8'))
    assert proof['error']is None and proof['source_changes']==[] and proof['fullgraph_comparison']['equal']
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    return load_state(OT208Machine(firmware,profile),path),firmware,profile,path


@pytest.fixture
def f(actual):
    m=actual[0];parent=m.opaque_vapdn_route_update
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,tick=m.device_clock()+1,word=(0,31),sources=dict(queued_output=parent.validate_queued_output(),
        post_analog_sha256=parent._source['analog_history_sha256'],vapdn_word=m.vapdn_authored_word(),analog=m.analog_audio_power_request.snapshot()))
    def read(a,n):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('input proof attempted another functional peripheral read')
    f.owner=VirtualVoiceAudioOffZero(f.image,memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        source_snapshot=lambda:deepcopy(f.sources),authored_word=lambda:f.word,device_clock=lambda:f.tick,enabled=True)
    return f


def sample(f,**kw):
    args=dict(pc=READ_PC,sp=f.regs[13],r2=f.regs[2]);args.update(kw)
    return f.owner.read_override(ADDRESS,2,**args)


def test_actual_strict_phone_still_rejects_unknown_fullword_without_new_inputs(actual):
    _,firmware,profile,path=actual;m=load_state(OT208Machine(firmware,profile),path)
    before=m.analog_audio_power_request.snapshot();old=m.keypad.snapshot()
    with pytest.raises(Trap):m.run(1,quantum=1)
    assert m.analog_audio_power_request.snapshot()==before and m.keypad.snapshot()==old


def test_intrinsic_disabled_and_earlier_contexts_supply_nothing(f):
    f.owner.enabled=False;f.owner._source=lambda:pytest.fail('disabled input queried source history')
    assert sample(f)is None
    f.owner.enabled=True
    assert f.owner.read_override(0x8050010C,2,pc=READ_PC)is None and sample(f,pc=READ_PC+2)is None
    f.sources.update(queued_output=None,post_analog_sha256=None);f.owner._source=lambda:deepcopy(f.sources)
    assert sample(f)is None and f.owner._request is None


def test_selected_single_input_preserves_authority_and_all_source_records(f):
    before=deepcopy(f.sources);assert sample(f)==0
    assert f.sources==before and f.word==(0,31)
    assert f.owner.snapshot()['authority_unknown_mask']==0xFFE0
    f.owner.validate_state()
    with pytest.raises(Trap):sample(f)
    f.owner._read=lambda *a:pytest.fail('retained input reread an expired native frame')
    f.sources['analog']['synthetic_later_metadata']=1
    f.sources['vapdn_word']=(0x24,0x3F)
    f.owner.validate_state()


def test_selected_fixture_executes_native_clock_gate_and_stops_before_unknown_afe_read(f):
    # Isolated original-code policy test. It does not execute or patch the saved phone.
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for a,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000)),
            (0x80400000,bytes(0x1000)),(0x80000000,bytes(0x1000))):
        cpu.mem_map(a,len(data));cpu.mem_write(a,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
    for r,v in zip(REGS,f.regs):cpu.reg_write(r,v)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    reads=[];writes=[]
    def read(uc,k,a,w,v,u):
        assert(a,w,uc.reg_read(REGS[15]))==(ADDRESS,2,READ_PC)
        reads.append((a,w));assert sample(f)==0;uc.mem_write(a,bytes(w))
    def code(uc,pc,w,u):
        if pc==NEXT_AFE_READ_PC:uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x80000000,end=0x8FFFFFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v,uc.reg_read(REGS[15]))))
    before=deepcopy(f.sources);cpu.emu_start(READ_PC|1,0,count=32)
    assert cpu.reg_read(REGS[15])==NEXT_AFE_READ_PC and reads==[(ADDRESS,2)]
    assert writes==[(0x80000318,2,0x1000,0x080D8EF2)] and f.sources==before and f.word==(0,31)
    f.owner.validate_state()


def test_all2048_physical_upper_patterns_diverge_so_zero_requires_explicit_virtual_selection(f):
    # Counterfactual original code only; neither the live phone nor input owner runs.
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(0x08000000,len(f.image));cpu.mem_write(0x08000000,f.image)
    cpu.mem_map(0x80500000,0x1000);value=[0];groups={}
    def code(uc,pc,w,u):
        if pc in(0x080D8EEE,0x080D8F02):uc.emu_stop()
    def read(uc,k,a,w,v,u):
        assert(a,w,uc.reg_read(REGS[15]))==(ADDRESS,2,READ_PC)
        uc.mem_write(a,value[0].to_bytes(w,'little'))
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x80500000,end=0x80500FFF)
    for upper in range(2048):
        value[0]=upper<<5;cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,v in zip(REGS,f.regs):cpu.reg_write(reg,v)
        cpu.emu_start(READ_PC|1,0,count=8);target=cpu.reg_read(REGS[15]);groups[target]=groups.get(target,0)+1
    assert groups=={0x080D8EEE:1,0x080D8F02:2047} and f.owner._request is None


@pytest.mark.parametrize('kind',['width','SP','register','flags','frame','queue','AM','software-flag','task',
    'code','copy','word','mask','vapdn','parent','post-hash','zero','voice13','age'])
def test_changed_fresh_request_cannot_consume_the_finite_input(f,kind):
    width=2;sp=f.regs[13]
    if kind=='width':width=4
    elif kind=='SP':sp-=4
    elif kind=='register':f.regs[0]=0
    elif kind=='flags':f.flags=0x33
    elif kind=='frame':f.sram[0x5C14]^=1
    elif kind=='queue':f.low[0x45B94]^=1
    elif kind=='AM':f.low[0x45BAC]^=1
    elif kind=='software-flag':f.low[0x45B78]=0
    elif kind=='task':f.sram[0x6594]^=4
    elif kind=='code':f.image=f.image[:0xD8EE8]+bytes([f.image[0xD8EE8]^1])+f.image[0xD8EE9:]
    elif kind=='copy':f.sram[0x3200]^=1
    elif kind=='word':f.word=(0x13,31)
    elif kind=='mask':f.word=(0,65535)
    elif kind=='vapdn':f.sources['vapdn_word']=(0x24,0x3F)
    elif kind=='parent':f.sources['queued_output']['value']=0
    elif kind=='post-hash':f.sources['post_analog_sha256']='0'*64
    elif kind=='zero':f.sources['analog']['captured_voice_dac_shutdown_zero_request']['value']=1
    elif kind=='voice13':f.sources['analog']['captured_voice_dac_route_request']['value']=0
    else:f.tick=f.sources['queued_output']['proof']['device_tick']
    old=f.owner.snapshot()
    with pytest.raises((Trap,ValueError)):f.owner.read_override(ADDRESS,width,pc=READ_PC,sp=sp,r2=f.regs[2])
    assert f.owner.snapshot()==old


@pytest.mark.parametrize('kind',['disabled','source-hash','parent-hash','zero-hash','frame','register','bool-clock','code'])
def test_retained_finite_input_rejects_missing_or_changed_real_context(f,kind):
    assert sample(f)==0
    if kind=='disabled':f.owner.enabled=False
    elif kind=='source-hash':f.owner._request['post_analog_sha256']='0'*64
    elif kind=='parent-hash':f.owner._request['queued_output_sha256']='0'*64
    elif kind=='zero-hash':f.owner._request['zero_request_sha256']='0'*64
    elif kind=='frame':q=list(f.owner._request['native_frame']);q[0]^=1;f.owner._request['native_frame']=tuple(q)
    elif kind=='register':q=list(f.owner._request['registers']);q[8]^=1;f.owner._request['registers']=tuple(q)
    elif kind=='bool-clock':f.owner._request['device_tick']=True
    else:f.owner._request['code_sha256'][0]='0'*64
    with pytest.raises(ValueError):f.owner.validate_state()
