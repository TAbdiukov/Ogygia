"""Declared-task common18 header fragments, not task creation or GUI acceptance.

Task/pool attachments, entries, caller inputs and prior arena cursors are
controlled prerequisites. The first geometry matches076/task2000; other
geometries exercise the same original1C1C4 constructor under a declared2000
stack depth and the already-evidenced5001 profile at a new depth. Native
allocation/header/retry/stores execute; no callback or task return is supplied.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import task_header_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,arm,PERIOD
from test_ot756_task_header_fields import progress
from test_ot756_task_header_fields_task9000 import architecture
from test_ot756_flash_execute import until

ARENA,CURSOR,REMAINING,RECORDS=0x033C1300,0x031699F0,0x031699F2,0x033C9AF8
# stack,size,entry,currentTCB,original profile index,SP,prior cursor
ACTUAL=(0x0314F5C8,0x4B0,0x03C9ABA7,0x217C,16,0x0314F9B8,0x68)
SCENARIOS=(ACTUAL,(*ACTUAL[:5],ACTUAL[0]+ACTUAL[1]-0x140,0x100),
           (0x031524A8,0x2710,0x03CF05EB,0x1B7C,23,0x03154A38,0x200))


def protected(m,scenario=ACTUAL):
    stack,size,entry,tcb,index,sp,cursor=scenario
    return (architecture(m),m.read(stack,size),m.read(ARENA,0x640),m.read(CURSOR,4),
        m.read(RECORDS+24*index,24),deepcopy(m.board.interrupts.snapshot()),
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction)


def query(m,scenario=ACTUAL):
    stack,size,entry,tcb,index,sp,cursor=scenario
    seed(m);arm(m);progress(m,409*PERIOD);m.board.interrupts.mask|=2
    m.w32(0x2D30,tcb);m.w32(tcb+0x18,stack);m.w32(tcb+0x1C,size)
    m.write(stack,b'\xA5'*size);m.w32(stack,entry);m.w32(stack+size-12,0x03B80EF3)
    # Explicit current-task attachment; its other row words are not header inputs.
    m.w32(RECORDS+24*index+8,tcb)
    m.write(ARENA,b'\xCC'*0x640)
    m.write(CURSOR,cursor.to_bytes(2,'little'));m.write(REMAINING,(0x640-cursor).to_bytes(2,'little'))
    assert m.u32(0x03B84B90)==0x0315E2E4
    m.write(0x0315E2E4,bytes(6))  # Explicit unselected native eligibility record.
    for r,v in ((0,0),(1,0x1000),(2,0),(3,0),(7,0xA5A5A5A5),
                (10,stack),(13,sp+0x60),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x1C1C5);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


@pytest.mark.parametrize('scenario',SCENARIOS,ids=('native076-geometry','2000-deeper','5001-new-depth'))
@pytest.mark.parametrize('boundary',(0x1565C,0x15664))
def test_common_constructor_allocates_and_restores_original_header_outputs(controlled_library,tmp_path,scenario,boundary):
    m=query(controlled_library,scenario);until(m,boundary,quantum=1000)
    stack,size,entry,tcb,index,sp,cursor=scenario;packet=ARENA+cursor
    assert m.read(packet,2)==b'\x40\x18'
    assert m.read(CURSOR,4)==(cursor+0x18).to_bytes(2,'little')+(0x628-cursor).to_bytes(2,'little')
    assert m.u32(sp+8)==m.u32(sp+0x14)==sp+0x48 and m.u32(sp+0x44)==0x1C1E1
    old=m;before=protected(old,scenario);allocated=m.read(packet,0x18)
    path=tmp_path/f'CONTROLLED-common18-{stack:x}-{sp:x}-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m,scenario)==protected(old,scenario)==before
    until(m,0x1BF88,quantum=1000)
    assert m.read(packet+9,4)==bytes((0,0,409%26,409%51))
    after=m.read(packet,0x18);assert after[:9]==allocated[:9] and after[13:]==allocated[13:]
    assert m.cpu.reg(13)==sp+0x10 and m.board.interrupts.depth==0
    assert protected(old,scenario)==before


def test_common18_native_retry_resamples_the_existing_clock(controlled_library):
    m=query(controlled_library);until(m,0x15662,quantum=1000)
    first=m.cpu.reg(1);progress(m,PERIOD)
    until(m,0x1BF88,quantum=1000)
    assert first!=((410%13)|(((410//13)&1)<<4)|(((410//13)&7)<<8))
    assert m.read(ARENA+ACTUAL[-1]+9,4)==bytes((0,0,410%26,410%51))


@pytest.mark.parametrize('changed',('profile','attachment','entry','entry-code','size','caller',
    'trampoline','descriptor','latest-allocation','mode','width','lease','unknown-stack','protection'))
def test_common18_counter_input_does_not_depend_on_constructor_or_task_geometry(controlled_library,changed):
    m=query(controlled_library);until(m,0x1565C,quantum=1000)
    stack,size,entry,tcb,index,sp,cursor=ACTUAL;width=2
    if changed=='profile':m.write(0x03B849CC+4,(size+4).to_bytes(4,'little'))
    elif changed=='attachment':m.w32(RECORDS+24*index+8,tcb+0x40)
    elif changed=='entry':m.w32(stack,0x50001)  # No original upper-image entry backing.
    elif changed=='entry-code':m.write(entry&~1,b'\0\0')
    elif changed=='size':m.w32(tcb+0x1C,size+4)
    elif changed=='caller':m.w32(sp+0x44,0x03B250BD)
    elif changed=='trampoline':m.w32(stack+size-12,0x03B80EEF)
    elif changed=='descriptor':m.w32(sp+8,sp+0x4C);m.w32(sp+0x14,sp+0x4C)
    elif changed=='latest-allocation':
        m.write(CURSOR,(cursor+0x30).to_bytes(2,'little'));m.write(REMAINING,(0x610-cursor).to_bytes(2,'little'))
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='width':width=4
    elif changed=='lease':m.device_transaction=(m.board,fields.H38,fields.H38+2)
    elif changed=='unknown-stack':m.cpu.set_reg(10,stack+4)
    else:
        m.memory.descriptors[:]=[replace(r,permissions='w') if r.base<=stack<r.base+r.size else r
                                 for r in m.memory.descriptors]
    before=protected(m)
    if changed in ('width','lease'):
        with pytest.raises(Trap):fields.read(m,fields.H38,width)
    else:
        assert fields.read(m,fields.H38,width)==((409%13)|(((409//13)&1)<<4)|(((409//13)&7)<<8))
    assert protected(m)==before


def test_common18_counter_read_never_prefetches_task_frame_or_packet(controlled_library,monkeypatch):
    m=query(controlled_library);until(m,0x1565C,quantum=1000)
    stack,size,entry,tcb,index,sp,cursor=ACTUAL;packet=ARENA+cursor
    m.write(packet+2,b'\xA5'*0x16)
    before=protected(m);read=m.read
    allowed={0,4,8,0xC,0x10,0x14,0x2C,0x44,stack+size-12-sp}
    def checked(a,n):
        assert not (a<packet+0x18 and packet<a+n)
        assert not (a<RECORDS+42*24 and RECORDS<a+n)
        assert not (a<stack+size and stack<a+n)
        return read(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked)
        assert fields.read(m,fields.H38,2)==((409%13)|(((409//13)&1)<<4)|(((409//13)&7)<<8))
    assert protected(m)==before
    until(m,0x1BF88,quantum=1000)
    assert m.read(packet+9,4)==bytes((0,0,409%26,409%51))
    assert m.read(packet+2,7)==b'\xA5'*7 and m.read(packet+13,0xB)==b'\xA5'*0xB
