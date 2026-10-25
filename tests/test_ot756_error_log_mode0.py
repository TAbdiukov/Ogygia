"""Declared native public mode0 calls; physical shutdown is separate evidence.

Actual F22070 builds the observed SDK event/tag and interworking veneer call.
Task/profile installation and unrelated scheduling are explicit prerequisites;
every logger PUSH/gate/HIGH/LOW/ring store/return instruction stays original.
"""
from copy import deepcopy
from dataclasses import replace
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import error_log_timestamp as e
from ot756 import log_timestamp as legacy
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_error_log_timestamp import seed_error,advance_model,enter_original
from test_ot756_error_log_native_abi import declare as declare_old, start as start_old
from test_ot756_flash_execute import until

SDK=(35,0x1CBC,0x0315913C,0x2EE0,0x03E82DDD,0x0315BE7C)
LOG=(13,0x1FFC,0x0314E948,0xC80,0x03CD66DB,legacy.SP)
SPI=(4,0x1F7C,0x0314BC28,0x640,0x03B3D6A1,0x0314C098)
END=0x03B5CC0E


def stop(m,pc):until(m,pc,budget=50,quantum=1000)


def declare(m,task):
    index,tcb,base,size,entry,_=task
    m.write(tcb,bytes(0x40));m.w32(tcb+0x18,base);m.w32(tcb+0x1C,size)
    m.write(base,bytes(size));m.w32(base,entry);m.w32(base+size-12,0x03B80EF3)
    m.w32(e.TASK_RECORDS+24*index+8,tcb)


def seed(m,grid='legacy1024'):
    m.profile=replace(m.profile,virtual_frame_timebase=grid)
    seed_error(m);declare_old(m)
    for task in (SDK,LOG):declare(m,task)
    return m


def start(m,route='simple',task=SDK):
    _,tcb,base,_,_,sp=task
    m.w32(0x2D30,tcb);m.write(0x2D35,b'\0')
    m.board.interrupts.depth=0;m.board.interrupts.mask|=2
    for r,v in ((0,0 if route=='simple'else 0x91000148),(1,10 if route=='simple'else 0),
                (2,8),(4,0x46),(5,0),(6,0xFFFFFFFF),(7,0x032FD140),
                (10,base),(13,sp+0x48),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    # Packed route starts at an original BL with declared public arguments.
    # Simple route executes the whole native event91/group-code wrapper.
    m.cpu.branch((0x03F22070 if route=='simple'else 0x03B24F96)|1)


def finish(m):
    stop(m,END)
    assert m.board.interrupts.depth==0 and m.board.error_log_timestamp.pending is None


def protected(m):
    return (export_context(m.cpu.save(),m.cpu),deepcopy(m.board.error_log_timestamp.summary()),
            deepcopy(m.board.log_timestamp.summary()),deepcopy(m.board.frame_clock.summary()),
            deepcopy(m.board.source0_timer.summary()),deepcopy(m.board.interrupts.snapshot()),
            tuple(m.read(base,size)for _,_,base,size,_,_ in (SDK,LOG,SPI)),
            tuple(m.read(tcb,0x40)for _,tcb,_,_,_,_ in (SDK,LOG,SPI)),
            m.read(e.TASK_RECORDS,42*24),m.read(e.SINGLE,0x20),m.read(e.RING,0x500),
            m.read(e.INDEX,2),m.read(e.MARKER,4),m.flash.snapshot(),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,m.instruction_entries,m.irq_entries,
            deepcopy(m.pending),deepcopy(m.device_transaction))


@pytest.mark.parametrize('grid',('legacy1024','counter32768'))
@pytest.mark.parametrize('route,task',(('simple',SDK),('packed',SPI)))
def test_original_public_mode0_publishes_only_ring_for_initialized_tasks(controlled_library,grid,route,task):
    m=seed(controlled_library,grid);index=m.read(e.INDEX,1)[0]
    primary=m.read(e.SINGLE,0x20);marker=m.read(e.MARKER,4)
    start(m,route,task);finish(m);owner=m.board.error_log_timestamp
    assert owner.calls==1 and m.board.log_timestamp.calls==0
    row=owner.history[-1]
    assert set(row)==e.MODE0_HISTORY and row['public_mode']==0 and row['kind']=='ring'
    assert (row['tag'],row['event'],row['profile_index'],row['entry'])==(0x148,0x91,task[0],task[4])
    assert row['outer_return']==(0x03F22081 if route=='simple'else 0x03B24F9B)
    assert m.u32(e.RING+index*32+4)==row['frame_number']
    assert m.read(e.RING+index*32+0xA,6)==bytes.fromhex('480191123400')
    assert m.read(e.INDEX,2)==bytes((index+1,8))
    assert m.read(e.SINGLE,0x20)==primary and m.read(e.MARKER,4)==marker
    owner.validate_state()


def test_same_finite_stack_address_with_real_simple_ancestry_uses_public_owner(controlled_library):
    m=seed(controlled_library);start(m,task=LOG);finish(m)
    assert m.board.error_log_timestamp.calls==1 and m.board.log_timestamp.calls==0
    assert m.board.error_log_timestamp.history[-1]['sp']==legacy.SP


@pytest.mark.parametrize('boundary',(e.LOW_PC,e.POST_LOW))
def test_public_at_finite_sp_then_actual_finite_low_restores_its_own_typed_owner(controlled_library,tmp_path,boundary):
    m=seed(controlled_library);start(m,task=LOG);finish(m)
    assert m.board.error_log_timestamp.calls==1 and m.board.log_timestamp.calls==0
    public_before=deepcopy(m.board.error_log_timestamp.summary())
    # Execute the original CD674E BL/B7EB14 path with declared task1002
    # arguments. The native PUSHes construct its separate finite ancestry.
    m.w32(0x2D30,LOG[1]);m.write(0x2D35,b'\0');m.board.interrupts.depth=0
    for r,v in ((0,0x14000C00),(1,0),(4,0),(5,0),(6,0x03162BD4),
                (7,0x14000C00),(10,LOG[2]),(13,legacy.SP+0x48),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x03CD674F)
    stop(m,boundary)
    assert m.board.error_log_timestamp.pending is None
    assert m.board.error_log_timestamp.summary()==public_before
    assert bool(m.board.log_timestamp.pending)==(boundary==e.LOW_PC)
    before=protected(m);p=tmp_path/f'CONTROLLED-public-then-finite-{boundary:x}.ppst'
    save_state(m,p);clone=load_state(m,p)
    assert clone is not m and protected(clone)==before and protected(m)==before
    finish(clone)
    assert clone.board.log_timestamp.calls==1 and clone.board.log_timestamp.pending is None
    assert clone.board.error_log_timestamp.calls==1 and clone.board.error_log_timestamp.summary()==public_before
    assert protected(m)==before


def test_finite_ancestry_does_not_delegate_an_unlatched_primary_low(controlled_library,tmp_path):
    m=seed(controlled_library);start(m,task=LOG);finish(m)
    # Retired public history at this numeric SP must still reject a primary
    # LOW without HIGH, even when the saved outer frame looks finite mode0.
    m.w32(legacy.SP+0x3C,0x03B7EB2F);m.w32(legacy.SP+0x44,0x03CD6753)
    m.cpu.set_reg(13,legacy.SP);m.cpu.set_reg(14,e.SINGLE_LR);m.cpu.branch(e.LOW_PC|1)
    before=protected(m)
    with pytest.raises(ValueError):m.board.error_log_timestamp.validate_state()
    p=tmp_path/'REJECTED-finite-ancestry-primary-low.ppst';save_state(m,p)
    with pytest.raises(ValueError):load_state(m,p)
    assert protected(m)==before


@pytest.mark.parametrize('route,task',(('simple',SDK),('packed',SPI)))
@pytest.mark.parametrize('boundary',(e.HIGH_PC,e.LOW_PC,e.POST_LOW,END))
def test_actual_mode0_boundaries_restore_replacement_and_continue_native(controlled_library,tmp_path,route,task,boundary):
    m=seed(controlled_library);start(m,route,task);stop(m,boundary);before=protected(m)
    p=tmp_path/f'CONTROLLED-mode0-{route}-{boundary:x}.ppst';save_state(m,p)
    clone=load_state(m,p)
    assert clone is not m and protected(clone)==before and protected(m)==before
    if boundary!=END:finish(clone)
    assert clone.board.error_log_timestamp.calls==1 and clone.board.error_log_timestamp.pending is None
    clone.board.error_log_timestamp.validate_state();assert protected(m)==before


def test_mode0_latched_low_retains_accepted_high_after_later_clock_epoch(controlled_library):
    m=seed(controlled_library);start(m);stop(m,e.LOW_PC)
    sample=m.board.error_log_timestamp.pending['frame_number'];advance_model(m,1024)
    assert m.board.frame_clock.frames>sample
    stop(m,e.POST_LOW);row=m.board.error_log_timestamp.history[-1]
    assert row['frame_number']==sample and m.cpu.reg(0)==sample&0xFFFF
    assert row['completed_epoch']>row['sampled_epoch'];finish(m)


def test_repeated_mode0_and_mode80_pairs_keep_distinct_retired_grammars(controlled_library):
    m=seed(controlled_library)
    for _ in range(6):start(m);finish(m)
    assert [r['sequence']for r in m.board.error_log_timestamp.history]==[3,4,5,6]
    # Original old1008 caller after public mode0 must use its generic ABI,
    # rather than reinterpret a mode0 receipt as a finite legacy pair.
    start_old(m,1008);enter_original(m);finish(m)
    assert m.board.error_log_timestamp.calls==8
    start(m);finish(m)
    assert [set(r)for r in m.board.error_log_timestamp.history]==[e.MODE0_HISTORY,e.DRIVER_HISTORY,e.DRIVER_HISTORY,e.MODE0_HISTORY]
    m.board.error_log_timestamp.validate_state()


@pytest.mark.parametrize('changed',('attachment','r10','sp','gate','native-gate','payload','length',
                                  'event','forwarded-tag','caller','record','veneer','leaf','width','transaction'))
def test_mode0_live_owner_and_native_code_fail_atomically_before_sampling(controlled_library,changed):
    m=seed(controlled_library);start(m);stop(m,e.HIGH_PC);sp=SDK[-1]
    if changed=='attachment':m.w32(e.TASK_RECORDS+24*SDK[0]+8,SPI[1])
    elif changed=='r10':m.cpu.set_reg(10,SDK[2]+4)
    elif changed=='sp':m.cpu.set_reg(13,sp+1)
    elif changed=='gate':m.board.interrupts.depth=0
    elif changed=='native-gate':m.write(0x2D35,b'\1')
    elif changed=='payload':m.w32(sp+0xC,1)
    elif changed=='length':m.w32(sp+0x10,1)
    elif changed=='event':m.w32(sp+4,0x191)
    elif changed=='forwarded-tag':m.w32(sp+0x20,0x149)
    elif changed=='caller':m.w32(sp+0x3C,0x03F22083)
    elif changed=='record':m.write(e.RING+m.read(e.INDEX,1)[0]*32+0xA,b'xx')
    elif changed=='veneer':m.memory.write_code(e.SIMPLE_VENEER+12,bytes(4))
    elif changed=='leaf':m.memory.write_code(e.HIGH_PC,bytes(2))
    elif changed=='transaction':m.device_transaction={'foreign':True}
    before=protected(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(e.HIGH,4 if changed=='width'else 2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('mode','high','frame'))
def test_bad_mode0_pending_is_not_adopted_by_archive(controlled_library,tmp_path,changed):
    m=seed(controlled_library);start(m);stop(m,e.LOW_PC)
    if changed=='mode':m.board.error_log_timestamp.pending['public_mode']=1
    elif changed=='high':m.cpu.set_reg(1,m.cpu.reg(1)^1)
    else:m.w32(SDK[-1]+0x3C,0x03F22083)
    before=protected(m);p=tmp_path/f'REJECTED-mode0-{changed}.ppst';save_state(m,p)
    with pytest.raises(ValueError):load_state(m,p)
    assert protected(m)==before


def test_mode0_retired_history_never_reads_expired_task_or_ring_storage(controlled_library,monkeypatch):
    m=seed(controlled_library);start(m);finish(m);m.cpu.branch(0x50001)
    before=deepcopy(m.board.error_log_timestamp.summary());read=m.read
    forbidden=[(SDK[2],SDK[2]+SDK[3]),(SDK[1],SDK[1]+0x40),
               (e.SINGLE,e.RING+0x500),(e.INDEX,e.MARKER+4),
               (e.TASK_RECORDS,e.TASK_RECORDS+42*24),(0x2D30,0x2D38)]
    def checked(a,n):
        assert not any(a<end and begin<a+n for begin,end in forbidden)
        return read(a,n)
    with monkeypatch.context()as patch:
        patch.setattr(m,'read',checked)
        m.board.error_log_timestamp.validate_state();json.dumps(m.board.error_log_timestamp.summary())
    assert m.board.error_log_timestamp.summary()==before
