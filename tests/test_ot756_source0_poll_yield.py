"""Complete original Source0 busy-loop cycles; no synthesized status or ACK."""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756 import state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_timer import seed_due,protocol_inputs,POLL,STATUS
from test_ot756_frame_poll_yield import guest_state,witness


@pytest.fixture(params=('queued25','deadline18'))
def timer(controlled_library,request):
    if request.param=='queued25':return seed_due(controlled_library)
    from test_ot756_deadline18_active import due
    return due(controlled_library)


def fixed_point(m,lr=None):
    protocol_inputs(m)
    m.board.interrupts.mask|=3
    if lr is not None:m.cpu.set_reg(14,lr)
    m.cpu.run(3)
    c=m.board.source0_timer
    assert m.cpu.reg(15)==POLL and m.cpu.reg(0)==c._status_word()<<16
    assert c.phase=='ack-pending' and c.receipt['pc']==POLL and c.receipt['value']==c._status_word()
    return m


@pytest.mark.parametrize('quantum',(1,2,3,4,5,6,9,31,1000,8000))
def test_exact_work_budget_keeps_full_cpu_devices_storage_and_prior_receipts(timer,monkeypatch,quantum):
    # These controlled fragments declare their body/dispatcher prerequisites.
    # The first real LDRH/LSLS/BPL cycle establishes the reusable busy receipt.
    m=fixed_point(timer);c=m.board.source0_timer
    before_receipt=deepcopy(c.receipt)
    # The actual work is compared on independent normal replacements. POLL+2
    # is an existing accepted archive boundary after a real busy LDRH.
    m.cpu.run(1)
    assert m.cpu.reg(15)==POLL+2
    from pathlib import Path
    path=Path(m.output)/'CONTROLLED-source0-busy.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    try:
        start=a.instruction_entries
        with monkeypatch.context() as patch:
            patch.setattr(type(a.board.source0_timer),'poll_yield_boundary',lambda *args:False)
            assert a.run(1,quantum=quantum)=='budget_exhausted'
        assert b.run(1,quantum=quantum)=='budget_exhausted'
        assert guest_state(a)==guest_state(b)
        assert a.instruction_entries==start+quantum
        assert a.instruction_entries-b.instruction_entries==3*(quantum//3)
        for owner in (a,b):
            t=owner.board.source0_timer
            assert t.phase=='ack-ready' and t.history==c.history
            assert t.receipt==before_receipt
            assert owner.board.card_channel_transport.last_entry==owner.instruction_entries
    finally:state.dispose(a);state.dispose(b)


@pytest.mark.parametrize('phase',(0,1,2))
def test_busy_predicate_is_readonly_at_all_three_original_phases(timer,phase):
    m=fixed_point(timer)
    if phase:m.cpu.run(phase)
    before=guest_state(m),m.instruction_entries,deepcopy(m.board.source0_timer.receipt)
    with witness(m):assert m.board.source0_timer.poll_yield_boundary(POLL+2*phase,2)
    assert (guest_state(m),m.instruction_entries,m.board.source0_timer.receipt)==before


@pytest.mark.parametrize('change',('receipt','flags','r0','lr','shadow','busy','frame','unrelated-irq','lease','pending-card'))
def test_nonfixed_or_foreign_context_retains_native_path(timer,change):
    m=fixed_point(timer);c=m.board.source0_timer
    failure=False
    if change=='receipt':c.receipt['value']^=12
    elif change=='flags':m.uc.reg_write(UC_ARM_REG_CPSR,m.cpu.cpsr|0x40000000)
    elif change=='r0':m.cpu.set_reg(0,8)
    elif change=='lr':m.cpu.set_reg(14,0x16BEF)
    elif change=='shadow':m.write(0x03166B1C,(c._status_word()^12).to_bytes(2,'little'));failure=True
    elif change=='busy':m.write(0x03166ADC,b'\1');failure=True
    elif change=='frame':m.w32(m.cpu.reg(13)+12,0x218);failure=True
    elif change=='unrelated-irq':m.board.interrupts.causes|=1<<7;m.board.interrupts.mask&=~(1<<7)
    elif change=='lease':m.device_transaction=(m.board,STATUS,STATUS+2)
    else:m.board.card_channel_transport.card.rx.append(0x3B)
    before=guest_state(m),m.instruction_entries
    with witness(m):
        if failure:
            with pytest.raises(Trap):c.poll_yield_boundary(POLL,2)
        else:assert c.poll_yield_boundary(POLL,2) is False
    assert (guest_state(m),m.instruction_entries)==before


def test_no_epoch_or_receipt_is_created_by_direct_cpu_poll_work(timer):
    m=fixed_point(timer);c=m.board.source0_timer
    before=(m.quanta,m.board.timers.elapsed_ticks,m.board.timers.epochs,deepcopy(c.receipt))
    entries=m.instruction_entries
    m.cpu.run(30)
    assert m.instruction_entries==entries+30
    assert (m.quanta,m.board.timers.elapsed_ticks,m.board.timers.epochs,c.receipt)==before


@pytest.mark.parametrize('phase',(0,1,2))
def test_existing_opaque_tail_abi_preserves_full_original_poll_cycle(timer,phase):
    m=fixed_point(timer,0x03CD1FA5)
    if phase:m.cpu.run(phase)
    before=guest_state(m),m.instruction_entries
    with witness(m):assert m.board.source0_timer.poll_yield_boundary(POLL+2*phase,2)
    assert (guest_state(m),m.instruction_entries)==before


def test_opaque_cycle_context_does_not_authorize_status_read_at_lsls(timer):
    m=fixed_point(timer,0x03CD1FA5);m.cpu.run(1)
    mailbox=m.board.dsp_mailbox
    assert not mailbox.owns_source0_tail(POLL+2,m.cpu.reg(13))
    assert mailbox.owns_source0_tail(POLL+2,m.cpu.reg(13),poll_cycle=True)
    before=guest_state(m),m.instruction_entries
    with pytest.raises(Trap):m.board.read(STATUS,2)
    assert (guest_state(m),m.instruction_entries)==before


def test_changed_opaque_lr_does_not_reuse_previous_read_ownership(timer):
    m=fixed_point(timer,0x03CD1FA5);m.cpu.set_reg(14,0x03CD1FA7)
    before=guest_state(m),m.instruction_entries
    with witness(m):assert not m.board.source0_timer.poll_yield_boundary(POLL,2)
    assert (guest_state(m),m.instruction_entries)==before


@pytest.mark.parametrize('quantum',(9,1000,8000))
def test_opaque_cycle_runs_match_full_native_cpu_and_state(timer,tmp_path,monkeypatch,quantum):
    m=fixed_point(timer,0x03CD1FA5);m.cpu.run(1)
    path=tmp_path/'CONTROLLED-opaque-source0.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    try:
        before=deepcopy(a.board.source0_timer.receipt);entries=a.instruction_entries
        with monkeypatch.context() as patch:
            patch.setattr(type(a.board.source0_timer),'poll_yield_boundary',lambda *args:False)
            assert a.run(1,quantum=quantum)=='budget_exhausted'
        assert b.run(1,quantum=quantum)=='budget_exhausted'
        assert guest_state(a)==guest_state(b)
        assert a.instruction_entries==entries+quantum
        assert a.instruction_entries-b.instruction_entries==3*(quantum//3)
        assert a.board.source0_timer.receipt==b.board.source0_timer.receipt==before
    finally:state.dispose(a);state.dispose(b)
