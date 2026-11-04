"""Genuine pre-status replay; no receipt/bootstrap or guest-memory patches."""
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


@pytest.fixture(scope='module')
def source():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    supplied=os.environ.get('OT208_RETIRED_SIM_DMA_RUN')
    if not firmware or not supplied:pytest.skip('genuine SIM139 pre-status capture and external image required')
    root=Path(supplied)
    profile=OT208Profile(**json.loads((root/'pre-status-diagnostic.json').read_text())['settings'])
    path=root/'pre-status.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='2bb52c1ce39c814c84182e4e94c7857c8507062d40447c6835ccbf574a773131'
    return firmware,profile,path


def phone(source,path=None):
    return load_state(OT208Machine(source[0],source[1]),path or source[2])


def retained(m):
    # Ordinary old passive status observations may advance on the real read;
    # all prior completed-fence, engine, payload and finite-input histories stay.
    return deepcopy(dict(engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),dma=m.board.dma.snapshot(),
        boot=m.opaque_idle_emi_fence.snapshot(),completed=m.opaque_completed_sim_dma_fence.snapshot(),
        irq=m.opaque_completed_sim_dma_irq_fence.snapshot(),pending=m.opaque_pending_sim_dma_irq_fence.snapshot(),
        published=m.opaque_published_sim_dma_irq_fence.snapshot(),publication=m.sim_t0_publication_receipt.snapshot(),
        receive=m.virtual_receive_job_underflow.snapshot(),requests=m.dsp_runtime_request.snapshot(),
        initial=m.virtual_initial_playback_ack.snapshot(),stop=m.virtual_wt_stop_service.snapshot(),
        contacts=m.keypad.snapshot()))


@pytest.fixture(scope='module')
def observed(source,tmp_path_factory):
    m=phone(source)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206885686,334992118,0x40000E9A)
    assert m.retired_sim_dma_status_receipt._receipt is None
    assert m.opaque_retired_sim_dma_fence.admitted_reads==0
    before=retained(m)
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206885687,334992119,0x40000E9C)
    row=m.retired_sim_dma_status_receipt.snapshot()['eligible_receipt']
    assert row['ordinal']==1 and row['width']==4 and row['value']==0 and row['source']['command_serial']==139
    assert retained(m)==before
    path=tmp_path_factory.mktemp('retired-sim-status')/'accepted-read.ppst'
    save_state(m,path)
    return m,path,before


def test_genuine_native_e9a_read_seals_receipt_and_full_archive_rebinds_actual_owners(source,observed):
    m,path,before=observed
    r=phone(source,path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before
    assert r.retired_sim_dma_status_receipt._dma.__self__ is r.board.dma
    assert r.retired_sim_dma_status_receipt._card.__self__ is r.virtual_sim_card
    assert r.opaque_retired_sim_dma_fence._status.__self__ is r.retired_sim_dma_status_receipt
    assert r.opaque_retired_sim_dma_fence._read.__self__ is r


@pytest.fixture(scope='module')
def finished(source,observed,tmp_path_factory):
    _,path,before=observed
    m=phone(source,path)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(cpu,pc,width,user):
        if m.pending is None and m.opaque_retired_sim_dma_fence.completed_discards==1:
            m.pending=('stop','retired_native_clobber');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x40000ED6,end=0x40000ED6)
    try:assert m.run(1,quantum=100)=='retired_native_clobber'
    finally:m.uc.hook_del(hook)
    assert (m.instruction_clock(),m.device_clock())==(206885716,334992148)
    assert m.cpu.reg(0)==0 and m.cpu.cpsr==0x400000F3 and m._active_opaque_control is None
    assert m.diagnostic_memory_read(0,0x100000)==low
    changed=bytearray(sram);changed[0x6130:0x6134]=b'\1\0\0\0'
    assert m.diagnostic_memory_read(0x40000000,0xA000)==bytes(changed)
    assert retained(m)==before
    target=tmp_path_factory.mktemp('retired-sim-native-tail')/'complete.ppst'
    save_state(m,target)
    return m,target,before


def test_native_original_tail_then_complete_graph_roundtrip_keeps139_cleanup_and_old_budgets(source,finished):
    m,path,before=finished
    r=phone(source,path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before
    state=r.opaque_retired_sim_dma_fence.snapshot()
    assert state['admitted_reads']==state['completed_discards']==state['native_known_stores']==1
    assert state['last_bus_proof']['retired_sim_dma_source']['native_cleaned_transfers']==139
    assert r.sim_dma._registers[0x80030518]==0
    assert r.board.dma.accepted_dma_starts==139 and r.board.dma.known_quiet is False
    assert r.board.dma.snapshot()['global_status'] is None


def test_genuine_old_pre_fence_archive_cannot_reconstruct_missing_status_receipt(source):
    path=source[2].with_name('pre-fence.ppst')
    assert sha256(path.read_bytes()).hexdigest()=='d684d8a9cb14729ae0d92460050bb3446120a4f76ae337cc6ae6decd7c4ec442'
    m=phone(source,path);before=retained(m)
    assert m.retired_sim_dma_status_receipt._receipt is None
    with pytest.raises(Trap,match='receipt'):m.board.read_value(0x24000000,2)
    assert retained(m)==before and m.opaque_retired_sim_dma_fence.admitted_reads==0


@pytest.mark.parametrize('bad',['receipt-root','fence-root','receipt-field','fence-field','receipt-bool'])
def test_current_archive_requires_fresh_separate_history_fields(source,finished,tmp_path,bad):
    _,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='receipt-root':del root['retired_sim_dma_status_receipt']
        elif bad=='fence-root':del root['opaque_retired_sim_dma_fence']
        elif bad=='receipt-field':del nodes[root['retired_sim_dma_status_receipt']['ref']]['attrs']['_receipt']
        elif bad=='fence-field':del nodes[root['opaque_retired_sim_dma_fence']['ref']]['attrs']['_bus_proof']
        else:nodes[root['retired_sim_dma_status_receipt']['ref']]['attrs']['_observed']=True
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):phone(source,target)
