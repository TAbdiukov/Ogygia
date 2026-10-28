"""Passive timer-register input and the original stable-snapshot consumer."""
from copy import deepcopy
from dataclasses import replace

import pytest

from phoneemu.errors import Trap
from ot756.time_grid import ticks_for_frame
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline18_active import (program,finish_source1,advance_all,
    enter_program,protected,LOW,HIGH,NODE)
from test_ot756_deadline_timer import seed_deadline,staged_pair
from test_ot756_flash_execute import until


def passive(m):
    return (protected(m),m.board.timers.elapsed_ticks,m.board.timers.epochs,
            deepcopy(m.board.frame_clock.summary()),m.instruction_entries,m.quanta)


def reads(m):
    return [m.board.read(address,2) for address in (LOW,HIGH,LOW,HIGH)]


@pytest.mark.parametrize('pc',(0x03B787FA,0x03B78804,0x50000))
def test_remaining_count_has_no_caller_allowlist_or_read_side_effects(controlled_library,pc):
    m=program(controlled_library);m.cpu.branch(pc|1)
    before=passive(m)
    assert reads(m)==[2,0,2,0]
    assert passive(m)==before


@pytest.mark.parametrize('grid',('legacy1024','counter32768'))
def test_read_count_uses_existing_grid_and_expiry_never_acknowledges(controlled_library,grid):
    m=controlled_library;m.profile=replace(m.profile,virtual_frame_timebase=grid)
    program(m);finish_source1(m)
    clock=m.board.frame_clock;p=m.board.deadline_timer.active
    assert reads(m)==[2,0,2,0]
    advance_all(m,ticks_for_frame(clock,406,clock.arm['ticks'])-m.board.timers.elapsed_ticks,select=False)
    assert reads(m)==[1,0,1,0]
    advance_all(m,p['due_ticks']-m.board.timers.elapsed_ticks,select=False)
    before=passive(m)
    assert reads(m)==[0,0,0,0]
    assert passive(m)==before and m.board.deadline_timer.due is not None
    assert m.board.deadline_timer.acknowledged_generation==0


def test_original_count_getter_retires_its_snapshot_and_native_return(controlled_library):
    m=program(controlled_library);finish_source1(m)
    destination=0x50000;stack=0x51000;returned=0x50020
    m.cpu.set_reg(0,destination);m.cpu.set_reg(13,stack);m.cpu.set_reg(14,returned|1)
    m.cpu.branch(0x03B787D1)
    before=deepcopy(m.board.deadline_timer.summary())
    # CPU-only work proves original loads, compares, store and return without
    # assigning an epoch between the LOW/HIGH/LOW snapshot instructions.
    for _ in range(80):
        if m.cpu.reg(15)==returned:break
        m.cpu.run(1)
    assert m.cpu.reg(15)==returned and m.cpu.reg(0)==1
    assert m.u32(destination)==2 and m.cpu.reg(13)==stack
    assert m.board.deadline_timer.summary()==before


def test_count_halves_split_an_original_large_native_program(controlled_library):
    m=enter_program(controlled_library)
    m.w32(NODE+4,0x10555);m.w32(NODE+8,0x10555-404)
    until(m,0x16EE2,budget=100,quantum=8)
    p=m.board.deadline_timer.active
    assert p['loaded']==0x10555-405
    before=passive(m)
    assert reads(m)==[p['loaded']&0xFFFF,1,p['loaded']&0xFFFF,1]
    assert passive(m)==before


@pytest.mark.parametrize('width',(1,4,8,True,2.0))
def test_malformed_read_width_rejects_before_effects(controlled_library,width):
    m=program(controlled_library);before=passive(m)
    with pytest.raises(Trap):m.board.read(LOW,width)
    assert passive(m)==before


@pytest.mark.parametrize('unsafe',('foreign-lease','staged-low','corrupt-backing'))
def test_unsafe_read_transaction_rejects_before_effects(controlled_library,unsafe):
    m=seed_deadline(controlled_library)
    if unsafe=='staged-low':m.board.write(LOW,2,0)
    else:staged_pair(m)
    if unsafe=='foreign-lease':m.device_transaction=(m.board.timers,LOW,LOW+2)
    elif unsafe=='corrupt-backing':m.board.deadline_timer.completed['low']=True
    before=passive(m)
    with pytest.raises(Trap):m.board.read(LOW,2)
    assert passive(m)==before
