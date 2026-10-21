"""Original task1007 parameter caller under declared outer mode/task inputs.

The retained fixture accepts the original initializer's nine MMIO protocols.
Original B27DBE follows its already-active branch and B2BD40 executes all four
loads/stores. The test stops before unrelated B27D1E packet construction; it
does not establish boot, a waveform, a peripheral transfer or a GUI result.
"""
from copy import deepcopy

import pytest

from ot756 import channel_parameters as p
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel,rmw  # noqa:F401
from test_ot756_external_link import architecture,start,until

S,END,STATE=0x0314C118,p.STACK+p.SIZE,0x031639A8
RETURN=0x03B27E1C


def old_record(m):
    return deepcopy({k:v for k,v in vars(m.board.channel_config).items() if k not in ('machine','firmware')})


def protected(m):
    return (architecture(m),deepcopy(m.board.configuration),old_record(m),
        m.read(p.STACK,p.SIZE),m.read(STATE,0x50),deepcopy(m.board.interrupts.snapshot()),
        m.board.requested_clock_mask,m.flash.snapshot(),m.device_transaction,m.pending)


def enter(m,s=S,boundary=p.READ_CC,*,initialized=False):
    if not initialized:
        for i in range(9):rmw(m,i)
        assert m.board.channel_config.step==9
        for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40)):m.w32(address,value)
        m.w32(0x2D30,p.TCB);m.write(0x2D35,b'\0')
        m.write(p.TCB,bytes(0x40));m.w32(p.TCB+0x18,p.STACK);m.w32(p.TCB+0x1C,p.SIZE)
        m.write(p.STACK,b'\xA5'*p.SIZE);m.w32(p.STACK,p.ENTRY);m.w32(END-12,0x03B80EF3)
        # Declared outer mode fields select the original already-active branch
        # and already-matching flag helper, avoiding unrelated hardware calls.
        m.w32(STATE+4,0);m.write(STATE+0x2B,b'\1');m.write(STATE+0x2E,b'\1')
    start(m,0x03B27DBE,((0,4),(10,p.STACK)))
    m.cpu.set_reg(13,s+0x28);m.cpu.set_reg(14,0x03B27F39)
    until(m,boundary,budget=30,quantum=100)
    assert m.cpu.reg(13)==s
    assert (m.u32(s),m.u32(s+12),m.u32(s+0x24))==(4,p.LR,0x03B27F39)
    return m


def finish(m,s=S):
    until(m,RETURN,budget=20,quantum=100)
    assert m.cpu.reg(0)==1 and m.cpu.reg(13)==s+0x10
    assert m.board.configuration[p.CC]==0 and m.board.configuration[p.C8]==0x6000
    m.board.validate_state();m.board.channel_config.validate_state()


@pytest.mark.parametrize('s',(S,END-0x100))
def test_original_parameter_pair_and_repeated_stored_read_preserve_retired_initializer(channel,s):
    m=enter(channel,s);retired=old_record(m)
    assert not p.REGISTERS&set(m.board.configuration)
    finish(m,s)
    assert old_record(m)==retired
    # The same original caller now reads the values its prior stores retained.
    enter(m,s,boundary=p.READ_C8,initialized=True)
    before=protected(m);assert m.board.read(p.C8,2)==0x6000 and protected(m)==before
    finish(m,s);assert old_record(m)==retired


@pytest.mark.parametrize('boundary',(p.READ_CC,p.WRITE_CC+2,p.READ_C8,p.WRITE_C8+2))
def test_actual_parameter_load_store_boundaries_restore_returned_replacement(channel,tmp_path,boundary):
    m=enter(channel,boundary=boundary);retired=old_record(m)
    if boundary==p.READ_CC:assert not p.REGISTERS&set(m.board.configuration)
    elif boundary!=p.WRITE_C8+2:assert p.REGISTERS&set(m.board.configuration)=={p.CC}
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-CC-C8-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    finish(m);assert old_record(m)==retired and protected(old)==before


@pytest.mark.parametrize('changed',('width','caller','code','task','clock','gate','lease','operand'))
def test_parameter_access_rejects_unknown_owner_before_any_backing_change(channel,changed):
    write=changed in ('lease','operand')
    m=enter(channel,boundary=p.WRITE_CC if write else p.READ_CC)
    if changed=='caller':m.w32(S+0x24,0x03B27F3B)
    elif changed=='code':m.write(0x03B27E10,b'\0\0')
    elif changed=='task':m.w32(p.TCB+0x1C,p.SIZE+4)
    elif changed=='clock':m.board.requested_clock_mask&=~0x200
    elif changed=='gate':m.board.interrupts.depth=1
    elif changed=='lease':m.device_transaction=(object(),p.CC,p.CC+2)
    elif changed=='operand':m.cpu.set_reg(2,1)
    before=protected(m)
    with pytest.raises(Trap):
        if write:m.board.write(p.CC,2,0)
        else:m.board.read(p.CC,4 if changed=='width' else 2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('missing-CC','boolean-CC','wrong-C8'))
def test_parameter_saved_prefix_rejects_impossible_keys_and_values(channel,changed):
    m=enter(channel);finish(m)
    if changed=='missing-CC':del m.board.configuration[p.CC]
    elif changed=='boolean-CC':m.board.configuration[p.CC]=False
    else:m.board.configuration[p.C8]=0x2000
    before=protected(m)
    with pytest.raises(ValueError):m.board.validate_state()
    assert protected(m)==before


def test_C8_store_rechecks_the_consumed_old_backing_without_new_receipt_fields(channel):
    m=enter(channel);finish(m)
    enter(m,boundary=p.WRITE_C8,initialized=True)
    assert m.cpu.reg(2)==0x4000
    del m.board.configuration[p.C8]  # A legal earlier prefix, but not the loaded old value.
    before=protected(m)
    with pytest.raises(Trap,match='source operands'):m.board.write(p.C8,2,0x6000)
    assert protected(m)==before


def test_parameter_guard_ignores_expired_initializer_and_saved_opaque_registers(channel,monkeypatch):
    m=enter(channel);original=m.read;before=protected(m)
    def read(address,n):
        assert not (0x2A34<=address<0x2A44)
        if S<=address<END:assert (address,n) in ((S,4),(S+12,4),(S+0x24,4),(END-12,4))
        return original(address,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        assert m.board.read(p.CC,2)==0
    assert protected(m)==before
