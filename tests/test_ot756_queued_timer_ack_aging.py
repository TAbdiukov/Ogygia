"""Stable queued ACKs after genuine mixed-kind Source0 history aging.

Task/dispatcher and source1 programmer inputs use the retained controlled
fixtures. A real queued final LDRH, then32 real empty-TX IRQ/POLL services,
age the queued journal entry. No ACK, due event or retired record is staged.
The notification tail for queued service remains explicitly protocol-only.
"""
from copy import deepcopy
from dataclasses import replace

import pytest

from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_queued_timer_mixed_ack import mixed_retirements,settle_source1,final_poll
from test_ot756_deadline18_active import queued_program_on_same_handler,finish_source1,advance_all
from test_ot756_frame_clock import first_status
from test_ot756_source0_timer import setup_data,original_entry
from test_ot756_mailbox_source0_generic import request,enter,finish
from test_ot756_mailbox_demand import architecture,fields
from test_ot756_flash_execute import until


def protected(m):
    return (architecture(m),fields(m.board.queued_timer),fields(m.board.source0_timer),
            m.board.interrupts.snapshot(),m.read(0x58E8,0x20),m.read(0x03169D40,0x18),
            m.device_transaction)


def next_queued_program(m):
    # Reuse the established frame grid and genuinely enter its next Source1
    # service. The retained helper admits the original paired native stores;
    # its already-retired STRH boundary is explicitly controlled, not executed.
    clock=m.board.frame_clock
    target=clock.arm['ticks']+(clock.frames+1)*1024
    advance_all(m,target-m.board.timers.elapsed_ticks)
    first_status(m)
    queued_program_on_same_handler(m,0)
    finish_source1(m)
    target=m.board.queued_timer.active['due_ticks']
    advance_all(m,target-m.board.timers.elapsed_ticks)
    settle_source1(m)
    setup_data(m);m.write(0x03167ACD,b'\0')
    q,s=m.board.queued_timer,m.board.source0_timer
    assert (q.writes,q.acknowledged_generation,s.generation,s.queued_acknowledged_generation)==(3,2,3,2)
    assert s.phase=='due' and s.kind=='queued25' and s.event==q.due
    return m


def test_native_history_aging_new_due_and_both_ack_archives(controlled_library,tmp_path,monkeypatch):
    m=mixed_retirements(controlled_library)
    q,s=m.board.queued_timer,m.board.source0_timer
    assert q.acknowledged_generation==s.queued_acknowledged_generation==2
    m.profile=replace(m.profile,virtual_dsp_mailbox=True,counter_ticks_per_opportunity=1)
    setup_data(m);m.write(0x03167ACD,b'\0')
    for generation in range(1,33):
        request(m);enter(m);finish(m)
        assert q.acknowledged_generation==s.queued_acknowledged_generation==2
    assert len(s.history)==32 and all(r['kind']=='mailbox-tx' for r in s.history)
    assert s.serviced==1 and s.mailbox_serviced==32
    next_queued_program(m)
    old=protected(m)
    path=tmp_path/'aged-queued-new-due.ppst';save_state(m,path)
    replacement=load_state(m,path)
    assert replacement is not m and protected(replacement)==old
    q,s=replacement.board.queued_timer,replacement.board.source0_timer
    # Retired ACK validation must not reread the old queue node/controller or
    # its Source1 programmer stack. The current IRQ has not entered yet.
    read=replacement.read
    def bounded(address,size):
        assert not any(address<end and start<address+size for start,end in
                       ((0x58E8,0x5908),(0x03169D40,0x03169D58),(0x3C2D0,0x3C2E8)))
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(replacement,'read',bounded)
        q.validate_state();s.validate_state()
    original_entry(replacement);until(replacement,0x16DA6,quantum=1000)
    assert q.acknowledged_generation==s.queued_acknowledged_generation==2
    final_poll(replacement)  # Original final LDRH updates both stable ACKs.
    assert q.acknowledged_generation==s.queued_acknowledged_generation==3
    assert q.due is None and s.phase=='idle' and s.serviced==2
    after=protected(replacement)
    path=tmp_path/'aged-queued-retired.ppst';save_state(replacement,path)
    retired=load_state(replacement,path)
    assert retired is not replacement and protected(retired)==after
    assert protected(m)==old


@pytest.mark.parametrize('owner,value',(('queued',0),('queued',1),('source0',1),('source0',3),('source0',True)))
def test_stable_ack_mirror_or_type_corruption_is_rejected_without_effects(controlled_library,owner,value):
    m=mixed_retirements(controlled_library)
    if owner=='queued':m.board.queued_timer.acknowledged_generation=value
    else:m.board.source0_timer.queued_acknowledged_generation=value
    before=protected(m)
    with pytest.raises(ValueError):m.board.queued_timer.validate_state()
    assert protected(m)==before
    with pytest.raises(ValueError):m.board.source0_timer.validate_state()
    assert protected(m)==before


def test_matching_forged_ack_cannot_override_retained_native_receipt(controlled_library):
    m=mixed_retirements(controlled_library)
    m.board.queued_timer.acknowledged_generation=m.board.source0_timer.queued_acknowledged_generation=1
    before=protected(m)
    with pytest.raises(ValueError):m.board.queued_timer.validate_state()
    with pytest.raises(ValueError):m.board.source0_timer.validate_state()
    assert protected(m)==before
