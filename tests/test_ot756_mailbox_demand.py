"""Demand storage and native RMW fragments; no RTOS or DSP-success claim.

The original initializer and first012B enqueue inputs use existing controlled
fixtures. Their original LDRH/mask/STRH executes. An active legacy RMW is
constructed through its real component API solely to test owner exclusion.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG, UC_ARM_REG_CPSR

from ot756 import mailbox_selector_gate as demand
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_interrupt_setup import setup, first  # noqa:F401
from test_ot756_mailbox_control import seed, READ, WRITE, GATE
from test_ot756_flash_execute import until


def architecture(m):
    result = export_context(m.cpu.save())
    result['cp15'] = {name:m.uc.reg_read(UC_ARM_REG_CP_REG, reg) for name,reg in CP15.items()}
    return result


def fields(obj):
    return deepcopy({key:value for key,value in vars(obj).items() if key not in ('machine','firmware')})


def protected(m):
    return (architecture(m), fields(m.board.dsp_mailbox), fields(m.board.source0_timer),
            fields(m.board.interrupt_setup), m.board.interrupts.snapshot(),
            (m.board.timers.elapsed_ticks,m.board.timers.epochs),
            m.read(0x03166B1C,0x310), m.device_transaction)


def test_reset_storage_has_no_caller_frame_or_task_permission(controlled_library, monkeypatch):
    m=controlled_library
    for reg,value in ((10,0x123),(13,1),(14,0x12345678)):
        m.cpu.set_reg(reg,value)
    m.cpu.branch(0x50000)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x1F)  # Ordinary ARM System context.
    before=protected(m)
    with monkeypatch.context() as patch:
        # The passive register must not inspect caller inputs, queues or RAM.
        patch.setattr(m,'read',lambda *args:(_ for _ in ()).throw(AssertionError('unexpected RAM read')))
        assert demand.owns_site(m,GATE)
        assert demand.read(m,GATE,2)==0
    assert protected(m)==before
    assert m.board.dsp_mailbox.demand_word is None


def test_arbitrary_halfword_readback_does_not_modify_setup_or_raise_ready_when_disabled(controlled_library):
    m=controlled_library
    before=protected(m)
    for value in (0xFFFF,0xA5A4,0x0000,0x1235):
        m.board.write(GATE,2,value)
        assert m.board.read(GATE,2)==value
        assert m.board.dsp_mailbox.demand_word==value
        assert m.board.dsp_mailbox.ready_generation==0
        assert m.board.dsp_mailbox.ready_event is None
    after=protected(m)
    # Only the new stored device word changes; CPU, setup, time and IRQ do not.
    expected=deepcopy(before[1]);expected['demand_word']=0x1235
    assert after==(before[0],expected,*before[2:])


@pytest.mark.parametrize('boundary',(READ,READ+2,WRITE,WRITE+2))
def test_original_first_rmw_and_returned_archives_preserve_initializer_witness(controlled_library,tmp_path,boundary):
    m=seed(controlled_library)
    original=fields(m.board.interrupt_setup)
    assert original['mailbox_phase']=='idle' and original['configuration'][GATE]==1
    until(m,boundary,budget=20,quantum=1000)
    if boundary==READ+2:
        assert m.cpu.reg(2)==1
    if boundary==WRITE+2:
        assert m.board.dsp_mailbox.demand_word==0
    before=protected(m)
    path=tmp_path/'native-first-demand-rmw.ppst'
    save_state(m,path);replacement=load_state(m,path)
    assert replacement is not m and protected(replacement)==before
    until(replacement,WRITE+2,budget=20,quantum=1000)
    assert replacement.cpu.reg(2)==0
    assert replacement.board.dsp_mailbox.demand_word==0
    assert fields(replacement.board.interrupt_setup)==original
    assert protected(m)==before


@pytest.mark.parametrize('width',(True,0,1,4))
def test_width_rejection_is_atomic(controlled_library,width):
    m=controlled_library;before=protected(m)
    with pytest.raises(Trap):m.board.read(GATE,width)
    assert protected(m)==before
    with pytest.raises(Trap):m.board.write(GATE,width,0)
    assert protected(m)==before


@pytest.mark.parametrize('value',(True,-1,0x10000))
def test_value_rejection_is_atomic(controlled_library,value):
    m=controlled_library;before=protected(m)
    with pytest.raises(Trap):m.board.write(GATE,2,value)
    assert protected(m)==before


def test_foreign_bus_lease_cannot_use_the_generic_demand_endpoint(controlled_library):
    m=controlled_library
    m.device_transaction=(object(),GATE,GATE+2)
    before=protected(m)
    with pytest.raises(Trap):demand.write(m,GATE,2,0)
    assert protected(m)==before


def test_actual_initializer_owner_reserves_the_register(setup):
    m=setup;first(m)
    assert m.board.interrupt_setup.owner is not None
    assert not demand.owns_site(m,GATE)
    before=protected(m)
    with pytest.raises(Trap):demand.read(m,GATE,2)
    assert protected(m)==before
    # Board keeps this owned address with the strict initializer, including
    # invalid accesses. It cannot fall through to the generic store.
    with pytest.raises(Trap):m.board.write(GATE,1,0)
    assert protected(m)==before


def test_live_legacy_rmw_owner_cannot_be_bypassed(controlled_library):
    m=seed(controlled_library)
    assert m.board.interrupt_setup.read(GATE,2)==1
    assert m.board.interrupt_setup.mailbox_owner is not None
    assert not demand.owns_site(m,GATE)
    before=protected(m)
    with pytest.raises(Trap):demand.write(m,GATE,2,0)
    assert protected(m)==before
    with pytest.raises(Trap):m.board.read(GATE,4)
    assert protected(m)==before
