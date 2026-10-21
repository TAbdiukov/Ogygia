"""Controlled original constructor fills; not reset/UI evidence."""
from copy import deepcopy
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,load_state,save_state
from ot756 import fixed_global_fill as fill
from test_ot756_rom_library import architectural_state,assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until

SITE,TCB=0x10E9A,0x1B3C


def seed(m,caller=0x02ED21AE):
    # Native-shaped current task/profile/outer returns are synthetic inputs.
    # The native constructor below independently builds its own PUSH frame.
    for a,v in ((0x660,0x1A3C),(0x664,0x32),(0x668,0x40),(0x2D30,TCB),
                (TCB+0x18,fill.STACK_BASE),(TCB+0x1C,fill.STACK_SIZE)):
        m.w32(a,v)
    m.write(fill.STACK_BASE,b'\xA5'*fill.STACK_SIZE);m.w32(fill.STACK_BASE,fill.ENTRY)
    for offset,value in fill.FRAME_WORDS.items():m.w32(fill.SP+offset,value)
    m.write(fill.MODULE-4,b'\xCA'*(fill.MODULE_SIZE+8));m.write(fill.MODULE,b'\0')
    # All four native allocator slots are already busy. Original ED3190 must
    # return4; no host handle, initialized flag or allocation is manufactured.
    m.write(0x032F3E58,b'\xA5'*4)
    destination,count=fill.CALLS[caller]
    for r,v in ((0,destination),(1,0),(2,count),(3,0x0400EC11),(4,fill.MODULE),
                (5,0x02EC09B5),(10,fill.STACK_BASE),(12,0x10E99),
                (13,fill.SP),(14,caller+5)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(SITE|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def protected(m):
    return (architectural_state(m),m.read(fill.MODULE-4,fill.MODULE_SIZE+8),
            m.rom_library.calls,m.rom_library.bytes_written,deepcopy(m.rom_library.history),
            m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks,m.device_transaction)


@pytest.mark.parametrize('archive',(False,True))
def test_original_constructor_builds_frames_fills_and_publishes_actual_allocator_result(controlled_library,tmp_path,archive):
    m=seed(controlled_library);before=m.read(fill.MODULE-4,fill.MODULE_SIZE+8)
    m.write(fill.SP,b'\xA5'*0x10)
    m.cpu.set_reg(0,0x02EC09B5);m.cpu.set_reg(4,0x032F5320)
    m.cpu.set_reg(13,fill.SP+0x10);m.cpu.set_reg(14,0x02ED2239)
    m.cpu.branch(0x02ED2199);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    if archive:
        until(m,0x02ED21AE,quantum=20)
        stopped=protected(m);state=tmp_path/'CONTROLLED-native-constructor.state';save_state(m,state)
        old=m;m=load_state(old,state)
        assert m is not old and protected(m)==stopped and protected(old)==stopped
    until(m,0x02ED2238,quantum=20)
    expected=bytearray(before)
    for caller,(destination,count) in fill.CALLS.items():
        first=destination-(fill.MODULE-4);expected[first:first+count]=bytes(count)
    expected[4]=1
    for address,value in ((fill.MODULE+4,4),(0x032F3E1C,0),(0x032F3E20,0),(0x032F3E24,0x02EC09B5)):
        offset=address-(fill.MODULE-4);expected[offset:offset+4]=value.to_bytes(4,'little')
    assert m.read(fill.MODULE-4,len(expected))==bytes(expected)
    assert m.cpu.reg(13)==fill.SP+0x10 and m.cpu.reg(15)==0x02ED2238
    assert m.rom_library.calls==2 and m.rom_library.bytes_written==0x7B8
    assert [r['caller'] for r in m.rom_library.history]==list(fill.CALLS)
    assert m.read(0x032F3E58,4)==b'\xA5'*4
    if archive:assert protected(old)==stopped


@pytest.mark.parametrize('changed',('destination','count','flag','frame','task','entry','bridge','lower-caller','view'))
def test_general_fill_ignores_retired_constructor_metadata_but_keeps_return_backing_guard(controlled_library,changed):
    m=seed(controlled_library)
    if changed=='destination':m.cpu.set_reg(0,m.cpu.reg(0)+4)
    elif changed=='count':m.cpu.set_reg(2,m.cpu.reg(2)-1)
    elif changed=='flag':m.write(fill.MODULE,b'\1')
    elif changed=='frame':m.w32(fill.SP+0x1C,0x02ECA9B7)
    elif changed=='task':m.w32(TCB+0x1C,fill.STACK_SIZE+4)
    elif changed=='entry':m.w32(fill.STACK_BASE,0x02EC09D1)
    elif changed=='bridge':m.memory.write_code(fill.BRIDGE+12,b'\0'*4)
    elif changed=='lower-caller':m.cpu.set_reg(14,0x02ED2259)
    else:m.flash_execute=object()
    before=protected(m)
    if changed=='view':
        with pytest.raises(Trap):m.rom_library.prepare(SITE,2)
        assert protected(m)==before
    else:
        destination,count=m.cpu.reg(0),m.cpu.reg(2)
        expected=bytearray(before[1]);offset=destination-(fill.MODULE-4)
        expected[offset:offset+count]=bytes(count)
        assert_success_preserves_call_state(m,SITE)
        assert m.read(fill.MODULE-4,len(expected))==bytes(expected)
        assert protected(m)[5:]==before[5:]


def test_completion_does_not_reopen_constructor_flag(controlled_library):
    m=seed(controlled_library);prepared=m.rom_library.prepare(SITE,2)
    m.write(fill.MODULE,b'\1');before=protected(m)
    m.rom_library.apply(prepared)
    assert m.read(fill.MODULE,1)==b'\1'
    assert m.read(prepared['destination'],prepared['size'])==bytes(prepared['size'])
    assert protected(m)[5:]==before[5:]


def test_second_fill_uses_memory_abi_without_requiring_first_constructor_call(controlled_library):
    m=seed(controlled_library,0x02ED21B8);before=protected(m)
    assert_success_preserves_call_state(m,SITE)
    assert m.read(fill.CALLS[0x02ED21B8][0],0x10)==bytes(0x10)
    assert m.rom_library.calls==1 and m.rom_library.bytes_written==0x10


def test_retired_fill_history_validates_scalars_without_reopening_native_frames(controlled_library,monkeypatch):
    m=seed(controlled_library);prepared=m.rom_library.prepare(SITE,2);m.rom_library.apply(prepared)
    m.write(fill.SP,b'R'*0x48);m.write(fill.MODULE,b'\1')
    def expired(*args):pytest.fail('retired history reopened live RAM/NOR')
    monkeypatch.setattr(m,'read',expired)
    m.rom_library.validate_state()
