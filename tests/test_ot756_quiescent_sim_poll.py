"""Quiescent initialized SIM permits only complete native busy-loop cycles."""
from copy import deepcopy
from dataclasses import replace

import pytest

from ot756.frame_clock import POLL
from ot756 import state
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import clock  # noqa:F401
from test_ot756_frame_poll_yield import (fixed_point,guest_state,architecture,native_run,witness,
    quiescent_card_watermark)
from test_ot756_card_channel_transport import (setup,native_drain,native_send,write,read,TX,C300,
    STATUS,RX)


def initialized(m,inserted):
    setup(m,inserted)
    if inserted:
        assert native_drain(m)==b'\x3b\0'
        native_send(m,bytes.fromhex('a07f000000'))
        assert native_drain(m)==bytes.fromhex('6d00')
    assert m.board.card_channel_config.initialized
    assert quiescent_card_watermark(m)
    return m


@pytest.mark.parametrize('inserted',(False,True))
@pytest.mark.parametrize('grid',('legacy1024','counter32768'))
@pytest.mark.parametrize('quantum',(1,2,3,9,1000,8000))
def test_initialized_quiescent_card_matches_native_full_state_and_retained_history(clock,tmp_path,monkeypatch,inserted,grid,quantum):
    m=clock
    m.profile=replace(m.profile,virtual_frame_timebase=grid)
    # Native SIM fragments use their retained20-instruction helper budget.
    # Keep Source1 masked until the separately declared handler fixture; its
    # corrected151/152-tick period must not starve that unrelated initializer.
    m.board.interrupts.mask|=2
    m=initialized(m,inserted)
    fixed_point(m)
    past=deepcopy((m.board.card_channel_transport.receipt,m.board.card_channel_transport.history))
    path=tmp_path/'CONTROLLED-quiescent-SIM.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    try:
        before=a.instruction_entries
        assert native_run(a,monkeypatch,quantum)==b.run(1,quantum=quantum)=='budget_exhausted'
        assert guest_state(a)==guest_state(b)
        assert a.instruction_entries==before+quantum
        assert a.instruction_entries-b.instruction_entries==3*(quantum//3)
        for owner in (a,b):
            t=owner.board.card_channel_transport
            assert t.last_entry==owner.instruction_entries
            assert (t.receipt,t.history)==past
            t.validate_live()
    finally:
        state.dispose(a);state.dispose(b)


def preserved_frame_call(m,call):
    context=m.cpu.save();last=m.last_instruction
    try:call()
    finally:m.cpu.restore(context);m.last_instruction=last


@pytest.mark.parametrize('kind',('staged-tx','started-tx','pending-tx','pending-reset','rx-event','rx-replay'))
def test_live_native_card_fences_retain_complete_poll_work(clock,kind):
    if kind in ('rx-event','rx-replay'):
        setup(clock,True)
        clock.board.interrupts.mask|=1<<8
    else:
        initialized(clock,False)
    m=fixed_point(clock);t=m.board.card_channel_transport
    def stage():
        if kind in ('rx-event','rx-replay'):
            if kind=='rx-replay':
                assert read(m,STATUS)==1
                assert read(m,RX)==0x3B
                # Retire the actual STATUS LDRH alone. At this point its
                # receipt has no later native instruction and must fence RX.
                m.cpu.set_reg(5,C300);m.cpu.branch(0x03B460B5);m.cpu.run(1)
                assert t.receipt['value']==0x8000 and t.receipt['entry']==m.instruction_entries
                assert t.event is None and t.card.rx
            return
        if kind=='pending-reset':
            write(m,C300,0xA300);write(m,C300,0xA380);write(m,C300,0xA343)
            assert t.pending['kind']=='reset';return
        write(m,TX,0xA0)
        if kind!='staged-tx':write(m,C300,0xA343)
        if kind=='pending-tx':
            write(m,C300,0xA743);assert t.pending['kind']=='tx'
    preserved_frame_call(m,stage)
    before=guest_state(m),m.instruction_entries
    with witness(m):assert m.board.frame_clock.poll_yield_boundary(POLL,2) is False
    assert (guest_state(m),m.instruction_entries)==before
    entry=m.instruction_entries
    assert m.run(1,quantum=9)=='budget_exhausted'
    # An equal-age RX receipt fences the initial boundary. One actual cycle
    # then satisfies that age naturally; the remaining six may be omitted.
    assert m.instruction_entries==entry+(3 if kind=='rx-replay' else 9)


@pytest.mark.parametrize('change',('pending-data','malformed-header','partial-data','foreign-owner'))
def test_malformed_or_foreign_card_owner_disables_yield_atomically(clock,change):
    m=fixed_point(initialized(clock,False));t=m.board.card_channel_transport
    if change=='pending-data':t.card.pending_data=1
    elif change=='malformed-header':t.card.header.extend(b'\xA0'*6)
    elif change=='partial-data':t.card.data.append(0)
    else:t.machine=object()
    before=architecture(m),m.instruction_entries,m.board.timers.elapsed_ticks
    with witness(m):assert m.board.frame_clock.poll_yield_boundary(POLL,2) is False
    assert (architecture(m),m.instruction_entries,m.board.timers.elapsed_ticks)==before
