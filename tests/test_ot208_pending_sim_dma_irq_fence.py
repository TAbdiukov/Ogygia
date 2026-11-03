"""First actual pending-card category context and labelled metadata negatives."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.pending_sim_dma_irq_fence import OpaquePendingSIMDMAIRQFence,pending_source,_source_valid
from ot208.opaque_idle_emi_fence import ADDRESS
from ot208.opaque_idle_emi_recovery import READ_PC,CLOBBER_PC
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
KEYS=dict(dma='dma_idle',sim_dma='sim_dma',card='virtual_sim_card',status='sim_dma_status_receipt',
    idle_fence='opaque_completed_sim_dma_fence',idle_sleep='idle_sleep',irq='interrupts',tdma='tdma_clock')


@pytest.fixture(scope='module')
def evidence():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_PENDING_SIM_IRQ_RUN')
    if not image or not root:pytest.skip('external image and genuine pending-card IRQ capture required')
    root=Path(root);d=json.loads((root/'diagnostic.json').read_text())
    assert(d['instruction_admissions'],d['device_clock_ticks'],d['registers']['registers'][15])==(
        102351254,114028230,READ_PC)
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    return load_unlocked(image)[0].data,root,d


@pytest.fixture
def f(evidence):
    image,root,d=evidence
    f=SimpleNamespace(image=image,sources={k:deepcopy(d[v])for k,v in KEYS.items()},
        regs=d['registers']['registers'][:],tick=114028231,cpu=102351255,
        low=bytearray((root/'low-ram.bin').read_bytes()),sram=bytearray((root/'sram.bin').read_bytes()),flash=deepcopy(d['flash']))
    # JSON renders these native snapshot integer keys as strings; restore only
    # their actual public interface, never a guest/device state or receipt.
    timed=f.sources['tdma']['timed_events']
    for key in('active_interrupt_positions','irq_levels'):
        timed[key]={int(k):v for k,v in timed[key].items()}
    def read(a,n):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted device/unbounded memory inspection')
    f.read=read
    callbacks={name+'_snapshot':lambda key=key:deepcopy(f.sources[key])for key,name in(
        ('dma','dma'),('sim_dma','sim_dma'),('card','card'),('status','status'),('idle_fence','idle_fence'),
        ('idle_sleep','idle_sleep'),('irq','irq'),('tdma','tdma'))}
    f.owner=OpaquePendingSIMDMAIRQFence(image,memory_read=lambda a,n:f.read(a,n),registers=lambda n:f.regs[n],
        bus_snapshot=lambda:dict(coherent_memory=True,pending_flash_restores=0,dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash)),
        instruction_clock=lambda:f.cpu,device_clock=lambda:f.tick,**callbacks,enabled=True)
    return f


def start(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13])


def test_actual_n76_sources_match_status22_idle2_with_card_still_pending_and_real_ctirq1(f):
    before=deepcopy(f.sources)
    p=pending_source(**f.sources,device_tick=f.tick)
    assert _source_valid(p)
    assert(p['command_serial'],p['status_ordinal'],p['idle_discard_count'],p['sleep_sequence'])==(76,22,2,190)
    assert p['completed_engine_source']==f.sources['status']['eligible_receipt']['source']
    assert p['wake_device_tick']==114028192 and p['card_response_deadline']==114033007
    assert p['tdma_pulse'][1]['instruction']==114028224 and p['tdma_ctirq1_count']==320
    assert f.sources==before and f.sources['card']['t0_commands']==75
    assert f.sources['card']['pending_kind']=='t0' and not f.sources['card']['irq_asserted']


@pytest.mark.parametrize('bad',['status','status-count','idle-count','idle-receipt','new-dma','active-dma',
    'card-response','card-deadline','card-history','sleep','sleep-frame','wake-source','wake-time',
    'wake-sequence','wake-elapsed','irq-pending','irq-asserted','irq-active','irq-mask',
    'tdma-disabled','tdma-wrap','tdma-ratio','pulse-kind','pulse-source','pulse-assertion',
    'pulse-width','pulse-position','pulse-count','pulse-validation','pulse-level','pulse-key-alias','level-key-alias'])
def test_other_card_dma_idle_irq_or_pulse_history_stays_diagnostic(f,bad):
    s=f.sources;timed=s['tdma']['timed_events']
    if bad=='status':s['status']['eligible_receipt']=None
    elif bad=='status-count':s['status']['observed_native_global_reads']+=1
    elif bad=='idle-count':s['idle_fence']['completed_discards']=1
    elif bad=='idle-receipt':s['idle_fence']['last_bus_proof']['native_status_receipt']['ordinal']+=1
    elif bad=='new-dma':s['dma']['accepted_dma_starts']+=1
    elif bad=='active-dma':s['sim_dma']['active_transfer']={}
    elif bad=='card-response':s['card'].update(pending_kind=None,t0_commands=76,irq_asserted=True)
    elif bad=='card-deadline':s['card']['next_deadline']=f.tick
    elif bad=='card-history':s['card']['data_reads']+=1
    elif bad=='sleep':s['idle_sleep']['sleeping']=True
    elif bad=='sleep-frame':s['idle_sleep']['last_request']['frame_sp']-=4
    elif bad=='wake-source':s['idle_sleep']['last_wake']['hardware_lines']=[3]
    elif bad=='wake-time':s['idle_sleep']['last_wake']['time']+=1
    elif bad=='wake-sequence':s['idle_sleep']['last_wake']['request_sequence']-=1
    elif bad=='wake-elapsed':s['idle_sleep']['last_wake']['elapsed_device_ticks']+=1
    elif bad=='irq-pending':s['irq']['pending']=0
    elif bad=='irq-asserted':s['irq']['asserted']=1
    elif bad=='irq-active':s['irq']['active']=0
    elif bad=='irq-mask':s['irq']['mask']^=1
    elif bad=='tdma-disabled':timed['enabled']=0
    elif bad=='tdma-wrap':s['tdma']['wrap']=4998
    elif bad=='tdma-ratio':s['tdma']['instructions_per_qbit']=31
    elif bad=='pulse-kind':timed['recent'][-1]['kind']='dtirq_timing_request'
    elif bad=='pulse-source':timed['recent'][-1]['logical_source']=2
    elif bad=='pulse-assertion':timed['recent'][-2]['asserted']=1
    elif bad=='pulse-width':timed['recent'][-1]['instruction']+=1
    elif bad=='pulse-position':timed['active_interrupt_positions'][0x80200014]+=1
    elif bad=='pulse-count':timed['event_counts']['ctirq1']=True
    elif bad=='pulse-validation':timed['validation_count']=False
    elif bad=='pulse-level':timed['irq_levels'][1]=True
    elif bad=='pulse-key-alias':timed['active_interrupt_positions']={str(k):v for k,v in timed['active_interrupt_positions'].items()}
    elif bad=='level-key-alias':timed['irq_levels']={True:False,2:False}
    before=deepcopy(s)
    with pytest.raises(Trap):pending_source(**s,device_tick=f.tick)
    assert s==before


def native(f):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in((0,0x100000,f.low),(0x40000000,0xA000,f.sram),(0x08000000,0x400000,f.image),(ADDRESS,0x1000,b'')):
        u.mem_map(base,size)
        if data:u.mem_write(base,bytes(data))
    f.read=lambda a,n:bytes(u.mem_read(a,n));u.reg_write(arm.UC_ARM_REG_CPSR,0xB2)
    for reg,value in zip(REGS,f.regs):u.reg_write(reg,value)
    f.cpu,f.tick=102351254,114028230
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


def test_original_native_no_store_discard_appends_one_detached_receipt_without_new_status(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    u,writes=native(f)
    assert not writes and u.reg_read(arm.UC_ARM_REG_R0)==3 and u.reg_read(arm.UC_ARM_REG_CPSR)==0xB2
    assert bytes(u.mem_read(0,0x100000))==before[1] and bytes(u.mem_read(0x40000000,0xA000))==before[2]
    assert f.sources==before[0] and len(f.owner._records)==1
    assert(f.owner._last_status_ordinal,f.owner._last_idle_count,f.owner._last_sleep_sequence)==(22,2,190)
    f.owner.validate_state()
    view=f.owner.snapshot();view['records'][0]['proof']['pending_card_source']['command_serial']=0
    assert f.owner._records[0]['proof']['pending_card_source']['command_serial']==76
    assert 'records'not in f.owner.trace_snapshot()
    assert bytes.fromhex(f.owner.snapshot()['records'][0]['frame_hex'])==f.owner._records[0]['frame']
    json.dumps(f.owner.snapshot());json.dumps(f.owner.trace_snapshot())
    # Labelled replay-negative registers, not another executed native request.
    f.regs[0]=ADDRESS;f.regs[15]=READ_PC
    with pytest.raises(Trap,match='fresh actual'):start(f)


def test_intrinsic_off_and_original_boot_delegation_do_not_create_receipts(f):
    f.owner.enabled=False;assert start(f)is None;f.owner.validate_state()
    f.owner.enabled=True;f.sources['sim_dma']['accepted_starts']=0
    assert start(f)is None;f.owner.validate_state()


@pytest.mark.parametrize('phase',[None,'reset','refill','off'])
def test_actual_non_t0_card_phase_delegates_without_mutating_old_or_new_history(f,phase):
    # Synthetic category-selection metadata. The None phase is the legitimate
    # older n73/9404 response category; its own reader retains all its guards.
    f.sources['card']['pending_kind']=phase
    before=deepcopy(f.sources),f.owner.snapshot(),f.cpu,f.tick
    assert start(f)is None
    assert(f.sources,f.owner.snapshot(),f.cpu,f.tick)==before
    f.owner.validate_state()


def test_genuine_n73_response_delegates_and_the_unchanged_older_reader_still_proves_it(f):
    supplied=os.environ.get('OT208_COMPLETED_DMA_IRQ_RUN')
    if not supplied:pytest.skip('external genuine n73 response IRQ capture required')
    root=Path(supplied);d=json.loads((root/'diagnostic.json').read_text())
    assert(d['instruction_admissions'],d['device_clock_ticks'])==(102034077,113588461)
    f.sources={k:deepcopy(d[v])for k,v in KEYS.items()}
    for key in('active_interrupt_positions','irq_levels'):
        f.sources['tdma']['timed_events'][key]={int(k):v for k,v in f.sources['tdma']['timed_events'][key].items()}
    f.regs[:]=d['registers']['registers'];f.cpu,f.tick=102034078,113588462
    f.low[:]=(root/'low-ram.bin').read_bytes();f.sram[:]=(root/'sram.bin').read_bytes()
    before=deepcopy(f.sources),f.owner.snapshot()
    assert start(f)is None
    assert(f.sources,f.owner.snapshot())==before
    from ot208.completed_sim_dma_irq_fence import OpaqueCompletedSIMDMAIRQFence
    callbacks={name+'_snapshot':lambda key=key:deepcopy(f.sources[key])for key,name in(
        ('dma','dma'),('sim_dma','sim_dma'),('card','card'),('status','status'),('idle_fence','idle_fence'),
        ('idle_sleep','idle_sleep'),('irq','irq'))}
    old=OpaqueCompletedSIMDMAIRQFence(f.image,memory_read=lambda a,n:f.read(a,n),registers=lambda n:f.regs[n],
        bus_snapshot=lambda:dict(coherent_memory=True,pending_flash_restores=0,dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash)),
        instruction_clock=lambda:f.cpu,device_clock=lambda:f.tick,**callbacks,enabled=True)
    # Isolated existing component admission, not another live request/input.
    assert old.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13])==0 and old.sequence_pending
    assert f.sources==before[0] and f.owner.admitted_reads==0


@pytest.mark.parametrize('bad',['missing-phase','missing-card','pending-bad-history','malformed-phase'])
def test_unavailable_or_unproved_pending_card_source_cannot_gain_category_credit(f,bad):
    if bad=='missing-phase':f.sources['card'].pop('pending_kind')
    elif bad=='missing-card':f.owner._card=lambda:None
    elif bad=='malformed-phase':f.sources['card']['pending_kind']=False
    else:f.sources['card']['data_reads']+=1
    before=deepcopy(f.sources),f.owner.snapshot()
    with pytest.raises(Trap):start(f)
    assert f.sources==before[0] and f.owner.admitted_reads==0 and not f.owner._records


@pytest.mark.parametrize('bad',['width','entry-clock','native-frame','native-code'])
def test_native_width_clock_code_and_frame_stay_strict(f,bad):
    if bad=='entry-clock':f.tick-=1
    elif bad=='native-frame':f.sram[f.regs[13]-0x40000000+0x20]^=1
    elif bad=='native-code':f.sram[0xF48]^=1
    with pytest.raises(Trap):
        if bad=='width':f.owner.read_override(ADDRESS,4,pc=READ_PC,sp=f.regs[13])
        else:start(f)


@pytest.mark.parametrize('bad',['pending','dropped','duplicate','scalar','hash','pulse','frame','last-alias','last-progress','limit','old-clock'])
def test_partial_missing_replayed_or_corrupt_append_only_component_history_is_rejected(f,bad):
    native(f)
    if bad=='pending':f.owner._next_step=0
    elif bad=='dropped':f.owner._records=[]
    elif bad=='duplicate':
        f.owner._records.append(deepcopy(f.owner._records[0]));f.owner.admitted_reads=f.owner.completed_discards=2
    elif bad=='scalar':f.owner._records[0]['proof']['pending_card_source']['status_ordinal']=True
    elif bad=='hash':f.owner._records[0]['proof']['pending_card_source']['status_sha256']='unknown'
    elif bad=='pulse':f.owner._records[0]['proof']['pending_card_source']['tdma_pulse'][1]['instruction']+=1
    elif bad=='frame':f.owner._records[0]['frame']=b'\0'*40
    elif bad=='last-alias':f.owner._entry=f.owner._entry[:2]+(False,)+f.owner._entry[3:]
    elif bad=='last-progress':f.owner._last_status_ordinal=23
    elif bad=='limit':f.owner._records*=513
    elif bad=='old-clock':f.owner._records[0]['proof']['pending_card_source']['native_status_read_cpu']=102351256
    with pytest.raises(ValueError):f.owner.validate_state()


def test_finite_runtime_cap_cannot_mint_more_credit_even_with_other_eligible_metadata(f):
    f.owner._records=[None]*512  # Labelled exhausted-counter negative, not native receipts.
    before=deepcopy(f.sources)
    with pytest.raises(Trap,match='finite512'):start(f)
    assert f.sources==before
