"""Controlled task5001 allocator/header fragments; no native startup claim.

Task/outer frames, prior arena cursor and eligibility record are synthetic.
Original 1C1C4 constructs its descriptor and original allocator/getter executes.
"""
# Counter reads are caller-independent. Altered caller/task/packet metadata
# below is inspected only by the direct endpoint independence checks;
# those checks do not resume damaged firmware/frame inputs.

from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import task_header_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,arm,PERIOD
from test_ot756_task_header_fields import progress
from test_ot756_flash_execute import until

STACK,SIZE,ENTRY,TCB=0x031524A8,0x2710,0x03CF05EB,0x22BC
S,ARENA,PACKET=STACK+SIZE-0xB8,0x033C1300,0x033C13D8
CURSOR,REMAINING=0x031699F0,0x031699F2


def architecture(m):
    value=export_context(m.cpu.save())
    value['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return value


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),m.read(ARENA,0x640),
            m.read(CURSOR,4),deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks)


def query(m):
    seed(m);arm(m);progress(m,409*PERIOD);m.board.interrupts.mask|=2
    m.w32(0x2D30,TCB);m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY);m.w32(S+0xAC,0x03B80EF3)
    m.write(ARENA,b'\xCC'*0x640)
    m.write(CURSOR,(0xD8).to_bytes(2,'little'));m.write(REMAINING,(0x568).to_bytes(2,'little'))
    assert m.u32(0x03B84B90)==0x0315E2E4
    m.write(0x0315E2E4,bytes(6))  # Explicit unselected native record0 input.
    for r,v in ((0,0),(1,0x1234),(2,0x56789ABC),(3,0xA5A5A5A5),
                (7,0x5A5A5A5A),(10,STACK),(13,S+0x60),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x1C1C5);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


@pytest.mark.parametrize('boundary',(0x1565C,0x15664))
def test_task5001_original_allocator_header_and_archive(controlled_library,tmp_path,boundary):
    m=query(controlled_library);until(m,boundary,quantum=1000)
    assert m.read(PACKET,2)==b'\x40\x18' and m.read(CURSOR,4)==b'\xF0\0\x50\x05'
    assert m.u32(S+8)==m.u32(S+0x14)==S+0x48 and m.u32(S+0x44)==0x1C1E1
    old=m;before=protected(old);packet=m.read(PACKET,0x18)
    path=tmp_path/f'CONTROLLED-task5001-header-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==before
    until(m,0x1BF88,quantum=1000)
    assert m.read(PACKET+9,4)==bytes((0,0,409%26,409%51))
    after=m.read(PACKET,0x18);assert after[:9]==packet[:9] and after[13:]==packet[13:]
    assert m.cpu.reg(13)==S+0x10 and m.board.interrupts.depth==0
    assert protected(old)==before


@pytest.mark.parametrize('changed',('old-entry','old-family','later-allocation'))
def test_counter_read_ignores_task5001_scope_and_old_packet(controlled_library,changed):
    m=query(controlled_library);until(m,0x1565C,quantum=1000)
    if changed=='old-entry':m.w32(STACK,0x03CE1347)
    elif changed=='old-family':
        m.w32(S+8,S+0x4C);m.w32(S+0x14,S+0x4C);m.w32(S+0x44,0x03B7E92D)
    else:
        m.write(CURSOR,(0x108).to_bytes(2,'little'));m.write(REMAINING,(0x538).to_bytes(2,'little'))
    before=protected(m)
    assert fields.read(m, fields.H38, 2) == (((409%13)|(((409//13)&1)<<4)|(((409//13)&7)<<8)))
    assert protected(m)==before


def test_task5001_does_not_prefetch_future_fields_or_word4(controlled_library,monkeypatch):
    m=query(controlled_library);until(m,0x1565C,quantum=1000);m.write(PACKET+2,b'\xA5'*0x16)
    read=m.read;u32=m.u32
    def checked(a,n):
        assert not (a<PACKET+0x18 and PACKET+2<a+n)
        return read(a,n)
    def checked_word(a):
        assert not (a<PACKET+0x18 and PACKET+2<a+4)
        return u32(a)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked);patch.setattr(m,'u32',checked_word)
        assert fields.read(m,fields.H38,2)==((409%13)|(((409//13)&1)<<4)|(((409//13)&7)<<8))
    until(m,0x1BF88,quantum=1000)
    assert m.read(PACKET+9,4)==bytes((0,0,409%26,409%51))
    assert m.read(PACKET+2,7)==b'\xA5'*7 and m.read(PACKET+13,0xB)==b'\xA5'*0xB
