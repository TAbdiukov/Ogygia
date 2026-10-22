"""Controlled native channel-zero pulse; no reset/card-presence or boot claim.

Original29-step auxiliary configuration is retired first. The later parent
entry/task context is controlled, and original B46226/BB9518 constructs both
PUSH frames, gates, writes0200, delays, releases and POPs. No API return or
peripheral response is substituted. Following C300 configuration is not run.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_aux_serial_config import seed as seed_aux,TCB,S as OLD_AUX_SP
from test_ot756_flash_execute import until


BASE,WRITE,POST,RETURN=0x06000800,0x03BB9524,0x03BB9526,0x03B46236
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
S=STACK+SIZE-0xF8


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def fields(obj):return deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware')})


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),fields(m.board.power),
        fields(m.board.aux_serial_config),deepcopy(m.board.configuration),
        deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,
        m.board.timers.epochs,m.board.timers.counter,m.device_transaction,deepcopy(m.pending))


def enter(m):
    seed_aux(m)
    until(m,0x03B3D768,budget=500,quantum=20)
    assert m.board.aux_serial_config.step==29 and m.board.aux_serial_config.owner is None
    assert m.board.interrupts.depth==0 and m.board.power.phase=='idle'
    m.write(S,b'\xA5'*0x18)
    # Synthetic parent-entry prerequisites. Both sparse saved returns and
    # saved channel0 are then constructed by the two original PUSHes.
    for register,value in ((0,0),(3,0xA5A5A5A5),(4,0xBAD00004),(5,0xBAD00005),
            (6,0xBAD00006),(7,0x1A00),(10,STACK),(13,S+0x18),(14,0x03B453CD)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03B46227);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def at_store(m):
    enter(m);until(m,WRITE,budget=20,quantum=1000)
    assert m.cpu.reg(13)==S and m.board.interrupts.depth==1
    assert (m.u32(S),m.u32(S+4),m.u32(S+0x14))==(0,0x03B46237,0x03B453CD)
    return m


def test_original_parent_and_pulse_delay_release_pop_preserve_independent_owners(controlled_library):
    m=enter(controlled_library)
    old_aux=fields(m.board.aux_serial_config);old_power=fields(m.board.power)
    old_config=deepcopy(m.board.configuration);old_irq=deepcopy(m.board.interrupts.snapshot())
    ticks,epoch=m.board.timers.elapsed_ticks,m.board.timers.epochs
    until(m,RETURN,budget=20,quantum=1000)
    assert (m.cpu.reg(13),m.cpu.reg(0),m.cpu.reg(4))==(S+8,0,0)
    assert m.board.interrupts.snapshot()==old_irq and m.board.interrupts.depth==0
    assert fields(m.board.aux_serial_config)==old_aux and m.board.configuration==old_config
    power=fields(m.board.power)
    assert power.pop('elapsed_ticks')>old_power.pop('elapsed_ticks')
    assert power.pop('epochs')>old_power.pop('epochs') and power==old_power
    assert m.board.timers.elapsed_ticks>ticks and m.board.timers.epochs>epoch
    assert any(row['address']==0x03BB9BEE for row in m.recent_instructions) or m.cpu.reg(14)==0x03BB9C01
    assert m.board.interrupts.causes==0 and m.board.power.phase=='idle'


@pytest.mark.parametrize('boundary',(WRITE,POST))
def test_actual_native_pre_post_store_archive_returns_replacement_and_continues(controlled_library,tmp_path,boundary):
    m=enter(controlled_library);until(m,boundary,budget=20,quantum=1000)
    assert m.cpu.reg(13)==S and m.board.interrupts.depth==1
    before=protected(m);path=tmp_path/f'CONTROLLED-card-pulse-{boundary:x}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    aux=fields(restored.board.aux_serial_config);config=deepcopy(restored.board.configuration)
    until(restored,RETURN,budget=20,quantum=1000)
    assert restored.cpu.reg(13)==S+8 and restored.board.interrupts.depth==0
    assert fields(restored.board.aux_serial_config)==aux and restored.board.configuration==config
    assert restored.board.power.phase=='idle' and restored.board.power.pending is None
    assert restored.board.interrupts.causes==0 and protected(m)==before


def test_direct_pulse_observation_changes_no_guest_power_configuration_or_clock(controlled_library):
    m=at_store(controlled_library);before=protected(m)
    m.board.write(BASE,2,0x200)
    assert protected(m)==before


@pytest.mark.parametrize('width,value',((1,0x200),(2,0x201)))
def test_exact_halfword_and_command_reject_without_effects(controlled_library,width,value):
    m=at_store(controlled_library);before=protected(m)
    with pytest.raises(Trap):m.board.write(BASE,width,value)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('power','aux','lease','pending'))
def test_pulse_requires_current_native_owner_before_any_effect(controlled_library,changed):
    m=at_store(controlled_library)
    if changed=='code':m.write(0x03BB9518,b'\0\0')
    elif changed=='profile':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='caller':m.cpu.set_reg(14,0x03B46241)
    elif changed=='gate':m.board.interrupts.depth=0
    elif changed=='power':m.board.power.phase='preparing'  # Deliberately invalid competing-owner input.
    elif changed=='aux':m.board.aux_serial_config.step=28
    elif changed=='lease':m.device_transaction=(m.board,BASE,BASE+4)
    else:m.pending=('stop','UNRELATED_PENDING')
    before=protected(m)
    with pytest.raises(Trap):m.board.write(BASE,2,0x200)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('code','profile','caller','gate'))
def test_ordinary_card_power_pulse_does_not_use_caller_or_task_catalog(controlled_library,changed):
    m=at_store(controlled_library)
    if changed=='code':m.write(0x03BB9518,b'\0\0')
    elif changed=='profile':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='caller':m.cpu.set_reg(14,0x03B46241)
    else:m.board.interrupts.depth=0
    before=protected(m)
    m.board.write(BASE,2,0x200)
    assert protected(m)==before
    t=m.board.card_channel_transport
    assert t.powered and t.pending is None and t.event is None and t.card.resets==0


def test_completed_auxiliary_frame_is_not_reopened_by_new_pulse(controlled_library,monkeypatch):
    m=at_store(controlled_library);m.write(OLD_AUX_SP,b'\x5A'*(STACK+SIZE-OLD_AUX_SP))
    before=protected(m);read=m.read;u32=m.u32
    def checked(address,count):
        assert not (address<STACK+SIZE and OLD_AUX_SP<address+count)
        return read(address,count)
    def checked_word(address):
        assert not OLD_AUX_SP<=address<STACK+SIZE
        return u32(address)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked);patch.setattr(m,'u32',checked_word)
        m.board.write(BASE,2,0x200)
    assert protected(m)==before
