"""Host-only scalar validation units; no machine, CPU, firmware or archive.

These deliberately synthetic journals exercise the internal scalar grammar and
mapping proof lifetime only. Existing firmware/IRQ/archive fixtures and matched
ordinary-run state equality must establish the integrated behavior separately.
"""
from collections import deque
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from ot756.frame_clock import Source1PeriodicClock, HANDLER_SP, PERIOD
from ot756.queued_timer import QueuedTimerCounter, SP

STACK, SIZE = 0x03180000, 0x1000


def clock_scalar(*, retired=3):
    machine=SimpleNamespace(profile=SimpleNamespace(virtual_periodic_clock=True),
        board=SimpleNamespace(interrupts=SimpleNamespace(causes=0)),
        memory=SimpleNamespace(descriptors=[MemoryRegion(0,0x60000),
            MemoryRegion(0x03000000,0x3CEBB8)]),
        context=lambda: {'scope':'synthetic scalar unit, no CPU'})
    clock=Source1PeriodicClock(machine)
    if retired:
        clock.phase='armed'
        clock.arm=dict(retired_sp=0x2A3C,control=0x60,gate=1,ticks=1,epoch=1)
        clock.frames=clock.generation=clock.serviced=retired
        clock.last_ticks=retired*PERIOD+2
        clock.last_epoch=retired*2+1
        clock.next_due=1+(retired+1)*PERIOD
        clock.history=deque((dict(generation=i,tcb=0x1B7C,stack_kind='task',
            stack_base=STACK,stack_size=SIZE,interrupted_sp=STACK+0xF00,sp=HANDLER_SP,
            first_ticks=1+i*PERIOD,first_epoch=2*i,retired_ticks=2+i*PERIOD,
            retired_epoch=2*i+1,status_first=1,status_final=0x8000)
            for i in range(1,retired+1)),maxlen=32)
    return clock


def scalar_state(clock):
    return deepcopy({k:v for k,v in vars(clock).items() if k not in ('machine','firmware')})


def test_empty_history_preserves_minimal_unarmed_scalar_context():
    clock=clock_scalar(retired=0)
    del clock.machine.memory
    clock._structure()


def test_mapping_proof_is_reused_only_within_one_synchronous_scan(monkeypatch):
    clock=clock_scalar(); before=scalar_state(clock)
    original=clock._ram; calls=[]
    def checked(address,size):
        calls.append((address,size)); return original(address,size)
    monkeypatch.setattr(type(clock),'_ram',lambda self,address,size: checked(address,size))
    clock._structure()
    assert calls.count((STACK,SIZE))==1
    clock._structure()
    assert calls.count((STACK,SIZE))==2  # No persistent mapping trust.
    assert scalar_state(clock)==before


def test_next_validation_rejects_changed_mapping_permissions():
    clock=clock_scalar(); clock._structure(); before=scalar_state(clock)
    clock.machine.memory.descriptors[1]=replace(clock.machine.memory.descriptors[1],permissions='r')
    with pytest.raises(Trap,match='invalid retired scalar generation/history'):
        clock._structure()
    assert scalar_state(clock)==before


def test_custom_descriptor_objects_keep_original_per_record_checks(monkeypatch):
    clock=clock_scalar()
    clock.machine.memory.descriptors=[SimpleNamespace(base=r.base,size=r.size,permissions=r.permissions)
        for r in clock.machine.memory.descriptors]
    original=clock._ram; calls=[]
    def checked(address,size):
        calls.append((address,size)); return original(address,size)
    monkeypatch.setattr(type(clock),'_ram',lambda self,address,size: checked(address,size))
    clock._structure()
    assert calls.count((STACK,SIZE))==len(clock.history)


@pytest.mark.parametrize('field,value',(('stack_base',[]),('stack_size',{}),('status_final',True)))
def test_unhashable_or_coerced_history_scalars_raise_the_existing_trap(field,value):
    clock=clock_scalar(); clock.history[-1][field]=value; before=scalar_state(clock)
    with pytest.raises(Trap,match='invalid retired scalar generation/history'):
        clock._structure()
    assert scalar_state(clock)==before


@pytest.mark.parametrize('field,value',(('interrupted_sp',STACK+SIZE),('first_epoch',1)))
def test_reused_extent_does_not_skip_later_record_bounds_or_chronology(field,value):
    clock=clock_scalar(); clock.history[-1][field]=value; before=scalar_state(clock)
    with pytest.raises(Trap,match='invalid retired scalar generation/history'):
        clock._structure()
    assert scalar_state(clock)==before


def queued_scalars():
    machine=SimpleNamespace(context=lambda: {'scope':'synthetic scalar unit, no CPU'})
    counter=QueuedTimerCounter(machine); counter.writes=counter.reads=1
    # This remains a host-only synthetic journal, with the exact clock class
    # required by the sibling geometry grammar; no machine/CPU is constructed.
    clock=Source1PeriodicClock(machine)
    clock.arm={'ticks':1,'epoch':1}
    clock.last_ticks,clock.last_epoch,clock.generation=4098,8,3
    program=dict(generation=1,loaded=9,prior_delta=10,commit_frame=3,commit_ticks=3073,
        commit_epoch=7,duration_frames=10,due_frame=13,due_ticks=13313,arm_ticks=1,arm_epoch=1,
        node=0x58E8,handle=0x100,tcb=0x1B7C,sp=SP,source1_generation=3)
    write=dict(sequence=1,operation='active-write',write_sequence=1,generation=3,tcb=0x1B7C,
        sp=SP,first_ticks=3073,first_epoch=7,retired_ticks=3073,retired_epoch=7,
        low=9,high=0,program=program)
    read=dict(write,sequence=2,operation='active-read',first_ticks=4097,first_epoch=8,
        retired_ticks=4097,retired_epoch=8,low=8,sampled_frame=4,sampled_word=8)
    legacy={k:v for k,v in write.items() if k!='program'}
    legacy.update(operation='write',low=0,high=0x8000)
    return counter,clock,program,(legacy,write,read)


def test_all_three_retired_record_grammars_and_program_equations_remain_nonmutating():
    counter,clock,program,records=queued_scalars(); before=deepcopy((program,records))
    counter._program(program,clock)
    for record in records: counter._scalar_record(record,clock)
    assert (program,records)==before


@pytest.mark.parametrize('target,value',(('program',True),('legacy',1.0),('active-read',-1)))
def test_exact_integer_grammar_rejects_coercion_in_each_changed_scalar_path(target,value):
    counter,clock,program,records=queued_scalars()
    if target=='program':
        program['loaded']=value; action=lambda: counter._program(program,clock)
    else:
        record=records[0 if target=='legacy' else 2]
        record['low' if target=='legacy' else 'sampled_frame']=value
        action=lambda: counter._scalar_record(record,clock)
    before=deepcopy((program,records))
    with pytest.raises(Trap): action()
    assert (program,records)==before
