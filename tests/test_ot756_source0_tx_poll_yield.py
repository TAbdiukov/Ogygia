"""Native TX-ready complete cycles retain the full selected-demand contract."""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn import UC_HOOK_MEM_READ,UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756 import state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_source0_generic import seed,request,native_to,POLL,STATUS
from test_ot756_source0_timer import original_entry
from test_ot756_frame_poll_yield import guest_state,witness
from test_ot756_source0_busy_save import exact_state


def fixed_point(m,lr=None,*,nested=False):
    seed(m);request(m)
    if nested:
        from test_ot756_source0_nested import enter_nested
        enter_nested(m)
    else:original_entry(m)
    def cpu_to(address):
        def stop(uc,pc,width,data):uc.emu_stop()
        hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=address,end=address)
        try:
            for _ in range(40):
                m.pending=None;m.cpu.run(1000)
                if m.cpu.reg(15)==address:return
                if m.pending is not None:
                    assert m.pending[0]=='rom_hle'
                    assert m._finish_run_pending() is None
            pytest.fail('Original native TX body did not reach its boundary')
        finally:m.uc.hook_del(hook)
    if lr is not None:cpu_to(0x16DE2);m.cpu.set_reg(14,lr)
    cpu_to(POLL)
    m.pending=None
    m.profile=replace(m.profile,virtual_epoch_policy='instruction-budget')
    m.board.interrupts.mask|=3
    m.cpu.run(3)
    c=m.board.source0_timer
    assert c.kind=='mailbox-tx' and c.phase=='ack-pending'
    assert m.cpu.reg(15)==POLL and m.cpu.reg(0)==0x10000
    assert c.receipt['pc']==POLL and c.receipt['value']==1
    return m


@pytest.mark.parametrize('lr',(None,0x03B76B43))
@pytest.mark.parametrize('phase',(0,1,2))
def test_native_tx_fixed_point_predicate_is_pure_at_all_original_phases(controlled_library,lr,phase):
    m=fixed_point(controlled_library,lr)
    if phase:m.cpu.run(phase)
    before=exact_state(m)
    with witness(m):assert m.board.source0_timer.poll_yield_boundary(POLL+phase*2,2)
    assert exact_state(m)==before


@pytest.mark.parametrize('quantum',(1,2,3,4,9,32,1000,16000))
def test_equal_allowance_keeps_full_guest_state_and_every_prior_tx_receipt(controlled_library,tmp_path,monkeypatch,quantum):
    m=fixed_point(controlled_library,0x03B76B43);m.cpu.run(1)
    path=tmp_path/'CONTROLLED-native-tx-busy.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    prior=deepcopy((m.board.source0_timer.receipt,m.board.source0_timer.history,
        m.board.dsp_mailbox.ready_history,m.board.dsp_mailbox.ready_event))
    try:
        with monkeypatch.context() as patch:
            patch.setattr(type(a.board.source0_timer),'poll_yield_boundary',lambda *args:False)
            assert a.run(1,quantum=quantum)=='budget_exhausted'
        assert b.run(1,quantum=quantum)=='budget_exhausted'
        assert guest_state(a)==guest_state(b)
        assert a.instruction_entries-b.instruction_entries==3*(quantum//3)
        for owner in(a,b):
            assert (owner.board.source0_timer.receipt,owner.board.source0_timer.history,
                owner.board.dsp_mailbox.ready_history,owner.board.dsp_mailbox.ready_event)==prior
            assert owner.board.source0_timer.phase=='ack-ready'
            assert owner.board.dsp_mailbox.ready_serviced==0
        # The original later LDRH, rather than the yield, acknowledges TX-ready.
        for owner in(a,b):native_to(owner,0x214)
        assert guest_state(a)==guest_state(b)
        assert a.board.source0_timer.phase=='idle'
        assert a.board.source0_timer.receipt['value']==0x8000
        assert a.board.dsp_mailbox.ready_serviced==1
    finally:state.dispose(a);state.dispose(b)


@pytest.mark.parametrize('change',('receipt-generation','receipt-owner','status','event-generation',
    'demand-generation','header','body','publication','saved-frame','tcb','external-pending','sim-pending'))
def test_foreign_or_incomplete_tx_context_keeps_native_path(controlled_library,change):
    m=fixed_point(controlled_library);c=m.board.source0_timer;box=m.board.dsp_mailbox
    failure=False
    if change=='receipt-generation':c.receipt['generation']+=1
    elif change=='receipt-owner':c.receipt['lr']^=2
    elif change=='status':c.receipt['value']=2
    elif change=='event-generation':box.ready_event['generation']+=1;failure=True
    elif change=='demand-generation':box.ready_trigger['generation']+=1;failure=True
    elif change=='header':c.inputs['header']=2;failure=True
    elif change=='body':c.inputs['body_done']=False;failure=True
    elif change=='publication':box.published+=1;failure=True
    elif change=='saved-frame':m.w32(m.cpu.reg(13)+12,0x218);failure=True
    elif change=='tcb':m.w32(0x2D30,0);failure=True
    elif change=='external-pending':
        from ot756.external_link import ExternalLink
        m.profile=replace(m.profile,virtual_external_port=True)
        m.board.external_link=ExternalLink(m)
        m.board.external_link.pending.append(dict(entry=m.instruction_entries+10))
    else:m.board.card_channel_transport.card.rx.append(0x3B)
    before=guest_state(m),m.instruction_entries
    with witness(m):
        if failure:
            with pytest.raises((Trap,ValueError)):c.poll_yield_boundary(POLL,2)
        else:assert not c.poll_yield_boundary(POLL,2)
    assert (guest_state(m),m.instruction_entries)==before


@pytest.mark.parametrize('lr',(None,0x03B76B43))
def test_actual_tx_bpl_boundary_saves_loads_and_resumes_without_changing_any_blob(controlled_library,tmp_path,lr):
    m=fixed_point(controlled_library,lr);before=exact_state(m)
    path=tmp_path/'actual-native-tx-bpl.ppst';save_state(m,path)
    clone=load_state(m,path)
    try:
        assert exact_state(m)==exact_state(clone)==before
        for owner in(m,clone):
            assert owner.run(1,quantum=3)=='budget_exhausted'
            owner.cpu.run(3)
        assert exact_state(m)==exact_state(clone)
        assert clone.board.source0_timer.receipt['value']==0x8000
        assert clone.board.dsp_mailbox.ready_serviced==1
    finally:state.dispose(clone)


def test_unretired_tx_ldrh_cannot_claim_the_prior_completed_cycle(controlled_library,tmp_path):
    m=fixed_point(controlled_library)
    def stop(uc,kind,address,width,value,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_MEM_READ,stop,begin=STATUS,end=STATUS)
    try:m.cpu.run(1)
    finally:m.uc.hook_del(hook)
    assert m.last_instruction==(POLL,2)
    before=exact_state(m)
    with pytest.raises(ValueError):m.board.source0_timer.validate_state()
    path=tmp_path/'INVALID-unretired-tx-poll.ppst';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert exact_state(m)==before


def test_actual_nested_tx_retains_native_work_and_its_previous_archive_boundary(controlled_library):
    m=fixed_point(controlled_library,nested=True);c=m.board.source0_timer
    assert c.handler['handler_sp']==0x3C294 and c.handler['irq_depth']==2
    before=exact_state(m)
    with witness(m):assert not c.poll_yield_boundary(POLL,2)
    # Nested TX complete-cycle archive acceptance is deliberately outside this
    # ordinary-workspace change; the existing post-LDRH boundary still works.
    with pytest.raises(ValueError):c.validate_state()
    assert exact_state(m)==before
    m.cpu.run(1);c.validate_state()
