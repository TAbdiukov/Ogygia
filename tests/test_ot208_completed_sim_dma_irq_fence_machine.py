"""Normal native SIM IRQ recovery, complete archives, and exact legacy retention."""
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


def source_from(env):
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get(env)
    if not firmware or not path:pytest.skip('external image and genuine '+env+' archive required')
    path=Path(path);d=json.loads(path.with_name('next-boundary-diagnostic.json').read_text())
    return firmware,path,OT208Profile(**d['settings']),d


@pytest.fixture(scope='module')
def source():return source_from('OT208_COMPLETED_DMA_IRQ_STATE')


def phone(source):return load_state(OT208Machine(source[0],source[2]),source[1])


def retained(m):
    return deepcopy(dict(dma=m.board.dma.snapshot(),engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),
        status=m.sim_dma_status_receipt.snapshot(),idle=m.opaque_completed_sim_dma_fence.snapshot(),
        boot=m.opaque_idle_emi_fence.snapshot(),old_irq=m.opaque_idle_emi_recovery.snapshot(),
        sleep=m.idle_sleep.snapshot(),irq=m.interrupts.snapshot(),requests=m.dsp_runtime_request.snapshot(),
        initial=m.virtual_receive_underflow.snapshot(),deferred=m.virtual_deferred_receive_underflow.snapshot(),
        whole=m.virtual_receive_job_underflow.snapshot(),fm=m.virtual_fm_no_ack.snapshot(),
        spill=m.fm_irq_spill.snapshot(),keypad=m.keypad.snapshot(),key_count=m.native_key_event_count))


def test_exact_v42_archive_adds_only_unissued_irq_fence_and_fresh_bindings(source):
    m=phone(source);owner=m.opaque_completed_sim_dma_irq_fence
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(102034077,113588461,0x40000F7E)
    assert owner.admitted_reads==owner.completed_discards==0 and owner._frame is None
    assert owner._status.__self__ is m.sim_dma_status_receipt
    assert owner._idle.__self__ is m.opaque_completed_sim_dma_fence
    assert owner._sleep.__self__ is m.idle_sleep and owner._irq.__self__ is m.interrupts
    assert m.sim_dma_status_receipt._observed==13 and m.opaque_completed_sim_dma_fence.completed_discards==1
    assert m.opaque_idle_emi_recovery.completed_discards==186


@pytest.fixture(scope='module')
def finished(source,tmp_path_factory):
    m=phone(source);before=retained(m)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def gate(cpu,pc,width,user):
        if m.pending is None and m.opaque_completed_sim_dma_irq_fence.completed_discards==1:
            m.pending=('stop','native_completed_sim_irq_fence_clobber');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,gate,begin=0x40000F82,end=0x40000F82)
    try:assert m.run(1,quantum=100)=='native_completed_sim_irq_fence_clobber'
    finally:m.uc.hook_del(hook)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(102034079,113588463,0x40000F82)
    assert m.cpu.reg(0)==3 and m.cpu.cpsr==0xB2
    assert m.diagnostic_memory_read(0,0x100000)==low
    assert m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert retained(m)==before
    target=tmp_path_factory.mktemp('native-completed-sim-irq')/'complete.ppst';save_state(m,target)
    return m,target,before


def test_actual_irq_ldrh_movs3_has_no_store_status_irq_or_contact_side_effect(finished):
    m,_,before=finished;owner=m.opaque_completed_sim_dma_irq_fence
    assert owner.admitted_reads==owner.completed_discards==1 and not owner.sequence_pending
    assert m._active_opaque_control is None and not m.opaque_debug_gate.active
    assert retained(m)==before
    assert m.board.dma.accepted_dma_starts==73 and m.sim_dma._registers[0x80030518]==0x8000
    assert m.virtual_sim_card.snapshot()['registers']['0x80140068']==0x94
    assert m.virtual_sim_card.snapshot()['registers']['0x8014006c']==4
    assert m.virtual_sim_card.irq_asserted and m.interrupts.asserted==8
    assert m.native_key_event_count==0 and m.display.frame_count==1


def test_normal_completed_archive_keeps_full_graph_cpu_and_original_receipt_aliases(source,finished):
    m,path,before=finished;r=load_state(OT208Machine(source[0],source[2]),path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before
    assert r.opaque_completed_sim_dma_irq_fence._read.__self__ is r
    assert r.opaque_completed_sim_dma_irq_fence._sim.__self__ is r.sim_dma
    assert r.opaque_completed_sim_dma_irq_fence._status.__self__ is r.sim_dma_status_receipt


def test_actual_unknown_read_cannot_be_saved_before_native_clobber(source,tmp_path):
    m=phone(source)
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==0x40000F80 and m.opaque_completed_sim_dma_irq_fence.sequence_pending
    target=tmp_path/'partial.ppst'
    with pytest.raises(ValueError,match='exclusive opaque sequence'):save_state(m,target)
    assert not target.exists()


@pytest.mark.parametrize('bad',['root','frame','source','count'])
def test_current44_archive_cannot_drop_or_corrupt_its_independent_irq_receipt(source,finished,tmp_path,bad):
    _,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='root':del root['opaque_completed_sim_dma_irq_fence'];return
        attrs=nodes[root['opaque_completed_sim_dma_irq_fence']['ref']]['attrs']
        if bad=='frame':del attrs['_frame']
        elif bad=='source':del attrs['_bus_proof']
        else:attrs['completed_discards']=False
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],source[2]),target)


@pytest.fixture(scope='module')
def source43():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_V43_SHUTDOWN_STATE')
    if not firmware or not path:pytest.skip('external image and genuine completed V43 shutdown SIM mask required')
    path=Path(path);d=json.loads(path.with_name('pre-boundary-diagnostic.json').read_text())
    return firmware,path,OT208Profile(**d['settings']),d


def test_exact43_migration_preserves_completed_sim_mask_final_zero_and_all_authority(source43):
    m=phone(source43);d=source43[3]
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(221963906,546324738,0x080F6DD8)
    assert m.opaque_completed_sim_dma_irq_fence is None
    assert m.opaque_shutdown_sim_off_probe.snapshot()==d['opaque_shutdown_sim_off_probe']
    assert m.analog_audio_power_request.snapshot()==d['analog_audio_power_request']
    expected_bpi=deepcopy(d['bpi'])
    for field in ('write_slots','event_enable_bus_writes'):
        expected_bpi[field]={int(k):v for k,v in expected_bpi[field].items()}
    assert m.bpi.snapshot()==expected_bpi
    assert m.virtual_receive_underflow._cold_context==d['virtual_receive_underflow'].get('native_cold_receive_context')
    assert m.analog_audio_power_request._shutdown_audio_final_zero is not None
    assert m.analog_audio_power_request._shutdown_audio_low2 is not None
    assert m.analog_audio_power_request._shutdown_audio_ff is not None


@pytest.mark.parametrize('bad',['final-zero','bpi-output','cold-context'])
def test_exact43_migration_cannot_reconstruct_preexisting_required_authority(source43,tmp_path,bad):
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='final-zero':
            owner=nodes[root['analog_audio_power_request']['ref']]['attrs'];del owner['_shutdown_audio_final_zero']
        elif bad=='bpi-output':
            owner=nodes[root['bpi']['ref']]['attrs'];del owner['output']
        else:
            owner=nodes[root['virtual_receive_underflow']['ref']]['attrs'];del owner['_cold_context']
    target=tmp_path/(bad+'.ppst');rewrite(source43[1],target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source43[0],source43[2]),target)
