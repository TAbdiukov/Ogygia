"""Controlled final-source1 busy loop; real IRQ returns checked separately.

Original LDRH1/LSLS16/BPL cycles and LDRH8000/POP/BX-PC execute. The retained
fixture declares the dispatcher/task frame and first-status protocol. No boot,
software wake, device callback or complete exception-unwind claim is made here.
"""
from collections import deque
from contextlib import contextmanager
from hashlib import sha256
from types import MappingProxyType

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG
from ot756 import state as state_module
from ot756.frame_clock import POLL,POLL_LOOP,HANDLER_SP
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,HOST_FIELDS,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import clock,due,first_status,handler,seed  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_external_link import link_machine,launched  # noqa:F401

def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result

def dormant_card_watermark(m):
    """Only a pristine provider has no protocol entry receipt to preserve."""
    from ot756.card_channel_transport import CardChannelTransport
    t=m.board.card_channel_transport
    return (type(t) is CardChannelTransport and t.machine is m
        and t.bank is m.board.card_channel_config and t.bank.initialized is False
        and t.bank.configuration=={} and t.powered is False and t.reset_phase=='off'
        and t.irq_owned is False and t.pending is t.event is t.receipt is None
        and t.tx==[] and t.tx_started is False
        and (t.reset_generation,t.tx_generation,t.serviced)==(0,0,0)
        and not t.card.rx and not t.card.header and not t.card.data and t.card.pending_data==0
        and t.card.resets==t.card.transactions==0 and not t.card.read_files)


def assert_actual_card_watermark(m):
    assert dormant_card_watermark(m)
    assert m.board.card_channel_transport.last_entry==m.instruction_entries


def quiescent_card_watermark(m):
    t=m.board.card_channel_transport
    return (t.pending is t.event is None and not t.tx and not t.tx_started
        and not t.card.rx and not t.card.header and not t.card.data and not t.card.pending_data
        and t.reset_phase in ('off','active'))


def board_state(m):
    """All Board values/aliases, omitting only host state and named diagnostics."""
    seen={}
    def visit(value,path=()):
        if value is None or type(value) in (bool,int,str,float,bytes):return value
        if type(value) is bytearray:return ('bytearray',bytes(value))
        known=seen.get(id(value))
        if known is not None:return ('ref',known)
        index=len(seen);seen[id(value)]=index
        if type(value) in (dict,MappingProxyType):
            return ('dict',index,tuple((visit(k),visit(v,path+(str(k),)))
                for k,v in sorted(value.items(),key=lambda item:repr(item[0]))))
        if type(value) in (tuple,list,deque,set,frozenset):
            items=sorted(value,key=repr) if type(value) in (set,frozenset) else value
            return (type(value).__name__,index,getattr(value,'maxlen',None),
                    tuple(visit(v,path+(str(i),)) for i,v in enumerate(items)))
        fields=vars(value);name=type(value).__name__
        omitted=(HOST_FIELDS|set(state_module.EXCLUDED.get(name,()))|{'machine'})\
            -set(state_module.INCLUDED.get(name,()))
        if name=='Board':omitted=omitted|{'transactions'}
        return (name,index,tuple((k,('actual-entry-offset',v-m.instruction_entries)
            if name=='CardChannelTransport' and value is m.board.card_channel_transport
                and k=='last_entry' and quiescent_card_watermark(m) else visit(v,path+(k,)))
            for k,v in sorted(fields.items()) if k not in omitted and not callable(v)))
    return visit(m.board)

def guest_state(m):
    # AddressSpace.descriptors contain ordinary storage, not MMIO apertures.
    storage=tuple((r.base,r.size,sha256(m.read(r.base,r.size)).hexdigest())
              for r in m.memory.descriptors)
    return (architecture(m),m.memory.snapshot(),storage,board_state(m),m.flash.snapshot(),
        m.profile.snapshot(),m.remapped,dict(m.milestones),m.pending,m.halted,m.device_transaction)


def fixed_point(m):
    due(m);first_status(m)
    # Declared dispatcher in-service mask/parent context, with native busy
    # status and both ALU/branch instructions then actually retired.
    m.board.interrupts.mask|=2
    handler(m,poll=True,reset_frame=False)
    m.cpu.run(3)
    assert m.cpu.reg(15)==POLL and m.cpu.reg(0)==0x10000
    assert m.cpu.cpsr&0xE0000000==0 and m.board.frame_clock.phase=='ack-pending'
    assert m._frame_poll_run is None
    m.board.frame_clock.validate_state()
    return m


def pair(m,tmp_path):
    fixed_point(m);before=guest_state(m)
    path=tmp_path/'CONTROLLED-frame-poll.ppst';save_state(m,path)
    a=load_state(m,path);b=load_state(m,path)
    assert a is not b and a is not m and b is not m
    assert guest_state(a)==guest_state(b)==guest_state(m)==before
    return a,b


def native_run(m,monkeypatch,q):
    with monkeypatch.context() as patch:
        patch.setattr(type(m.board.frame_clock),'poll_yield_boundary',lambda *args:False)
        return m.run(1,quantum=q)


@pytest.mark.parametrize('q',(1,2,3,4,5,6,7,8,10,11,12,20,31,1000))
def test_equal_q_preserves_architecture_all_storage_board_and_final_native_return(clock,tmp_path,monkeypatch,q):
    a,b=pair(clock,tmp_path);start=a.instruction_entries
    assert native_run(a,monkeypatch,q)=='budget_exhausted'
    assert b.run(1,quantum=q)=='budget_exhausted'
    assert_actual_card_watermark(a);assert_actual_card_watermark(b)
    assert guest_state(a)==guest_state(b)
    assert a.quanta==b.quanta and a.requested_instructions==b.requested_instructions
    assert a.instruction_entries==start+q
    assert a.instruction_entries-b.instruction_entries==3*(q//3)
    assert a.board.frame_clock.phase==b.board.frame_clock.phase=='ack-ready'
    assert a._frame_poll_run is b._frame_poll_run is None
    # Last-instruction/transaction histories and actual entry counts are
    # diagnostics, not manufactured completed work. All Board values match.
    for m in (a,b):until(m,0x218,budget=20,quantum=1000)
    assert guest_state(a)==guest_state(b)
    assert a.cpu.cpsr&0x3F==0x13
    assert a.board.frame_clock.handler is None and a.board.frame_clock.phase=='armed'
    assert a.board.frame_clock.serviced==1


@contextmanager
def witness(m,q=9,remaining=None):
    # Explicit host-predicate control, never an accepted archive precursor.
    assert m._frame_poll_run is None
    left=q if remaining is None else remaining
    m._frame_poll_run=(q,m.instruction_entries-(q-left))
    try:yield
    finally:m._frame_poll_run=None


@pytest.mark.parametrize('phase',range(3))
def test_three_actual_phases_are_readonly_fixed_points(clock,phase):
    m=fixed_point(clock)
    if phase:m.cpu.run(phase)
    before=guest_state(m),m.instruction_entries,m.last_instruction
    with witness(m):assert m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert (guest_state(m),m.instruction_entries,m.last_instruction)==before


@pytest.mark.parametrize('remaining',(0,1,2,4,5))
def test_zero_partial_and_noncycle_remaining_budgets_stay_native(clock,remaining):
    m=fixed_point(clock)
    m.cpu.run(9)  # Actual earlier cycles make the simulated budget start nonnegative.
    before=guest_state(m),m.instruction_entries
    with witness(m,remaining=remaining):
        assert m.board.frame_clock.poll_yield_boundary(POLL,2) is False
    assert (guest_state(m),m.instruction_entries)==before


def test_direct_cpu_run_remains_native_and_uses_no_epoch(clock):
    m=fixed_point(clock);before=m.board.timers.elapsed_ticks,m.board.timers.epochs
    entry=m.instruction_entries;m.cpu.run(30)
    assert m.instruction_entries==entry+30 and m.cpu.reg(15)==POLL
    assert (m.board.timers.elapsed_ticks,m.board.timers.epochs)==before
    assert m.board.frame_clock.phase=='ack-pending' and m._frame_poll_run is None


@pytest.mark.parametrize('phase',range(3))
def test_busy_and_later_ready_archives_return_an_independent_replacement(clock,tmp_path,phase):
    m=fixed_point(clock)
    if phase:m.cpu.run(phase)
    before=guest_state(m);path=tmp_path/'busy.ppst';save_state(m,path);n=load_state(m,path)
    assert n is not m and guest_state(n)==guest_state(m)==before
    assert n.run(1,quantum=9)=='budget_exhausted'
    assert n.board.frame_clock.phase=='ack-ready'
    ready=guest_state(n);p=tmp_path/'ready.ppst';save_state(n,p);r=load_state(n,p)
    assert r is not n and guest_state(r)==guest_state(n)==ready
    until(r,0x218,budget=20,quantum=1000)
    assert r.board.frame_clock.phase=='armed' and r.board.frame_clock.serviced==1
    assert guest_state(m)==before and guest_state(n)==ready


@pytest.mark.parametrize('change',('r0','flags','lr','r4','gate','predecessor','width','foreign-irq','fiq','lease'))
def test_nonfixed_or_foreign_boundary_falls_back_atomically(clock,change):
    m=fixed_point(clock);width=2
    if change=='r0':m.cpu.set_reg(0,1)
    elif change=='flags':m.uc.reg_write(UC_ARM_REG_CPSR,m.cpu.cpsr|0x40000000)
    elif change=='lr':m.cpu.set_reg(14,0x16E59)
    elif change=='r4':m.cpu.set_reg(4,m.cpu.reg(4)+4)
    elif change=='gate':m.board.interrupts.depth=1
    elif change=='predecessor':m.last_instruction=(POLL,2)
    elif change=='width':width=4
    elif change=='foreign-irq':m.board.interrupts.causes|=1<<7;m.board.interrupts.mask&=~(1<<7)
    elif change=='fiq':m.board.interrupts.fiq_selection=1
    else:m.device_transaction=(m.board,0x06004010,0x06004012)
    before=guest_state(m),m.instruction_entries
    with witness(m):assert m.board.frame_clock.poll_yield_boundary(POLL,width) is False
    assert (guest_state(m),m.instruction_entries)==before


@pytest.mark.parametrize('change',('copied-code','handler-frame','task-size','profile'))
def test_existing_live_image_frame_owner_guards_are_reproved(clock,change):
    from dataclasses import replace
    m=fixed_point(clock)
    if change=='copied-code':m.memory.write_code(POLL,b'\0\0')
    elif change=='handler-frame':m.w32(HANDLER_SP+12,0x218)
    elif change=='task-size':m.w32(m.u32(0x2D30)+0x1C,0x1004)
    else:m.profile=replace(m.profile,virtual_periodic_clock=False)
    before=guest_state(m),m.instruction_entries
    with witness(m),pytest.raises(Trap):m.board.frame_clock.poll_yield_boundary(POLL,2)
    assert (guest_state(m),m.instruction_entries)==before


def test_genuine_pending_processor_event_retains_a_fully_native_opportunity(link_machine):
    # Original external launch creates the actual pending event. The following
    # clock/task/dispatcher are the separate retained controlled prerequisites.
    m=launched(link_machine);pending=m.board.external_link.pending[0].copy()
    seed(m);fixed_point(m)
    assert m.board.external_link.pending[0]==pending
    before=guest_state(m);entry=m.instruction_entries
    with witness(m):assert m.board.frame_clock.poll_yield_boundary(POLL,2) is False
    assert guest_state(m)==before
    assert m.run(1,quantum=9)=='budget_exhausted' and m.instruction_entries==entry+9
    assert m.board.external_link.event['code']==1
    assert m.board.external_link.event['words']==[0]
    assert m.board.frame_clock.phase=='ack-ready'


def test_run_local_witness_is_excluded_unsaveable_and_always_cleared(clock,tmp_path,monkeypatch):
    m=fixed_point(clock)
    with witness(m):
        with pytest.raises(ValueError,match='active native frame poll budget'):save_state(m,tmp_path/'bad.ppst')
        with pytest.raises(Trap,match='active frame poll budget'):m.run(1,quantum=9)
    assert not (tmp_path/'bad.ppst').exists()
    for q in (0,-1):
        with pytest.raises(ValueError):m.run(1,quantum=q)
        assert m._frame_poll_run is None
    def failure(q):
        assert m._frame_poll_run==(9,m.instruction_entries)
        raise Trap('CONTROLLED CPU failure')
    monkeypatch.setattr(m.cpu,'run',failure)
    with pytest.raises(Trap,match='CONTROLLED CPU failure'):m.run(1,quantum=9)
    assert m._frame_poll_run is None
    assert '_frame_poll_run' in state_module.EXCLUDED['OT756Machine']
    reset=m.reset();assert reset._frame_poll_run is None


def test_powered_quiescent_card_yields_without_changing_past_receipts(clock):
    from copy import deepcopy
    from test_ot756_card_channel_transport import setup
    # Actual absent-card controller initializer/reset, before source1 setup.
    # No RX/TX event or instruction receipt is invented by this fixture.
    setup(clock,inserted=False);m=fixed_point(clock)
    assert m.board.card_channel_transport.powered
    assert m.board.card_channel_transport.pending is m.board.card_channel_transport.event is None
    before=guest_state(m),m.instruction_entries,m.last_instruction
    past=deepcopy((m.board.card_channel_transport.receipt,m.board.card_channel_transport.history))
    with witness(m):assert m.board.frame_clock.poll_yield_boundary(POLL,2) is True
    assert (guest_state(m),m.instruction_entries,m.last_instruction)==before
    entry=m.instruction_entries
    assert m.run(1,quantum=9)=='budget_exhausted'
    assert m.instruction_entries==entry
    assert m.board.card_channel_transport.last_entry==m.instruction_entries
    assert m.board.frame_clock.phase=='ack-ready'
    assert (m.board.card_channel_transport.receipt,m.board.card_channel_transport.history)==past
