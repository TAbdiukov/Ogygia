"""Actual saved IRQ context plus detached metadata/native component fixtures."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.completed_sim_dma_irq_fence import OpaqueCompletedSIMDMAIRQFence, response_source
from ot208.opaque_idle_emi_fence import ADDRESS
from ot208.opaque_idle_emi_recovery import READ_PC, CLOBBER_PC
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
KEYS=dict(dma='dma_idle',sim_dma='sim_dma',card='virtual_sim_card',status='sim_dma_status_receipt',
    idle_fence='opaque_completed_sim_dma_fence',idle_sleep='idle_sleep',irq='interrupts')


@pytest.fixture(scope='module')
def evidence():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_COMPLETED_DMA_IRQ_RUN')
    if not image or not root:pytest.skip('external image and genuine SIM IRQ pre-read capture required')
    root=Path(root);d=json.loads((root/'diagnostic.json').read_text())
    assert (d['instruction_admissions'],d['device_clock_ticks'],d['registers']['registers'][15])==(
        102034077,113588461,READ_PC)
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    return load_unlocked(image)[0].data,root,d


@pytest.fixture
def f(evidence):
    image,root,d=evidence
    f=SimpleNamespace(image=image,sources={k:deepcopy(d[v])for k,v in KEYS.items()},
        regs=d['registers']['registers'][:],tick=113588462,cpu=102034078,
        low=bytearray((root/'low-ram.bin').read_bytes()),sram=bytearray((root/'sram.bin').read_bytes()),
        flash=deepcopy(d['flash']))
    def read(a,n):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted a device or unbounded read')
    f.read=read
    callbacks={name+'_snapshot':lambda key=key:deepcopy(f.sources[key])for key,name in (
        ('dma','dma'),('sim_dma','sim_dma'),('card','card'),('status','status'),
        ('idle_fence','idle_fence'),('idle_sleep','idle_sleep'),('irq','irq'))}
    f.owner=OpaqueCompletedSIMDMAIRQFence(image,memory_read=lambda a,n:f.read(a,n),registers=lambda n:f.regs[n],
        bus_snapshot=lambda:dict(coherent_memory=True,pending_flash_restores=0,
            dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash)),
        instruction_clock=lambda:f.cpu,device_clock=lambda:f.tick,**callbacks,enabled=True)
    return f


def start(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def test_actual_sources_keep_73_complete_transfers_the_original_idle_receipt_and_real_response(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    p=response_source(**f.sources,device_tick=f.tick)
    assert p['command_serial']==73 and p['native_status_ordinal']==13 and p['native_idle_discard']==1
    assert p['native_sleep_sequence']==187 and p['wake_device_tick']==113588423
    assert p['retained_pre_response_card_sha256']==f.sources['status']['eligible_receipt']['source']['card_sha256']
    assert f.sources['card']['registers']['0x80140068']==0x94
    assert f.sources['card']['registers']['0x8014006c']==4
    assert f.sources['sim_dma']['registers']['0x80030518']==0x8000
    assert 'stop_pc'not in f.sources['sim_dma']['completed_transfers'][-1]
    assert (f.sources,bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('bad',['status-lost','status-counter','status-bool','idle-lost','idle-source',
    'dma-starts','dma-quiet','dma-active','dma-stop','dma-cleanup','response-count',
    'response-sw1','response-sw2','response-irq','response-pending','response-bytes',
    'response-tx','response-other-field','backend-count','backend-selected','journal',
    'sleep-sequence','sleep-pending','sleep-store','wake-clock','wake-lines','wake-elapsed',
    'wake-observation','irq-line','irq-active','irq-mode'])
def test_any_unproved_response_evolution_or_dma_idle_irq_history_stays_diagnostic(f,bad):
    s=f.sources
    if bad=='status-lost':s['status']['eligible_receipt']=None
    elif bad=='status-counter':s['status']['observed_native_global_reads']+=1
    elif bad=='status-bool':s['status']['eligible_receipt']['source']['retained_start_word']=True
    elif bad=='idle-lost':s['idle_fence']['completed_discards']=0
    elif bad=='idle-source':s['idle_fence']['last_bus_proof']['completed_sim_dma_source']['card_sha256']='0'*64
    elif bad=='dma-starts':s['dma']['accepted_dma_starts']+=1
    elif bad=='dma-quiet':s['dma'].update(known_quiet=True,global_status=0)
    elif bad=='dma-active':s['sim_dma']['active_transfer']={}
    elif bad=='dma-stop':s['sim_dma']['registers']['0x80030518']=0
    elif bad=='dma-cleanup':s['sim_dma']['completed_transfers'][-1]['stop_pc']=0x08187C48
    elif bad=='response-count':s['card']['t0_commands']=74
    elif bad=='response-sw1':s['card']['registers']['0x80140068']=0x90
    elif bad=='response-sw2':s['card']['registers']['0x8014006c']=0
    elif bad=='response-irq':s['card']['irq_asserted']=False
    elif bad=='response-pending':s['card']['pending_kind']='t0'
    elif bad=='response-bytes':s['card']['data_reads']+=1
    elif bad=='response-tx':s['card']['tx']=[0xA0]
    elif bad=='response-other-field':s['card']['status_reads']+=1
    elif bad=='backend-count':s['card']['card']['transactions']=74
    elif bad=='backend-selected':s['card']['card']['selected']='0x7f43'
    elif bad=='journal':s['card']['recent'].pop()
    elif bad=='sleep-sequence':s['idle_sleep']['requests']=188
    elif bad=='sleep-pending':s['idle_sleep']['sleeping']=True
    elif bad=='sleep-store':s['idle_sleep']['last_request']['committed_cpsr']=0xB2
    elif bad=='wake-clock':s['idle_sleep']['last_wake']['time']+=1
    elif bad=='wake-lines':s['idle_sleep']['last_wake']['hardware_lines']=[True]
    elif bad=='wake-elapsed':s['idle_sleep']['last_wake']['elapsed_device_ticks']+=1
    elif bad=='wake-observation':s['idle_sleep']['last_irq_observation']['eligible_mask']=1
    elif bad=='irq-line':s['irq']['asserted']=2
    elif bad=='irq-active':s['irq']['active']=3
    elif bad=='irq-mode':s['irq']['mode']^=8
    before=deepcopy(s)
    with pytest.raises(Trap):response_source(**s,device_tick=f.tick)
    assert s==before


def test_default_off_boot_delegation_and_unissued_metadata_are_preserved(f):
    f.owner.enabled=False
    assert start(f)is None;f.owner.validate_state()
    f.owner.enabled=True;f.sources['sim_dma']['accepted_starts']=0
    assert start(f)is None;f.owner.validate_state()


@pytest.mark.parametrize('bad',['width','clock','frame','helper','caller','veneer','state3'])
def test_original_raw_frame_clock_and_width_guards_are_not_relaxed(f,bad):
    if bad=='clock':f.tick-=1
    elif bad=='frame':f.sram[f.regs[13]-0x40000000+0x20]^=1
    elif bad=='helper':f.sram[0xF48]^=1
    elif bad=='caller':f.sram[0xD78]^=1
    elif bad=='veneer':f.sram[0x4758]^=1
    elif bad=='state3':f.sram[0x6130]=2
    with pytest.raises(Trap):
        if bad=='width':f.owner.read_override(ADDRESS,4,pc=READ_PC,sp=f.regs[13])
        else:start(f)
    assert f.owner.admitted_reads==0


def native(f):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in ((0,0x100000,f.low),(0x40000000,0xA000,f.sram),(0x08000000,0x400000,f.image),
            (ADDRESS,0x1000,b'')):
        u.mem_map(base,size)
        if data:u.mem_write(base,bytes(data))
    f.read=lambda a,n:bytes(u.mem_read(a,n))
    u.reg_write(arm.UC_ARM_REG_CPSR,0xB2)
    for reg,value in zip(REGS,f.regs):u.reg_write(reg,value)
    f.cpu=102034077;f.tick=113588461
    def sync():f.regs[:]=[u.reg_read(r)for r in REGS]
    def code(uc,pc,width,user):
        f.cpu+=1;f.tick+=1;sync()
        if pc!=READ_PC:
            f.owner.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],
                cpsr=u.reg_read(arm.UC_ARM_REG_CPSR),sp=f.regs[13])
        if pc==CLOBBER_PC:uc.emu_stop()
    def read(uc,access,a,n,value,user):
        sync();assert f.owner.read_override(a,n,pc=f.regs[15],sp=f.regs[13])==0
        uc.mem_write(a,b'\0'*n)
    writes=[]
    u.hook_add(UC_HOOK_CODE,code,begin=READ_PC,end=CLOBBER_PC)
    u.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    u.hook_add(UC_HOOK_MEM_WRITE,lambda uc,access,a,n,v,user:writes.append((a,n,v)),begin=0,end=0xFFFFFFFF)
    u.emu_start(READ_PC|1,CLOBBER_PC+2,count=6)
    return u,writes


def test_original_native_ldrh_movs3_converges_without_guest_store_or_any_new_dma_card_effect(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    u,writes=native(f)
    assert not writes and u.reg_read(arm.UC_ARM_REG_R0)==3
    assert u.reg_read(arm.UC_ARM_REG_CPSR)==0xB2 and u.reg_read(arm.UC_ARM_REG_PC)==CLOBBER_PC
    assert bytes(u.mem_read(0,0x100000))==before[1]
    assert bytes(u.mem_read(0x40000000,0xA000))==before[2] and f.sources==before[0]
    assert f.owner.admitted_reads==f.owner.completed_discards==1
    f.owner.validate_state()
    view=f.owner.snapshot();view['last_bus_proof']['completed_sim_response_source']['command_serial']=0
    assert f.owner.snapshot()['last_bus_proof']['completed_sim_response_source']['command_serial']==73
    with pytest.raises(Trap,match='only one'):start(f)


@pytest.mark.parametrize('bad',['pending','lost-source','bad-source','lost-frame','count','extra-store','timestamp',
    'entry-register','saved-return'])
def test_partial_or_corrupt_completed_component_state_is_diagnostic(f,bad):
    native(f)
    if bad=='pending':f.owner._next_step=0
    elif bad=='lost-source':f.owner._bus_proof.pop('completed_sim_response_source')
    elif bad=='bad-source':f.owner._bus_proof['completed_sim_response_source']['command_serial']=True
    elif bad=='lost-frame':f.owner._frame=None
    elif bad=='count':f.owner.completed_discards=0
    elif bad=='extra-store':f.owner.native_known_stores=1
    elif bad=='timestamp':f.owner._bus_proof['irq_read_device_tick']+=1
    elif bad=='entry-register':f.owner._entry=(0,)+f.owner._entry[1:]
    elif bad=='saved-return':f.owner._frame=f.owner._frame[:0x24]+b'\0'*4
    with pytest.raises(ValueError):f.owner.validate_state()
