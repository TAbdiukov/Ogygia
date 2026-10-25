"""Scalar guard checks following actual original queued25 disabled stores.

The source1/task prerequisites are controlled, as in the retained timer fixture.
Only the original updater creates the retired record used by these checks.
"""
from copy import copy, deepcopy

import pytest

from ot756.queued_timer import _LEGACY_RECORD_INTEGERS
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library,architectural_state  # noqa:F401
from test_ot756_queued_timer import seed_queued,enter_original,RETURN
from test_ot756_flash_execute import until


@pytest.fixture
def retired(controlled_library):
    m=seed_queued(controlled_library)
    enter_original(m)
    until(m,RETURN,quantum=1000)
    q=m.board.queued_timer
    assert q.writes==1 and q.reads==0 and q.pending is None
    assert q.completed==q.history[-1] and q.completed['operation']=='write'
    return m


def protected(m):
    return (architectural_state(m),deepcopy(m.board.queued_timer.summary()),
        deepcopy(m.board.frame_clock.summary()),m.board.interrupts.snapshot(),
        m.read(0x3C2D0,0x28),m.flash.snapshot(),m.quanta,m.instruction_entries,
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction)


@pytest.mark.parametrize('field',_LEGACY_RECORD_INTEGERS)
def test_every_integer_field_rejects_bool_without_observation_effects(retired,field):
    m=retired;q=m.board.queued_timer;r=deepcopy(q.completed)
    r[field]=False;before=protected(m);bad=deepcopy(r)
    with pytest.raises(Trap,match='invalid retired scalar disabled pair record'):
        q._legacy_record(r,m.board.frame_clock)
    assert r==bad and protected(m)==before


@pytest.mark.parametrize('changed',('missing','extra','operation-subclass','integer-subclass','list','negative'))
def test_schema_and_type_failures_keep_the_original_trap(retired,changed):
    class Integer(int):pass
    class Operation(str):pass
    m=retired;q=m.board.queued_timer;r=deepcopy(q.completed)
    if changed=='missing':del r['first_epoch']
    elif changed=='extra':r['unused']=0
    elif changed=='operation-subclass':r['operation']=Operation('write')
    elif changed=='integer-subclass':r['generation']=Integer(r['generation'])
    elif changed=='list':r['first_epoch']=[]
    else:r['retired_ticks']=-1
    before=protected(m);bad=deepcopy(r)
    with pytest.raises(Trap,match='invalid retired scalar disabled pair record'):
        q._legacy_record(r,m.board.frame_clock)
    assert r==bad and protected(m)==before


@pytest.mark.parametrize('changed',('future-generation','before-arm','epoch-order','future-retirement','wrong-disabled-word'))
def test_native_chronology_and_disabled_pair_values_are_still_checked(retired,changed):
    m=retired;q=m.board.queued_timer;c=m.board.frame_clock;r=deepcopy(q.completed)
    if changed=='future-generation':r['generation']=c.generation+1
    elif changed=='before-arm':r['first_ticks']=c.arm['ticks']-1
    elif changed=='epoch-order':r['retired_epoch']=r['first_epoch']-1
    elif changed=='future-retirement':r['retired_ticks']=c.last_ticks+1
    else:r['low']=1
    before=protected(m)
    with pytest.raises(Trap,match='invalid retired scalar disabled pair record'):q._legacy_record(r,c)
    assert protected(m)==before


def test_each_call_rechecks_current_scalar_values_and_clock_bounds(retired):
    m=retired;q=m.board.queued_timer;c=m.board.frame_clock;r=deepcopy(q.completed);before=protected(m)
    q._legacy_record(r,c)
    generation=r['generation'];r['generation']=c.generation+1
    with pytest.raises(Trap):q._legacy_record(r,c)
    r['generation']=generation;q._legacy_record(r,c)
    clock=copy(c);clock.last_ticks=r['retired_ticks']-1
    with pytest.raises(Trap,match='invalid retired scalar disabled pair record'):
        q._legacy_record(r,clock)
    assert protected(m)==before


def test_nonnegative_integer_schema_keeps_unbounded_python_tick_values(retired):
    m=retired;q=m.board.queued_timer;c=m.board.frame_clock;r=deepcopy(q.completed)
    shift=1<<80
    # Retain the real clock class required by the pure sibling-geometry guard.
    # Only this detached scalar proof changes; the live clock remains untouched.
    clock=copy(c);clock.last_ticks+=shift
    clock.arm=dict(c.arm,ticks=c.arm['ticks']+shift)
    r['first_ticks']+=shift;r['retired_ticks']+=shift;before=protected(m)
    q._legacy_record(r,clock)
    assert protected(m)==before


def test_successful_scalar_validation_never_reopens_guest_data_or_writes(retired,monkeypatch):
    m=retired;q=m.board.queued_timer;r=deepcopy(q.completed);before=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('scalar journal validation accessed guest or device data')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden)
        patch.setattr(m,'write',forbidden)
        patch.setattr(m.memory,'write_code',forbidden)
        patch.setattr(m.flash,'read',forbidden)
        patch.setattr(m.flash,'write',forbidden)
        q._legacy_record(r,m.board.frame_clock)
    assert protected(m)==before
