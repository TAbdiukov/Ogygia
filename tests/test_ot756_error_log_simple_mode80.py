"""Original simple mode80 no-payload wrapper on declared native task profiles.

The task installation and input error code are controlled prerequisites. The
original D4C388 caller sets event50/tagBC00 and executes all public logger
instructions, native primary/ring publications, gate release and return.
"""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import error_log_timestamp as e,state
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_error_log_native_abi import seed as base_seed,stop,TASKS
from test_ot756_source0_busy_save import exact_state

PROFILE,TCB,BASE,SIZE,ENTRY,SP=23,0x1B7C,0x031524A8,0x2710,0x03CF05EB,0x03154A98
RETURN=0x03D4C39A


def seed(m):
    base_seed(m)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,BASE);m.w32(TCB+0x1C,SIZE)
    m.write(BASE,bytes(SIZE));m.w32(BASE,ENTRY);m.w32(BASE+SIZE-12,0x03B80EF3)
    m.w32(e.TASK_RECORDS+24*PROFILE+8,TCB)
    m.w32(0x2D30,TCB);m.write(0x2D35,b'\0');m.board.interrupts.depth=0
    for reg,value in((0,0x3C00),(4,0),(5,0),(6,0),(7,0),(10,BASE),(13,SP+0x48),(14,0x50001)):
        m.cpu.set_reg(reg,value)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x03D4C389)
    return m


def finish(m):
    stop(m,RETURN)
    owner=m.board.error_log_timestamp
    assert owner.calls==2 and owner.pending is None and m.board.interrupts.depth==0
    assert [r['kind']for r in owner.history]==['single','ring']
    assert all((r['tag'],r['event'],r['outer_return'],r['profile_index'])==(0xBC00,0x50,RETURN+1,PROFILE)
               for r in owner.history)
    assert m.u32(e.MARKER)==e.MARKER_VALUE
    owner.validate_state()


@pytest.mark.parametrize('ring',(False,True))
@pytest.mark.parametrize('boundary',(e.HIGH_PC,e.LOW_PC,e.POST_LOW))
def test_simple_mode80_native_pair_boundaries_restore_and_keep_every_blob(
        controlled_library,tmp_path,ring,boundary):
    m=seed(controlled_library)
    if ring:stop(m,0x03B5CF66)
    stop(m,boundary)
    assert m.u32(SP+0x3C)==RETURN+1
    if boundary==e.LOW_PC:assert len(m.board.error_log_timestamp.pending['frame'])==0x40
    before=exact_state(m);path=tmp_path/f'simple-mode80-{ring}-{boundary:x}.ppst'
    save_state(m,path);clone=load_state(m,path)
    try:
        assert clone is not m and exact_state(clone)==before==exact_state(m)
        finish(m);finish(clone)
        assert exact_state(m)==exact_state(clone)
        end=tmp_path/'native-return.ppst';save_state(clone,end)
        final=load_state(clone,end)
        try:assert exact_state(final)==exact_state(clone)
        finally:state.dispose(final)
    finally:state.dispose(clone)


@pytest.mark.parametrize('change',('payload','length','event','tag','saved-event','saved-tag',
    'leaf-return','wrapper','caller-code','profile','attachment'))
def test_simple_mode80_live_abi_rejects_changed_arguments_and_original_caller(
        controlled_library,change):
    m=seed(controlled_library);stop(m,e.HIGH_PC)
    if change=='payload':m.w32(SP+0xC,1)
    elif change=='length':m.w32(SP+0x10,1)
    elif change=='event':m.w32(SP+4,0x100)
    elif change=='tag':m.w32(SP+8,0x3C00)
    elif change=='saved-event':m.w32(SP+0x1C,0x51)
    elif change=='saved-tag':m.w32(SP+0x20,0xBC01)
    elif change=='leaf-return':m.w32(SP+0x24,0x03B5CC11)
    elif change=='wrapper':m.w32(SP+0x3C,0x03B7EB2F)
    elif change=='caller-code':m.memory.write_code(RETURN-4,b'\0'*4)
    elif change=='profile':m.cpu.set_reg(10,BASE+4)
    else:m.w32(e.TASK_RECORDS+24*PROFILE+8,TCB+64)
    before=exact_state(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(e.HIGH,2)
    assert exact_state(m)==before


@pytest.mark.parametrize('change',('caller','payload','primary-timestamp','primary-marker'))
def test_simple_mode80_pair_join_and_retired_caller_remain_strict(controlled_library,change):
    m=seed(controlled_library)
    if change=='caller':
        finish(m);m.board.error_log_timestamp.history[-1]['outer_return']=RETURN+3
        with pytest.raises(ValueError):m.board.error_log_timestamp.validate_state()
        return
    stop(m,0x03B5CF66)
    if change=='payload':m.w32(SP+0xC,1)
    elif change=='primary-timestamp':m.w32(e.SINGLE+4,m.u32(e.SINGLE+4)^1)
    else:m.w32(e.MARKER,m.u32(e.MARKER)^1)
    stop(m,e.HIGH_PC);before=exact_state(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(e.HIGH,2)
    assert exact_state(m)==before


@pytest.mark.parametrize('outer',e.OUTERS)
@pytest.mark.parametrize('boundary',(e.HIGH_PC,e.LOW_PC))
def test_simple_at_finite_sp_does_not_use_unowned_outer_caller_padding(
        controlled_library,tmp_path,outer,boundary):
    m=base_seed(controlled_library)
    m.w32(0x2D30,TASKS[1008][1]);m.write(0x2D35,b'\0');m.board.interrupts.depth=0
    for reg,value in((0,0x3C00),(10,e.STACK_BASE),(13,e.SP+0x48),(14,outer)):
        m.cpu.set_reg(reg,value)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x03D4C389)
    stop(m,boundary)
    assert m.cpu.reg(13)==e.SP and m.u32(e.SP+0x3C)==RETURN+1 and m.u32(e.SP+0x44)==outer
    before=exact_state(m);path=tmp_path/'simple-at-finite-sp.ppst';save_state(m,path)
    clone=load_state(m,path)
    try:
        assert exact_state(clone)==before
        stop(clone,RETURN);owner=clone.board.error_log_timestamp
        assert owner.calls==2 and all(set(r)==e.DRIVER_HISTORY and r['outer_return']==RETURN+1
                                     for r in owner.history)
        owner.validate_state()
        assert exact_state(m)==before
    finally:state.dispose(clone)
