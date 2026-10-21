"""Controlled native cold configuration; explicit task/ancestor prerequisites."""
from copy import deepcopy
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from ot756 import e000_config as config
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until


def architecture(m):return export_context(m.cpu.save(),m.cpu)


def enter(m):
    for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,0x1FBC),(0x2D34,1)):
        m.w32(address,value)
    m.write(0x1FBC,bytes(0x40));m.w32(0x1FBC+0x18,config.STACK);m.w32(0x1FBC+0x1C,config.SIZE)
    m.write(config.STACK,b'\xA5'*config.SIZE);m.w32(config.STACK,config.ENTRY)
    for offset,value in ((0xC,0x03B76F01),(0x14,0x03B3E321),(0x34,0x03B80EF3)):
        m.w32(config.SP+offset,value)
    m.w32(0x0315F460,0)  # Synthetic native clock7-not-requested precondition (BB90B8 literal).
    m.write(config.STATE,b'\xA5'*4)
    m.board.interrupts.depth=0
    for register,value in ((0,0xDEADBEEF),(4,0xA1B2C3D4),(10,config.STACK),
                           (13,config.SP+8),(14,0x03B3779F)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03BB9D19);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


@pytest.mark.parametrize('archive',(False,True))
def test_original_seven_zero_stores_and_native_state_bytes_with_replacement_archive(controlled_library,tmp_path,archive):
    m=enter(controlled_library)
    if archive:
        until(m,0x03BB9D30,quantum=1000);old=m
        before=architecture(old),deepcopy(old.board.configuration),old.read(config.STATE,4)
        path=tmp_path/'CONTROLLED-cold-e000.state';save_state(old,path);m=load_state(old,path)
        assert m is not old and (architecture(m),m.board.configuration,m.read(config.STATE,4))==before
    until(m,0x03BB9D4C,quantum=1000)
    assert {a:m.board.configuration[a] for a in config.ADDRESSES}==dict.fromkeys(config.ADDRESSES,0)
    assert m.read(config.STATE,4)==b'\0\0\0\x80'
    assert m.cpu.reg(13)==config.SP and m.cpu.reg(4)==0
    if archive:assert (architecture(old),old.board.configuration,old.read(config.STATE,4))==before
    else:
        stores=[r for r in m.board.transactions if r['operation']=='write' and r['address'] in config.ADDRESSES]
        assert [(r['pc'],r['address'],r['width'],r['value']) for r in stores]==[(pc,a,2,0) for pc,a in config.STORES.items()]


@pytest.mark.parametrize('changed',('value','width','caller','lease'))
def test_configuration_values_and_callers_are_general_but_bad_width_and_lease_fail(controlled_library, changed):
    m=enter(controlled_library);until(m,0x03BB9D2A,quantum=1000);width,value=2,0
    if changed=='value':value=1
    elif changed=='width':width=4
    elif changed=='caller':m.w32(config.SP+4,0x03B377A1)
    else:m.device_transaction=(m.board,config.BASE,config.BASE+4)
    before=architecture(m),deepcopy(m.board.configuration),m.read(config.STACK,config.SIZE),m.device_transaction
    if changed in ('width','lease'):
        with pytest.raises(Trap):config.write(m,config.BASE,width,value)
        assert (architecture(m),m.board.configuration,m.read(config.STACK,config.SIZE),m.device_transaction)==before
    else:
        config.write(m,config.BASE,width,value)
        assert m.board.configuration[config.BASE]==value
        assert (architecture(m),m.read(config.STACK,config.SIZE),m.device_transaction)==(before[0],before[2],before[3])


def test_stored_configuration_readback_does_not_advance_time_or_set_status(controlled_library):
    m=enter(controlled_library);until(m,0x03BB9D4C,quantum=1000)
    before=architecture(m),deepcopy(m.board.configuration),m.read(config.STATE,4),m.board.timers.elapsed_ticks,m.board.interrupts.snapshot()
    assert m.board.read(config.BASE,2)==0
    assert (architecture(m),m.board.configuration,m.read(config.STATE,4),m.board.timers.elapsed_ticks,m.board.interrupts.snapshot())==before
