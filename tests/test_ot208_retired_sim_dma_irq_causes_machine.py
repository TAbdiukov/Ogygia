"""Genuine CTIRQ1 recovery, retaining the native v1 CTIRQ2 receipt exactly."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.hle_access import HLE_ACCESS
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');root=os.environ.get('OT208_RETIRED_SIM_CTIRQ1_RUN')
    if not fw or not root:pytest.skip('external image and genuine CTIRQ1 pre-read state required')
    root=Path(root);path=root/'pre-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='aa8a4bdcf6c681d5498a4a9aeef3bed11d10bc2d91bf80a3e88a6fb1684acbf5'
    d=json.loads((root/'diagnostic.json').read_text());proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None
    assert HLE_ACCESS.snapshot()==dict(version=1,default='allow',denials=[])
    return fw,OT208Profile(**d['settings']),path,d


def phone(evidence,path=None):return load_state(OT208Machine(evidence[0],evidence[1]),path or evidence[2])


def retained(m):
    return deepcopy(dict(dma=m.board.dma.snapshot(),engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),
        status=m.retired_sim_dma_status_receipt.snapshot(),idle=m.opaque_retired_sim_dma_fence.snapshot(),
        boot=m.opaque_idle_emi_fence.snapshot(),oldirq=m.opaque_idle_emi_recovery.snapshot(),
        published=m.opaque_published_sim_dma_irq_fence.snapshot(),pending=m.opaque_pending_sim_dma_irq_fence.snapshot(),
        completed=m.opaque_completed_sim_dma_irq_fence.snapshot(),publication=m.sim_t0_publication_receipt.snapshot(),
        sleep=m.idle_sleep.snapshot(),receive=m.virtual_receive_job_underflow.snapshot(),
        commands=m.dsp_runtime_request.snapshot(),ack=m.virtual_initial_playback_ack.snapshot(),
        stop=m.virtual_wt_stop_service.snapshot(),keypad=m.keypad.snapshot(),native_keys=m.native_key_event_count))


@pytest.fixture(scope='module')
def finished(evidence,tmp_path_factory):
    m=phone(evidence);o=m.opaque_retired_sim_dma_irq_fence
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206886298,335148230,0x40000F7E)
    # No reconstruction or normalization: the already saved v1 public row and
    # old-only snapshot still match their original diagnostic representation.
    assert json.dumps(o.snapshot(),sort_keys=True)==json.dumps(evidence[3]['opaque_retired_sim_dma_irq_fence'],sort_keys=True)
    old=retained(m);old_rows=json.dumps(o.snapshot()['records'],separators=(',',':'))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(u,pc,n,user):
        if m.pending is None and o.completed_discards==2:
            m.pending=('stop','actual_ctirq1_clobber');u.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x40000F82,end=0x40000F82)
    try:assert m.run(1,quantum=16)=='actual_ctirq1_clobber'
    finally:m.uc.hook_del(hook)
    assert(m.instruction_clock(),m.device_clock())==(206886300,335148232)
    assert m.cpu.reg(0)==3 and m.cpu.cpsr==0xB2 and m._active_opaque_control is None
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert retained(m)==old
    assert json.dumps(o.snapshot()['records'][:1],separators=(',',':'))==old_rows
    path=tmp_path_factory.mktemp('actual-retired-ctirq1')/'complete-native-ctirq1.ppst';save_state(m,path)
    return m,path,old


def test_actual_native_f82_keeps_v1_and_records_actual_cause1_with_equal_independent_counts(finished):
    m,_,old=finished;rows=m.opaque_retired_sim_dma_irq_fence._records
    assert len(rows)==2 and retained(m)==old
    first,second=[r['proof']['retired_sim_dma_source']for r in rows]
    assert first['tag']=='retired-local-sim139-ctirq2-recovery-v1'
    assert second['tag']=='retired-local-sim139-ctirq1-recovery-v2'
    assert first['tdma_ctirq2_count']==second['tdma_selected_event_count']==1702
    assert second['ctirq_logical_source']==1 and second['sleep_sequence']==1744


def test_normal_whole_state_roundtrip_retains_both_receipts_and_all_aliases(evidence,finished):
    m,path,old=finished;r=phone(evidence,path)
    comparison=compare(m,r);assert comparison['equal'],comparison['differences']
    assert retained(r)==old and r.opaque_retired_sim_dma_irq_fence.completed_discards==2
    assert r.opaque_retired_sim_dma_irq_fence._status.__self__ is r.retired_sim_dma_status_receipt
    assert r.opaque_retired_sim_dma_irq_fence._idle.__self__ is r.opaque_retired_sim_dma_fence


@pytest.mark.parametrize('bad',['missing-cause','cause-bool','count-bool'])
def test_new_source_receipt_requires_its_actual_typed_cause_and_selected_count(evidence,finished,tmp_path,bad):
    _,path,_=finished
    def change(manifest):
        ns=manifest['graph']['nodes'];root=ns[manifest['graph']['root']['ref']]['attrs']
        owner=ns[root['opaque_retired_sim_dma_irq_fence']['ref']]['attrs']
        row=ns[owner['_records']['ref']]['items'][1]
        def item(ref,key):return next(v for k,v in ns[ref['ref']]['items']if k==key)
        source=item(item(row,'proof'),'retired_sim_dma_source');items=ns[source['ref']]['items']
        key='tdma_selected_event_count'if bad=='count-bool'else'ctirq_logical_source'
        index=next(i for i,pair in enumerate(items)if pair[0]==key)
        if bad=='missing-cause':items.pop(index)
        else:items[index][1]=True
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):phone(evidence,target)
