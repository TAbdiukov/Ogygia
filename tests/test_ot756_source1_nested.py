"""Controlled source1 PUSH/FIRST/POLL/POP in native nested IRQ geometry.

The prior ARM frame/root task and post-housekeeping return context are declared
fixture inputs. Original source1 PUSH, status loads, shadow store and POP run;
application housekeeping and architectural exception return are not claimed.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.frame_clock import FIRST,POLL,HANDLER_SP,_HANDLER_FIELDS,_HISTORY_FIELDS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,due,handler,advance
from test_ot756_mailbox_demand import architecture,fields
from test_ot756_frame_poll_yield import guest_state,assert_actual_card_watermark

ACTUAL_H,DISPATCH,SHADOW=0x3C27C,0x3C2FC,0x03166B1E


def enter_nested(m,*,handler_sp=ACTUAL_H,irq_depth=2,r10=0x38000):
    """Declare the already-saved immediate ARM frame, then native PUSH runs."""
    frame=bytearray(0x34)
    frame[:4]=(0x33).to_bytes(4,'little')
    for offset in range(4,0x30,4):
        frame[offset:offset+4]=(0x1000+offset).to_bytes(4,'little')
    frame[0x24:0x28]=(0xDEADBEEF).to_bytes(4,'little')  # Opaque saved r8.
    frame[0x30:0x34]=(0x03B44DC6).to_bytes(4,'little')
    m.write(handler_sp+0x10,bytes(frame));m.write(0x2D35,bytes((irq_depth,)))
    for r,v in ((4,0x2D35),(5,irq_depth-1),(7,0x06002800),(8,DISPATCH),
                (10,r10),(13,handler_sp+0x10),(14,0x214)):
        m.cpu.set_reg(r,v)
    # Declared native dispatcher in-service mask before entering its handler.
    m.board.interrupts.mask|=2
    m.cpu.branch(0x16E35);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    m.cpu.run(3)
    assert m.cpu.reg(15)==FIRST and m.cpu.reg(13)==handler_sp
    return m


def post_housekeeping(m):
    """Declared return from application helpers; no callback or result supplied."""
    assert m.cpu.reg(15)==FIRST+2
    m.cpu.run(2)  # Original LDR literal and STRH publish the real first result.
    assert m.read(SHADOW,2)==b'\1\0'
    m.cpu.set_reg(14,0x16E5B)
    m.cpu.branch(POLL|1)
    return m


def build_nested_source1(m,boundary=FIRST+2,*,handler_sp=ACTUAL_H,irq_depth=2):
    seed(m);due(m);handler(m)  # Explicit unchanged root task/IRQ prerequisites.
    enter_nested(m,handler_sp=handler_sp,irq_depth=irq_depth)
    if boundary==FIRST:return m
    m.cpu.run(1)
    assert m.cpu.reg(15)==FIRST+2 and m.cpu.reg(1)==1
    if boundary==FIRST+2:return m
    post_housekeeping(m)
    if boundary==POLL+2:finish(m)
    else:assert boundary==POLL
    return m


def finish(m):
    assert m.cpu.reg(15)==POLL
    advance(m,1)
    assert m.board.frame_clock.phase=='ack-ready'
    m.cpu.run(1)
    assert m.cpu.reg(15)==POLL+2 and m.cpu.reg(0)==0x8000
    assert m.board.frame_clock.handler is None


def native_pop(m):
    assert m.cpu.reg(15)==POLL+2
    m.cpu.run(3)
    assert m.cpu.reg(15)==0x214


def protected(m):
    root=m.u32(DISPATCH+0xFC)
    return (architecture(m),fields(m.board.frame_clock),m.board.interrupts.snapshot(),
        m.read(0x3BEFC,0x400),m.read(root,0x34),m.read(0x2D30,8),
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction,m.pending)


@pytest.mark.parametrize('h,depth',((ACTUAL_H,2),(0x3C220,3)))
def test_original_nested_loads_and_pop_preserve_local_and_root_frames(controlled_library,h,depth):
    m=build_nested_source1(controlled_library,handler_sp=h,irq_depth=depth)
    c=m.board.frame_clock;root=m.u32(DISPATCH+0xFC)
    local=m.read(h+0x10,0x34);outer=m.read(root,0x34)
    assert c.handler['sp']==h and c.handler['irq_depth']==depth
    assert c.handler['irq_frame']==local
    post_housekeeping(m);finish(m);native_pop(m)
    assert m.cpu.reg(13)==h+0x10
    assert (m.cpu.reg(4),m.cpu.reg(5),m.cpu.reg(7))==(0x2D35,depth-1,0x06002800)
    assert m.read(h+0x10,0x34)==local and m.read(root,0x34)==outer
    assert c.history[-1]['sp']==h and c.history[-1]['irq_depth']==depth


@pytest.mark.parametrize('boundary',(FIRST,FIRST+2,POLL,POLL+2))
def test_real_native_boundaries_restore_replacement_and_resume_without_repairs(controlled_library,tmp_path,boundary):
    m=build_nested_source1(controlled_library,boundary)
    before=guest_state(m);path=tmp_path/'CONTROLLED-nested-source1.ppst'
    save_state(m,path);r=load_state(m,path)
    assert r is not m and guest_state(r)==guest_state(m)==before
    if boundary==FIRST:r.cpu.run(1)
    if boundary in (FIRST,FIRST+2):post_housekeeping(r)
    if boundary!=POLL+2:finish(r)
    native_pop(r)
    assert r.cpu.reg(13)==ACTUAL_H+0x10 and guest_state(m)==before


@pytest.mark.parametrize('change',('prior-depth','push-r4','return-cpsr','return-pc',
    'return-unmapped','workspace','depth','depth255'))
def test_first_rejects_broken_native_geometry_without_effect(controlled_library,change):
    m=build_nested_source1(controlled_library,FIRST)
    if change=='prior-depth':m.w32(ACTUAL_H+4,0)
    elif change=='push-r4':m.w32(ACTUAL_H,0x2D34)
    elif change=='return-cpsr':m.w32(ACTUAL_H+0x10,0x12)
    elif change=='return-pc':m.w32(ACTUAL_H+0x40,0x03B44DC7)
    elif change=='return-unmapped':m.w32(ACTUAL_H+0x40,0x04001234)
    elif change=='workspace':m.cpu.set_reg(13,0x3BEFC)
    elif change=='depth':m.write(0x2D35,b'\3')
    else:m.write(0x2D35,b'\xFF');m.w32(ACTUAL_H+4,254)
    before=protected(m)
    with pytest.raises(Trap):m.board.read(0x06004010,2)
    assert protected(m)==before


@pytest.mark.parametrize('change',('push','arm-frame','owner-sp','owner-depth'))
def test_active_owner_is_reproved_before_original_poll(controlled_library,change):
    m=build_nested_source1(controlled_library,POLL);c=m.board.frame_clock
    if change=='push':m.w32(ACTUAL_H,m.u32(ACTUAL_H)^1)
    elif change=='arm-frame':m.w32(ACTUAL_H+0x18,m.u32(ACTUAL_H+0x18)^1)
    elif change=='owner-sp':c.handler['sp']+=4
    else:c.handler['irq_depth']=True
    before=protected(m)
    with pytest.raises(Trap):m.board.read(0x06004010,2)
    assert protected(m)==before


def test_higher_irq_can_observe_retained_owner_but_cannot_claim_its_poll(controlled_library):
    m=build_nested_source1(controlled_library,POLL);c=m.board.frame_clock
    m.write(0x2D35,b'\3')  # Declared unrelated higher exception, not dispatch proof.
    owner=deepcopy(c.handler);advance(m,1)
    assert c.handler==owner and c.phase=='ack-ready'
    c.validate_state();before=protected(m)
    with pytest.raises(Trap):m.board.read(0x06004010,2)
    assert protected(m)==before
    m.write(0x2D35,b'\2');m.cpu.run(1);native_pop(m)


def test_retired_geometry_never_reopens_expired_irq_workspace(controlled_library,monkeypatch):
    m=build_nested_source1(controlled_library,POLL);finish(m);c=m.board.frame_clock
    row=deepcopy(c.history[-1]);m.write(0x3BEFC,b'\xA5'*0x400);read=m.read
    def no_expired(address,size):
        assert not (address<DISPATCH and 0x3BEFC<address+size)
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',no_expired);c._structure()
    assert c.history[-1]==row


@pytest.mark.parametrize('change',('missing-depth','boolean','depth-one','outside'))
def test_retired_depth_and_sp_are_exact_typed_scalar_provenance(controlled_library,change):
    m=build_nested_source1(controlled_library,POLL);finish(m);row=m.board.frame_clock.history[-1]
    if change=='missing-depth':del row['irq_depth']
    elif change=='boolean':row['irq_depth']=True
    elif change=='depth-one':row['irq_depth']=1
    else:row['sp']=0x3BEFC
    with pytest.raises(ValueError):m.board.frame_clock.validate_state()


@pytest.mark.parametrize('q',(1,3,7))
def test_nested_busy_yield_has_equal_work_guest_state_and_native_final_return(controlled_library,tmp_path,monkeypatch,q):
    m=build_nested_source1(controlled_library,POLL)
    m.board.interrupts.mask|=2;m.cpu.run(3)
    assert m.cpu.reg(15)==POLL and m.cpu.reg(0)==0x10000
    path=tmp_path/'nested-busy.ppst';save_state(m,path)
    a=load_state(m,path);b=load_state(m,path)
    with monkeypatch.context() as patch:
        patch.setattr(type(a.board.frame_clock),'poll_yield_boundary',lambda *args:False)
        assert a.run(1,quantum=q)=='budget_exhausted'
    assert b.run(1,quantum=q)=='budget_exhausted'
    assert_actual_card_watermark(a);assert_actual_card_watermark(b)
    assert guest_state(a)==guest_state(b)
    assert a.requested_instructions==b.requested_instructions
    assert a.instruction_entries-b.instruction_entries==3*(q//3)
    # Align only through original loop instructions, then retire original POLL.
    for machine in (a,b):
        pc=machine.cpu.reg(15)
        if pc!=POLL:machine.cpu.run(3-(pc-POLL)//2)
        machine.cpu.run(1);native_pop(machine)
    assert guest_state(a)==guest_state(b)


def test_flat_capture_retains_exact_old_handler_and_history_shapes(controlled_library):
    from test_ot756_frame_clock import first_status,retire
    m=seed(controlled_library);due(m);first_status(m)
    assert set(m.board.frame_clock.handler)==_HANDLER_FIELDS
    retire(m)
    assert set(m.board.frame_clock.history[-1])==_HISTORY_FIELDS
