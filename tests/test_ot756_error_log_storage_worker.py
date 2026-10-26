"""Original logger execution with declared native storage-worker ownership.

The real startup failure and a healthy Home archive independently retain zero
auxiliary attachment. Fixtures declare that state; no task publication, error
decision, NOR return or outer caller return is supplied by the endpoint.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import error_log_timestamp as e
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_error_log_timestamp import seed_error
from test_ot756_error_log_native_abi import architecture
from test_ot756_flash_execute import until

INDEX,TCB,BASE,SIZE,ENTRY,SP=10,0x1DFC,0x0314DB38,0x3E8,0x03B6EFBD,0x0314DE88
ATTACHMENT=e.TASK_RECORDS+24*INDEX+8
END=0x03B5CC0E


def stop(m,pc):until(m,pc,budget=50,quantum=1000)


def seed(m,grid='legacy1024'):
    m.profile=replace(m.profile,virtual_frame_timebase=grid)
    seed_error(m)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,BASE);m.w32(TCB+0x1C,SIZE)
    m.write(BASE,bytes(SIZE));m.w32(BASE,ENTRY);m.w32(BASE+SIZE-12,0x03B80EF3)
    m.w32(ATTACHMENT,0);m.w32(0x2D30,TCB);m.write(0x2D35,b'\0')
    m.board.interrupts.depth=0;m.board.interrupts.mask|=2
    for register,value in ((0,0x1200344C),(1,0x80),(10,BASE),(13,SP+0x48)):
        m.cpu.set_reg(register,value)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    m.cpu.branch(0x03B35655)  # Actual original startup BL to public logger.
    return m


def protected(m):
    return (architecture(m),deepcopy(m.board.error_log_timestamp.summary()),
            m.read(BASE,SIZE),m.read(TCB,0x40),m.read(ATTACHMENT,4),
            m.read(e.SINGLE,0x20),m.read(e.RING,0x500),m.read(e.INDEX,2),m.read(e.MARKER,4),
            deepcopy(m.board.interrupts.snapshot()),deepcopy(m.flash.snapshot()),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,m.pending,m.device_transaction)


@pytest.mark.parametrize('grid',('legacy1024','counter32768'))
def test_original_storage_logger_publishes_both_pairs_without_attaching_task(controlled_library,grid):
    m=seed(controlled_library,grid);nor=deepcopy(m.flash.snapshot())
    ticks=m.board.timers.elapsed_ticks;stop(m,END)
    rows=list(m.board.error_log_timestamp.history)
    assert m.board.error_log_timestamp.calls==2 and [r['kind']for r in rows]==['single','ring']
    assert all((r['profile_index'],r['entry'],r['outer_return'],r['tag'],r['event'])==
               (INDEX,ENTRY,0x03B35659,0xB44C,0x12)for r in rows)
    assert m.u32(e.SINGLE+4)==rows[0]['frame_number']
    assert m.u32(rows[1]['record']+4)==rows[1]['frame_number']
    assert m.u32(e.MARKER)==e.MARKER_VALUE
    after=m.flash.snapshot()
    assert after.pop('elapsed_ticks')-nor.pop('elapsed_ticks')==m.board.timers.elapsed_ticks-ticks
    assert m.u32(ATTACHMENT)==0 and after==nor
    assert m.cpu.reg(13)==SP+0x28 and m.board.interrupts.depth==0
    m.board.error_log_timestamp.validate_state()


@pytest.mark.parametrize('ring',(False,True))
@pytest.mark.parametrize('boundary',(e.HIGH_PC,e.LOW_PC,e.POST_LOW))
def test_storage_logger_real_boundaries_restore_and_resume_native(controlled_library,tmp_path,ring,boundary):
    m=seed(controlled_library)
    if ring:stop(m,0x03B5CF66)
    stop(m,boundary);before=protected(m)
    path=tmp_path/f'CONTROLLED-storage-log-{ring}-{boundary:x}.ppst'
    save_state(m,path);clone=load_state(m,path)
    assert clone is not m and protected(clone)==before
    stop(clone,END)
    assert clone.board.error_log_timestamp.calls==2 and clone.u32(ATTACHMENT)==0
    assert protected(m)==before


@pytest.mark.parametrize('changed',('foreign-attachment','entry','return-sentinel','constructor',
                                   'entry-literal','r10','stack','profile'))
def test_missing_attachment_still_requires_exact_original_storage_owner(controlled_library,changed):
    m=seed(controlled_library);stop(m,e.HIGH_PC)
    if changed=='foreign-attachment':m.w32(ATTACHMENT,TCB+0x40)
    elif changed=='entry':m.w32(BASE,0x03B476DD)
    elif changed=='return-sentinel':m.w32(BASE+SIZE-12,0)
    elif changed=='constructor':m.memory.write_code(0x03B485A6,bytes(2))
    elif changed=='entry-literal':m.memory.write_code(0x03B486C8,bytes(4))
    elif changed=='r10':m.cpu.set_reg(10,BASE+4)
    elif changed=='stack':m.cpu.set_reg(13,BASE+SIZE-0x44)
    else:m.w32(TCB+0x1C,SIZE-4)
    before=protected(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(e.HIGH,2)
    assert protected(m)==before


def test_foreign_attachment_after_high_is_not_adopted_on_load(controlled_library,tmp_path):
    m=seed(controlled_library);stop(m,e.LOW_PC);m.w32(ATTACHMENT,TCB+0x40)
    before=protected(m);path=tmp_path/'REJECTED-storage-low-foreign-attachment.ppst'
    save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_retired_storage_pair_never_reopens_expired_task_metadata(controlled_library,monkeypatch):
    m=seed(controlled_library);stop(m,END);m.cpu.branch(0x50001)
    before=deepcopy(m.board.error_log_timestamp.summary());read=m.read

    def checked(address,size):
        assert not any(address<end and begin<address+size for begin,end in
                       ((BASE,BASE+SIZE),(TCB,TCB+0x40),(ATTACHMENT,ATTACHMENT+4)))
        return read(address,size)

    with monkeypatch.context()as patch:
        patch.setattr(m,'read',checked);m.board.error_log_timestamp.validate_state()
    assert m.board.error_log_timestamp.summary()==before
