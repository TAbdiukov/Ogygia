"""One owned pending deadline cause; original accepted counter programs.

Outer task/IRQ/list/cache inputs are controlled prerequisites. Original17658
and17540 perform program/collection stores. Final acknowledgments execute the
actual native LDRH. This is not boot, nested-vector or callback-delivery proof.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline18_active import (program,finish_source1,collect_original,
    protocol_final_poll,setup_data,NODE,CONTROL,STATUS)
from test_ot756_deadline_timer import enter_original
from test_ot756_external_link import advance_epoch
from test_ot756_deadline_nested import protected
from test_ot756_flash_execute import until


def selected_due(m):
    program(m)
    d=m.board.deadline_timer;s=m.board.source0_timer
    # Keep the explicitly declared Source1 outer handler in service while the
    # original program expires. The separate Source0 IRQ has not entered yet.
    advance_epoch(m,d.active['due_ticks']-m.board.timers.elapsed_ticks)
    assert d.due is not None and s.phase=='due' and s.handler is None
    return deepcopy(d.due),deepcopy(d.counter_event)


def reprogram_original(m):
    d=m.board.deadline_timer
    head=m.read(CONTROL+4,2)
    cached=m.u32(CONTROL+12)+1
    enter_original(m)
    # A separate controlled updater call retains the existing software head;
    # its declared cached native FN has advanced by one. No event/ACK is seeded.
    m.write(CONTROL+4,head);m.w32(CONTROL+12,cached)
    until(m,0x16EE2,budget=20,quantum=1000)
    assert d.completed['program']['origin']=='source1'
    return deepcopy(d.active)


def insert_original(m,target):
    # The original insertion expects the existing list's selected-target cache
    # and the preinitialized inactive-slot sentinel, as the retained fixture.
    assert m.read(NODE+12,1)==b'\0'
    m.w32(0x03167C5C,m.u32(NODE+4));m.write(NODE+13,b'\xFF')
    for register,value in ((0,9),(1,target),(2,0),(13,0x3C200),(14,0x50001)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x17385);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(m,0x50000,budget=20,quantum=1000)
    assert m.cpu.reg(0)==0 and m.read(NODE+12,3)==b'\1\xFF\0'
    assert m.u32(NODE+16)==target and m.read(CONTROL+5,1)==b'\2'


def real_ack(m):
    protocol_final_poll(m)
    if m.board.source0_timer.phase=='ack-pending':advance_epoch(m)
    # Actual final LDRH, then original LSL/BPL/POP. CPU-only stepping preserves
    # the precise acknowledgment epoch for the immediate archive case.
    m.pending=None;m.cpu.run(1)
    assert m.cpu.reg(0)==0x8000 and m.cpu.reg(15)==0x16BF0
    m.cpu.run(3)
    assert m.cpu.reg(15)==0x214 and m.board.source0_timer.phase=='idle'


def finish_updater(m):
    finish_source1(m)
    setup_data(m)  # Explicit native input-ring and quiet-body prerequisites.
    m.w32(0x03168854+8,0)  # Backing for the original dead FF-head arithmetic.


@pytest.mark.parametrize('new_programs',(1,2))
def test_new_expired_programs_hold_first_latch_until_real_native_collection(controlled_library,new_programs):
    m=controlled_library;old,event=selected_due(m)
    d=m.board.deadline_timer;s=m.board.source0_timer
    m.board.interrupts.mask|=1
    for _ in range(new_programs):
        latest=reprogram_original(m)
        assert latest['generation']>old['generation'] and latest['due_frame']==old['due_frame']
        assert (d.due,d.counter_event)==(old,event)
        assert s.event==old and s.counter_program==event and s.handler is None
        assert m.board.interrupts.causes&1 and d.acknowledged_generation==0
    # A second software node at the same absolute frame is also genuine native
    # input. Original17540 must remove both zero-delta heads in this one service.
    insert_original(m,old['due_frame'])
    finish_updater(m);collect_original(m)
    assert m.read(NODE+12,3)==b'\0\xFF\1'
    assert d.active is None and (d.due,d.counter_event)==(old,event)
    real_ack(m)
    assert d.acknowledged_generation==old['generation'] and d.due is None
    advance_epoch(m)
    assert d.due is None and s.phase=='idle' and not m.board.interrupts.causes&1


def future_after_old_collection(m):
    old,event=selected_due(m);reprogram_original(m)
    insert_original(m,old['due_frame']+1)
    finish_updater(m)
    from test_ot756_source0_timer import original_entry
    original_entry(m);until(m,0x16D0A,budget=20,quantum=1000)
    d=m.board.deadline_timer
    assert m.read(NODE,3)==b'\0\xFF\1' and m.read(NODE+12,1)==b'\1'
    assert d.active['index']==9 and d.active['due_frame']==old['due_frame']+1
    assert (d.due,d.counter_event)==(old,event)
    return old,event,deepcopy(d.active)


def test_future_program_survives_old_ack_without_premature_event(controlled_library):
    m=controlled_library;old,_,future=future_after_old_collection(m)
    real_ack(m);d=m.board.deadline_timer
    assert d.due is None and d.active==future and d.acknowledged_generation==old['generation']
    advance_epoch(m,future['due_ticks']-m.board.timers.elapsed_ticks)
    assert d.due['generation']==future['generation']
    assert d.counter_event==future and m.board.interrupts.causes&1


def test_expired_new_program_relatches_only_after_real_ack_and_later_epoch(controlled_library,tmp_path):
    m=controlled_library;old,event,future=future_after_old_collection(m)
    d=m.board.deadline_timer
    advance_epoch(m,future['due_ticks']-m.board.timers.elapsed_ticks)
    assert (d.due,d.counter_event)==(old,event)
    real_ack(m)
    assert d.due is None and d.active==future
    assert d.acknowledged_generation==old['generation']
    # Re-observing the same epoch cannot manufacture a replacement event.
    d.observe_epoch()
    assert d.due is None and d.counter_event is None
    before=protected(m);path=tmp_path/'coalesced-real-ack.ppst'
    save_state(m,path);replacement=load_state(m,path)
    try:
        assert replacement is not m and protected(replacement)==before
        assert replacement.board.deadline_timer.due is None
        advance_epoch(replacement)
        assert replacement.board.deadline_timer.counter_event==future
        assert replacement.board.deadline_timer.due['generation']==future['generation']
        assert replacement.board.interrupts.causes&1
        assert protected(m)==before
    finally:dispose(replacement)


@pytest.mark.parametrize('changed',('missing','old-epoch','bool-generation'))
def test_expired_unlatched_program_requires_its_actual_same_epoch_ack(controlled_library,changed):
    m=controlled_library;_,_,future=future_after_old_collection(m)
    advance_epoch(m,future['due_ticks']-m.board.timers.elapsed_ticks)
    real_ack(m);s=m.board.source0_timer
    if changed=='missing':s.history.clear()
    elif changed=='old-epoch':s.history[-1]['retired_epoch']-=1
    else:s.history[-1]['generation']=True
    before=protected(m)
    with pytest.raises(ValueError):m.board.deadline_timer.validate_state()
    assert protected(m)==before
