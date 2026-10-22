"""Ignored original six-store cleanup fragment; controlled callback, not boot.

Aux29, configuration/reset and activation execute first. The separately staged
timeout callback frame is probe033's observed ancestry, entered at B45576 after
module lookup/release. Original no-first-byte predicate, nested cleanup helpers,
shadows, six MMIO stores and delays execute. Stop at B4541C before timer-state
and cancellation dependencies; this fixture does not publish status7 or a UI.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_activation import enter as enter_activation,DONE as ACTIVATED
from test_ot756_card_channel_config import stop,protected,C300,C310,C31C,CLOCK8,STACK,SIZE
from test_ot756_card_channel_pulse import fields


BASE,C30C=0x06000800,0x0600C30C
CALLBACK_SP,Q,R=STACK+SIZE-0xB0,STACK+SIZE-0xD0,STACK+SIZE-0xE0
DONE=0x03B4541C
FRAME={0xC:0x03B7C835,0x14:0x1B251,0x2C:0x1B37B,0x44:0x03B5D6B5,0x4C:0x03B3D7E3}
BUS=((0x03BB9612,BASE,1),(0x03BB962E,C30C,0),(0x03BB95A4,BASE,1),
     (0x03BB95DC,C300,0),(0x03BB95EE,C30C,0),(0x03BB95F4,BASE,1))
FINAL={C300:0xA350,C30C:0xA200,C310:0x3000,C31C:0x031F,CLOCK8:0x8000}


def enter(m):
    enter_activation(m);stop(m,ACTIVATED)
    assert m.board.card_channel_config.configuration[C300]==0xA34B
    # Both shadow values are genuine prior initializer/activation outputs.
    assert m.read(0x56DC,4)==bytes.fromhex('4ba300a0')
    assert m.read(0x0316414C,1)==b'\0' and m.read(0x58D3,1)==b'\0'
    m.write(CALLBACK_SP,b'\xA5'*0x50)
    for offset,value in FRAME.items():m.w32(CALLBACK_SP+offset,value)
    for register,value in ((4,0x03164367),(5,0x03B83D84),(7,0x1A0E),(10,STACK),(13,CALLBACK_SP)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03B45577);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def test_original_timeout_predicate_cleanup_stores_delays_and_return_preserve_independent_owners(controlled_library):
    m=enter(controlled_library);aux=fields(m.board.aux_serial_config)
    board=deepcopy(m.board.configuration);irq=deepcopy(m.board.interrupts.snapshot())
    power=fields(m.board.power);seen=[];delays=[];sites={pc:(address,gate) for pc,address,gate in BUS}
    def record(uc,pc,width,data):
        if pc in sites:
            address,gate=sites[pc]
            seen.append((pc,address,m.cpu.reg(0)&0xFFFF,m.board.interrupts.depth))
        if pc in (0x03BB9618,0x03BB957A,0x03BB95AA,0x03BB95FA):delays.append((pc,m.cpu.reg(0)))
    hook=m.uc.hook_add(UC_HOOK_CODE,record)
    try:stop(m,DONE)
    finally:m.uc.hook_del(hook)
    assert [(pc,address,gate) for pc,address,_,gate in seen]==list(BUS)
    assert [value for _,_,value,_ in seen]==[0x200,0xA400,0x200,0xA350,0xA200,0x100]
    assert delays==[(0x03BB9618,64),(0x03BB957A,200),(0x03BB95AA,64),(0x03BB95FA,64)]
    assert m.board.card_channel_config.configuration==FINAL
    # Cleanup deliberately retains hardware A350 while native logical shadow is A250.
    assert m.read(0x56DC,4)==bytes.fromhex('50a200a0')
    assert (m.cpu.reg(13),m.cpu.reg(4),m.cpu.reg(5))==(Q+0x10,0x58D3,1)
    assert fields(m.board.aux_serial_config)==aux and m.board.configuration==board
    assert m.board.interrupts.snapshot()==irq and m.board.interrupts.causes==0
    after=fields(m.board.power)
    assert after.pop('elapsed_ticks')>power.pop('elapsed_ticks')
    assert after.pop('epochs')>power.pop('epochs') and after==power


@pytest.mark.parametrize('boundary',(0x03BB9612,0x03BB9630,0x03BB95DE,0x03BB95F6))
def test_native_cleanup_pulse_and_bank_store_archives_continue_returned_replacement(controlled_library,tmp_path,boundary):
    m=enter(controlled_library);stop(m,boundary)
    assert m.cpu.reg(13)==(Q if boundary in (0x03BB9612,0x03BB9630) else R)
    assert m.board.interrupts.depth==(1 if boundary in (0x03BB9612,0x03BB95F6) else 0)
    if boundary==0x03BB9630:assert m.board.card_channel_config.configuration[C30C]==0xA400
    if boundary==0x03BB95DE:
        assert m.board.card_channel_config.configuration[C300]==0xA350
        assert m.read(0x56DC,2)==b'\x4B\xA3'  # Native shadow update is still ahead.
    before=protected(m);path=tmp_path/f'CONTROLLED-card-cleanup-{boundary:x}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    aux=fields(restored.board.aux_serial_config)
    stop(restored,DONE)
    assert restored.board.card_channel_config.configuration==FINAL
    assert restored.board.interrupts.depth==0 and restored.board.interrupts.causes==0
    assert fields(restored.board.aux_serial_config)==aux and protected(m)==before


@pytest.mark.parametrize('changed',('first-caller','first-gate','c30c-source'))
def test_cleanup_register_and_power_values_ignore_obsolete_outer_catalog(controlled_library,changed):
    m=enter(controlled_library)
    if changed=='c30c-source':
        stop(m,0x03BB962E);address=C30C;value=(m.cpu.reg(0)^1)&0xFFFF
    else:
        stop(m,0x03BB9612);address=BASE;value=0x200
        if changed=='first-caller':m.w32(Q+0xC,0x03B45419)
        else:m.board.interrupts.depth=0
    before=protected(m)
    m.board.write(address,2,value)
    after=protected(m)
    assert after[:4]+after[5:]==before[:4]+before[5:]
    if address==C30C:assert m.board.card_channel_config.configuration[C30C]==value
    else:assert m.board.card_channel_transport.powered
