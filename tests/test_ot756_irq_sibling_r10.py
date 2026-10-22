"""Unused R10 stays opaque in controlled original Source1 sibling helpers.

The shared fixture declares the immediate ARM/root frame and helper entry.
Native PUSH/FIRST and helper instructions execute; this is not a reset, complete
IRQ dispatcher/housekeeping, or boot proof. Stack ownership comes from native
TCB/frame metadata, independently of this preserved general-purpose register.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_frame_poll_yield import guest_state
from test_ot756_source1_siblings_nested import (
    KINDS,CANONICAL,prepare,at_boundary,complete,component,protected)
import test_ot756_frame_snapshot as snapshot
import test_ot756_frame_power as power
import test_ot756_source1_sample as sample
import test_ot756_deadline_timer as deadline
import test_ot756_queued_timer_active as active25

VALUES=(0,0xDEADBEEF)


def work(m):
    return (m.quanta,m.requested_instructions,m.instruction_entries,m.irq_entries,
        m.board.timers.elapsed_ticks,m.board.timers.epochs)


def owned_stack(m):
    h=m.board.frame_clock.handler
    assert h['stack_base']==m.u32(h['tcb']+0x18)==0x38000
    return h['sp'],h['stack_base'],h['tcb']


@pytest.mark.parametrize('kind',KINDS)
@pytest.mark.parametrize('r10',VALUES,ids=('zero','opaque'))
def test_original_sibling_preserves_unused_r10_and_native_owned_frame(controlled_library,kind,r10):
    m=prepare(controlled_library,kind);h,base,tcb=owned_stack(m)
    local=m.read(h,0x44);root_sp=m.board.frame_clock.handler['interrupted_sp']
    root=m.read(root_sp,0x34);m.cpu.set_reg(10,r10)
    q=complete(m,kind);row=q.history[-1]
    assert m.cpu.reg(10)==r10 and m.u32(tcb+0x18)==base
    assert m.read(h,0x44)==local and m.read(root_sp,0x34)==root
    assert (row['sp'],row['irq_depth'],row['tcb'])==(CANONICAL[kind]+h-0x3C2E8,2,tcb)
    if kind=='snapshot':assert m.u32(snapshot.CACHE)==row['frame_number']
    elif kind=='power':assert row['value']==0x80 and m.read(power.FLAG,1)==b'\2'
    elif kind=='sample':
        assert row['stack_base']==q.receipt['stack_base']==base!=r10
        assert m.read(sample.OUTPUT+h-0x3C2E8,4)==b'\0\xA5\0\0'
    elif kind in ('deadline','queued'):assert (row['low'],row['high'])==(0,0x8000)
    else:assert q.active['loaded']==(2 if kind=='active18' else 9)
    q.validate_state()


@pytest.mark.parametrize('kind',('snapshot','power','sample','active18','active25'))
@pytest.mark.parametrize('r10',VALUES,ids=('zero','opaque'))
def test_real_adjacent_boundary_resaves_and_resumes_preserving_opaque_r10(controlled_library,tmp_path,kind,r10):
    m=prepare(controlled_library,kind);_,base,_=owned_stack(m);m.cpu.set_reg(10,r10)
    at_boundary(m,kind)
    assert m.cpu.reg(10)==r10
    if kind=='sample':
        assert component(m,kind).owner['stack_base']==component(m,kind).receipt['stack_base']==base
    before=guest_state(m);before_work=work(m)
    first=tmp_path/(kind+'-r10.ppst');second=tmp_path/(kind+'-resaved.ppst')
    a=b=None
    try:
        save_state(m,first);a=load_state(m,first)
        assert a is not m and guest_state(a)==before and work(a)==before_work
        assert component(a,kind) is not component(m,kind)
        assert a.board.frame_clock.handler['stack_base']==base
        save_state(a,second);b=load_state(a,second)
        assert b is not a and guest_state(b)==before and work(b)==before_work
        complete(b,kind)
        assert b.cpu.reg(10)==r10 and component(b,kind).history[-1]['irq_depth']==2
        assert b.board.frame_clock.handler['stack_base']==base
        assert guest_state(a)==guest_state(m)==before
        assert work(a)==work(m)==before_work
    finally:
        if b is not None:dispose(b)
        if a is not None:dispose(a)


@pytest.mark.parametrize('kind',('snapshot','active18','active25'))
def test_opaque_r10_does_not_authorize_a_changed_consumed_native_frame(controlled_library,kind):
    m=prepare(controlled_library,kind);m.cpu.set_reg(10,0xDEADBEEF);at_boundary(m,kind)
    q=component(m,kind);p=q.pending;assert p is not None
    offset=0x14 if kind=='active18' else 4
    address=p['sp']+offset;m.w32(address,m.u32(address)^1)
    before=protected(m,kind);native=deepcopy(m.board.frame_clock.handler)
    with pytest.raises(Trap):
        if kind=='snapshot':q.read(snapshot.LOW,2)
        elif kind=='active18':q.write(deadline.HIGH,2,0)
        else:q.write(active25.HIGH,2,0)
    assert protected(m,kind)==before and m.board.frame_clock.handler==native
    assert m.cpu.reg(10)==0xDEADBEEF
