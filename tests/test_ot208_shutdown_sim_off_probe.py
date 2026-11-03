"""Actual external shutdown frame; isolated proof callbacks, no new SIM input."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked
from ot208.opaque_shutdown_sim_off_probe import OpaqueShutdownSIMOffProbe,ADDRESS,READ_PC,SHIFT_PC,GATE_PC
from phoneemu.errors import Trap

IDS=[getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]


@pytest.fixture(scope='module')
def actual():
    fw,capture=(os.environ.get(k)for k in('OT208_UNLOCKED_FIRMWARE','OT208_SHUTDOWN_SIM_OFF_CAPTURE'))
    if not fw or not capture:pytest.skip('external unlocked image and actual final-shutdown SIM pre-read capture required')
    path=Path(capture);d=json.loads((path/'diagnostic.json').read_text())
    image,_=load_unlocked(fw)
    assert d['registers']['registers'][15]==READ_PC and d['instruction_admissions']==221963901
    return image.data,(path/'low-ram.bin').read_bytes(),(path/'sram.bin').read_bytes(),d


@pytest.fixture
def f(actual):
    image,low,sram,d=actual;cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for a,data in((0,low),(0x40000000,sram),(0x08000000,image)):
        cpu.mem_map(a,len(data));cpu.mem_write(a,data)
    cpu.mem_map(ADDRESS,0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR,d['registers']['cpsr'])
    for n,v in enumerate(d['registers']['registers']):cpu.reg_write(IDS[n],v)
    states={name:deepcopy(d[key])for name,key in dict(sim='sim_startup',retry='virtual_sim_initial_retries',
        zero='analog_shutdown_final_zero',cleanup='opaque_afe_final_shutdown_clear',lifecycle='native_shutdown_lifecycle').items()}
    # Snapshot callbacks are isolated, explicitly labelled test doubles loaded
    # from the real capture. They never publish or manufacture device outputs.
    args=dict(memory_read=cpu.mem_read,diagnostic_memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(IDS[n]),sim_snapshot=lambda:states['sim'],retry_snapshot=lambda:states['retry'],
        final_zero_snapshot=lambda:states['zero'],cleanup_snapshot=lambda:states['cleanup'],lifecycle_snapshot=lambda:states['lifecycle'])
    owner=OpaqueShutdownSIMOffProbe(image,enabled=True,**args)
    return SimpleNamespace(cpu=cpu,owner=owner,args=args,states=states,image=image,low=low,sram=sram)


def run(f):
    reads=[];writes=[]
    def read(cpu,access,a,n,v,user):
        result=f.owner.read_override(a,n,pc=cpu.reg_read(IDS[15]),sp=cpu.reg_read(IDS[13]),r2=cpu.reg_read(IDS[2]))
        assert result==0;reads.append((a,n,result));cpu.mem_write(a,result.to_bytes(n,'little'))
    def write(cpu,access,a,n,v,user):
        writes.append((a,n,v));f.owner.observe_guest_write(a,n,v,pc=cpu.reg_read(IDS[15]))
    def code(cpu,pc,n,user):
        if f.owner.sequence_pending:
            f.owner.observe_instruction(pc,r0=cpu.reg_read(IDS[0]),r1=cpu.reg_read(IDS[1]),r2=cpu.reg_read(IDS[2]),
                cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR),sp=cpu.reg_read(IDS[13]))
        if pc==0x080F6DD8:cpu.emu_stop()
    hooks=[f.cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE,write),f.cpu.hook_add(UC_HOOK_CODE,code)]
    try:f.cpu.emu_start(READ_PC|1,0,count=20)
    finally:
        for h in hooks:f.cpu.hook_del(h)
    return reads,writes


def test_actual_native_retained_off_probe_masks_unknown_lanes_then_returns_without_commands(f):
    before=deepcopy(f.states);reads,writes=run(f)
    assert reads==[(ADDRESS,2,0)] and writes==[]
    assert f.cpu.reg_read(IDS[15])==0x080F6DD8 and f.cpu.reg_read(IDS[0])==0
    assert f.owner.snapshot()['completed'] and not f.owner.sequence_pending
    assert f.states==before
    assert bytes(f.cpu.mem_read(0,len(f.low)))==f.low
    assert bytes(f.cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert f.owner.snapshot()['physical_full_control_known_mask']==0
    assert f.owner.snapshot()['guest_writes_card_data_irqs_and_new_virtual_inputs']==0
    f.owner.validate_state()
    assert f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=0x247D4)is None


def test_default_off_and_original_startup_do_not_consult_or_take_ownership(f):
    def forbidden(*a):pytest.fail('strict actor consulted a runtime callback')
    args={k:forbidden for k in f.args}
    owner=OpaqueShutdownSIMOffProbe(f.image,**args)
    assert owner.read_override(ADDRESS,2,pc=READ_PC,sp=0x247D4)is None
    f.states['cleanup']['completed']=False
    assert f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=0x247D4)is None


@pytest.mark.parametrize('bad',['width','pc','sp','register','caller','code','task','flags','old-probe','off-store','authority','command-count','cleanup','lifecycle'])
def test_unproved_shutdown_read_retains_strict_behavior_and_no_history(f,bad):
    args=dict(address=ADDRESS,width=2,pc=READ_PC,sp=0x247D4)
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']+=2
    elif bad=='sp':args['sp']+=4
    elif bad=='register':f.cpu.reg_write(IDS[4],0)
    elif bad in('caller','code','task','flags'):
        a={'caller':0x247D4+0x24,'code':READ_PC,'task':0x24860+0x10,'flags':0x96A3D}[bad]
        f.cpu.mem_write(a,bytes([f.cpu.mem_read(a,1)[0]^1]))
    elif bad=='old-probe':f.states['retry']['zero_probes'][1]['completed']=False
    elif bad=='off-store':f.states['retry']['current_deactivation']['off_global_store_observed']=False
    elif bad=='authority':f.states['sim']['control_knowledge']['known_mask']=3
    elif bad=='command-count':f.states['sim']['control_knowledge']['accepted_writes']+=1
    elif bad=='cleanup':f.states['cleanup']['ordinary_flag_store_observed']=False
    else:f.states['lifecycle']['calls']=[{'name':'invented'}]
    with pytest.raises(Trap):f.owner.read_override(**args)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('what',['instruction','register','frame','write','device','source','read'])
def test_no_escape_or_intervening_mutation_before_mask(f,what):
    assert f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=0x247D4,r2=f.cpu.reg_read(IDS[2]))==0
    f.cpu.reg_write(IDS[0],0);f.cpu.reg_write(IDS[15],SHIFT_PC)
    if what=='write':
        with pytest.raises(Trap):f.owner.observe_guest_write(0,1,0,pc=SHIFT_PC)
    elif what=='device':
        with pytest.raises(Trap):f.owner.write_override(ADDRESS,2,0,pc=SHIFT_PC)
    elif what=='read':
        with pytest.raises(Trap):f.owner.read_override(ADDRESS+4,2,pc=SHIFT_PC,sp=0x247D4)
    else:
        if what=='register':f.cpu.reg_write(IDS[1],0)
        elif what=='frame':f.cpu.mem_write(0x247D4,b'\0')
        elif what=='source':f.states['sim']['control_knowledge']['accepted_writes']+=1
        with pytest.raises(Trap):f.owner.observe_instruction(SHIFT_PC+2 if what=='instruction'else SHIFT_PC,
            r0=0,r1=f.cpu.reg_read(IDS[1]),r2=f.cpu.reg_read(IDS[2]),cpsr=0x80000033,sp=0x247D4)
    assert f.owner.sequence_pending


@pytest.mark.parametrize('bad',['register','frame','proof','phase','flags','enabled'])
def test_captured_scalar_state_cannot_drop_or_rewrite_its_provenance(f,bad):
    run(f)
    if bad=='register':f.owner._entry=(0,)+f.owner._entry[1:]
    elif bad=='frame':f.owner._frame=b'\0'
    elif bad=='proof':f.owner._proof['sim']['control_knowledge']['accepted_writes']=0
    elif bad=='phase':f.owner._next=READ_PC
    elif bad=='flags':f.owner._flags=None
    else:f.owner.enabled=False
    with pytest.raises(ValueError):f.owner.validate_state()


def test_all_16384_upper_patterns_and_native_fast_return_converge_without_any_store(f):
    """Exhaustive mathematical alternatives, not supplied hardware responses."""
    base=f.cpu.context_save();stores=[]
    def write(cpu,access,a,n,v,user):stores.append((a,n,v))
    def stop(cpu,pc,n,user):cpu.emu_stop()
    hooks=[f.cpu.hook_add(UC_HOOK_MEM_WRITE,write),
        f.cpu.hook_add(UC_HOOK_CODE,stop,begin=0x080F6DD8,end=0x080F6DD8)]
    golden=None
    try:
        for word in range(0,0x10000,4):
            f.cpu.context_restore(base);f.cpu.mem_write(ADDRESS,word.to_bytes(2,'little'));stores.clear()
            f.cpu.emu_start(READ_PC|1,0,count=12)
            current=tuple(f.cpu.reg_read(r)for r in IDS)+(f.cpu.reg_read(arm.UC_ARM_REG_CPSR),)
            if golden is None:golden=current
            assert current==golden and current[15]==0x080F6DD8 and stores==[]
    finally:
        for h in hooks:f.cpu.hook_del(h)
