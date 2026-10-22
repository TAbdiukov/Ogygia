"""Ignored original activation fragment; synthetic callback ancestry, not boot.

Genuine Aux29 and original configuration/reset retire first. B454F0 is the
fragment entry after the caller's module lookup/release, whose result is not
emulated here. The original channel load/BL/shadow mask/store/hardware STRH/BX
execute. Stop at B454F8 before the native timer allocation and state transition.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_config import enter as enter_config,stop,protected,C300,STACK,SIZE,RETURN
from test_ot756_card_channel_pulse import fields


S,WRITE,POST,DONE=STACK+SIZE-0xB8,0x03BB9514,0x03BB9516,0x03B454F8
FRAME={0x14:0x03B7C835,0x1C:0x0001B251,0x34:0x0001B37B,
       0x4C:0x03B5D6B5,0x54:0x03B3D7E3}


def enter(m):
    enter_config(m);stop(m,RETURN)
    assert m.board.card_channel_config.configuration[C300]==0xA343
    assert m.read(0x56DC,2)==b'\x43\xA3' and m.board.interrupts.depth==0
    assert m.read(0x58D3,1)==b'\0'  # Explicit channel0 prerequisite; never a presence flag.
    m.write(S,b'\xA5'*0x58)
    for offset,value in FRAME.items():m.w32(S+offset,value)
    for register,value in ((4,0x03164367),(5,0x03B83D84),(7,0x1A0E),(10,STACK),(13,S)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03B454F1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def test_original_activation_fragment_sets_only_bit3_and_preserves_old_snapshot(controlled_library):
    m=enter(controlled_library);aux=fields(m.board.aux_serial_config)
    bank=deepcopy(m.board.card_channel_config.configuration)
    old_irq=deepcopy(m.board.interrupts.snapshot());old_config=deepcopy(m.board.configuration)
    stop(m,DONE)
    assert m.cpu.reg(13)==S and m.cpu.reg(14)==0x03B454F9
    assert m.read(0x56DC,2)==b'\x4B\xA3'
    bank[C300]=0xA34B
    assert m.board.card_channel_config.configuration==bank
    assert fields(m.board.aux_serial_config)==aux and m.board.configuration==old_config
    assert m.board.interrupts.snapshot()==old_irq and m.board.interrupts.causes==0


@pytest.mark.parametrize('boundary',(WRITE,POST))
def test_actual_activation_store_archives_continue_returned_replacement(controlled_library,tmp_path,boundary):
    m=enter(controlled_library);stop(m,boundary)
    # The native RAM shadow store at9510 precedes both archive boundaries.
    assert m.read(0x56DC,2)==b'\x4B\xA3' and m.cpu.reg(13)==S
    assert m.board.card_channel_config.configuration[C300]==(0xA343 if boundary==WRITE else 0xA34B)
    before=protected(m);path=tmp_path/f'CONTROLLED-card-activation-{boundary:x}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    aux=fields(restored.board.aux_serial_config)
    stop(restored,DONE)
    assert restored.board.card_channel_config.configuration[C300]==0xA34B
    assert restored.read(0x56DC,2)==b'\x4B\xA3'
    assert fields(restored.board.aux_serial_config)==aux and restored.board.interrupts.depth==0
    assert protected(m)==before


@pytest.mark.parametrize('changed',('caller','gate'))
def test_activation_stored_value_is_available_without_callback_catalog(controlled_library,changed):
    m=enter(controlled_library);stop(m,WRITE)
    if changed=='caller':m.w32(S+0x14,0x03B7C831)
    else:m.board.interrupts.depth=1
    before=protected(m)
    value=m.cpu.reg(0)&0xFFFF
    m.board.write(C300,2,value)
    after=protected(m)
    assert after[:4]+after[5:]==before[:4]+before[5:]
    assert m.board.card_channel_config.configuration[C300]==value
