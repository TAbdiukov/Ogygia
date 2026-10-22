"""Ignored native pin-mode RMW fragment; no card-detect or No-SIM claim.

Genuine Aux29 retires first. The manager's copied channel/status and probe037
callback ancestry are explicit controlled prerequisites. Original B43318 loads
channel0, sets argument1 and calls B44B44; native read/mask/shift/store/BX runs.
Stop at B43324 before the copied-status branch and manager notification.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_aux_serial_config import seed as seed_aux
from test_ot756_card_channel_pulse import architecture,fields
from test_ot756_flash_execute import until


PIN,READ,WRITE,RETURN=0x0600081C,0x03B44B4A,0x03B44B66,0x03B43324
STACK,SIZE=0x0314BC28,0x640
S,RECORD=STACK+SIZE-0xC0,0x03164070
FRAME={0x1C:0x03B7C835,0x24:0x1B251,0x3C:0x1B37B,0x54:0x03B5D6B5,0x5C:0x03B3D7E3}


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),m.read(RECORD+0x10,2),
        fields(m.board.aux_serial_config),fields(m.board.card_channel_config),
        fields(m.board.power),deepcopy(m.board.configuration),
        deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,
        m.board.timers.epochs,m.device_transaction,deepcopy(m.pending))


def stop(m,pc):until(m,pc,budget=20,quantum=1000)


def enter(m):
    seed_aux(m);until(m,0x03B3D768,budget=500,quantum=20)
    assert m.board.aux_serial_config.step==29 and m.board.aux_serial_config.owner is None
    assert m.board.aux_serial_config.configuration[PIN]==8 and m.board.interrupts.depth==0
    m.write(S,b'\xA5'*0x60)
    for offset,value in FRAME.items():m.w32(S+offset,value)
    m.write(RECORD+0x10,b'\0\x07')  # Copied native channel0/status7 input, not a SIM-ready flag.
    for register,value in ((0,0xBAD00000),(1,0xBAD00001),(2,0xBAD00002),(3,0xBAD00003),
            (4,0),(5,RECORD),(6,0x03163E14),(7,0x03164094),(10,STACK),(13,S)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03B43319);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def test_original_manager_fragment_reads_stored8_and_sets_only_config_bit3(controlled_library):
    m=enter(controlled_library);aux=fields(m.board.aux_serial_config)
    bank=fields(m.board.card_channel_config);board=deepcopy(m.board.configuration)
    irq=deepcopy(m.board.interrupts.snapshot());power=fields(m.board.power)
    stop(m,READ);assert (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(0,1,0x06000800)
    stop(m,0x03B44B4C);assert m.cpu.reg(0)==8
    stop(m,RETURN)
    assert tuple(m.cpu.reg(r) for r in (0,1,2,3,13,14))==(8,8,0x06000800,0xFFFFFFF7,S,0x03B43325)
    assert fields(m.board.aux_serial_config)==aux and fields(m.board.card_channel_config)==bank
    assert m.board.configuration=={**board,PIN:8} and m.board.interrupts.snapshot()==irq
    after=fields(m.board.power)
    assert after.pop('elapsed_ticks')>power.pop('elapsed_ticks')
    assert after.pop('epochs')>power.pop('epochs') and after==power


@pytest.mark.parametrize('boundary',(READ,0x03B44B4C,WRITE,0x03B44B68))
def test_native_pin_read_and_store_archives_continue_returned_replacement(controlled_library,tmp_path,boundary):
    m=enter(controlled_library);stop(m,boundary)
    before=protected(m);path=tmp_path/f'CONTROLLED-card-pin-mode-{boundary:x}.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    aux=fields(restored.board.aux_serial_config);bank=fields(restored.board.card_channel_config)
    stop(restored,RETURN)
    assert restored.cpu.reg(0)==8 and restored.cpu.reg(13)==S
    assert restored.board.interrupts.depth==0
    assert fields(restored.board.aux_serial_config)==aux and fields(restored.board.card_channel_config)==bank
    assert protected(m)==before


@pytest.mark.parametrize('changed',('argument','code','frame'))
def test_stored_pin_read_ignores_obsolete_caller_arguments_code_and_frame(controlled_library,changed):
    m=enter(controlled_library);stop(m,READ)
    if changed=='argument':m.cpu.set_reg(1,0)
    elif changed=='code':m.write(0x03B44B4C,b'\0\0')
    else:m.w32(S+0x1C,0x03B7C831)
    before=protected(m)
    assert m.board.read(PIN,2)==8
    assert protected(m)==before


def test_pin_configuration_does_not_read_copied_status_upstream_or_uninitialized_fields(controlled_library,monkeypatch):
    m=enter(controlled_library);stop(m,READ)
    m.write(RECORD+0x11,b'\xA5')  # Deliberately changed future status; no native continuation afterward.
    before=protected(m);read=m.read;u32=m.u32
    def checked(a,n):
        assert (a,n)==(RECORD+0x10,1) or not (a<RECORD+0x1C and RECORD<a+n)
        return read(a,n)
    def checked_word(a):
        assert not (a<RECORD+0x1C and RECORD<a+4)
        return u32(a)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked);patch.setattr(m,'u32',checked_word)
        assert m.board.read(PIN,2)==8
    assert protected(m)==before


@pytest.mark.parametrize('changed',('width','typed-value','lease'))
def test_pin_storage_rejects_actual_unsafe_access_before_effect(controlled_library,changed):
    m=enter(controlled_library);stop(m,READ)
    if changed=='lease':m.device_transaction=(m.flash,PIN,PIN+2)
    before=protected(m)
    with pytest.raises(Trap):m.board.write(PIN,1 if changed=='width' else 2,True if changed=='typed-value' else 8)
    assert protected(m)==before
