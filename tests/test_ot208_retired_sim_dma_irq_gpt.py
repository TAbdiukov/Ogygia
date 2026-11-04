"""Actual GPT0 level wake; no new timer/status/IRQ or card input.

Detached source mutations and the isolated native fragment are guard tests,
not additional hardware events or runtime acceptance.
"""
from copy import copy,deepcopy
from hashlib import sha256
import json,os
from pathlib import Path

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.retired_sim_dma_irq_fence import (OpaqueRetiredSIMDMAIRQFence,retired_irq_source,
    _source_valid,GPT0_V3,CTIRQ1_V2,CTIRQ2_V1)
from ot208.opaque_idle_emi_fence import ADDRESS
from ot208.opaque_idle_emi_recovery import READ_PC,CLOBBER_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_RETIRED_SIM_GPT_RUN')
    if not fw or not value:pytest.skip('external image and genuine held-Clear GPT pre-read state required')
    root=Path(value);path=root/'pre-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='3e3bb85b6bf1b9007123a456f8cd6ca0139008cadf773cad614f772bdf45d3de'
    d=json.loads((root/'diagnostic.json').read_text());proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None
    profile=OT208Profile(**d['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208229339,347145016,READ_PC)
    assert m.keypad.pressed=={24} and m.opaque_retired_sim_dma_irq_fence.completed_discards==5
    return fw,profile,path,m


@pytest.fixture
def f(evidence):
    class Fixture:pass
    actual=evidence[3];f=Fixture();f.image=actual.firmware.data
    f.regs=[actual.cpu.reg(i)for i in range(16)];f.cpu=208229340;f.tick=347145017
    f.low=bytearray(actual.diagnostic_memory_read(0,0x100000));f.sram=bytearray(actual.diagnostic_memory_read(0x40000000,0xA000))
    f.sources=dict(dma=actual.board.dma.snapshot(),sim_dma=actual.sim_dma.snapshot(),card=actual.virtual_sim_card.snapshot(),
        status=actual.retired_sim_dma_status_receipt.snapshot(),idle_fence=actual.opaque_retired_sim_dma_fence.snapshot(),
        idle_sleep=actual.idle_sleep.snapshot(),irq=actual.interrupts.snapshot(),tdma=actual.tdma_clock.snapshot(),
        timers=actual.timers.snapshot())
    f.flash=actual.flash.snapshot()
    def read(a,n):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted nonordinary memory access')
    f.read=read
    def timers():
        t=deepcopy(f.sources['timers']);elapsed=f.tick-t['last_clock']
        t['last_clock']+=elapsed;t['phase_numerators'][0]+=elapsed*16
        return t
    f.timers=timers
    f.owner=copy(actual.opaque_retired_sim_dma_irq_fence)
    f.owner._records=deepcopy(f.owner._records);f.owner._bus_proof=deepcopy(f.owner._bus_proof)
    for attr,key in(('_dma','dma'),('_sim','sim_dma'),('_card','card'),('_status','status'),
            ('_idle','idle_fence'),('_sleep','idle_sleep'),('_irq','irq'),('_tdma','tdma')):
        setattr(f.owner,attr,lambda key=key:deepcopy(f.sources[key]))
    f.owner._timers=lambda:f.timers();f.owner._read=lambda a,n:f.read(a,n);f.owner._regs=lambda i:f.regs[i]
    f.owner._instruction=lambda:f.cpu;f.owner._clock=lambda:f.tick
    f.owner._bus=lambda:dict(coherent_memory=True,pending_flash_restores=0,dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash))
    return f


def source(f):return retired_irq_source(**dict(f.sources,timers=f.timers()),device_tick=f.tick)
def start(f):return f.owner.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13])


def test_actual_status139_idle6_sleep1881_joins_real_gpt115_without_ctirq_credit(f):
    old=deepcopy(f.sources),deepcopy(f.owner._records)
    p=source(f)
    assert _source_valid(p) and p['tag']==GPT0_V3
    assert(p['status_ordinal'],p['idle_discard_count'],p['sleep_sequence'],p['gpt_expiration_count'])==(139,6,1881,115)
    assert p['wake_device_tick']==347144978 and f.timers()['phase_numerators'][0]==624
    assert p['gpt_timer']['hardware_line']==9 and 'tdma_selected_event_count'not in p
    assert start(f)==0 and f.owner.admitted_reads==6 and f.owner.completed_discards==5
    assert(f.sources,f.owner._records)==old


@pytest.mark.parametrize('bad',['cause','cause-bool','eligible','pending','asserted','requests','active',
    'observation','sleep-sequence','sleep-time','wake-time','wake-elapsed','status-receipt','idle-count',
    'timer-absent','timer-status','timer-status-bool','timer-level','timer-control','timer-period',
    'timer-prescaler','timer-ratio','timer-running','timer-remaining','timer-count','timer-count-bool',
    'timer-phase','timer-phase-bool','timer-clock','timer-other-running','engine','card'])
def test_actual_timer_level_phase_and_fresh_sleep_are_required_atomically(f,bad):
    s=f.sources;t=s['timers'];wake=s['idle_sleep']['last_wake']
    if bad=='cause':wake['hardware_lines']=[8]
    elif bad=='cause-bool':wake['hardware_lines']=[True]
    elif bad=='eligible':wake['eligible_mask']=1
    elif bad=='pending':s['irq']['pending']=512
    elif bad=='asserted':s['irq']['asserted']=0
    elif bad=='requests':s['irq']['requests']=0
    elif bad=='active':s['irq']['active']=9
    elif bad=='observation':s['idle_sleep']['last_irq_observation']['asserted']=0
    elif bad=='sleep-sequence':s['idle_sleep']['last_request']['sequence']-=1
    elif bad=='sleep-time':s['idle_sleep']['last_request']['store_time']=1
    elif bad=='wake-time':wake['time']-=1
    elif bad=='wake-elapsed':wake['elapsed_device_ticks']+=1
    elif bad=='status-receipt':s['status']['eligible_receipt']=None
    elif bad=='idle-count':s['idle_fence']['completed_discards']=5
    elif bad=='timer-absent':f.timers=lambda:None
    elif bad=='timer-status':t['status']=0
    elif bad=='timer-status-bool':t['status']=True
    elif bad=='timer-level':t['irq_asserted']=False
    elif bad=='timer-control':t['registers'][0]=0x8000
    elif bad=='timer-period':t['registers'][4]=8
    elif bad=='timer-prescaler':t['registers'][20]=3
    elif bad=='timer-ratio':t['instructions_per_tick']+=1
    elif bad=='timer-running':t['running'][0]=1
    elif bad=='timer-remaining':t['remaining'][0]=8
    elif bad=='timer-count':t['expirations'][0]=0
    elif bad=='timer-count-bool':t['expirations'][0]=True
    elif bad=='timer-phase':t['phase_numerators'][0]+=1
    elif bad=='timer-phase-bool':t['phase_numerators'][1]=False
    elif bad=='timer-clock':f.timers=lambda:dict(t,last_clock=f.tick-1)
    elif bad=='timer-other-running':t['running'][1]=True
    elif bad=='engine':s['sim_dma']['active_transfer']={}
    else:s['card']['data_reads']+=1
    before=f.owner.snapshot(),deepcopy(f.sources)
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
    f.cpu,f.tick=208229339,347145016
    def sync():f.regs[:]=[uc.reg_read(r)for r in REGS]
    def code(u,pc,size,user):
        f.cpu+=1;f.tick+=1;sync()
        if pc!=READ_PC:f.owner.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=f.regs[13])
        if pc==CLOBBER_PC:u.emu_stop()
    def read(u,k,a,n,v,user):sync();assert start(f)==0;u.mem_write(a,bytes(n))
    writes=[]
    def write(u,k,a,n,v,user):writes.append((a,n,v));f.owner.observe_guest_write(a,n,v,pc=u.reg_read(arm.UC_ARM_REG_PC))
    uc.hook_add(UC_HOOK_CODE,code,begin=READ_PC,end=CLOBBER_PC)
    uc.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    uc.hook_add(UC_HOOK_MEM_WRITE,write,begin=0,end=0xFFFFFFFF)
    uc.emu_start(READ_PC|1,CLOBBER_PC+2,count=6)
    return uc,writes


def test_original_discard_revalidates_advancing_phase_and_preserves_all_old_rows(f):
    rows=deepcopy(f.owner._records);sources=deepcopy(f.sources);p=source(f)
    f.tick+=1;assert source(f)==p  # Stable expiry receipt after fresh phase check.
    u,writes=native(f)
    assert not writes and u.reg_read(arm.UC_ARM_REG_R0)==3 and u.reg_read(arm.UC_ARM_REG_CPSR)==0xB2
    assert bytes(u.mem_read(0,0x100000))==f.low and bytes(u.mem_read(0x40000000,0xA000))==f.sram
    assert f.owner._records[:5]==rows and f.sources==sources
    assert {r['proof']['retired_sim_dma_source']['tag']for r in rows}<={CTIRQ1_V2,CTIRQ2_V1}
    assert f.owner.completed_discards==6 and f.owner._records[-1]['proof']['retired_sim_dma_source']['tag']==GPT0_V3
    f.owner.validate_state()


@pytest.mark.parametrize('bad',['count-bool','line','status-bool','extra-ctirq','missing-timer','expiry-phase'])
def test_gpt_saved_variant_is_closed_typed_and_cause_separate(f,bad):
    p=source(f)
    if bad=='count-bool':p['gpt_expiration_count']=True
    elif bad=='line':p['gpt_timer']['hardware_line']=1
    elif bad=='status-bool':p['gpt_timer']['status']=True
    elif bad=='extra-ctirq':p['tdma_ctirq2_count']=115
    elif bad=='missing-timer':p.pop('gpt_timer')
    else:p['gpt_timer']['expiry_phase_numerator']=1
    assert not _source_valid(p)


def test_gpt_counter_replay_rejects_independently_of_ctirq_counts(f):
    native(f)
    row=deepcopy(f.owner._records[-1]);p=row['proof'];s=p['retired_sim_dma_source']
    s['status_ordinal']+=1;s['idle_discard_count']+=1;s['sleep_sequence']+=1
    s['wake_device_tick']+=1000000;s['native_status_read_cpu']+=1000
    s['native_status_read_tick']+=1000000;s['idle_request_store_tick']+=1000000
    p['dma_reads']+=1;p['irq_read_cpu']+=1000;p['irq_read_tick']+=1000000
    assert _source_valid(s)  # Closed shape is valid; same GPT expiry is reused.
    f.owner._records.append(row);f.owner._bus_proof=deepcopy(p)
    f.owner.admitted_reads=f.owner.completed_discards=7
    f.owner._last_status_ordinal=s['status_ordinal'];f.owner._last_idle_count=s['idle_discard_count']
    f.owner._last_sleep_sequence=s['sleep_sequence']
    with pytest.raises(ValueError):f.owner.validate_state()


def test_timer_callback_failure_propagates_without_fallback_or_credit(f):
    def fail():raise RuntimeError('test timer observer unavailable')
    f.owner._timers=fail;before=f.owner.snapshot()
    with pytest.raises(RuntimeError,match='test timer'):start(f)
    assert f.owner.snapshot()==before


def test_noncallable_optional_callback_rejects_before_constructor(f):
    with pytest.raises(ValueError,match='callback'):
        OpaqueRetiredSIMDMAIRQFence(f.image,memory_read=f.read,registers=lambda i:f.regs[i],
            bus_snapshot=f.owner._bus,dma_snapshot=f.owner._dma,sim_dma_snapshot=f.owner._sim,
            card_snapshot=f.owner._card,status_snapshot=f.owner._status,idle_fence_snapshot=f.owner._idle,
            idle_sleep_snapshot=f.owner._sleep,irq_snapshot=f.owner._irq,tdma_snapshot=f.owner._tdma,
            instruction_clock=lambda:f.cpu,device_clock=lambda:f.tick,timers_snapshot=1)


@pytest.fixture(scope='module')
def finished(evidence,tmp_path_factory):
    fw,profile,path,_=evidence;m=load_state(OT208Machine(fw,profile),path);o=m.opaque_retired_sim_dma_irq_fence
    before=deepcopy(o._records);low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    protected={k:deepcopy(getattr(m,k).snapshot())for k in('sim_dma','virtual_sim_card','virtual_second_wt_stop_service','opaque_second_audio_off_control')}
    def stop(u,pc,n,user):
        if m.pending is None and o.completed_discards==6:m.pending=('stop','actual_gpt_clobber');u.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=CLOBBER_PC,end=CLOBBER_PC)
    try:assert m.run(1,quantum=16)=='actual_gpt_clobber'
    finally:m.uc.hook_del(hook)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(0),m.cpu.cpsr)==(208229341,347145018,3,0xB2)
    assert o._records[:5]==before and m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert {k:getattr(m,k).snapshot()for k in protected}==protected and m.keypad.pressed=={24}
    output=tmp_path_factory.mktemp('actual-gpt')/'gpt-discard.ppst';save_state(m,output)
    return m,output


def test_normal_machine_native_gpt_tail_and_complete_archive(evidence,finished):
    m,path=finished;r=load_state(OT208Machine(evidence[0],evidence[1]),path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert r.opaque_retired_sim_dma_irq_fence._timers.__self__ is r.timers
    assert r.opaque_retired_sim_dma_irq_fence.completed_discards==6 and r.keypad.pressed=={24}


@pytest.mark.parametrize('bad',['missing-gpt-count','count-bool','line-bool'])
def test_normal_loader_rejects_malformed_gpt_history(evidence,finished,tmp_path,bad):
    path=finished[1]
    def change(manifest):
        ns=manifest['graph']['nodes'];root=ns[manifest['graph']['root']['ref']]['attrs'];owner=ns[root['opaque_retired_sim_dma_irq_fence']['ref']]['attrs']
        def item(ref,key):return next(v for k,v in ns[ref['ref']]['items']if k==key)
        row=ns[owner['_records']['ref']]['items'][-1];source=item(item(row,'proof'),'retired_sim_dma_source')
        items=ns[source['ref']]['items']
        if bad=='line-bool':items=ns[item(source,'gpt_timer')['ref']]['items'];key='hardware_line'
        else:key='gpt_expiration_count'
        index=next(i for i,pair in enumerate(items)if pair[0]==key)
        if bad=='missing-gpt-count':items.pop(index)
        else:items[index][1]=True
    output=tmp_path/(bad+'.ppst');rewrite(path,output,change)
    with pytest.raises(ValueError):load_state(OT208Machine(evidence[0],evidence[1]),output)
