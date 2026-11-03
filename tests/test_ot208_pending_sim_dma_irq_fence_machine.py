"""Actual pending-card IRQ discard, complete state, and prior policy retention."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


def source_from(env,name='next-boundary.ppst',diagnostic='next-boundary-diagnostic.json'):
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get(env)
    if not firmware or not path:pytest.skip('external image and genuine '+env+' capture required')
    path=Path(path);path=path/name if path.is_dir()else path
    d=json.loads(path.with_name(diagnostic).read_text())
    return firmware,path,OT208Profile(**d['settings']),d


@pytest.fixture(scope='module')
def source():return source_from('OT208_PENDING_SIM_IRQ_STATE')


def phone(source,trace=None):return load_state(OT208Machine(source[0],source[2],trace=trace),source[1])


def retained(m):
    return deepcopy(dict(dma=m.board.dma.snapshot(),engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),
        status=m.sim_dma_status_receipt.snapshot(),idle=m.opaque_completed_sim_dma_fence.snapshot(),
        boot=m.opaque_idle_emi_fence.snapshot(),old_irq=m.opaque_idle_emi_recovery.snapshot(),
        published_irq=m.opaque_completed_sim_dma_irq_fence.snapshot(),
        sleep=m.idle_sleep.snapshot(),irq=m.interrupts.snapshot(),requests=m.dsp_runtime_request.snapshot(),
        initial=m.virtual_receive_underflow.snapshot(),deferred=m.virtual_deferred_receive_underflow.snapshot(),
        whole=m.virtual_receive_job_underflow.snapshot(),fm=m.virtual_fm_no_ack.snapshot(),
        spill=m.fm_irq_spill.snapshot(),contacts=m.keypad.snapshot(),keys=m.native_key_event_count))


def run_to(m,ready):
    def gate(cpu,pc,width,user):
        if m.pending is None and ready():m.pending=('stop','native_pending_sim_irq_clobber');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,gate,begin=0x40000F82,end=0x40000F82)
    try:assert m.run(1,quantum=100)=='native_pending_sim_irq_clobber'
    finally:m.uc.hook_del(hook)


def test_exact_v44_addition_is_unissued_and_bound_to_actual_status_idle_and_tdma(source):
    m=phone(source);o=m.opaque_pending_sim_dma_irq_fence
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(102351254,114028230,0x40000F7E)
    assert o.admitted_reads==o.completed_discards==0 and not o._records
    assert o._status.__self__ is m.sim_dma_status_receipt and o._idle.__self__ is m.opaque_completed_sim_dma_fence
    assert o._tdma.__self__ is m.tdma_clock and o._sleep.__self__ is m.idle_sleep
    assert m.opaque_completed_sim_dma_irq_fence.completed_discards==1
    assert m.opaque_completed_sim_dma_fence.completed_discards==2 and m.sim_dma_status_receipt._observed==22


@pytest.fixture(scope='module')
def finished(source,tmp_path_factory):
    events=[]
    m=phone(source,lambda category,event,**data:events.append((category,event,data)))
    before=retained(m);low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    events.clear();run_to(m,lambda:len(m.opaque_pending_sim_dma_irq_fence._records)==1)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(102351256,114028232,0x40000F82)
    assert m.cpu.reg(0)==3 and m.cpu.cpsr==0xB2 and retained(m)==before
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    target=tmp_path_factory.mktemp('pending-sim-irq')/'complete.ppst';save_state(m,target)
    return m,target,before,events


def test_actual_native_discard_keeps_card_pending_all_prior_owners_and_trace_bounded(finished):
    m,_,before,events=finished;o=m.opaque_pending_sim_dma_irq_fence
    assert o.admitted_reads==o.completed_discards==1 and len(o._records)==1
    assert(o._last_status_ordinal,o._last_idle_count,o._last_sleep_sequence)==(22,2,190)
    assert m.virtual_sim_card.snapshot()['pending_kind']=='t0'
    assert m.virtual_sim_card.snapshot()['next_deadline']==114033007 and not m.virtual_sim_card.irq_asserted
    assert m.board.dma.accepted_dma_starts==76 and m.sim_dma._registers[0x80030518]==0x8000
    assert retained(m)==before and m._active_opaque_control is None
    relevant=[(event,data)for category,event,data in events if event in(
        'opaque_pending_sim_dma_irq_read','opaque_pending_sim_dma_irq_discarded')]
    assert[event for event,data in relevant]==['opaque_pending_sim_dma_irq_read','opaque_pending_sim_dma_irq_discarded']
    assert all('records'not in data for event,data in relevant)
    assert relevant[-1][1]['record_count']==1 and len(relevant[-1][1]['last_record']['frame_hex'])==80
    json.dumps(relevant)


def test_completed_archive_restores_full_graph_private_frame_bytes_and_source_aliases(source,finished):
    m,path,before,_=finished;r=load_state(OT208Machine(source[0],source[2]),path)
    p=compare(m,r);assert p['equal'],p['differences']
    assert retained(r)==before
    assert type(r.opaque_pending_sim_dma_irq_fence._records[0]['frame'])is bytes
    assert r.opaque_pending_sim_dma_irq_fence._tdma.__self__ is r.tdma_clock
    assert r.opaque_pending_sim_dma_irq_fence._read.__self__ is r
    json.dumps(r.diagnostic('pending_irq_complete'))


def test_partial_unknown_read_is_not_an_archive_boundary(source,tmp_path):
    m=phone(source);assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==0x40000F80 and m.opaque_pending_sim_dma_irq_fence.sequence_pending
    path=tmp_path/'partial.ppst'
    with pytest.raises(ValueError,match='exclusive opaque sequence'):save_state(m,path)
    assert not path.exists()


@pytest.mark.parametrize('bad',['root','records-field','records-empty','progress'])
def test_current46_archive_requires_the_complete_append_only_receipts(source,finished,tmp_path,bad):
    _,path,_,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='root':del root['opaque_pending_sim_dma_irq_fence'];return
        attrs=nodes[root['opaque_pending_sim_dma_irq_fence']['ref']]['attrs']
        if bad=='records-field':del attrs['_records']
        elif bad=='records-empty':nodes[attrs['_records']['ref']]['items']=[]
        else:attrs['_last_status_ordinal']=True
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],source[2]),target)


def test_genuine_published_n73_case_still_reaches_its_unchanged_reader():
    source=source_from('OT208_COMPLETED_DMA_IRQ_STATE');m=phone(source)
    run_to(m,lambda:m.opaque_completed_sim_dma_irq_fence.completed_discards==1)
    assert(m.instruction_clock(),m.device_clock())==(102034079,113588463)
    assert m.opaque_pending_sim_dma_irq_fence.admitted_reads==0 and not m.opaque_pending_sim_dma_irq_fence._records


@pytest.fixture(scope='module')
def off_source():return source_from('OT208_POWER_OFF_RUN','powered-off.ppst','diagnostic.json')


def test_exact_v45_power_off_receipt_and_all_authority_survive_migration(off_source):
    m=phone(off_source);d=off_source[3]
    assert m.powered_off is True and m.opaque_pending_sim_dma_irq_fence is None
    assert m.virtual_rtc_power_off.snapshot()==d['virtual_rtc_power_off']
    assert m.analog_audio_power_request.snapshot()==d['analog_audio_power_request']
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(227402971,551763803,0x080DC688)


@pytest.mark.parametrize('bad',['receipt','final-zero'])
def test_exact_v45_migration_cannot_recreate_a_missing_existing_power_receipt(off_source,tmp_path,bad):
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        owner,key=('virtual_rtc_power_off','_receipt')if bad=='receipt'else('analog_audio_power_request','_shutdown_audio_final_zero')
        del nodes[root[owner]['ref']]['attrs'][key]
    target=tmp_path/(bad+'.ppst');rewrite(off_source[1],target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(off_source[0],off_source[2]),target)
