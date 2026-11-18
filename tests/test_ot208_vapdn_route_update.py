"""Original-code VAPDN24 upper10 confinement and six actual producer stores."""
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
from ot208.opaque_vapdn_route_update import OpaqueVAPDNRouteUpdate,ADDRESS,READ_PC,GATE_PC,PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VAPDN_ROUTE_UPDATE_RUN')
    if not fw or not value:pytest.skip('external image and genuine AD6AA pre-read state required')
    root=Path(value);path=root/'pre-cancel-vapdn24.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='e7f10b71041f6125418150180074074eaa20d4c6f4e233aad4f6af949d374a6f'
    p=json.loads((root/'proof.json').read_text(encoding='utf-8'));assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    return load_state(OT208Machine(fw,profile),path)


@pytest.fixture
def f(actual):
    m=actual;f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,tick=m.device_clock(),sources=m.vapdn_route_update_source_snapshot(),word=(0x24,0x3F))
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('proof source attempted a functional peripheral read')
    f.owner=OpaqueVAPDNRouteUpdate(f.image,memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        source_snapshot=lambda:deepcopy(f.sources),authored_word=lambda:f.word,device_clock=lambda:f.tick,enabled=True)
    return f


def admit(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def native(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    def reset():
        cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    return cpu,reset


def execute(f,order='board-first'):
    cpu,reset=native(f);reset();f.owner._read=cpu.mem_read
    f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    initial=f.tick;count=[0]
    def code(uc,pc,width,user):
        count[0]+=1;f.tick=initial+count[0]
        if pc in PATH:
            f.owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),r2=uc.reg_read(REGS[2]),
                sp=uc.reg_read(REGS[13]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR))
        if pc==GATE_PC:uc.emu_stop()
    def read(uc,k,a,w,v,u):
        assert(a,w,uc.reg_read(REGS[15]))==(ADDRESS,2,READ_PC)
        assert f.owner.read_override(a,w,pc=READ_PC,sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))==0x24
        uc.mem_write(a,(0x24).to_bytes(w,'little'))
    def write(uc,k,a,w,v,u):
        pc=uc.reg_read(REGS[15]);global_=lambda:f.owner.observe_guest_write(a,w,v,pc=pc)
        if a==ADDRESS:
            board=lambda:f.owner.write_override(a,w,v,pc=pc,sp=uc.reg_read(REGS[13]))
            first,last=(board,global_)if order=='board-first'else(global_,board)
            first();last()
        else:global_()
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x80000000,end=0x8FFFFFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.emu_start(READ_PC|1,0,count=256)
    assert cpu.reg_read(REGS[15])==GATE_PC and cpu.reg_read(REGS[5])==0x80500100
    f.owner.validate_state();return cpu


@pytest.mark.parametrize('order',['board-first','global-first'])
def test_native_same24_and_six_producer_stores_leave_all_old_receipts_unchanged(f,order):
    old=deepcopy(f.sources);cpu=execute(f,order)
    assert f.sources==old and f.owner._source['zero_request_sha256']==f.sources['zero']['request_sha256']
    assert 'zero'not in f.owner._source and 'analog'not in f.owner._source
    assert len(f.owner._stores)==6 and [r['width']for r in f.owner._stores]==[2,4,2,4,4,4]
    assert[(r['address'],r['value'])for r in f.owner._stores][-3:]==[(0x45B94,ADDRESS),(0x45B98,0x25),(0x45B7C,27)]
    assert int.from_bytes(cpu.mem_read(0x45B7C,4),'little')==27
    assert f.owner.read_override(ADDRESS,2,pc=READ_PC)is None


def test_all1024_upper10_patterns_have_identical_path_six_known_stores_and_final_state(f):
    cpu,reset=native(f);sample=[0];path=[];writes=[];reference=None
    def code(uc,pc,w,u):
        path.append(pc)
        if pc==GATE_PC:uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda uc,k,a,w,v,u:uc.mem_write(a,sample[0].to_bytes(w,'little')),begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v,uc.reg_read(REGS[15]))))
    modified=[]
    for upper in range(1024):
        for a,w in modified:
            if a<0x100000:cpu.mem_write(a,bytes(f.low[a:a+w]))
            elif 0x40000000<=a<0x4000A000:cpu.mem_write(a,bytes(f.sram[a-0x40000000:a-0x40000000+w]))
        reset();sample[0]=(upper<<6)|0x24;path.clear();writes.clear();cpu.emu_start(READ_PC|1,0,count=256)
        current=(list(path),list(writes),[cpu.reg_read(reg)for reg in REGS],cpu.reg_read(arm.UC_ARM_REG_CPSR))
        if reference is None:reference=current;modified=[(a,w)for a,w,v,p in writes if a!=ADDRESS]
        else:assert current==reference
    assert reference[0]==[READ_PC,*PATH]and len(reference[1])==6


def test_synthetic_stack_upper_half_is_preserved_as_ordinary_queue_data(f):
    # Counterfactual ordinary scratch, not a different live state or hardware input.
    offset=f.regs[13]-0x40000000+0x1A;f.sram[offset:offset+2]=bytes.fromhex('cdab')
    execute(f)
    assert f.owner._stores[4]['value']==0xABCD0025 and f.owner._stores[2]['value']==0x25


@pytest.mark.parametrize('kind',['width','register','flags','frame','task','queue','AM','header','zero',
    'zero-hash','zero-extra','route','word','mask','code'])
def test_changed_actual_source_or_entry_cannot_adopt_read(f,kind):
    width=2
    if kind=='width':width=4
    elif kind=='register':f.regs[0]=0
    elif kind=='flags':f.flags=0x33
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x20]^=1
    elif kind=='task':f.low[int.from_bytes(f.sram[0x6594:0x6598],'little')+12]^=1
    elif kind=='queue':f.low[0x45B7C]^=1
    elif kind=='AM':f.low[0x45BAC]=0
    elif kind=='header':f.low[0x45B2D]=1
    elif kind=='zero':f.sources['zero']['completed']=False
    elif kind=='zero-hash':f.sources['zero']['request_sha256']='0'*64
    elif kind=='zero-extra':f.sources['zero']['captured_source']={}
    elif kind=='route':f.sources['route']['captured_route']['value']=0
    elif kind=='word':f.word=(0,0x3F)
    elif kind=='mask':f.word=(0x24,0xFFFF)
    else:f.image=f.image[:0x1AD6F2]+bytes([f.image[0x1AD6F2]^1])+f.image[0x1AD6F3:]
    old=f.owner.snapshot()
    with pytest.raises((Trap,ValueError)):f.owner.read_override(ADDRESS,width,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])
    assert f.owner.snapshot()==old


def test_disabled_unrelated_and_pending_paths_have_no_generic_read_authority(f):
    f.owner.enabled=False;f.owner._sources=lambda:pytest.fail('disabled actor queried sources')
    assert admit(f)is None
    f.owner.enabled=True;assert f.owner.read_override(0x80500208,2,pc=READ_PC)is None
    f.owner._sources=lambda:deepcopy(f.sources);assert admit(f)==0x24
    with pytest.raises(Trap):admit(f)
    with pytest.raises(Trap):f.owner.observe_guest_write(0x735C,2,0,pc=READ_PC)
    with pytest.raises(ValueError):f.owner.validate_state()


def test_device_zero_passive_word_delegates_without_starting_active_route_proof(f):
    f.word = (0, 0x3F)
    f.regs[0] = f.regs[1] = 0
    f.owner._sources = lambda: pytest.fail('passive read queried prior route history')
    before = f.owner.snapshot()
    assert admit(f) is None
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('kind',['store','order','board','source','frame','header','clock','analog-hash','AM-bool','task-float'])
def test_retained_producer_rejects_changed_owned_history_without_dead_frame_reads(f,kind):
    execute(f);f.owner._read=lambda *a:pytest.fail('retained producer reread an expired frame')
    f.owner.validate_state()
    if kind=='store':f.owner._stores[4]['value']=0
    elif kind=='order':f.owner._stores[2],f.owner._stores[3]=f.owner._stores[3],f.owner._stores[2]
    elif kind=='board':f.owner._board_store=False
    elif kind=='source':f.owner._source['zero_source_sha256']='0'*64
    elif kind=='frame':f.owner._frame=bytes(128)
    elif kind=='header':f.owner._source['native_context']['afe_header_hex']='00'*0x58
    elif kind=='clock':f.owner._stores[2]['device_tick']-=1
    elif kind=='analog-hash':f.owner._source['analog_history_sha256']='0'*64
    elif kind=='AM-bool':
        q=list(f.owner._source['native_context']['am_queue']);q[1]=False
        f.owner._source['native_context']['am_queue']=tuple(q)
    else:f.owner._source['native_context']['task']['tcb']=float(f.owner._source['native_context']['task']['tcb'])
    with pytest.raises((Trap,ValueError)):f.owner.validate_state()


def test_retained_hash_joins_owned_zero_source_after_new_metadata_without_live_frame_read(f):
    execute(f);old=deepcopy(f.owner._source)
    f.sources['analog']['later_independent_metadata']={'actual_receipt':'retained elsewhere'}
    f.owner._read=lambda *a:pytest.fail('retained producer reread an expired frame')
    f.owner.validate_state()
    assert f.owner._source==old
