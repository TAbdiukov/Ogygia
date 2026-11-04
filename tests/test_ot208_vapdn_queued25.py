"""Actual queued native command25, with no new read or virtual input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_vapdn_route_update import OpaqueVAPDNRouteUpdate,ADDRESS,QUEUED_PC,SOURCE_KEYS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VAPDN_QUEUED25_RUN')
    if not firmware or not value:pytest.skip('external image and genuine queued25 pre-store archive required')
    root=Path(value);path=root/'pre-queued-vapdn25.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='755eb1906796199ac039daedf6354680ef8f88284d72982f3154adc13ea6dd4f'
    proof=json.loads((root/'proof.json').read_text(encoding='utf-8'))
    assert proof['error']is None and proof['source_changes']==[] and proof['fullgraph_comparison']['equal']
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    return load_state(OT208Machine(firmware,profile),path)


@pytest.fixture
def f(actual):
    m=actual;f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,tick=m.device_clock()+1,word=(0x24,0x3F),sources=m.vapdn_route_update_source_snapshot())
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('queued25 queried functional MMIO instead of ordinary provenance')
    f.owner=OpaqueVAPDNRouteUpdate(f.image,memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        source_snapshot=lambda:deepcopy(f.sources),authored_word=lambda:f.word,device_clock=lambda:f.tick,enabled=True)
    for name,value in m.opaque_vapdn_route_update.__dict__.items():
        if name not in('_image','_read','_regs','_cpsr','_sources','_authored','_clock'):
            setattr(f.owner,name,deepcopy(value))
    return f


def decode(f,*,width=2,value=0x25,pc=QUEUED_PC,sp=0x40005C14):
    return f.owner.write_override(ADDRESS,width,value,pc=pc,sp=sp)


def native(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for a,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(a,len(data));cpu.mem_write(a,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(REGS[n]);f.owner._cpsr=lambda:cpu.reg_read(arm.UC_ARM_REG_CPSR)
    def write(uc,k,a,w,v,u):
        assert(a,w,v,uc.reg_read(REGS[15]))==(ADDRESS,2,0x25,QUEUED_PC)
        assert f.owner.claims_pending_native_output(a,w,v,pc=QUEUED_PC)
        assert decode(f);f.word=(0x25,0x3F)  # Canonical Board handling of this actual CPU output.
    cpu.hook_add(UC_HOOK_MEM_WRITE,write);cpu.emu_start(QUEUED_PC|1,0,count=1)
    return cpu


def test_original_native_strh_retains_first_producer_and_old_sources_byte_for_byte(f):
    producer=deepcopy(f.owner.__dict__);sources=deepcopy(f.sources);cpu=native(f)
    assert cpu.reg_read(REGS[15])==QUEUED_PC+2 and bytes(cpu.mem_read(ADDRESS,2))==b'\x25\0'
    row=f.owner.validate_queued_output(current_word=f.word)
    assert row['value']==0x25 and row['proof']['register_queue'][:2]==(27,27)
    assert row['proof']['register_queue'][6:8]==(ADDRESS,0x25) and row['proof']['am_queue'][:4]==(2,0,27,27)
    assert {k:f.owner._source[k]for k in SOURCE_KEYS}==producer['_source'] and f.sources==sources
    for key in('_entry','_flags','_frame','_last_pc','_read_tick','_board_tick','_stores'):
        assert getattr(f.owner,key)==producer[key]
    f.owner._read=lambda *args:pytest.fail('retained command reread expired native RAM')
    f.sources['analog']['synthetic_later_metadata']=1
    assert f.owner.validate_queued_output(current_word=f.word)==row
    with pytest.raises(Trap):decode(f)


@pytest.mark.parametrize('kind',['width','value','SP','register','frame','slot','cursor','AM','flags','task',
    'task-header','task-self','code','word','mask','producer','producer-store','source'])
def test_wrong_or_missing_native_producer_consumer_never_changes_owner(f,kind):
    width,value,sp=2,0x25,0x40005C14
    if kind=='width':width=4
    elif kind=='value':value=0x24
    elif kind=='SP':sp-=4
    elif kind=='register':f.regs[1]=0x80500208
    elif kind=='frame':f.sram[0x5C14+0x10]^=1
    elif kind=='slot':f.low[0x45B94]^=1
    elif kind=='cursor':f.low[0x45B80]-=1
    elif kind=='AM':f.low[0x45BAC]^=1
    elif kind=='flags':f.low[0x45B78]=0
    elif kind=='task':f.sram[0x6594]^=4
    elif kind=='task-header':f.low[0x29490+12]^=1
    elif kind=='task-self':f.low[0x29490+0x80]^=4
    elif kind=='code':f.image=f.image[:0xD8EAA]+bytes([f.image[0xD8EAA]^1])+f.image[0xD8EAB:]
    elif kind=='word':f.word=(0,0x3F)
    elif kind=='mask':f.word=(0x24,0xFFFF)
    elif kind=='producer':f.owner._completed=False
    elif kind=='producer-store':f.owner._stores.pop()
    else:f.sources['zero']['post_analog_sha256']='0'*64
    old=f.owner.snapshot()
    with pytest.raises((Trap,ValueError)):decode(f,width=width,value=value,sp=sp)
    assert f.owner.snapshot()==old


def test_routing_is_cheap_and_disabled_unissued_wrong_port_cannot_grant_output(f):
    f.owner._sources=lambda:pytest.fail('early routing queried full source history')
    assert not f.owner.claims_pending_native_output(0x80500208,2,0x25,pc=QUEUED_PC)
    assert not f.owner.claims_pending_native_output(ADDRESS,2,0x25,pc=QUEUED_PC+2)
    assert not decode(f,pc=QUEUED_PC+2)
    f.owner.enabled=False;assert not decode(f)
    f.owner.enabled=True;f.owner._issued=False;assert not decode(f)


@pytest.mark.parametrize('kind',['producer-hash','slot','width','task','AM-bool','clock','missing'])
def test_retained_queued_output_requires_complete_typed_history(f,kind):
    assert decode(f);f.word=(0x25,0x3F)
    f.owner._read=lambda *args:pytest.fail('retained command reread native RAM')
    assert f.owner.validate_queued_output(current_word=f.word)
    row=f.owner._source['queued_output'];p=row['proof']
    if kind=='producer-hash':p['producer_sha256']='0'*64
    elif kind=='slot':q=list(p['register_queue']);q[6]^=1;p['register_queue']=tuple(q)
    elif kind=='width':row['width']=4
    elif kind=='task':p['task']['self_link']+=4
    elif kind=='AM-bool':q=list(p['am_queue']);q[1]=False;p['am_queue']=tuple(q)
    elif kind=='clock':p['device_tick']=f.owner._read_tick
    else:f.owner._source.pop('queued_output')
    with pytest.raises(ValueError):f.owner.validate_queued_output(current_word=f.word)
