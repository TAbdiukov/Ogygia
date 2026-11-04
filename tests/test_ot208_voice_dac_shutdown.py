"""Native13 masks/CPUzero/clobber; unknown upper11 are never read authority."""
from copy import copy,deepcopy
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
from ot208.opaque_voice_dac_shutdown import OpaqueVoiceDACShutdown,ADDRESS,READ_PC,STORE_PC,GATE_PC,PATH,KEY
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_SHUTDOWN_RUN')
    if not fw or not value:pytest.skip('external image and genuine183F62 pre-read state required')
    root=Path(value);path=root/'pre-cancel-analog13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='9b498fa6659c105a140e79600c37fd7475ec565dec88c26372a79cbea635964a'
    p=json.loads((root/'proof.json').read_text(encoding='utf-8'));assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    return load_state(OT208Machine(fw,profile),path)


@pytest.fixture
def f(actual):
    m=actual;f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,tick=m.device_clock(),route=m.voice_dac_route_requests.snapshot(),publications=[])
    f.authority=copy(m.analog_audio_power_request);f.authority.backing=deepcopy(f.authority.backing)
    def read(address,size):
        for base,buf in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(buf):return bytes(buf[address-base:address-base+size])
        pytest.fail('opaque proof attempted a functional device read')
    def publish(**kwargs):
        assert f.authority.record_voice_dac_shutdown_zero(**kwargs)is True
        f.publications.append(deepcopy(kwargs));return True
    f.args=dict(memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        source_snapshot=lambda:dict(route=deepcopy(f.route),analog=f.authority.snapshot()),
        authored_word=lambda:(f.authority.backing[ADDRESS],0x1F),record_zero=publish,device_clock=lambda:f.tick)
    f.owner=OpaqueVoiceDACShutdown(f.image,**f.args,enabled=True)
    return f


def admit(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def native(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,buf in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(buf));cpu.mem_write(base,bytes(buf))
    def reset():
        cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    return cpu,reset


def execute(f,order='board-first'):
    cpu,reset=native(f);reset();f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    def code(uc,pc,w,u):
        if pc in PATH:
            f.owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),r2=uc.reg_read(REGS[2]),
                sp=uc.reg_read(REGS[13]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR))
        if pc==GATE_PC:uc.emu_stop()
    def read(uc,k,a,w,v,u):
        assert f.owner.read_override(a,w,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))==0x13
        uc.mem_write(a,(0x13).to_bytes(w,'little'))
    def write(uc,k,a,w,v,u):
        b=lambda:f.owner.write_override(a,w,v,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
        g=lambda:f.owner.observe_guest_write(a,w,v,pc=uc.reg_read(REGS[15]))
        first,last=(b,g)if order=='board-first'else(g,b)
        first();assert not f.publications and f.authority.backing[ADDRESS]==0x13
        last();assert len(f.publications)==1 and f.authority.backing[ADDRESS]==0
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.emu_start(READ_PC|1,0,count=32)
    assert cpu.reg_read(REGS[15])==GATE_PC and cpu.reg_read(REGS[0])==0x14 and cpu.reg_read(REGS[2])==0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    assert cpu.mem_read(0,len(f.low))==f.low and cpu.mem_read(0x40000000,len(f.sram))==f.sram
    f.owner.validate_state();return cpu


@pytest.mark.parametrize('order',['board-first','global-first'])
def test_actual_native_masks_and_zero_publish_only_after_both_observers(f,order):
    old=f.authority.snapshot();route=deepcopy(f.route)
    execute(f,order);state=f.authority.snapshot()
    assert state[KEY]==f.owner._receipt and state['authored_configuration_word']==0
    assert state['partial_control_word']==dict(representative=0,known_mask=0x1F,unknown_mask=0xFFE0)
    assert f.route==route and state['captured_voice_dac_route_request']==old['captured_voice_dac_route_request']
    for k,v in old.items():
        if k not in('authored_configuration_word','partial_control_word'):assert state[k]==v


def test_all2048_upper_patterns_reach_same_zero_store_and_complete_register_flag_convergence(f):
    cpu,reset=native(f);value=[0];path=[];writes=[]
    def code(uc,pc,w,u):
        path.append(pc)
        if pc==GATE_PC:uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda uc,k,a,w,v,u:uc.mem_write(a,value[0].to_bytes(w,'little')),begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v,uc.reg_read(REGS[15]))))
    expected=f.regs[:15];expected[0]=0x14;expected[2]=0
    for upper in range(2048):
        reset();value[0]=(upper<<5)|0x13;path.clear();writes.clear();cpu.emu_start(READ_PC|1,0,count=32)
        assert path==[READ_PC,*PATH]and writes==[(ADDRESS,2,0,STORE_PC)]
        assert [cpu.reg_read(reg)for reg in REGS[:15]]==expected
        assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    assert cpu.mem_read(0,len(f.low))==f.low and cpu.mem_read(0x40000000,len(f.sram))==f.sram


@pytest.mark.parametrize('kind',['width','reg','flags','frame','task','queue','am','native-flags','code','route',
    'record','source-word','mask','typed-word'])
def test_synthetic_bad_admission_never_changes_authority_or_native_proof(f,kind):
    width=2
    if kind=='width':width=4
    elif kind=='reg':f.regs[6]=1
    elif kind=='flags':f.flags|=0x10000000
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x10]=0
    elif kind=='task':f.low[int.from_bytes(f.sram[0x6594:0x6598],'little')+12]^=1
    elif kind=='queue':f.low[0x45B80]^=1
    elif kind=='am':f.low[0x45BAC]=0
    elif kind=='native-flags':f.low[0x45B74]=1
    elif kind=='code':f.image=f.image[:0x183F64]+bytes([f.image[0x183F64]^1])+f.image[0x183F65:]
    elif kind=='route':f.route['captured_route']['value']=0x20
    elif kind=='record':f.route['captured_analog_request']=None
    elif kind=='source-word':f.authority.backing[ADDRESS]=0x1C
    elif kind=='mask':f.owner._authored=lambda:(0x13,0xFFFF)
    else:f.owner._authored=lambda:[0x13,0x1F]
    old=f.authority.snapshot();state=f.owner.snapshot()
    with pytest.raises((Trap,ValueError)):f.owner.read_override(ADDRESS,width,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])
    assert f.authority.snapshot()==old and f.owner.snapshot()==state and not f.publications


def test_intrinsic_disabled_and_unrelated_traffic_do_not_query_sources(f):
    f.owner._sources=lambda:pytest.fail('disabled/unrelated query took a source snapshot')
    f.owner.enabled=False;assert admit(f)is None
    f.owner.enabled=True;assert f.owner.read_override(0x80500100,2,pc=READ_PC)is None
    assert f.owner.write_override(ADDRESS,2,0,pc=STORE_PC)is False


def test_pending_sequence_rejects_other_device_and_ordinary_writes(f):
    assert admit(f)==0x13
    with pytest.raises(Trap):f.owner.write_override(0x80500100,2,0,pc=STORE_PC)
    with pytest.raises(Trap):f.owner.observe_guest_write(0x735C,2,0,pc=STORE_PC)
    with pytest.raises(Trap):admit(f)
    with pytest.raises(ValueError):f.owner.validate_state()


def test_retained_zero_does_not_reread_expired_frames_or_current_read_as_zero(f):
    execute(f);old=f.owner.snapshot();f.owner._read=lambda *a:pytest.fail('retained nativezero reread expired RAM')
    f.owner.validate_state();assert f.owner.snapshot()==old
    assert f.owner.read_override(ADDRESS,2,pc=READ_PC)is None


@pytest.mark.parametrize('kind',['entry','frame','context','source','receipt','gate','dual','word-mask'])
def test_retained_source_and_publication_corruption_reject(f,kind):
    execute(f)
    if kind=='entry':f.owner._entry=tuple(1 if n==6 else v for n,v in enumerate(f.owner._entry))
    elif kind=='frame':f.owner._frame=bytes(80)
    elif kind=='context':f.owner._source['native_context']['am_queue']=tuple([0]*20)
    elif kind=='source':f.owner._source['analog']['captured_voice_dac_route_request']['value']=0
    elif kind=='receipt':f.owner._receipt['proof']['source_sha256']='0'*64
    elif kind=='gate':f.owner._last_pc=STORE_PC
    elif kind=='dual':f.owner._global_store=False
    else:
        state=f.authority.snapshot();state['partial_control_word']['unknown_mask']=0
        f.owner._sources=lambda:dict(route=f.route,analog=state)
    with pytest.raises((Trap,ValueError)):f.owner.validate_state()
