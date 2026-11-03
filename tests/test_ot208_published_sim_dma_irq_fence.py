"""Actual prospective publication77 IRQ context; no invented card response."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.published_sim_dma_irq_fence import OpaquePublishedSIMDMAIRQFence,published_source,_source_valid
from ot208.opaque_idle_emi_fence import ADDRESS
from ot208.opaque_idle_emi_recovery import READ_PC,CLOBBER_PC
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
KEYS=dict(dma='dma_idle',sim_dma='sim_dma',card='virtual_sim_card',status='sim_dma_status_receipt',
    idle_fence='opaque_completed_sim_dma_fence',idle_sleep='idle_sleep',irq='interrupts',publication='sim_t0_publication_receipt')


@pytest.fixture(scope='module')
def evidence():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_PUBLICATION_RUN')
    if not image or not root:pytest.skip('external image and genuine pending-card IRQ capture required')
    root=Path(root);d=json.loads((root/'diagnostic.json').read_text())
    assert(d['instruction_admissions'],d['device_clock_ticks'],d['registers']['registers'][15])==(
        102363449,114182103,READ_PC)
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    return load_unlocked(image)[0].data,root,d


@pytest.fixture
def f(evidence):
    image,root,d=evidence
    f=SimpleNamespace(image=image,sources={k:deepcopy(d[v])for k,v in KEYS.items()},
        regs=d['registers']['registers'][:],tick=114182104,cpu=102363450,
        low=bytearray((root/'low-ram.bin').read_bytes()),sram=bytearray((root/'sram.bin').read_bytes()),flash=deepcopy(d['flash']))
    def read(a,n):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted device/unbounded memory inspection')
    f.read=read
    callbacks={name+'_snapshot':lambda key=key:deepcopy(f.sources[key])for key,name in(
        ('dma','dma'),('sim_dma','sim_dma'),('card','card'),('status','status'),('idle_fence','idle_fence'),
        ('idle_sleep','idle_sleep'),('irq','irq'),('publication','publication'))}
    f.owner=OpaquePublishedSIMDMAIRQFence(image,memory_read=lambda a,n:f.read(a,n),registers=lambda n:f.regs[n],
        bus_snapshot=lambda:dict(coherent_memory=True,pending_flash_restores=0,dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash)),
        instruction_clock=lambda:f.cpu,device_clock=lambda:f.tick,**callbacks,enabled=True)
    return f


def start(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13])


def native(f):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in((0,0x100000,f.low),(0x40000000,0xA000,f.sram),(0x08000000,0x400000,f.image),(ADDRESS,0x1000,b'')):
        u.mem_map(base,size)
        if data:u.mem_write(base,bytes(data))
    f.read=lambda a,n:bytes(u.mem_read(a,n));u.reg_write(arm.UC_ARM_REG_CPSR,0xB2)
    for reg,value in zip(REGS,f.regs):u.reg_write(reg,value)
    f.cpu,f.tick=102363449,114182103
    def sync():f.regs[:]=[u.reg_read(r)for r in REGS]
    def code(uc,pc,width,user):
        f.cpu+=1;f.tick+=1;sync()
        if pc!=READ_PC:f.owner.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],cpsr=u.reg_read(arm.UC_ARM_REG_CPSR),sp=f.regs[13])
        if pc==CLOBBER_PC:uc.emu_stop()
    def read(uc,access,a,n,value,user):
        sync();assert f.owner.read_override(a,n,pc=f.regs[15],sp=f.regs[13])==0;uc.mem_write(a,b'\0'*n)
    writes=[]
    u.hook_add(UC_HOOK_CODE,code,begin=READ_PC,end=CLOBBER_PC)
    u.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    u.hook_add(UC_HOOK_MEM_WRITE,lambda uc,access,a,n,v,user:writes.append((a,n,v)),begin=0,end=0xFFFFFFFF)
    u.emu_start(READ_PC|1,CLOBBER_PC+2,count=6)
    return u,writes


def test_actual77_publication_before_after_hashes_join_the_real_status_idle_and_wake(f):
    before=deepcopy(f.sources)
    p=published_source(**f.sources,device_tick=f.tick)
    assert _source_valid(p)
    assert(p['command_serial'],p['status_ordinal'],p['idle_discard_count'],p['sleep_sequence'],p['publication_ordinal'])==(77,26,3,192,2)
    r=p['publication_receipt']
    assert r['before_card_sha256']==f.sources['status']['eligible_receipt']['source']['card_sha256']
    assert r['response_status']==[0x9F,15] and r['deadline']==r['publication_tick']==p['wake_device_tick']==114182065
    assert f.sources==before


def test_original_native_no_store_discard_preserves_card_dma_and_appends_its_own_receipt(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    u,writes=native(f)
    assert not writes and u.reg_read(arm.UC_ARM_REG_R0)==3 and u.reg_read(arm.UC_ARM_REG_CPSR)==0xB2
    assert bytes(u.mem_read(0,0x100000))==before[1] and bytes(u.mem_read(0x40000000,0xA000))==before[2]
    assert f.sources==before[0] and len(f.owner._records)==1
    assert(f.owner._last_status_ordinal,f.owner._last_idle_count,f.owner._last_sleep_sequence)==(26,3,192)
    f.owner.validate_state()
    view=f.owner.snapshot();view['records'][0]['proof']['published_card_source']['command_serial']=0
    assert f.owner._records[0]['proof']['published_card_source']['command_serial']==77
    assert 'records'not in f.owner.trace_snapshot()
    assert bytes.fromhex(f.owner.snapshot()['records'][0]['frame_hex'])==f.owner._records[0]['frame']
    json.dumps(f.owner.snapshot());json.dumps(f.owner.trace_snapshot())
    f.regs[0]=ADDRESS;f.regs[15]=READ_PC  # Labelled replay-negative metadata.
    with pytest.raises(Trap,match='fresh actual'):start(f)


@pytest.mark.parametrize('bad',['missing-publication','no-before','before-hash','after-hash','backend-hash',
    'publication-count','publication-row','publication-bool','publication-unavailable','source-join','request',
    'status','status-count','idle-count','idle-receipt','new-dma','active-dma','card-change','sleep',
    'sleep-frame','wake-source','wake-time','wake-sequence','wake-elapsed','irq-pending','irq-asserted','irq-active','irq-mask'])
def test_missing_stale_or_different_response_source_cannot_gain_discard_credit(f,bad):
    s=f.sources;p=s['publication'];r=p['eligible_receipt']
    if bad=='missing-publication':p['eligible_receipt']=None
    elif bad=='no-before':p.update(observed_publications=0,completed_publications=0,records=[],eligible_receipt=None)
    elif bad=='before-hash':r['before_card_sha256']='0'*64
    elif bad=='after-hash':r['after_card_sha256']='0'*64
    elif bad=='backend-hash':r['after_backend_sha256']='0'*64
    elif bad=='publication-count':p['observed_publications']+=1
    elif bad=='publication-row':p['records'].clear()
    elif bad=='publication-bool':r['ordinal']=True
    elif bad=='publication-unavailable':p['unavailable_reason']='missing actual callback'
    elif bad=='source-join':r['completed_engine_source']['last_transfer_sha256']='0'*64
    elif bad=='request':s['card']['dma_request']['later_requests'][-1]['device_tick']+=1
    elif bad=='status':s['status']['eligible_receipt']=None
    elif bad=='status-count':s['status']['observed_native_global_reads']+=1
    elif bad=='idle-count':s['idle_fence']['completed_discards']=2
    elif bad=='idle-receipt':s['idle_fence']['last_bus_proof']['native_status_receipt']['ordinal']+=1
    elif bad=='new-dma':s['dma']['accepted_dma_starts']+=1
    elif bad=='active-dma':s['sim_dma']['active_transfer']={}
    elif bad=='card-change':s['card']['data_reads']+=1
    elif bad=='sleep':s['idle_sleep']['sleeping']=True
    elif bad=='sleep-frame':s['idle_sleep']['last_request']['frame_sp']-=4
    elif bad=='wake-source':s['idle_sleep']['last_wake']['hardware_lines']=[0]
    elif bad=='wake-time':s['idle_sleep']['last_wake']['time']+=1
    elif bad=='wake-sequence':s['idle_sleep']['last_wake']['request_sequence']-=1
    elif bad=='wake-elapsed':s['idle_sleep']['last_wake']['elapsed_device_ticks']+=1
    elif bad=='irq-pending':s['irq']['pending']=8
    elif bad=='irq-asserted':s['irq']['asserted']=0
    elif bad=='irq-active':s['irq']['active']=3
    elif bad=='irq-mask':s['irq']['mask']^=1
    before=deepcopy(s)
    with pytest.raises(Trap):published_source(**s,device_tick=f.tick)
    assert s==before


@pytest.mark.parametrize('phase',['t0','reset','refill','off'])
def test_other_known_card_phases_delegate_without_new_or_old_credit(f,phase):
    f.sources['card']['pending_kind']=phase
    before=deepcopy(f.sources),f.owner.snapshot()
    assert start(f)is None and(f.sources,f.owner.snapshot())==before


def test_disabled_boot_and_historical73_delegation_cannot_consume_new_receipts(f):
    f.owner.enabled=False;assert start(f)is None;f.owner.validate_state()
    f.owner.enabled=True;f.sources['sim_dma']['accepted_starts']=0;assert start(f)is None
    f.sources['sim_dma']['accepted_starts']=73;f.sources['card']['t0_commands']=73
    assert start(f)is None and f.owner.admitted_reads==0


@pytest.mark.parametrize('bad',['width','entry-clock','native-frame','native-code'])
def test_original_native_width_clock_code_and_frame_guards_remain(f,bad):
    if bad=='entry-clock':f.tick-=1
    elif bad=='native-frame':f.sram[f.regs[13]-0x40000000+0x20]^=1
    elif bad=='native-code':f.sram[0xF48]^=1
    with pytest.raises(Trap):
        if bad=='width':f.owner.read_override(ADDRESS,4,pc=READ_PC,sp=f.regs[13])
        else:start(f)


@pytest.mark.parametrize('bad',['pending','dropped','duplicate','scalar','hash','publication','frame','last-alias','last-progress','old-clock'])
def test_saved_category_requires_complete_typed_ordered_receipts(f,bad):
    native(f)
    if bad=='pending':f.owner._next_step=0
    elif bad=='dropped':f.owner._records=[]
    elif bad=='duplicate':
        f.owner._records.append(deepcopy(f.owner._records[0]));f.owner.admitted_reads=f.owner.completed_discards=2
    elif bad=='scalar':f.owner._records[0]['proof']['published_card_source']['status_ordinal']=True
    elif bad=='hash':f.owner._records[0]['proof']['published_card_source']['status_sha256']='unknown'
    elif bad=='publication':f.owner._records[0]['proof']['published_card_source']['publication_receipt']['ordinal']=True
    elif bad=='frame':f.owner._records[0]['frame']=b'\0'*40
    elif bad=='last-alias':f.owner._entry=f.owner._entry[:2]+(False,)+f.owner._entry[3:]
    elif bad=='last-progress':f.owner._last_status_ordinal=27
    elif bad=='old-clock':f.owner._records[0]['proof']['published_card_source']['native_status_read_cpu']=102363450
    with pytest.raises(ValueError):f.owner.validate_state()
