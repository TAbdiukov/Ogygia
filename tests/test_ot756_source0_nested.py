"""Controlled native Source0 prologue/body in nested dispatcher geometry.

The saved ARM frame and prior native IRQ depth are declared prerequisites.
The original Source0 PUSH, all timing/header reads, body, final POLL and POP
execute; no complete dispatcher entry/architectural exception return is claimed.
No application packet, callback result, completion journal or event is seeded.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756.source0_timer import NATIVE_HANDLER_FIELDS,HISTORY_FIELDS
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_source0_generic import seed,request,native_to,finish,advance
from test_ot756_mailbox_demand import architecture,fields

FIRST,POLL,HANDLER,DISPATCH=0x16BD8,0x16BEE,0x3C2E8,0x3C2FC
ACTUAL_H,DEPTH=0x3C294,2


def enter_nested(m,*,handler_sp=ACTUAL_H,irq_depth=DEPTH):
    """Declare the already-saved ARM frame; execute the original Thumb PUSH."""
    frame=bytearray(0x34)
    frame[:4]=(0x13).to_bytes(4,'little')
    for offset in range(4,0x30,4):frame[offset:offset+4]=(0x1000+offset).to_bytes(4,'little')
    frame[0x24:0x28]=DISPATCH.to_bytes(4,'little')
    frame[0x30:0x34]=(0x123A8).to_bytes(4,'little')
    m.write(handler_sp+0x10,bytes(frame));m.write(0x2D35,bytes((irq_depth,)))
    for register,value in ((4,0x2D35),(5,irq_depth-1),(7,0x06002800),
            (8,DISPATCH),(10,0x38000),(13,handler_sp+0x10),(14,0x214)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x16BD5);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def build_nested_source0(m,boundary=POLL,*,handler_sp=ACTUAL_H,irq_depth=DEPTH):
    """Reusable genuine-demand/native-body fixture with controlled IRQ inputs."""
    seed(m);request(m);enter_nested(m,handler_sp=handler_sp,irq_depth=irq_depth)
    native_to(m,boundary)
    return m


def protected(m):
    return (architecture(m),fields(m.board.source0_timer),fields(m.board.dsp_mailbox),
        fields(m.board.queued_timer),fields(m.board.deadline_timer),
        m.board.interrupts.snapshot(),m.read(0x3BEFC,0x400),m.read(0x2D30,8),
        (m.board.timers.elapsed_ticks,m.board.timers.epochs),m.device_transaction)


@pytest.mark.parametrize('h,depth',((ACTUAL_H,2),(0x3C244,3)))
def test_original_nested_body_and_final_ack_preserve_both_saved_frames(controlled_library,h,depth):
    m=build_nested_source0(controlled_library,FIRST,handler_sp=h,irq_depth=depth)
    root_sp=m.u32(DISPATCH+0xFC);root=m.read(root_sp,0x34);local=m.read(h+0x10,0x34)
    native_to(m,POLL);s=m.board.source0_timer
    assert s.handler['handler_sp']==h and s.handler['irq_depth']==depth
    assert s.handler['irq_frame']==local and len(s.handler['frame'])==16
    assert s.inputs['header']==3 and s.inputs['last30']
    assert s.receipt['sp']==h-0x20
    finish(m)
    assert s.history[-1]['handler_sp']==h and s.history[-1]['irq_depth']==depth
    assert s.receipt['sp']==h and s.receipt['value']==0x8000
    assert (m.read(root_sp,0x34),m.read(h+0x10,0x34))==(root,local)
    native_to(m,0x214)
    assert m.cpu.reg(13)==h+0x10 and m.read(0x2D35,1)==bytes((depth,))
    assert (m.cpu.reg(4),m.cpu.reg(5))==(0x2D35,depth-1)


@pytest.mark.parametrize('boundary',(FIRST,FIRST+2,0x03B7248E,0x16DE4,POLL,POLL+2))
def test_nested_native_input_boundaries_restore_returned_replacement(controlled_library,tmp_path,boundary):
    m=build_nested_source0(controlled_library,min(boundary,POLL) if boundary==POLL+2 else boundary)
    if boundary==POLL+2:finish(m)
    before=protected(m);path=tmp_path/'CONTROLLED-native-nested-source0.ppst'
    save_state(m,path);r=load_state(m,path)
    assert r is not m and protected(r)==before
    if boundary!=POLL+2:
        if boundary!=POLL:native_to(r,POLL)
        finish(r)
    native_to(r,0x214)
    assert r.cpu.reg(13)==ACTUAL_H+0x10 and protected(m)==before


@pytest.mark.parametrize('changed',('prior-depth','saved-r4','saved-cpsr','return-align','return-unmapped','depth','impossible-depth','workspace'))
def test_first_rejects_broken_native_nested_frame_before_any_device_effect(controlled_library,changed):
    m=seed(controlled_library);request(m);enter_nested(m);native_to(m,FIRST)
    if changed=='prior-depth':m.w32(ACTUAL_H+4,0)
    elif changed=='saved-r4':m.w32(ACTUAL_H,0x2D34)
    elif changed=='saved-cpsr':m.w32(ACTUAL_H+0x10,0x12)
    elif changed=='return-align':m.w32(ACTUAL_H+0x40,0x123AA)
    elif changed=='return-unmapped':m.w32(ACTUAL_H+0x40,0x04001234)
    elif changed=='depth':m.write(0x2D35,b'\3')
    elif changed=='impossible-depth':m.write(0x2D35,b'\xFF');m.w32(ACTUAL_H+4,254)
    else:m.cpu.set_reg(13,0x3BEFC)
    before=protected(m)
    with pytest.raises(Trap):m.board.read(0x0600400C,2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('return-frame','push-frame','handler-sp','irq-depth'))
def test_active_nested_context_is_reproved_before_the_next_bus_read(controlled_library,changed):
    m=build_nested_source0(controlled_library,0x16DE2);s=m.board.source0_timer
    if changed=='return-frame':m.w32(ACTUAL_H+0x18,m.u32(ACTUAL_H+0x18)^1)
    elif changed=='push-frame':m.w32(ACTUAL_H,m.u32(ACTUAL_H)^1)
    elif changed=='handler-sp':s.handler['handler_sp']+=4
    else:s.handler['irq_depth']=True
    before=protected(m)
    with pytest.raises(Trap):m.board.read(0x06006030,2)
    assert protected(m)==before


def test_retired_nested_receipt_uses_scalar_geometry_without_reopening_irq_ram(controlled_library,monkeypatch):
    m=build_nested_source0(controlled_library);finish(m);s=m.board.source0_timer
    old=s.history[-1].copy();m.write(0x3BEFC,b'\xA5'*0x400)
    read=m.read
    def no_expired_frame(address,size):
        assert not (address<0x3C2FC and 0x3BEFC<address+size)
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',no_expired_frame)
        s._structure()
    assert s.history[-1]==old


@pytest.mark.parametrize('record',('missing','partial','boolean','depth-one'))
def test_retired_geometry_remains_exact_and_typed(controlled_library,record):
    m=build_nested_source0(controlled_library);finish(m);s=m.board.source0_timer
    if record=='missing':s.history[-1]=None
    elif record=='partial':del s.history[-1]['handler_sp']
    elif record=='boolean':s.history[-1]['handler_sp']=True
    else:s.history[-1]['irq_depth']=1
    with pytest.raises(ValueError):s.validate_state()


def test_ordinary_capture_adds_native_byte_and_preserves_history_grammar(controlled_library):
    from test_ot756_mailbox_source0_generic import enter
    m=seed(controlled_library);request(m);enter(m)
    assert set(m.board.source0_timer.handler)==NATIVE_HANDLER_FIELDS
    finish(m)
    assert set(m.board.source0_timer.history[-1])==HISTORY_FIELDS


@pytest.mark.parametrize('saved_r8',(0,0xDEADBEEF))
def test_saved_interrupted_r8_is_opaque_while_live_dispatcher_r8_is_owned(controlled_library,saved_r8):
    m=seed(controlled_library);request(m);enter_nested(m);native_to(m,FIRST)
    # ARM064 saves the interrupted callee's r8 before ARM068 loads DISPATCH.
    # Its value is opaque return state; current handler r8 still owns DISPATCH.
    m.w32(ACTUAL_H+0x34,saved_r8);saved=m.read(ACTUAL_H+0x10,0x34)
    native_to(m,POLL);s=m.board.source0_timer
    assert m.cpu.reg(8)==DISPATCH and s.handler['irq_frame']==saved
    finish(m)
    assert m.read(ACTUAL_H+0x10,0x34)==saved
    assert s.history[-1]['handler_sp']==ACTUAL_H and s.receipt['value']==0x8000
