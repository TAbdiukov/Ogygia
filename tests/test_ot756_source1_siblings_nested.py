"""Controlled nested Source1 helper fragments, not full IRQ housekeeping.

The immediate ARM/root frames and helper entries are declared prerequisites.
The Source1 PUSH/FIRST/shadow store and each sibling's original helper execute;
these tests do not replace callbacks or claim architectural exception return.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import retire,due,handler
from test_ot756_source1_nested import enter_nested,ACTUAL_H
from test_ot756_flash_execute import until
from test_ot756_mailbox_demand import architecture,fields
import test_ot756_frame_snapshot as snapshot
import test_ot756_frame_power as power
import test_ot756_source1_sample as sample
import test_ot756_deadline_timer as deadline
import test_ot756_deadline18_active as active18
import test_ot756_queued_timer as queued
import test_ot756_queued_timer_active as active25

KINDS=('snapshot','power','sample','deadline','active18','queued','active25')
COMPONENTS=dict(snapshot='frame_snapshot',power='frame_power',sample='source1_sample',
    deadline='deadline_timer',active18='deadline_timer',queued='queued_timer',active25='queued_timer')
CANONICAL=dict(snapshot=snapshot.S,power=power.S,sample=sample.S,
    deadline=deadline.S,active18=deadline.S,queued=queued.S,active25=queued.S)
BOUNDARY=dict(snapshot=snapshot.LOW_PC,power=power.POST,sample=sample.START+2,
    deadline=deadline.HIGH_PC,active18=deadline.HIGH_PC,
    queued=queued.WRITE_HIGH,active25=active25.HI_PC)
END=dict(snapshot=0x16ED2,power=0x16EEA,sample=0x16F44,
    deadline=0x16EE2,active18=0x16EE2,queued=0x16EE6,active25=0x16EE6)


def component(m,kind):return getattr(m.board,COMPONENTS[kind])


def prepare(m,kind,*,h=ACTUAL_H,depth=2):
    """Real nested FIRST, then declared entry into one original native helper."""
    if kind=='snapshot':snapshot.seed_snapshot(m)
    elif kind=='power':power.seed_command(m)
    elif kind=='sample':sample.seed(m)
    elif kind=='active18':active18.enter_program(m)
    elif kind=='deadline':deadline.seed_deadline(m)
    elif kind=='active25':active25.seed_active(m)
    else:queued.seed_queued(m)
    # Retire the earlier controlled service, then capture the new nested PUSH.
    retire(m);due(m);handler(m)
    enter_nested(m,handler_sp=h,irq_depth=depth)
    m.cpu.run(3)  # Real FIRST/LDR literal/STRH publishes Source1 shadow.
    assert m.read(0x03166B1E,2)==b'\1\0'
    m.board.interrupts.mask|=2
    if kind=='sample':
        # The inactive sample observes the same existing epoch before request.
        # This creates no ready input, conversion or instruction retirement.
        m.board.source1_sample.observe_epoch()
    # Canonical sample-entry staging can overlap a different declared nested
    # ARM frame before translation. Preserve that prerequisite during fixture
    # setup; no helper instruction executes until the translated inputs exist.
    irq_frame=m.read(h,0x44) if kind=='sample' else None
    if kind=='snapshot':
        m.write(snapshot.FLAG,b'\2\0');snapshot.enter_original_helper(m)
    elif kind=='power':power.enter_original(m)
    elif kind=='sample':sample.native_entry(m)
    elif kind in ('deadline','active18'):
        deadline.enter_original(m)
        if kind=='active18':
            # The same explicit allocated-list inputs as the retained fixture.
            m.write(active18.CONTROL+4,b'\x08\1');m.write(active18.CONTROL+8,b'\2\0')
            m.w32(active18.CONTROL+12,404)
            m.write(active18.NODE,b'\1\xFF\0\xA5')
            m.w32(active18.NODE+4,407);m.w32(active18.NODE+8,3)
            m.board.configuration[active18.CONFIG]=0x270
    elif kind=='active25':active25.enter_original(m)
    else:queued.enter_original(m)
    # Translate only declared helper-entry stack inputs. Original PUSHes still
    # construct every inner frame, and captured native IRQ bytes are untouched.
    translate_entry(m,kind,h)
    if irq_frame is not None:m.write(h,irq_frame)
    return m


def translate_entry(m,kind,h):
    delta=h-0x3C2E8;s=CANONICAL[kind]
    size=0x3C2E8-s
    m.write(s+delta,m.read(s,size))
    m.cpu.set_reg(13,m.cpu.reg(13)+delta)


def at_boundary(m,kind):
    if kind=='sample':sample.cpu_until(m,BOUNDARY[kind])
    else:until(m,BOUNDARY[kind],budget=250,quantum=8)
    return m


def complete(m,kind):
    until(m,END[kind],budget=300,quantum=100 if kind=='sample' else 8)
    return component(m,kind)


def protected(m,kind):
    return (architecture(m),fields(component(m,kind)),fields(m.board.frame_clock),
        m.board.interrupts.snapshot(),m.read(0x3BEFC,0x400),m.flash.snapshot(),
        m.device_transaction,m.pending,m.board.timers.elapsed_ticks,m.board.timers.epochs)


@pytest.mark.parametrize('kind',KINDS)
def test_original_helpers_use_actual_nested_stack_and_preserve_irq_frames(controlled_library,kind):
    m=prepare(controlled_library,kind);c=m.board.frame_clock
    h=c.handler['sp'];local=m.read(h,0x44);root=m.read(c.handler['interrupted_sp'],0x34)
    q=complete(m,kind);r=q.history[-1]
    assert (r['sp'],r['irq_depth'])==(CANONICAL[kind]+h-0x3C2E8,2)
    assert m.cpu.reg(13)==0x3C2E0+h-0x3C2E8
    assert m.read(h,0x44)==local and m.read(c.handler['interrupted_sp'],0x34)==root
    if kind=='snapshot':assert m.u32(snapshot.CACHE)==r['frame_number']
    elif kind=='power':assert m.read(power.FLAG,1)==b'\2'
    elif kind=='sample':assert m.read(sample.OUTPUT+h-0x3C2E8,4)==b'\0\xA5\0\0'
    elif kind in ('deadline','queued'):assert (r['low'],r['high'])==(0,0x8000)
    else:
        assert q.active['irq_depth']==2 and q.active['sp']==r['sp']
        assert q.active['loaded']==(2 if kind=='active18' else 9)
    q.validate_state()


@pytest.mark.parametrize('kind',('snapshot','active18','active25'))
def test_dynamic_geometry_is_not_a_second_fixed_stack_catalogue(controlled_library,kind):
    m=prepare(controlled_library,kind,h=0x3C220,depth=3)
    r=complete(m,kind).history[-1]
    assert r['sp']==CANONICAL[kind]+0x3C220-0x3C2E8 and r['irq_depth']==3


@pytest.mark.parametrize('kind',('snapshot','power','sample','active18','active25'))
def test_higher_unrelated_irq_cannot_consume_a_sibling_endpoint(controlled_library,kind):
    m=prepare(controlled_library,kind)
    # Stop at the actual first MMIO instruction, before any sibling effect.
    pc={'snapshot':snapshot.HIGH_PC,'power':power.WRITE,'sample':sample.START,
        'active18':deadline.LOW_PC,'active25':active25.LO_PC}[kind]
    until(m,pc,budget=250,quantum=8)
    m.write(0x2D35,b'\3');before=protected(m,kind)
    with pytest.raises(Trap):
        if kind=='snapshot':m.board.read(snapshot.HIGH,2)
        elif kind=='power':m.board.write(power.BASE,2,0x80)
        elif kind=='sample':m.board.write(sample.REQUEST,2,1)
        elif kind=='active18':m.board.write(active18.LOW,2,m.cpu.reg(0))
        else:m.board.write(active25.LOW,2,m.cpu.reg(0))
    assert protected(m,kind)==before


@pytest.mark.parametrize('kind',('snapshot','power','sample','active18','active25'))
def test_retired_record_cannot_lose_its_independent_nested_depth(controlled_library,kind):
    m=prepare(controlled_library,kind);q=complete(m,kind)
    del q.history[-1]['irq_depth']
    with pytest.raises(ValueError):q.validate_state()


@pytest.mark.parametrize('kind',('snapshot','deadline','queued'))
def test_pending_pair_cannot_change_to_another_nested_geometry(controlled_library,kind):
    m=at_boundary(prepare(controlled_library,kind),kind);q=component(m,kind)
    assert q.pending['irq_depth']==2
    q.pending['irq_depth']=3;before=protected(m,kind)
    with pytest.raises(Trap):
        if kind=='snapshot':m.board.read(snapshot.LOW,2)
        elif kind=='deadline':m.board.write(deadline.HIGH,2,0x8000)
        else:m.board.write(queued.HIGH,2,0x8000)
    assert protected(m,kind)==before


def test_retired_sibling_geometry_does_not_reopen_expired_irq_memory(controlled_library,monkeypatch):
    m=prepare(controlled_library,'power');q=complete(m,'power');saved=deepcopy(q.history)
    # Scalar journal proof must remain independent of the clock service deque.
    m.board.frame_clock.history.clear();read=m.read
    def no_expired(address,size):
        assert not (address<0x3C2FC and 0x3BEFC<address+size)
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',no_expired);q._structure()
    assert q.history==saved


def test_pending_sample_event_can_progress_while_an_unrelated_higher_irq_runs(controlled_library):
    m=at_boundary(prepare(controlled_library,'sample'),'sample');q=m.board.source1_sample
    m.write(0x2D35,b'\3')
    # An opportunity validates the captured frame; it does not claim execution
    # of the sample's MMIO instruction in this higher native IRQ context.
    from test_ot756_external_link import advance_epoch
    advance_epoch(m,1)
    assert q.phase=='ready' and q.owner['irq_depth']==2
    m.write(0x2D35,b'\2');complete(m,'sample')
    assert q.calls==1


def test_actual_nested_active_read_archive_preserves_post_high_geometry(controlled_library,tmp_path):
    m=prepare(controlled_library,'active25');complete(m,'active25')
    active25.enter_original(m,dirty=False);translate_entry(m,'active25',ACTUAL_H)
    until(m,queued.READ_HIGH+2,budget=250,quantum=8)
    q=m.board.queued_timer
    assert q.history[-1]['operation']=='active-read' and q.history[-1]['irq_depth']==2
    before=protected(m,'active25');path=tmp_path/'nested-active25-read.ppst'
    save_state(m,path);r=load_state(m,path)
    try:
        assert protected(r,'active25')==before
        complete(r,'active25');assert r.board.queued_timer.reads==q.reads
        assert protected(m,'active25')==before
    finally:dispose(r)
    m.cpu.set_reg(13,m.cpu.reg(13)+4);broken=protected(m,'active25')
    with pytest.raises(ValueError):q.validate_state()
    assert protected(m,'active25')==broken


def test_nested_source1_deadline_program_remains_owned_when_source0_selects_it(controlled_library):
    """Real program/expiry/selection; no Source0 body or final-ACK claim."""
    m=prepare(controlled_library,'active18');q=complete(m,'active18')
    p=deepcopy(q.active);c=m.board.frame_clock;s=m.board.source0_timer
    # Declared post-housekeeping context, then the real final LDRH and POP.
    from test_ot756_source1_nested import finish,native_pop
    from ot756.frame_clock import POLL
    m.cpu.set_reg(4,0x06004000);m.cpu.set_reg(5,0x03166B1E)
    m.cpu.set_reg(13,ACTUAL_H);m.cpu.set_reg(14,0x16E5B)
    m.cpu.branch(POLL|1);finish(m);native_pop(m)
    from test_ot756_external_link import advance_epoch
    advance_epoch(m,p['due_ticks']-m.board.timers.elapsed_ticks)
    assert q.due['generation']==p['generation']
    assert s.kind=='deadline18' and s.phase=='due' and s.handler is None
    assert s.counter_program==p and s.counter_program is not q.active
    assert (s.counter_program['sp'],s.counter_program['irq_depth'])==(p['sp'],2)
    assert m.board.interrupts.causes&1
    before=fields(s);s.validate_state();assert fields(s)==before
