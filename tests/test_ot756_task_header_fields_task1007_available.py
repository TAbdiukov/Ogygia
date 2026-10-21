"""Controlled original B2509E/header17 fragments, not startup acceptance.

The declared task/outer trampoline, frame clock, prior arena cursor and native
fallback selector are explicit fixture inputs. B2509E builds its descriptor;
1C060/1C164 allocate/tag the packet, and the four clock reads and formatter run.
The first geometry matches passive056; the second is an in-bounds ABI fixture.
"""
# Counter reads are caller-independent. Altered caller/task/packet metadata
# below is inspected only by the direct endpoint independence checks;
# those checks do not resume damaged firmware/frame inputs.

from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG

from ot756 import task_header_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,arm,PERIOD
from test_ot756_task_header_fields import progress,query as old_query
from test_ot756_flash_execute import until

STACK,SIZE,ENTRY,TCB=fields.STACK,fields.SIZE,fields.ENTRY,0x1F7C
END=STACK+SIZE
S,ARENA=END-0x1F8,fields.ARENA
SCENARIOS=((S,0),(END-0x180,0x100))
CURSOR,REMAINING=fields.CURSOR,fields.REMAINING


def architecture(m):
    value=export_context(m.cpu.save())
    value['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return value


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),m.read(ARENA,0x640),m.read(CURSOR,4),
            deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,
            m.board.timers.epochs,m.device_transaction)


def query(m,sp=S,cursor=0):
    seed(m);arm(m);progress(m,409*PERIOD);m.board.interrupts.mask|=2
    m.w32(0x2D30,TCB);m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY);m.w32(END-0xC,0x03B80EF3)
    m.write(ARENA,b'\xCC'*0x640)
    m.write(CURSOR,cursor.to_bytes(2,'little'));m.write(REMAINING,(0x640-cursor).to_bytes(2,'little'))
    m.write(0x58D9,b'\0')  # Native1C060 chooses its original fallback allocator.
    for reg,value in ((0,0),(1,0x1234),(2,0x5678),(3,0xA5A5A5A5),
                      (7,0x5A5A5A5A),(10,STACK),(13,sp+0x60),(14,0x50001)):
        m.cpu.set_reg(reg,value)
    m.cpu.branch(0x03B2509F);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


@pytest.mark.parametrize('sp,cursor',SCENARIOS,ids=('native056','controlled-depth'))
@pytest.mark.parametrize('boundary',(0x1565C,0x15664))
def test_available1007_native_constructor_allocator_header_archive(controlled_library,tmp_path,sp,cursor,boundary):
    m=query(controlled_library,sp,cursor);until(m,boundary,quantum=1000)
    packet=ARENA+cursor
    assert m.read(packet,2)==b'\xC0\x17'
    assert m.read(CURSOR,4)==(cursor+0x18).to_bytes(2,'little')+(0x628-cursor).to_bytes(2,'little')
    assert m.u32(sp+8)==m.u32(sp+0x14)==sp+0x48 and m.u32(sp+0x44)==0x03B250BD
    old=m;before=protected(old);prior=m.read(packet,0x18)
    path=tmp_path/f'CONTROLLED-available1007-header-{sp:x}-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==before
    until(m,0x03B250BC,quantum=1000)
    assert m.read(packet+8,10)==bytes((0x51,0,0,409%26,409%51,1,0,0x14,0,0x40))
    assert m.read(packet,8)==prior[:8] and m.read(packet+0x12,6)==prior[0x12:]
    assert m.cpu.reg(0)==packet and m.cpu.reg(13)==sp+0x48 and m.board.interrupts.depth==0
    assert protected(old)==before


def test_available1007_native_h38_retry_resamples_existing_clock(controlled_library):
    m=query(controlled_library);until(m,0x15662,quantum=1000)
    first=m.cpu.reg(1);progress(m,PERIOD)
    until(m,0x03B250BC,quantum=1000)
    assert first!=((410%13)|(((410//13)&1)<<4)|(((410//13)&7)<<8))
    assert m.read(ARENA+9,4)==bytes((0,0,410%26,410%51))


@pytest.mark.parametrize('changed',('entry','profile','caller','descriptor','prefix','length','later-allocation','outer-trampoline'))
def test_counter_read_ignores_available1007_constructor_and_allocation(controlled_library,changed):
    m=query(controlled_library);until(m,0x1565C,quantum=1000)
    if changed=='entry':m.w32(STACK,0x03B476DD)
    elif changed=='profile':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='caller':m.w32(S+0x44,0x1C1E1)
    elif changed=='descriptor':m.w32(S+8,S+0x4C);m.w32(S+0x14,S+0x4C)
    elif changed=='prefix':m.write(ARENA,b'\x40')
    elif changed=='length':m.write(ARENA+1,b'\x18')
    elif changed=='outer-trampoline':m.w32(END-0xC,0x03B80EEF)
    else:m.write(CURSOR,b'\x30\0');m.write(REMAINING,b'\x10\x06')
    before=protected(m)
    assert fields.read(m, fields.H38, 2) == (((409%13)|(((409//13)&1)<<4)|(((409//13)&7)<<8)))
    assert protected(m)==before


def test_available1007_does_not_read_packet_future_fields_or_retired_fixed_frame(controlled_library,monkeypatch):
    m=query(controlled_library);until(m,0x1565C,quantum=1000);m.write(ARENA+2,b'\xA5'*0x16)
    read=m.read;u32=m.u32
    denied=((ARENA+2,ARENA+0x18),(0x58D9,0x58DA),(fields.SP,fields.SP+0x60))
    def checked(a,n):
        assert all(not (a<end and start<a+n) for start,end in denied)
        return read(a,n)
    def checked_word(a):
        assert all(not (a<end and start<a+4) for start,end in denied)
        return u32(a)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked);patch.setattr(m,'u32',checked_word)
        assert fields.read(m,fields.H38,2)==((409%13)|(((409//13)&1)<<4)|(((409//13)&7)<<8))
    until(m,0x03B250BC,quantum=1000)
    assert m.read(ARENA+9,4)==bytes((0,0,409%26,409%51))
    assert m.read(ARENA+2,6)==b'\xA5'*6 and m.read(ARENA+0x12,6)==b'\xA5'*6


def test_original1007_fixed16_native_header_remains_executable(controlled_library):
    m=old_query(controlled_library,406);until(m,0x1BF88,quantum=1000)
    assert m.read(ARENA+9,4)==bytes((0,0,406%26,406%51))
    assert m.cpu.reg(13)==fields.SP+0x10 and m.board.interrupts.depth==0
