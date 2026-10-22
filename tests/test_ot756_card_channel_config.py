"""Ignored controlled native config/reset; no card, ATR, IRQ or boot claim.

Aux29 is genuinely retired by original instructions. The later parent-entry
ancestry and the captured fifteen-byte native configuration input are explicit
fixture prerequisites. Original B46226/BB98D4/BB948C computes every shadow,
hardware store and CLOCK8 read/mask/store; no peripheral result is substituted.
"""
from copy import deepcopy
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_pulse import enter as enter_pulse,architecture,fields
from test_ot756_aux_serial_config import TCB
from test_ot756_flash_execute import until


STACK,SIZE=0x0314BC28,0x640
C300,C30C,C310,C31C,CLOCK8=0x0600C300,0x0600C30C,0x0600C310,0x0600C31C,0x06000008
CONFIG_SP,RESET_SP=STACK+SIZE-0x104,STACK+SIZE-0x100
INPUT,RETURN=0x0315F581,0x03B46246
# Actual031 initialized input; this is not an ATR, identity or card-present flag.
CONFIG_INPUT=bytes.fromhex('000101010100010100000000000000')
# Independent original-instruction decode: PC, register address, source GPR.
BUS=((0x03BB9A26,C300,2),(0x03BB9A2E,C310,0),(0x03BB9A38,C31C,0),
     (0x03BB949E,C300,0),(0x03BB94A4,C300,0),(0x03BB94AE,C300,0),
     (0x03BB94C4,C300,0),(0x03BB94D8,C300,0),(0x03BB94DE,CLOCK8,None),
     (0x03BB94E2,CLOCK8,0),(0x03BB94FC,C31C,0))
FINAL={C300:0xA343,C30C:0xA000,C310:0x3000,C31C:0x031F,CLOCK8:0x8000}


def enter(m):
    enter_pulse(m)
    assert m.board.card_channel_config.initialized is False
    assert m.board.card_channel_config.configuration=={}
    # Native input only. Aux29's original shadow words are left unchanged.
    m.write(INPUT,CONFIG_INPUT)
    return m


def stop(m,pc):until(m,pc,budget=40,quantum=1000)


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),m.read(0x56D8,0x1A),m.read(INPUT,15),
        fields(m.board.card_channel_config),fields(m.board.aux_serial_config),
        fields(m.board.power),deepcopy(m.board.configuration),
        deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,
        m.board.timers.epochs,m.board.timers.counter,m.device_transaction,deepcopy(m.pending))


def test_original_parent_computes_all_config_reset_stores_and_live_clock_readback(controlled_library):
    m=enter(controlled_library);aux=fields(m.board.aux_serial_config)
    old_board=deepcopy(m.board.configuration);old_irq=deepcopy(m.board.interrupts.snapshot())
    power=fields(m.board.power);observed=[];readback=[]
    sites={pc:(address,source) for pc,address,source in BUS}
    def record(uc,pc,width,data):
        if pc in sites:
            address,source=sites[pc]
            observed.append((pc,address,m.board.card_channel_config.configuration[address]
                if source is None else m.cpu.reg(source)&0xFFFF))
        if pc==0x03BB94E0:readback.append(m.cpu.reg(0))
    hook=m.uc.hook_add(UC_HOOK_CODE,record)
    try:stop(m,RETURN)
    finally:m.uc.hook_del(hook)
    assert [(pc,address) for pc,address,_ in observed]==[(pc,address) for pc,address,_ in BUS]
    assert [value for _,_,value in observed]==[
        0xA352,0x3000,0x031F,0xA350,0xA350,0xA340,0xA3C0,0xA343,0x8000,0x8000,0x031F]
    assert readback==[0x8000] and m.board.card_channel_config.configuration==FINAL
    assert m.board.card_channel_config.initialized is True
    assert m.read(0x56D8,6)==bytes.fromhex('1f03003043a3')
    assert fields(m.board.aux_serial_config)==aux and m.board.configuration==old_board
    assert m.board.interrupts.snapshot()==old_irq and m.board.interrupts.causes==0
    assert (m.cpu.reg(13),m.cpu.reg(4),m.board.interrupts.depth)==(RESET_SP+0x10,0,0)
    after=fields(m.board.power)
    assert after.pop('elapsed_ticks')>power.pop('elapsed_ticks')
    assert after.pop('epochs')>power.pop('epochs') and after==power
    m.board.card_channel_config.validate_state();json.dumps(m.board.card_channel_config.summary())


@pytest.mark.parametrize('boundary',(0x03BB9A26,0x03BB9A28,0x03BB94E0,0x03BB94E4))
def test_native_pre_post_config_and_clock_store_archives_continue_returned_replacement(
        controlled_library,tmp_path,boundary):
    m=enter(controlled_library);stop(m,boundary)
    assert m.cpu.reg(13)==(CONFIG_SP if boundary in (0x03BB9A26,0x03BB9A28) else RESET_SP)
    assert m.board.interrupts.depth==0
    # The preceding accepted0200 pulse already seeded the authoritative bank.
    assert m.board.card_channel_config.initialized
    if boundary==0x03BB94E0:assert m.cpu.reg(0)==0x8000  # Actual native LDRH has retired.
    before=protected(m);path=tmp_path/f'CONTROLLED-card-config-{boundary:x}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    aux=fields(restored.board.aux_serial_config)
    stop(restored,RETURN)
    assert restored.board.card_channel_config.configuration==FINAL
    assert fields(restored.board.aux_serial_config)==aux
    assert restored.board.interrupts.depth==0 and restored.board.interrupts.causes==0
    assert restored.cpu.reg(13)==RESET_SP+0x10 and protected(m)==before


@pytest.mark.parametrize('changed',('width','foreign-lease'))
def test_invalid_width_or_foreign_lease_cannot_change_current_bank(controlled_library,changed):
    m=enter(controlled_library);stop(m,0x03BB9A26)
    assert m.cpu.reg(13)==CONFIG_SP and m.cpu.reg(2)==0xA352
    if changed=='foreign-lease':m.device_transaction=(m.flash,C300,C300+2)
    before=protected(m)
    with pytest.raises(Trap):m.board.write(C300,1 if changed=='width' else 2,m.cpu.reg(2))
    assert protected(m)==before


@pytest.mark.parametrize('changed',('caller','profile','source'))
def test_general_card_bank_accepts_actual_bus_value_without_outer_catalog(controlled_library,changed):
    m=enter(controlled_library);stop(m,0x03BB9A26)
    if changed=='caller':m.cpu.set_reg(14,0x03B46247)
    elif changed=='profile':m.w32(TCB+0x1C,SIZE+4)
    value=m.cpu.reg(2)^(changed=='source')
    before=protected(m)
    m.board.write(C300,2,value)
    after=protected(m)
    assert after[:4]+after[5:]==before[:4]+before[5:]
    assert m.board.card_channel_config.configuration[C300]==value
    t=m.board.card_channel_transport
    assert t.pending is None and t.event is None and t.card.resets==0


def test_retired_bank_never_reopens_old_frames_and_empty_transport_keeps_rx_strict(
        controlled_library,monkeypatch):
    m=enter(controlled_library);stop(m,RETURN)
    card=m.board.card_channel_config;aux=fields(m.board.aux_serial_config);bank=fields(card)
    # Deliberately expired task/initializer contents are not a retained bank lease.
    m.write(STACK,b'\xA5'*SIZE);m.write(TCB,b'\x5A'*0x40);m.write(INPUT,b'\xA5'*15)
    def forbidden(*args):raise AssertionError('retired bank reopened guest memory')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden);patch.setattr(m,'u32',forbidden)
        card.validate_state();json.dumps(card.summary())
    assert fields(card)==bank and fields(m.board.aux_serial_config)==aux
    # STATUS/COUNT now belong to the real byte transport. Execute an original
    # LDRH for each access so different bus reads have distinct actual entries.
    for address,value in ((0x0600C314,0x8000),(0x0600C320,0)):
        m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
        m.cpu.set_reg(5,address-0x14);m.cpu.branch(0x03B46075)
        def stop_read(uc,pc,width,data):uc.emu_stop()
        hook=m.uc.hook_add(UC_HOOK_CODE,stop_read,begin=0x03B46076,end=0x03B46076)
        try:m.cpu.run(10)
        finally:m.uc.hook_del(hook)
        assert m.cpu.reg(0)==value
    before=protected(m)
    with pytest.raises(Trap):m.board.read(0x0600C318,2)
    assert protected(m)==before
