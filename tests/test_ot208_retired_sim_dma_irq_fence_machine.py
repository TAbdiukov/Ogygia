"""Normal genuine49-to50 replay; no invented response, pulse or history."""
from copy import deepcopy
from hashlib import sha256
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


@pytest.fixture(scope='module')
def source():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    supplied=os.environ.get('OT208_RETIRED_SIM_IRQ_RUN')
    if not firmware or not supplied:pytest.skip('genuine retired139 pre-IRQ archive and external image required')
    root=Path(supplied);path=root/'pre-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='d64ec7b6c25c6440c35a90cc3b327e472f9c4a652881ca1bd0eba111f69eb65b'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return firmware,profile,path


def phone(source,path=None):return load_state(OT208Machine(source[0],source[1]),path or source[2])


def retained(m):
    return deepcopy(dict(engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),dma=m.board.dma.snapshot(),
        status49=m.retired_sim_dma_status_receipt.snapshot(),idle49=m.opaque_retired_sim_dma_fence.snapshot(),
        boot=m.opaque_idle_emi_fence.snapshot(),oldirq=m.opaque_idle_emi_recovery.snapshot(),
        completed=m.opaque_completed_sim_dma_fence.snapshot(),irq=m.opaque_completed_sim_dma_irq_fence.snapshot(),
        pending=m.opaque_pending_sim_dma_irq_fence.snapshot(),published=m.opaque_published_sim_dma_irq_fence.snapshot(),
        publication=m.sim_t0_publication_receipt.snapshot(),sleep=m.idle_sleep.snapshot(),
        receive=m.virtual_receive_job_underflow.snapshot(),requests=m.dsp_runtime_request.snapshot(),
        initial=m.virtual_initial_playback_ack.snapshot(),stop=m.virtual_wt_stop_service.snapshot(),contacts=m.keypad.snapshot()))


@pytest.fixture(scope='module')
def finished(source,tmp_path_factory):
    m=phone(source)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206885828,335128230,0x40000F7E)
    assert m.opaque_retired_sim_dma_irq_fence.admitted_reads==0
    before=retained(m)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(cpu,pc,width,user):
        if m.pending is None and m.opaque_retired_sim_dma_irq_fence.completed_discards==1:
            m.pending=('stop','retired_irq_native_clobber');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x40000F82,end=0x40000F82)
    try:assert m.run(1,quantum=16)=='retired_irq_native_clobber'
    finally:m.uc.hook_del(hook)
    assert(m.instruction_clock(),m.device_clock())==(206885830,335128232)
    assert m.cpu.reg(0)==3 and m.cpu.cpsr==0xB2 and m._active_opaque_control is None
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert retained(m)==before
    path=tmp_path_factory.mktemp('retired-sim-irq-native')/'complete.ppst';save_state(m,path)
    return m,path,before


def test_genuine49_migration_keeps_prospective_status_idle_wake_sources_and_new_owner_unissued(source):
    m=phone(source);o=m.opaque_retired_sim_dma_irq_fence
    assert not o._records and o.admitted_reads==o.completed_discards==0
    assert m.retired_sim_dma_status_receipt._receipt['ordinal']==1
    assert m.opaque_retired_sim_dma_fence.completed_discards==1
    assert m.idle_sleep.snapshot()['last_wake']['sequence']==1743
    assert o._status.__self__ is m.retired_sim_dma_status_receipt
    assert o._idle.__self__ is m.opaque_retired_sim_dma_fence
    assert o._sim.__self__ is m.sim_dma and o._card.__self__ is m.virtual_sim_card
    assert o._sleep.__self__ is m.idle_sleep


def test_original_native_irq_discard_has_no_stores_and_keeps_all_earlier_histories(finished):
    m,_,before=finished;o=m.opaque_retired_sim_dma_irq_fence
    assert o.admitted_reads==o.completed_discards==len(o._records)==1 and retained(m)==before
    s=o._records[0]['proof']['retired_sim_dma_source']
    assert(s['command_serial'],s['status_ordinal'],s['idle_discard_count'],s['sleep_sequence'])==(139,1,1,1743)
    assert s['wake_device_tick']==335128192 and s['tdma_pulse'][1]['instruction']==335128224
    assert o._records[0]['proof']['irq_read_cpu']==206885829
    assert m.board.dma.known_quiet is False and m.board.dma.snapshot()['global_status'] is None


def test_completed_irq_archive_roundtrip_preserves_whole_graph_and_fresh_callback_bindings(source,finished):
    m,path,before=finished;r=phone(source,path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert retained(r)==before
    o=r.opaque_retired_sim_dma_irq_fence
    assert o._read.__self__ is r and o._clock.__self__ is r and o._instruction.__self__ is r
    assert o._status.__self__ is r.retired_sim_dma_status_receipt
    assert o._idle.__self__ is r.opaque_retired_sim_dma_fence


@pytest.mark.parametrize('bad',['root','records','progress','bool','source'])
def test_current50_archive_requires_complete_typed_irq_history(source,finished,tmp_path,bad):
    _,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='root':del root['opaque_retired_sim_dma_irq_fence'];return
        attrs=nodes[root['opaque_retired_sim_dma_irq_fence']['ref']]['attrs']
        if bad=='records':del attrs['_records']
        elif bad=='progress':del attrs['_last_sleep_sequence']
        elif bad=='bool':attrs['_last_status_ordinal']=True
        else:
            # A detached archive corruption of the current receipt owner's
            # source counter, never a change to the native replay machine.
            nodes[root['retired_sim_dma_status_receipt']['ref']]['attrs']['_observed']=0
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):phone(source,target)
