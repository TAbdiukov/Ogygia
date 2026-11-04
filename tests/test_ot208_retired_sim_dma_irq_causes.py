"""Actual CTIRQ1 continuation with the genuine retained CTIRQ2 receipt.

Component negatives use detached metadata copies of a normally loaded state.
The isolated CPU does not publish an IRQ, status, card byte or completion.
"""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.retired_sim_dma_irq_fence import retired_irq_source,_source_valid,CTIRQ1_V2,CTIRQ2_V1
from ot208.opaque_idle_emi_fence import ADDRESS
from ot208.opaque_idle_emi_recovery import READ_PC,CLOBBER_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_RETIRED_SIM_CTIRQ1_RUN')
    if not firmware or not value:pytest.skip('external image and genuine retired139 CTIRQ1 pre-read state required')
    root=Path(value);path=root/'pre-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='aa8a4bdcf6c681d5498a4a9aeef3bed11d10bc2d91bf80a3e88a6fb1684acbf5'
    proof=json.loads((root/'proof.json').read_text());assert proof['source_changes']==[] and proof['error'] is None
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206886298,335148230,READ_PC)
    assert len(m.opaque_retired_sim_dma_irq_fence._records)==1
    return m


@pytest.fixture
def f(actual):
    class Fixture:pass
    f=Fixture();f.image=actual.firmware.data
    f.regs=[actual.cpu.reg(i)for i in range(16)];f.cpu=206886299;f.tick=335148231
    f.low=bytearray(actual.diagnostic_memory_read(0,0x100000));f.sram=bytearray(actual.diagnostic_memory_read(0x40000000,0xA000))
    f.sources=dict(dma=actual.board.dma.snapshot(),sim_dma=actual.sim_dma.snapshot(),card=actual.virtual_sim_card.snapshot(),
        status=actual.retired_sim_dma_status_receipt.snapshot(),idle_fence=actual.opaque_retired_sim_dma_fence.snapshot(),
        idle_sleep=actual.idle_sleep.snapshot(),irq=actual.interrupts.snapshot(),tdma=actual.tdma_clock.snapshot())
    f.flash=actual.board.flash.snapshot()if hasattr(actual.board,'flash')else actual.flash.snapshot()
    def read(a,n):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted nonordinary memory access')
    f.read=read
    # Clone the already observed component, never reconstruct it from a JSON
    # diagnostic. Its native v1 record and all source aliases were validated by
    # the normal complete-state loader above. Callback doubles are test-only.
    f.owner=copy(actual.opaque_retired_sim_dma_irq_fence)
    f.owner._records=deepcopy(f.owner._records);f.owner._bus_proof=deepcopy(f.owner._bus_proof)
    for attr,key in(('_dma','dma'),('_sim','sim_dma'),('_card','card'),('_status','status'),
            ('_idle','idle_fence'),('_sleep','idle_sleep'),('_irq','irq'),('_tdma','tdma')):
        setattr(f.owner,attr,lambda key=key:deepcopy(f.sources[key]))
    f.owner._read=lambda a,n:f.read(a,n);f.owner._regs=lambda i:f.regs[i]
    f.owner._instruction=lambda:f.cpu;f.owner._clock=lambda:f.tick
    f.owner._bus=lambda:dict(coherent_memory=True,pending_flash_restores=0,dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash))
    return f


def start(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13])


def source(f):return retired_irq_source(**f.sources,device_tick=f.tick)


def test_actual_ctirq1_joins_status2_idle2_sleep1744_with_separate_equal_counters(f):
    old=deepcopy(f.sources),deepcopy(f.owner._records)
    proof=source(f)
    assert _source_valid(proof) and proof['tag']==CTIRQ1_V2
    assert(proof['ctirq_logical_source'],proof['tdma_selected_event_count'])==(1,1702)
    assert(proof['status_ordinal'],proof['idle_discard_count'],proof['sleep_sequence'])==(2,2,1744)
    assert f.owner._records[0]['proof']['retired_sim_dma_source']['tdma_ctirq2_count']==1702
    assert proof['tdma_pulse'][0]['instruction']==335148192 and proof['tdma_pulse'][1]['instruction']==335148224
    assert start(f)==0 and f.owner.admitted_reads==2 and f.owner.completed_discards==1
    assert(f.sources,f.owner._records)==old


@pytest.mark.parametrize('bad',['cause','cause-bool','eligible','pulse-source','pulse-kind','pulse-width',
    'position','disabled','count-bool','count-zero','pending','asserted','wake-sequence','wake-time',
    'wake-elapsed','sleep-time','status','idle-count','engine','card-pending','card-history'])
def test_unproved_cause_count_or_wake_cannot_admit_a_new_scalar(f,bad):
    s=f.sources;t=s['tdma']['timed_events'];wake=s['idle_sleep']['last_wake']
    if bad=='cause':wake['hardware_lines']=[3]
    elif bad=='cause-bool':wake['hardware_lines']=[False]
    elif bad=='eligible':wake['eligible_mask']=2
    elif bad=='pulse-source':t['recent'][-1]['logical_source']=2
    elif bad=='pulse-kind':t['recent'][-1]['kind']='dtirq_timing_request'
    elif bad=='pulse-width':t['recent'][-1]['instruction']+=1
    elif bad=='position':t['active_interrupt_positions'][0x80200014]+=1
    elif bad=='disabled':t['enabled']&=~2  # EVTENA0 CTIRQ1 is bit1; bit0 is DSP DTIRQ.
    elif bad=='count-bool':t['event_counts']['ctirq1']=True
    elif bad=='count-zero':t['event_counts']['ctirq1']=0
    elif bad=='pending':s['irq']['pending']=2
    elif bad=='asserted':s['irq']['asserted']=1
    elif bad=='wake-sequence':wake['request_sequence']-=1
    elif bad=='wake-time':wake['time']-=1
    elif bad=='wake-elapsed':wake['elapsed_device_ticks']+=1
    elif bad=='sleep-time':s['idle_sleep']['last_request']['store_time']=1
    elif bad=='status':s['status']['eligible_receipt']=None
    elif bad=='idle-count':s['idle_fence']['completed_discards']=1
    elif bad=='engine':s['sim_dma']['active_transfer']={}
    elif bad=='card-pending':s['card']['pending_kind']='t0';s['card']['next_deadline']=f.tick+10
    else:s['card']['data_reads']+=1
    before=f.owner.snapshot(),deepcopy(f.sources)
    if bad=='card-pending':assert start(f)is None  # Its other proved category keeps ownership.
    else:
        with pytest.raises(Trap):start(f)
    assert(f.owner.snapshot(),f.sources)==before
    f.owner.validate_state()


def native(f):
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in((0,0x100000,f.low),(0x40000000,0xA000,f.sram),(0x08000000,0x400000,f.image),(ADDRESS,0x1000,b'')):
        uc.mem_map(base,size)
        if data:uc.mem_write(base,bytes(data))
    f.read=lambda a,n:bytes(uc.mem_read(a,n));uc.reg_write(arm.UC_ARM_REG_CPSR,0xB2)
    for reg,value in zip(REGS,f.regs):uc.reg_write(reg,value)
    f.cpu,f.tick=206886298,335148230
    def sync():f.regs[:]=[uc.reg_read(r)for r in REGS]
    def code(u,pc,size,user):
        f.cpu+=1;f.tick+=1;sync()
        if pc!=READ_PC:f.owner.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=f.regs[13])
        if pc==CLOBBER_PC:u.emu_stop()
    def read(u,k,a,n,v,user):
        sync();assert start(f)==0;u.mem_write(a,bytes(n))
    writes=[]
    def write(u,k,a,n,v,user):
        writes.append((a,n,v));f.owner.observe_guest_write(a,n,v,pc=u.reg_read(arm.UC_ARM_REG_PC))
    uc.hook_add(UC_HOOK_CODE,code,begin=READ_PC,end=CLOBBER_PC)
    uc.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    uc.hook_add(UC_HOOK_MEM_WRITE,write,begin=0,end=0xFFFFFFFF)
    uc.emu_start(READ_PC|1,CLOBBER_PC+2,count=6)
    return uc,writes


def test_original_native_discard_appends_v2_without_rewriting_v1_or_ram(f):
    before=json.dumps([f.owner._record_view(r)for r in f.owner._records],separators=(',',':')).encode()
    sources=deepcopy(f.sources);u,writes=native(f)
    assert not writes and u.reg_read(arm.UC_ARM_REG_R0)==3 and u.reg_read(arm.UC_ARM_REG_CPSR)==0xB2
    assert bytes(u.mem_read(0,0x100000))==bytes(f.low) and bytes(u.mem_read(0x40000000,0xA000))==bytes(f.sram)
    assert json.dumps([f.owner._record_view(f.owner._records[0])],separators=(',',':')).encode()==before
    assert f.owner._records[0]['proof']['retired_sim_dma_source']['tag']==CTIRQ2_V1
    assert f.owner._records[1]['proof']['retired_sim_dma_source']['tag']==CTIRQ1_V2
    assert f.owner.completed_discards==2 and f.sources==sources
    f.owner.validate_state()


@pytest.mark.parametrize('bad',['logical-bool','logical-other','count-bool','wrong-pulse','extra-v1-count'])
def test_v2_source_schema_is_closed_and_typed(f,bad):
    p=source(f)
    if bad=='logical-bool':p['ctirq_logical_source']=True
    elif bad=='logical-other':p['ctirq_logical_source']=2
    elif bad=='count-bool':p['tdma_selected_event_count']=True
    elif bad=='wrong-pulse':p['tdma_pulse'][0]['logical_source']=2
    else:p['tdma_ctirq2_count']=1702
    assert not _source_valid(p)


def test_replayed_selected_line_counter_rejects_even_if_other_global_fields_advance(f):
    native(f)
    # Deliberately malformed detached saved metadata. All global progress is
    # advanced consistently, but this line's actual selected count is reused.
    row=deepcopy(f.owner._records[-1]);p=row['proof'];s=p['retired_sim_dma_source']
    s['status_ordinal']+=1;s['idle_discard_count']+=1;s['sleep_sequence']+=1
    s['wake_device_tick']+=160000;s['native_status_read_cpu']+=1000
    s['native_status_read_tick']+=160000;s['idle_request_store_tick']+=160000
    for pulse in s['tdma_pulse']:pulse['instruction']+=160000;pulse['total_qbits']+=5000
    p['dma_reads']+=1;p['irq_read_cpu']+=1000;p['irq_read_tick']+=160000
    assert _source_valid(s)
    f.owner._records.append(row);f.owner._bus_proof=deepcopy(p)
    f.owner.admitted_reads=f.owner.completed_discards=3
    f.owner._last_status_ordinal=3;f.owner._last_idle_count=3;f.owner._last_sleep_sequence=1745
    with pytest.raises(ValueError):f.owner.validate_state()
