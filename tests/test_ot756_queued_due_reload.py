"""A native Source1 reload retains the selected, not-yet-entered IRQ0 latch.

Task/dispatcher/node prerequisites are controlled fixtures; the copied native
programmer executes its own decrement, cache stores, STRHs and POP.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_timer import (source0,seed_due,protocol_inputs,protected,STATUS)  # noqa:F401
from test_ot756_frame_clock import first_status,retire
from test_ot756_queued_timer_active import (
    enter_original,at_active,slot,advance_active,architecture,LOW,HIGH,HI_PC,RETURN,S,SHADOW)
from test_ot756_flash_execute import until
from test_ot756_deadline18_active import finish_source1


def reloading(m,loaded=5):
    old=deepcopy(m.board.queued_timer.active)
    # A new independently due Source1 handler runs before IRQ0, as in the
    # real fine-grid overlap. Exact in-service masks/shadow are prerequisites.
    advance_active(m,m.board.frame_clock.next_due-m.board.timers.elapsed_ticks)
    first_status(m);m.write(SHADOW,b'\x01\x00');m.board.interrupts.mask|=3
    enter_original(m,loaded,node_index=1)
    return old


@pytest.mark.parametrize('loaded',(0,5))
def test_original_reload_preserves_old_pending_event_cause_and_program(source0,loaded):
    m=source0;q=m.board.queued_timer;s=m.board.source0_timer
    old=reloading(m,loaded);due=deepcopy(q.due);event=deepcopy(s.event)
    until(m,RETURN,budget=100,quantum=8)
    assert q.writes==2 and q.active['generation']==2 and q.active['loaded']==loaded
    assert q.active['node']!=old['node'] and q.counter_event==old
    assert q.due==due and s.event==event and s.generation==1
    assert s.phase=='due' and s.handler is None and m.board.interrupts.causes&1
    assert q.acknowledged_generation==s.queued_acknowledged_generation==0
    q.validate_state();s.validate_state()


@pytest.mark.parametrize('boundary',(0x1BD10,0x1BD14,0x1BD18))
def test_reload_pair_archive_retains_old_latch_and_native_continuation(source0,tmp_path,boundary):
    m=source0;old=reloading(m)
    until(m,boundary,budget=100,quantum=8)
    before=architecture(m),deepcopy(m.board.queued_timer.summary())
    path=tmp_path/f'due-reload-{boundary:x}.ppst';save_state(m,path);clone=load_state(m,path)
    assert (architecture(clone),clone.board.queued_timer.summary())==before
    until(m,RETURN,budget=100,quantum=8);until(clone,RETURN,budget=100,quantum=8)
    assert architecture(clone)==architecture(m)
    assert clone.board.queued_timer.summary()==m.board.queued_timer.summary()
    assert clone.board.queued_timer.counter_event==old


def test_old_final_poll_ack_cannot_consume_new_countdown(source0):
    m=source0;q=m.board.queued_timer;s=m.board.source0_timer
    old=reloading(m,0);until(m,RETURN,budget=100,quantum=8)
    newer=deepcopy(q.active);finish_source1(m)
    # The new zero-loaded countdown has itself matured, while the original
    # one-deep IRQ latch still belongs to generation1.
    advance_active(m,newer['due_ticks']-m.board.timers.elapsed_ticks)
    assert q.counter_event==old and q.due['generation']==1
    protocol_inputs(m);advance_active(m,1)
    joined=[]
    def retired(uc,pc,width,data):
        before=deepcopy(q.summary())
        q.validate_state();s.validate_state()
        assert q.summary()==before
        joined.append((deepcopy(q.due),deepcopy(q.counter_event),q.acknowledged_generation,
                       s.queued_acknowledged_generation,m.board.timers.elapsed_ticks))
    hook=m.uc.hook_add(UC_HOOK_CODE,retired,begin=0x16BF0,end=0x16BF0)
    try:until(m,0x16BF0,budget=20,quantum=1000)
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(0)==0x8000
    assert joined==[(None,None,1,1,s.history[-1]['retired_ticks'])]
    assert q.active==newer and s.queued_acknowledged_generation==1
    assert q.due['generation']==2 and q.counter_event==newer and s.generation==2
    assert q.due['observed_ticks']>joined[0][-1]
    assert s.phase=='due' and m.board.interrupts.causes&1
    protocol_inputs(m);advance_active(m,1)
    until(m,0x16BF0,budget=20,quantum=1000)
    assert m.cpu.reg(0)==0x8000 and q.acknowledged_generation==2
    assert q.due is q.counter_event is None and s.phase=='idle'
    assert [r['generation'] for r in s.history]==[1,2]
    assert [r['status_final'] for r in s.history]==[0x8000,0x8000]
    q.validate_state();s.validate_state()


@pytest.mark.parametrize('changed',('foreign-kind','entered','event','generation','cause','disable'))
def test_other_due_owners_and_disable_decline_before_any_mutation(source0,changed):
    m=source0;q=m.board.queued_timer;s=m.board.source0_timer
    reloading(m);until(m,0x1BD0E,budget=100,quantum=8)
    if changed=='foreign-kind':s.kind='deadline18'
    elif changed=='entered':s.handler={}
    elif changed=='event':s.event=dict(s.event,due_ticks=s.event['due_ticks']+1)
    elif changed=='generation':s.generation+=1
    elif changed=='cause':m.board.interrupts.causes&=~1
    else:
        # Test the cancellation admission guard independently of its unrelated
        # empty-list/context grammar; it must never retire a pending due IRQ.
        before=protected(m)
        with pytest.raises(Trap):q._can_reprogram(clock=m.board.frame_clock)
        assert protected(m)==before
        return
    before=protected(m)
    with pytest.raises(Trap):m.board.write(LOW,2,5)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('generation','due-frame','node','missing'))
def test_retained_due_program_corruption_rejects(source0,changed):
    m=source0;q=m.board.queued_timer
    if changed=='generation':q.counter_event['generation']+=1
    elif changed=='due-frame':q.counter_event['due_frame']+=1
    elif changed=='node':q.counter_event['node']+=0x20
    else:q.counter_event=None
    before=protected(m)
    with pytest.raises(ValueError):q.validate_state()
    assert protected(m)==before
