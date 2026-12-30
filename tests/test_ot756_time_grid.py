"""Exact relative clock contracts; controlled native fragments are not boot."""
from copy import deepcopy
from dataclasses import asdict, replace
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import frame_clock, state
from ot756.profile import OT756Profile
from ot756.time_grid import COUNTER, LEGACY, frames_since, ticks_for_frame
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_frame_clock import seed, arm, advance, retire
from test_ot756_queued_timer_active import (seed_active, enter_original, advance_active,
    component as queued, RETURN)
from test_ot756_flash_execute import until
from test_ot756_deadline_timer import enter_original as enter_deadline
from test_ot756_deadline18_active import (advance_all, finish_source1,
    CONTROL, NODE, CONFIG)
from test_ot756_frame_clock import first_status
from phoneemu.errors import Trap


def grid(selection):
    return SimpleNamespace(machine=SimpleNamespace(profile=OT756Profile(
        virtual_frame_timebase=selection)))


@pytest.mark.parametrize('frame',(1,2,3,216,217,325,650,2715648,1<<80))
def test_corrected_boundary_is_first_exact_tick_without_rounding_drift(frame):
    c=grid(COUNTER);origin=12345
    tick=ticks_for_frame(c,frame,origin)
    assert (tick-origin)*325 >= frame*49152
    assert (tick-1-origin)*325 < frame*49152
    assert frames_since(c,tick-1,origin)==frame-1
    assert frames_since(c,tick,origin)==frame
    if frame%325==0:assert tick-origin==frame//325*49152


@pytest.mark.parametrize('ticks',(0,1,151,152,32768,98304,1<<80))
def test_legacy_grid_and_large_integer_clock_remain_exact(ticks):
    c=grid(LEGACY);origin=51
    assert frames_since(c,origin+ticks,origin)==ticks//1024
    assert ticks_for_frame(c,ticks,origin)==origin+ticks*1024


@pytest.mark.parametrize('invalid',(None,True,False,0,1,1.0,'','native','49152/325'))
def test_profile_rejects_unselected_timebase(invalid):
    with pytest.raises(ValueError,match='frame timebase'):
        OT756Profile(virtual_frame_timebase=invalid)


@pytest.mark.parametrize('call,args',((frames_since,(True,0)),
    (frames_since,(4,0.0)),(ticks_for_frame,(1.0,0)),(ticks_for_frame,(2,False))))
def test_grid_refuses_boolean_or_float_quantities(call,args):
    with pytest.raises(ValueError,match='exact integers'):call(grid(COUNTER),*args)


def test_legacy_snapshot_and_policy_identity_are_unchanged(controlled_library):
    m = controlled_library
    old = asdict(m.profile)
    for key in ('fast_nor', 'large_java_heap', 'large_openwave_heap',
                'virtual_frame_timebase', 'virtual_sound', 'virtual_epoch_policy',
                'virtual_boot_accessory', 'virtual_voltage_adc', 'virtual_uart_clock_multiplier'):
        del old[key]
    assert m.profile.snapshot()==old
    assert OT756Profile().snapshot()==OT756Profile(virtual_frame_timebase=LEGACY).snapshot()
    before=state.configuration(m);variants=state.configuration_variants(m)
    assert before['profile']==old and before['frame_clock_policy']==frame_clock.POLICY
    m.profile=replace(m.profile,virtual_frame_timebase=COUNTER)
    after=state.configuration(m)
    assert {k for k in before if before[k]!=after[k]}=={'profile','frame_clock_policy'}
    assert after['profile']==dict(old,virtual_frame_timebase=COUNTER)
    assert after['frame_clock_policy']==frame_clock.COUNTER_POLICY
    from ot756_factory_state_helpers import before_factory_variants
    assert before_factory_variants(m)==(state._before_bank2_configuration(after),
                                       state._before_sound_configuration(after))
    m.profile=replace(m.profile,virtual_frame_timebase=LEGACY)
    assert state.configuration(m)==before and state.configuration_variants(m)==variants


def corrected_machine(m):
    m.profile=replace(m.profile,virtual_frame_timebase=COUNTER)
    return m


def invoke_original(m,entry,*arguments):
    """Declared task/arguments; original function builds/pops its own frame."""
    for index,value in enumerate(arguments):m.cpu.set_reg(index,value)
    m.cpu.set_reg(10,0x38000);m.cpu.set_reg(13,0x38F00);m.cpu.set_reg(14,0x50001)
    m.cpu.branch(entry|1);m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    until(m,0x50000,budget=100,quantum=1000)
    assert m.cpu.reg(13)==0x38F00
    return m.cpu.reg(0)


@pytest.mark.parametrize('units',(1,3,17))
def test_original_counter_reader_and_native_timer_conversion_share_time_units(controlled_library,units):
    m=corrected_machine(controlled_library);seed(m);origin=arm(m)-152
    advance(m,units*32768)
    assert m.board.frame_clock.frames==units*650//3
    assert m.board.timers.counter==origin+units*32768
    assert invoke_original(m,0x03B5E5E8)==units
    output=0x50020
    # Original copied converter's own arithmetic/divider/store/return execute.
    # Unit4 converts the same time unit to650/3 frames plus inclusive rounding.
    assert invoke_original(m,0x1BC14,units,4,output)==0
    assert m.u32(output)==units*650//3+1


def native_queued_program(m,loaded=216):
    corrected_machine(m);seed_active(m,loaded);enter_original(m,loaded)
    until(m,RETURN,budget=100,quantum=8)
    p=deepcopy(queued(m).active);c=m.board.frame_clock
    assert p['loaded']==loaded and p['duration_frames']==loaded+1
    assert p['commit_frame']==frames_since(c,p['commit_ticks'],p['arm_ticks'])
    assert p['due_ticks']==ticks_for_frame(c,p['due_frame'],p['arm_ticks'])
    retire(m)
    m.cpu.set_reg(0,0x8000);m.cpu.branch(0x16E5D)
    return p


def test_original_queued_updater_uses_corrected_deadline_and_no_early_expiry(controlled_library):
    m=controlled_library;p=native_queued_program(m);c=m.board.frame_clock
    assert p['due_ticks']<p['arm_ticks']+p['due_frame']*1024
    advance_active(m,p['due_ticks']-m.board.timers.elapsed_ticks-1)
    assert queued(m).due is None and c.frames==p['due_frame']-1
    advance_active(m,1)
    assert c.frames==p['due_frame'] and queued(m).due['due_ticks']==p['due_ticks']


def test_active_corrected_grid_roundtrips_and_rejects_legacy_profile(controlled_library,tmp_path):
    m=controlled_library;p=native_queued_program(m,9)
    before=architectural_state(m),m.board.timers.elapsed_ticks,deepcopy(queued(m).active)
    path=tmp_path/'corrected-grid.ppst';save_state(m,path);clone=load_state(m,path)
    assert (architectural_state(clone),clone.board.timers.elapsed_ticks,queued(clone).active)==before
    assert clone.profile.virtual_frame_timebase==COUNTER
    assert clone.board.frame_clock.next_due==m.board.frame_clock.next_due
    # A matching legacy constructor cannot adopt or reinterpret an active grid.
    m.profile=replace(m.profile,virtual_frame_timebase=LEGACY)
    with pytest.raises(ValueError):load_state(m,path)
    assert architectural_state(m)==before[0] and m.board.timers.elapsed_ticks==before[1]
    assert queued(m).active==p


def test_original_absolute_deadline_and_source0_share_corrected_grid(controlled_library):
    m=corrected_machine(controlled_library);seed(m);arm(m);c=m.board.frame_clock
    advance_all(m,ticks_for_frame(c,405,c.arm['ticks'])-m.board.timers.elapsed_ticks)
    assert c.frames==405
    first_status(m);m.write(0x03166B1E,b'\1\0');m.board.interrupts.mask|=3
    enter_deadline(m)
    # Explicit native table/cache prerequisites, independently of clock rate.
    m.write(CONTROL+4,b'\x08\1');m.write(CONTROL+8,b'\2\0');m.w32(CONTROL+12,404)
    m.write(NODE,b'\1\xFF\0\xA5');m.w32(NODE+4,407);m.w32(NODE+8,3)
    m.board.configuration[CONFIG]=0x270
    until(m,0x16EE2,budget=100,quantum=8)
    d=m.board.deadline_timer;p=deepcopy(d.active)
    assert p['commit_frame']==405 and p['due_frame']==407
    assert p['due_ticks']==ticks_for_frame(c,407,c.arm['ticks'])
    wrong=dict(p,due_ticks=p['arm_ticks']+p['due_frame']*1024)
    with pytest.raises(Trap):d._program(wrong,c)
    assert d.active==p
    finish_source1(m)
    advance_all(m,p['due_ticks']-m.board.timers.elapsed_ticks-1)
    assert d.due is None
    advance_all(m,1)
    assert d.due['due_ticks']==p['due_ticks'] and c.frames==407
    assert m.board.source0_timer.counter_program==p


def test_corrected_grid_nested_current_geometry_roundtrips_without_historical_projection(controlled_library,tmp_path):
    from test_ot756_source1_nested import build_nested_source1
    from test_ot756_frame_clock import POLL
    m=corrected_machine(controlled_library)
    build_nested_source1(m,POLL+2)
    history=deepcopy(m.board.frame_clock.history)
    assert history and 'irq_depth' in history[-1]
    before=architectural_state(m),m.board.timers.elapsed_ticks
    p=tmp_path/'corrected-current-nested.ppst';save_state(m,p);clone=load_state(m,p)
    assert (architectural_state(clone),clone.board.timers.elapsed_ticks)==before
    assert clone.board.frame_clock.history==history
