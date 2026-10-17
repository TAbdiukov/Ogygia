"""Controlled negative transport; task/caller/descriptor prerequisites synthetic.

The original query wrappers, copied receiver, error poll, TX discard, cleanup
and negative wrapper returns execute. There is no successful reply or SIM proof.
"""
from copy import deepcopy
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from ot756 import serial_rx_error as error_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_serial_rx_error import e0  # noqa:F401
from test_ot756_serial_f0_error import f0  # noqa:F401
from test_ot756_serial_ea_error import ea,cleanup  # noqa:F401
from test_ot756_queued_query import queued_query,queued_transmit,arrange_queued  # noqa:F401
from test_ot756_flash_execute import until

BASE,STACK,SIZE,ENTRY=0x06009800,0x0314C524,0x3E8,0x03B476DD
FIRST_SP=STACK+SIZE-0xC0


def architecture(m):return export_context(m.cpu.save(),m.cpu)
def component(m):return m.board.serial.receive_error


def prefix(m):
    """Retire real endpoint protocols for the existing14+2 synthetic fixtures."""
    cleanup(m)
    queued_transmit(m,sp=0x0314D000,control=0)
    arrange_queued(m,sp=0x0314D000,caller=0x03B4011D)
    cleanup(m)
    assert component(m).cleanup_count==16
    return m


def enter(m,ordinal=0):
    sp=FIRST_SP+ordinal*0x10
    for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40)):m.w32(address,value)
    # Native handle publication/idle descriptor are synthetic prerequisites;
    # preceding manual cleanup helpers do not execute these native stores.
    m.w32(0x0315F4E0,1);m.w32(0x03168314+0x20,0)
    m.w32(0x2D30,0x1EFC);m.w32(0x2D34,1)
    m.write(0x1EFC,bytes(0x40));m.w32(0x1EFC+0x18,STACK);m.w32(0x1EFC+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    returns=((0x5C,0x03B4A251),(0x6C,0x03B47757),(0xB4,0x03B80EF3)) if not ordinal else (
             (0x5C,0x03B47757),(0xA4,0x03B80EF3))
    for offset,value in returns:m.w32(sp+offset,value)
    # Original wrapper PUSH and copied receiver build all the inner words.
    for r,v in ((0,sp+0x50),(4,0x03167FE6),(7,0),(10,STACK),
                (13,sp+0x50),(14,0x03B499F7 if not ordinal else 0x03B4A261)):
        m.cpu.set_reg(r,v)
    m.board.interrupts.depth=0
    m.cpu.branch((0x03B4A8EE if not ordinal else 0x03B4A822)|1)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return sp


def finish(m,ordinal):
    until(m,0x03B4A90A if not ordinal else 0x03B4A83A,budget=100,quantum=1000)
    assert m.cpu.reg(0)==0 and component(m).phase=='idle'
    assert not component(m).rx_tokens and component(m).cleanup_count==17+ordinal
    m.board.serial.validate_state()


def test_two_original_error_wrappers_leave_outputs_and_no_payload(queued_query,monkeypatch):
    m=prefix(queued_query);sp=enter(m);read=m.read
    def first_bounded(address,size):
        assert not (address<sp+0x42 and sp+0x41<address+size),'opaque reply scratch is not an input'
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',first_bounded);finish(m,0)
    assert m.read(sp+0x50,1)==b'\0'  # Original first wrapper initialized it.
    sp=enter(m,1);read=m.read
    def bounded(address,size):
        assert not (address<sp+0x51 and sp+0x50<address+size),'uninitialized second result is not an input'
        assert not (address<sp+0x42 and sp+0x41<address+size),'opaque reply scratch is not an input'
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded);finish(m,1)
    assert m.read(sp+0x50,1)==b'\xA5'
    assert [h['tail_index'] for h in list(component(m).queued_history)[-2:]]==[0,1]
    # A third replay is rejected; the finite counters are never reset.
    enter(m,0);until(m,0x1632A,quantum=1000)
    with pytest.raises(Trap):m.board.serial.write(BASE,2,0)


@pytest.mark.parametrize('ordinal',(0,1))
def test_actual_receiver_error_archive_resumes_on_replacement(queued_query,tmp_path,ordinal):
    m=prefix(queued_query)
    if ordinal:enter(m);finish(m,0)
    enter(m,ordinal);until(m,0x16394,quantum=1000)
    assert component(m).phase=='error'
    old=m;before=architecture(old),deepcopy(old.board.serial.summary())
    path=tmp_path/'CONTROLLED-negative-query.state';save_state(old,path);m=load_state(old,path)
    assert m is not old and (architecture(m),m.board.serial.summary())==before
    finish(m,ordinal)
    assert (architecture(old),old.board.serial.summary())==before


@pytest.mark.parametrize('changed',('caller','task','request'))
def test_new_tail_scope_rejects_before_endpoint_mutation(queued_query,changed):
    m=prefix(queued_query);sp=enter(m);until(m,0x1632A,quantum=1000)
    if changed=='caller':m.w32(sp+0x5C,0x03B4A253)
    elif changed=='task':m.w32(0x1EFC+0x1C,SIZE+4)
    else:m.write(sp+0x40,b'\xF0')
    before=architecture(m),deepcopy(m.board.serial.summary()),m.read(STACK,SIZE)
    with pytest.raises(Trap):m.board.serial.write(BASE,2,0)
    assert (architecture(m),m.board.serial.summary(),m.read(STACK,SIZE))==before


def test_retired_tail_validation_is_scalar_and_typed(queued_query,monkeypatch):
    m=prefix(queued_query);enter(m);finish(m,0);enter(m,1);finish(m,1)
    read=m.read
    def bounded(address,size):
        assert not (address<STACK+SIZE and STACK<address+size),'retired task stack must not reopen'
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded);component(m).validate_state()
    component(m).queued_history[-1]['tail_index']=True
    with pytest.raises(ValueError):component(m).validate_state()


def test_old_v6_policy_rejects_before_replacement_construction(queued_query,tmp_path,monkeypatch):
    m=prefix(queued_query);path=tmp_path/'old-v6.state'
    with monkeypatch.context() as patch:
        patch.setattr(error_module,'POLICY','ot756-finite-startup-and-owned-native-query-error-v6')
        save_state(m,path)
    before=architecture(m),deepcopy(m.board.serial.summary())
    def forbidden(*args,**kwargs):pytest.fail('v6 reached replacement construction')
    monkeypatch.setattr(state_module,'construct',forbidden)
    with pytest.raises(ValueError):load_state(m,path)
    assert (architecture(m),m.board.serial.summary())==before
