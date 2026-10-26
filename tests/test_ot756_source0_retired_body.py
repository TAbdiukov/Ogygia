"""POLL owns the live IRQ frame and real receipt, after the body frame pops.

Task/dispatcher prerequisites and volatile callback LR are controlled inputs.
Original nested exception entry, Source1 PUSH/FIRST/final POLL/POP and ARM
return execute. Application housekeeping uses the existing declared-return
fragment; this is not a whole native IRQ or fresh boot acceptance claim.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756 import state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_mailbox_source0_generic import seed,request,enter,finish,POLL
from test_ot756_source0_source1_preempted import protected,suspended
from test_ot756_source1_nested import post_housekeeping,native_pop
from test_ot756_mailbox_demand import architecture
from test_ot756_source0_busy_save import exact_state
import test_ot756_source0_source1_preempted as nesting

BODY=0x3C2C8


def opaque(m,boundary=POLL):
    seed(m);request(m);enter(m,boundary)
    m.cpu.set_reg(14,0x03B76B43)
    return m


def test_original_nested_irq_reuses_dead_body_but_preserves_real_parent_input(
        controlled_library,monkeypatch,tmp_path):
    m=controlled_library;prior=[];original_enter=nesting.enter
    def enter_opaque(owner):
        original_enter(owner);owner.cpu.set_reg(14,0x03B76B43)
        prior.append(owner.read(BODY,0x20))
    monkeypatch.setattr(nesting,'enter',enter_opaque)
    before,owner=suspended(m)
    assert m.read(BODY,0x20)!=prior[0]  # Actual original ARM frame stores.
    post_housekeeping(m)
    m.cpu.run(1)  # Genuine final Source1 status retires independently.
    assert m.cpu.reg(0)==0x8000 and m.board.frame_clock.handler is None
    native_pop(m);until(m,before['pc'],budget=20,quantum=64)
    expected=deepcopy(before)
    expected['banks']['18']['registers'][-1]=(before['cpsr']&~0x3F)|0x93
    expected['banks']['18']['spsr']=expected['banks']['19']['spsr']=before['cpsr']
    assert architecture(m)==expected and m.board.source0_timer.handler==owner
    read=m.read
    def no_dead_body(address,size):
        assert not(address<BODY+0x20 and BODY<address+size),'POLL reopened popped body frame'
        return read(address,size)
    with monkeypatch.context()as patch:
        patch.setattr(m,'read',no_dead_body)
        assert m.board.dsp_mailbox.owns_source0_tail(POLL,0x3C2E8)
        m.board.source0_timer.validate_state()
    frozen=exact_state(m)
    path=tmp_path/'parent-after-real-nested-irq.ppst';save_state(m,path)
    clone=load_state(m,path)
    try:
        assert exact_state(clone)==frozen
        with monkeypatch.context()as patch:
            patch.setattr(m,'read',no_dead_body)
            finish(m);finish(clone)
        assert exact_state(m)==exact_state(clone)
        assert m.board.source0_timer.receipt['value']==0x8000
        assert m.board.source0_timer.history[-1]['status_final']==0x8000
    finally:state.dispose(clone)


@pytest.mark.parametrize('boundary',(POLL,POLL+2))
def test_retired_body_bytes_do_not_authorize_or_deny_poll(controlled_library,monkeypatch,boundary):
    m=opaque(controlled_library)
    m.write(BODY,b'\xA5'*0x20)
    if boundary==POLL+2:
        finish(m)
        assert m.cpu.reg(15)==POLL+2
        return
    read=m.read;before=protected(m)
    def no_dead_body(address,size):
        assert not(address<BODY+0x20 and BODY<address+size),'retired body read'
        return read(address,size)
    with monkeypatch.context()as patch:
        patch.setattr(m,'read',no_dead_body)
        assert m.board.dsp_mailbox.owns_source0_tail(POLL,0x3C2E8)
    assert protected(m)==before
    with monkeypatch.context()as patch:
        patch.setattr(m,'read',no_dead_body)
        finish(m)
    assert m.board.source0_timer.phase=='idle'


@pytest.mark.parametrize('change',('live-body','handler-frame','receipt-generation','receipt-value',
    'receipt-time','depth','r8','shadow','busy','code'))
def test_live_body_and_current_poll_owners_remain_strict(controlled_library,change):
    m=opaque(controlled_library,0x16DE2 if change=='live-body'else POLL)
    s=m.board.source0_timer
    if change=='live-body':m.w32(BODY+0xC,0x06002800)
    elif change=='handler-frame':m.w32(0x3C2E8+12,0x218)
    elif change=='receipt-generation':s.receipt['generation']+=1
    elif change=='receipt-value':s.receipt['value']^=1
    elif change=='receipt-time':s.receipt['ticks']=s.handler['first_ticks']-1
    elif change=='depth':m.board.interrupts.depth=1
    elif change=='r8':m.cpu.set_reg(8,0x3C300)
    elif change=='shadow':m.write(0x03166B1C,b'\x08\0')
    elif change=='busy':m.write(0x03166ADC,b'\1')
    else:m.memory.write_code(POLL,b'\0\0')
    before=protected(m)
    address=0x06006030 if change=='live-body'else 0x0600400C
    with pytest.raises(Trap):m.board.source0_timer.read(address,2)
    assert protected(m)==before
