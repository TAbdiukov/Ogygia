"""EVTENA0 bits differ from CIRQ hardware masks; no new hardware output.

Bit combinations below are detached metadata negatives, not executed writes.
The native case starts from an actual CTIRQ1 pulse after DTIRQ was disabled.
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
from ot208.retired_sim_dma_irq_fence import retired_irq_source,_source_valid
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests import test_ot208_retired_sim_dma_irq_fence as historical
from tests import test_ot208_retired_sim_dma_irq_causes as causes
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');run=os.environ.get('OT208_RETIRED_SIM_DTIRQ_DISABLED_RUN')
    if not fw or not run:pytest.skip('external image and genuine CTIRQ1 after native DTIRQ-disable checkpoint required')
    root=Path(run);path=root/'pre-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='a20dc66382ec20ad8a7cb4eac436b904ae05740dc52c73a4842874f022cc90c2'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes']==[]
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206899342,335308230,0x40000F7E)
    assert m.tdma_clock.snapshot()['timed_events']['enabled']==0x3006
    return fw,profile,path,m


@pytest.fixture(scope='module')
def old_ctirq2():
    return historical.evidence.__wrapped__()


@pytest.fixture
def current(evidence):
    m=evidence[3];f=causes.f.__wrapped__(m)
    f.cpu=m.instruction_clock()+1;f.tick=m.device_clock()+1
    return f


@pytest.mark.parametrize('logical',[1,2])
@pytest.mark.parametrize('enabled',[0,1,2,4,6,7,0x3006,0x3007])
def test_live_and_saved_sources_require_selected_evt_enable_bit_not_controller_mask(current,old_ctirq2,logical,enabled):
    f=current if logical==1 else historical.f.__wrapped__(old_ctirq2)
    f.sources['tdma']['timed_events']['enabled']=enabled
    before=deepcopy(f.sources)
    selected=bool(enabled&(1<<logical))
    if selected:
        result=retired_irq_source(**f.sources,device_tick=f.tick)
        assert result['tdma_enabled']==enabled and _source_valid(result)
        # A controller bit alone never substitutes for its TDMA event enable.
        result['tdma_enabled']=1<<(logical-1)
        assert not _source_valid(result)
    else:
        with pytest.raises(Trap,match='TDMA pulse timing metadata'):
            retired_irq_source(**f.sources,device_tick=f.tick)
    assert f.sources==before


@pytest.mark.parametrize('bad',[True,False,2.0,None])
def test_evt_enable_requires_actual_integer_metadata(current,bad):
    current.sources['tdma']['timed_events']['enabled']=bad
    with pytest.raises(Trap):retired_irq_source(**current.sources,device_tick=current.tick)


def test_actual_native_dtirq_disable_leaves_both_ctirq_events_enabled(current):
    p=retired_irq_source(**current.sources,device_tick=current.tick)
    assert p['tdma_enabled']==0x3006 and p['ctirq_logical_source']==1
    assert(p['status_ordinal'],p['idle_discard_count'],p['sleep_sequence'])==(4,4,1746)
    assert p['tdma_selected_event_count']==1703
    assert [r['instruction']for r in p['tdma_pulse']]==[335308192,335308224]
    assert current.sources['idle_sleep']['last_wake']['hardware_lines']==[0]
    assert current.sources['idle_sleep']['last_wake']['eligible_mask']==1
    assert current.sources['card']['t0_commands']==139


def test_captured_native_evt_enable_programming_precedes_this_real_pulse(evidence):
    root=evidence[2].parent.parent
    run=root/'native-sim-recurring-wakes-20261104-151000'
    proof=json.loads((run/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['seed_sha256']=='821256682964c6fe0c52f70734682f63640ed0242252a07581c54c58e7f5a497'
    rows=[json.loads(line)for line in(run/'trace.jsonl').read_text().splitlines()]
    accesses=[row for row in rows if row.get('address')==0x80200150 and row.get('event')=='access']
    assert [(row['direction'],row['width'],row['value'])for row in accesses]==[
        ('write',2,0x3006),('read',2,0x3006),('write',2,0x3006)]
    assert accesses[0]['pc']==0x080EDE50  # STRH table[R0+38] -> EVTENA0.
    pre=json.loads((root/'native-sim-retired-ctirq1-pre-20261104-143800'/'diagnostic.json').read_text())
    assert pre['tdma_clock']['timed_events']['enabled']==0x3007


@pytest.fixture(scope='module')
def finished(evidence,tmp_path_factory):
    fw,profile,path,_=evidence;m=load_state(OT208Machine(fw,profile),path)
    o=m.opaque_retired_sim_dma_irq_fence
    before=json.dumps(o.snapshot()['records'],sort_keys=True,separators=(',',':'))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    retained=deepcopy((m.board.dma.snapshot(),m.sim_dma.snapshot(),m.virtual_sim_card.snapshot(),
        m.retired_sim_dma_status_receipt.snapshot(),m.opaque_retired_sim_dma_fence.snapshot(),
        m.virtual_wt_stop_service.snapshot(),m.virtual_initial_playback_ack.snapshot(),m.keypad.snapshot()))
    def stop(u,pc,n,user):
        if m.pending is None and o.completed_discards==4:
            m.pending=('stop','actual_dtirq_disabled_ctirq1_clobber');u.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x40000F82,end=0x40000F82)
    try:assert m.run(1,quantum=16)=='actual_dtirq_disabled_ctirq1_clobber'
    finally:m.uc.hook_del(h)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206899344,335308232,0x40000F82)
    assert m.cpu.reg(0)==3 and m.cpu.cpsr==0xB2 and m._active_opaque_control is None
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert json.dumps(o.snapshot()['records'][:3],sort_keys=True,separators=(',',':'))==before
    assert (m.board.dma.snapshot(),m.sim_dma.snapshot(),m.virtual_sim_card.snapshot(),
        m.retired_sim_dma_status_receipt.snapshot(),m.opaque_retired_sim_dma_fence.snapshot(),
        m.virtual_wt_stop_service.snapshot(),m.virtual_initial_playback_ack.snapshot(),m.keypad.snapshot())==retained
    target=tmp_path_factory.mktemp('actual-ctirq1-dtirq-disabled')/'complete-native-discard.ppst'
    save_state(m,target)
    return m,target


def test_actual_native_f7e_movs3_f82_preserves_old_receipts_and_all139_transfers(finished):
    m,_=finished;o=m.opaque_retired_sim_dma_irq_fence
    assert(o.admitted_reads,o.completed_discards,len(o._records))==(4,4,4)
    assert o._records[-1]['proof']['retired_sim_dma_source']['tdma_enabled']==0x3006
    assert m.native_key_event_count==0 and m.keypad.snapshot()['pressed']==[]


def test_normal_complete_state_restores_masks_histories_and_source_aliases(evidence,finished):
    m,path=finished;r=load_state(OT208Machine(evidence[0],evidence[1]),path)
    comparison=compare(m,r);assert comparison['equal'],comparison['differences']
    assert r.opaque_retired_sim_dma_irq_fence._tdma.__self__ is r.tdma_clock
    assert r.opaque_retired_sim_dma_irq_fence._status.__self__ is r.retired_sim_dma_status_receipt


def test_saved_source_cannot_replace_evt_enable_with_controller_mask(finished):
    from copy import copy
    o=copy(finished[0].opaque_retired_sim_dma_irq_fence)
    o._records=deepcopy(o._records);o._bus_proof=deepcopy(o._bus_proof)
    o._records[-1]['proof']['retired_sim_dma_source']['tdma_enabled']=1
    o._bus_proof['retired_sim_dma_source']['tdma_enabled']=1
    with pytest.raises(ValueError):o.validate_state()
