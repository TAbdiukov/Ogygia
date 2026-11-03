"""Prospective native status receipt and the separate complete IDLE discard.

All source archives are genuine runtime boundaries. No status receipt, register,
DMA history or ordinary memory is reconstructed for eligibility.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


def source_from(env, diagnostic):
    firmware, supplied = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(env)
    if not firmware or not supplied:
        pytest.skip('external image and genuine '+env+' archive required')
    path = Path(supplied)
    settings = json.loads(path.with_name(diagnostic).read_text())['settings']
    return firmware, path, OT208Profile(**settings)


@pytest.fixture(scope='module')
def source():
    result = source_from('OT208_COMPLETED_DMA_REPLAY_STATE', 'native-triplet-diagnostic.json')
    assert sha256(result[1].read_bytes()).hexdigest() == 'a50b59fe953467894e20da25e1f87b91e02fc8c737c4a62776be701ad2b043a4'
    return result


def phone(source):
    return load_state(OT208Machine(source[0], source[2]), source[1])


def run_to(m, pc, reason, *, ready=lambda:True, budget=2000000):
    def stop(cpu, address, width, user):
        if m.pending is None and ready():
            m.pending=('stop',reason);cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
    begin=m.instruction_clock()
    try:
        while m.instruction_clock()-begin < budget:
            result=m.run(1,quantum=20000)
            if result!='budget_exhausted':
                assert result==reason
                return
    finally:m.uc.hook_del(hook)
    pytest.fail('native replay did not reach its genuine bounded boundary')


def retained(m):
    return deepcopy(dict(engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),
        dma=m.board.dma.snapshot(),boot=m.opaque_idle_emi_fence.snapshot(),
        recovery=m.opaque_idle_emi_recovery.snapshot(),
        initial=m.virtual_receive_underflow.snapshot(),deferred=m.virtual_deferred_receive_underflow.snapshot(),
        whole=m.virtual_receive_job_underflow.snapshot(),requests=m.dsp_runtime_request.snapshot(),
        fm=m.virtual_fm_no_ack.snapshot(),irq=m.fm_irq_spill.snapshot()))


@pytest.fixture(scope='module')
def before_read(source,tmp_path_factory):
    m=phone(source)
    assert (m.instruction_clock(),m.cpu.reg(15))==(101223769,0x400018D0)
    old_boot=deepcopy(m.opaque_idle_emi_fence.snapshot())
    run_to(m,0x40000E9A,'native_completed_sim_dma_status_before_read',
        ready=lambda:len(m.sim_dma._completed)==73)
    assert (m.instruction_clock(),m.device_clock())==(102033935,113559017)
    assert m.sim_dma_status_receipt is not None and m.opaque_completed_sim_dma_fence is not None
    assert m.opaque_completed_sim_dma_fence.admitted_reads==0
    assert m.opaque_idle_emi_fence.snapshot()==old_boot
    path=tmp_path_factory.mktemp('completed-dma-before-read')/'prospective.ppst'
    save_state(m,path)
    return m,path,retained(m)


def test_normal_prospective_archive_adds_fresh_owners_without_changing_dma_or_boot_history(source,before_read):
    m,path,before=before_read
    r=load_state(OT208Machine(source[0],source[2]),path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before and r.board.dma.accepted_dma_starts==73
    assert r.sim_dma_status_receipt._receipt is None
    assert r.sim_dma_status_receipt._sim.__self__ is r.sim_dma
    assert r.opaque_completed_sim_dma_fence._status.__self__ is r.sim_dma_status_receipt


@pytest.fixture(scope='module')
def observed(source,before_read,tmp_path_factory):
    _,path,before=before_read
    m=load_state(OT208Machine(source[0],source[2]),path)
    count=m.sim_dma_status_receipt._observed
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(102033936,113559018,0x40000E9C)
    receipt=m.sim_dma_status_receipt.snapshot()['eligible_receipt']
    assert receipt['ordinal']==count+1
    assert receipt['pc']==0x40000E9A and receipt['value']==0 and receipt['width']==4
    assert receipt['instruction_clock']==102033936 and receipt['device_tick']==113559018
    assert retained(m)==before
    target=tmp_path_factory.mktemp('completed-dma-observed')/'actual-read.ppst'
    save_state(m,target)
    return m,target,before


def test_real_existing_dma_status_read_creates_receipt_and_complete_archive_rebinds_it(source,observed):
    m,path,before=observed
    r=load_state(OT208Machine(source[0],source[2]),path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before
    assert r.sim_dma_status_receipt._dma.__self__ is r.board.dma
    assert r.sim_dma_status_receipt._card.__self__ is r.virtual_sim_card
    assert r.sim_dma_status_receipt.snapshot()==m.sim_dma_status_receipt.snapshot()


@pytest.fixture(scope='module')
def finished(source,observed,tmp_path_factory):
    _,path,before=observed
    m=load_state(OT208Machine(source[0],source[2]),path)
    low=m.diagnostic_memory_read(0,0x100000)
    sram=m.diagnostic_memory_read(0x40000000,0xA000)
    run_to(m,0x40000ED6,'native_completed_sim_dma_fence_clobber',
        ready=lambda:m.opaque_completed_sim_dma_fence.completed_discards==1,budget=1000)
    assert m.cpu.reg(0)==0 and m.cpu.cpsr==0x400000F3
    assert m.diagnostic_memory_read(0,0x100000)==low
    changed=bytearray(sram);changed[0x6130:0x6134]=b'\1\0\0\0'
    assert m.diagnostic_memory_read(0x40000000,0xA000)==bytes(changed)
    assert retained(m)==before
    target=tmp_path_factory.mktemp('completed-dma-native-tail')/'complete.ppst'
    save_state(m,target)
    return m,target,before


def test_original_discard_tail_completes_with_pending_sim_response_and_all_old_histories_intact(finished):
    m,_,before=finished
    fence=m.opaque_completed_sim_dma_fence.snapshot()
    assert fence['admitted_reads']==fence['completed_discards']==fence['native_known_stores']==1
    assert not fence['sequence_pending'] and m._active_opaque_control is None
    assert fence['last_bus_proof']['completed_sim_dma_source']['completed_payload_transfers']==73
    assert fence['last_bus_proof']['completed_sim_dma_source']['native_cleaned_transfers']==72
    assert m.sim_dma._registers[0x80030518]==0x8000
    assert 'stop_pc' not in m.sim_dma._completed[-1] and 'ack_pc' not in m.sim_dma._completed[-1]
    assert m.virtual_sim_card.snapshot()['pending_kind']=='t0'
    assert m.virtual_sim_card.snapshot()['next_deadline']==113588423
    assert retained(m)==before and m.native_key_event_count==0 and m.display.frame_count==1


def test_completed_whole_archive_preserves_cpu_graph_aliases_and_distinct_fence_cursors(source,finished):
    m,path,before=finished
    r=load_state(OT208Machine(source[0],source[2]),path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before
    assert r.opaque_completed_sim_dma_fence._last_dma_reads==r.sim_dma_status_receipt._receipt['ordinal']
    assert r.opaque_idle_emi_fence._last_dma_reads==m.opaque_idle_emi_fence._last_dma_reads
    assert r.opaque_completed_sim_dma_fence._read.__self__ is r


def test_paused_pre_fence_archive_without_a_fresh_status_observer_remains_ineligible():
    source=source_from('OT208_COMPLETED_DMA_PRE_FENCE_STATE','next-boundary-diagnostic.json')
    m=phone(source);before=retained(m)
    assert m.cpu.reg(15)==0x40000ED0 and m.sim_dma_status_receipt._receipt is None
    with pytest.raises(Trap):m.board.read_value(0x24000000,2)
    assert retained(m)==before and m.opaque_completed_sim_dma_fence.admitted_reads==0


@pytest.mark.parametrize('bad',['receipt-root','fence-root','receipt-field','fence-field','receipt-counter'])
def test_current_archive_cannot_drop_separate_receipt_or_completed_fence_history(source,finished,tmp_path,bad):
    _,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='receipt-root':del root['sim_dma_status_receipt']
        elif bad=='fence-root':del root['opaque_completed_sim_dma_fence']
        elif bad=='receipt-field':del nodes[root['sim_dma_status_receipt']['ref']]['attrs']['_receipt']
        elif bad=='fence-field':del nodes[root['opaque_completed_sim_dma_fence']['ref']]['attrs']['_bus_proof']
        else:nodes[root['sim_dma_status_receipt']['ref']]['attrs']['_observed']=True
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],source[2]),target)


def test_exact_v41_migration_preserves_real_final_zero_authority_and_keeps_sim_roots_absent():
    source=source_from('OT208_V41_FINAL_ZERO_STATE','pre-boundary-diagnostic.json')
    m=phone(source)
    assert m.analog_shutdown_final_zero.snapshot()['mcu_final_zero_requests']==1
    assert m.analog_audio_power_request._shutdown_audio_final_zero is not None
    assert m.board.config[0x80500208]==0
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs']==1
    assert m.virtual_shutdown_final_off.snapshot()['issued_test_inputs']==0
    assert m.sim_dma_status_receipt is None and m.opaque_completed_sim_dma_fence is None
