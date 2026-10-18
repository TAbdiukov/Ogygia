"""Declared native no-payload logger ABI fragments; no task/UI return claim.

Real clock seed/first service precedes explicit native task/profile-row inputs.
Actual B24F90 loads its own event/tag literal and BLs B7EB14; controlled1008
uses its original B4A254 call at a different stack depth. Original generic
B5CD70/CF04 makes primary/ring records, copies no payload, releases its gate
and returns to B5CC0E. Stop before that wrapper's separate fatal-log policy.
Repeated entries are controlled fragments, not a fabricated application loop.
"""
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG

from ot756 import error_log_timestamp as module
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_error_log_timestamp import seed_error,advance_model,enter_original
from test_ot756_flash_execute import until


HIGH,LOW,HP,LP,POST=0x06006004,0x06006000,0x03B72062,0x03B72064,0x03B72066
SINGLE,RING,INDEX,COUNT,MARKER=0x503C,0x5064,0x5564,0x5565,0x556C
END,ROW_BASE=0x03B5CC0E,0x033C9AF8
# Original task profile index/currentTCB/base/size/entry/controlledloggerSP.
TASKS={1007:(4,0x1F7C,0x0314BC28,0x640,0x03B3D6A1,0x0314C098),
       1008:(6,0x1EFC,0x0314C524,0x3E8,0x03B476DD,0x0314C78C)}


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def stop(m,pc):until(m,pc,budget=50,quantum=1000)


def declare(m):
    for index,tcb,base,size,entry,sp in TASKS.values():
        m.write(tcb,bytes(0x40));m.w32(tcb+0x18,base);m.w32(tcb+0x1C,size)
        m.write(base,bytes(size));m.w32(base,entry);m.w32(base+size-0xC,0x03B80EF3)
        m.w32(ROW_BASE+24*index+8,tcb)
    m.board.interrupts.depth=0;m.board.interrupts.mask|=2
    return m


def seed(m):
    return declare(seed_error(m))


def start(m,task=1007):
    index,tcb,base,size,entry,sp=TASKS[task]
    assert module.SP!=sp  # Both new frames use generic scope, not legacy old1008SP.
    m.w32(0x2D30,tcb);m.write(0x2D35,bytes(1))
    m.board.interrupts.depth=0
    for r,v in ((0,0x10004009),(4,0xBAD00004),(5,0xBAD00005),(6,0xBAD00006),
                (7,0xBAD00007),(10,base),(13,sp+0x48)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    m.cpu.branch((0x03B24F90 if task==1007 else 0x03B4A254)|1)
    return sp


def high(m,*,ring=False,task=1007):
    start(m,task)
    if ring:stop(m,0x03B5CF66)
    stop(m,HP)


def finish(m,task=1007):
    stop(m,END)
    assert m.board.interrupts.depth==0 and m.cpu.reg(13)==TASKS[task][-1]+0x28
    assert m.board.error_log_timestamp.pending is None


def protected(m):
    return (architecture(m),deepcopy(m.board.error_log_timestamp.summary()),
        tuple(m.read(base,size) for _,_,base,size,_,_ in TASKS.values()),
        tuple(m.read(tcb,0x40) for _,tcb,_,_,_,_ in TASKS.values()),
        m.read(SINGLE,0x20),m.read(RING,0x500),m.read(INDEX,2),m.read(MARKER,4),
        deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,
        m.board.timers.epochs,m.flash.snapshot(),m.pending,m.device_transaction)


@pytest.mark.parametrize('task,tag,event,outer',((1007,0x9025,0x11,0x03B24F9B),
                                               (1008,0xC009,0x10,0x03B4A25B)))
def test_original_no_payload_calls_publish_native_pairs_for_declared_tasks(
        controlled_library,task,tag,event,outer):
    m=seed(controlled_library);index=m.read(INDEX,1)[0];start(m,task);finish(m,task)
    endpoint=m.board.error_log_timestamp;rows=list(endpoint.history)
    assert endpoint.calls==2 and [r['kind'] for r in rows]==['single','ring']
    assert all((r['profile_index'],r['entry'],r['tag'],r['event'],r['outer_return'])==
        (TASKS[task][0],TASKS[task][4],tag,event,outer) for r in rows)
    assert m.u32(SINGLE+4)==rows[0]['frame_number']
    assert m.u32(RING+index*0x20+4)==rows[1]['frame_number']
    expected=tag.to_bytes(2,'little')+bytes((event,0x12,0x34,0))
    assert m.read(SINGLE+0xA,6)==expected and m.read(RING+index*0x20+0xA,6)==expected
    assert m.u32(MARKER)==0xABBA6556 and m.read(INDEX,2)==bytes((index+1,8))
    endpoint.validate_state()


def test_six_original_calls_evict_old_pairs_without_reopening_retired_owner(controlled_library):
    m=seed(controlled_library);e=m.board.error_log_timestamp
    for i in range(6):
        task=1007 if i%2==0 else 1008;start(m,task);finish(m,task)
        assert e.calls==2*(i+1) and len(e.history)==min(e.calls,4)
        e.validate_state()
    assert [r['sequence'] for r in e.history]==[9,10,11,12]
    assert [r['kind'] for r in e.history]==['single','ring','single','ring']


@pytest.mark.parametrize('ring,boundary',((False,HP),(False,LP),(False,POST),
                                        (True,HP),(True,LP),(True,POST)))
def test_actual_generic_pair_boundaries_restore_returned_replacement(
        controlled_library,tmp_path,ring,boundary):
    m=seed(controlled_library);start(m)
    if ring:stop(m,0x03B5CF66)
    stop(m,boundary);before=protected(m)
    p=tmp_path/f'CONTROLLED-generic-log-{ring}-{boundary:x}.ppst'
    save_state(m,p);new=load_state(m,p)
    assert new is not m and protected(new)==before
    finish(new)
    assert new.board.error_log_timestamp.calls==2 and protected(m)==before


def test_evicted_window_can_begin_with_ring_and_restore_during_next_primary(controlled_library,tmp_path):
    m=seed(controlled_library)
    for _ in range(2):start(m);finish(m)
    start(m);stop(m,POST)
    e=m.board.error_log_timestamp
    assert e.calls==5 and [r['sequence'] for r in e.history]==[2,3,4,5]
    assert e.history[0]['kind']=='ring';e.validate_state()
    before=protected(m);p=tmp_path/'CONTROLLED-aged-first-ring.ppst'
    save_state(m,p);new=load_state(m,p)
    assert new is not m and protected(new)==before
    finish(new);assert new.board.error_log_timestamp.calls==6
    assert protected(m)==before


def test_native_low_uses_sampled_pair_after_existing_positive_frame_epoch(controlled_library):
    m=seed(controlled_library);start(m);stop(m,LP)
    e=m.board.error_log_timestamp;sample=e.pending['frame_number']
    assert sample==m.board.frame_clock.frames==1
    advance_model(m,1024)
    assert m.board.frame_clock.frames==2
    stop(m,POST)
    assert e.history[-1]['frame_number']==sample and m.cpu.reg(0)==sample&0xFFFF
    assert e.history[-1]['completed_ticks']>e.history[-1]['sampled_ticks']
    assert e.history[-1]['completed_epoch']>e.history[-1]['sampled_epoch']


@pytest.mark.parametrize('changed',('task-row','profile-code','stack','source-argument',
                                   'event-argument','tag-argument','outer','record','width'))
def test_generic_initialized_owner_arguments_reject_before_sampling(controlled_library,changed):
    m=seed(controlled_library);sp=TASKS[1007][-1];high(m)
    if changed=='task-row':m.w32(ROW_BASE+24*TASKS[1007][0]+8,TASKS[1008][1])
    elif changed=='profile-code':m.memory.write_code(0x03B8490C,bytes(2))
    elif changed=='stack':m.cpu.set_reg(13,sp+4)
    elif changed=='source-argument':m.w32(sp+0xC,1)
    elif changed=='event-argument':m.w32(sp+4,0x111)
    elif changed=='tag-argument':m.w32(sp+8,0x1025)
    elif changed=='outer':m.w32(sp+0x44,0x03B24F9D)
    elif changed=='record':m.write(SINGLE+0xA,b'xx')
    before=protected(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(HIGH,4 if changed=='width' else 2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('timestamp','marker'))
def test_generic_ring_rechecks_original_primary_publication(controlled_library,changed):
    m=seed(controlled_library);start(m);stop(m,0x03B5CF66)
    a=SINGLE+4 if changed=='timestamp' else MARKER;m.w32(a,m.u32(a)^1)
    stop(m,HP);before=protected(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(HIGH,2)
    assert protected(m)==before


def test_generic_pending_low_bad_high_cannot_be_adopted_on_restore(controlled_library,tmp_path):
    m=seed(controlled_library);start(m);stop(m,LP)
    m.cpu.set_reg(1,m.cpu.reg(1)^1);before=protected(m)
    p=tmp_path/'REJECTED-generic-low-high.ppst';save_state(m,p)
    with pytest.raises(ValueError):load_state(m,p)
    assert protected(m)==before


def test_retired_generic_history_never_reads_old_task_frames_or_log_records(controlled_library,monkeypatch):
    m=seed(controlled_library)
    for _ in range(3):start(m);finish(m)
    m.cpu.branch(0x50001);before=deepcopy(m.board.error_log_timestamp.summary());read=m.read
    forbidden=[(base,base+size) for _,_,base,size,_,_ in TASKS.values()]
    forbidden += [(tcb,tcb+0x40) for _,tcb,_,_,_,_ in TASKS.values()]
    forbidden += [(SINGLE,SINGLE+0x20),(RING,RING+0x500),(INDEX,COUNT+1),(MARKER,MARKER+4),
                  (0x2D30,0x2D38),(ROW_BASE,ROW_BASE+42*24)]
    def checked(a,n):
        assert not any(a<end and begin<a+n for begin,end in forbidden)
        return read(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked)
        m.board.error_log_timestamp.validate_state();json.dumps(m.board.error_log_timestamp.summary())
    assert m.board.error_log_timestamp.summary()==before


def test_genuine_legacy_pair_and_generic_pair_share_unchanged_archive_schema(controlled_library,tmp_path):
    m=seed_error(controlled_library);enter_original(m);stop(m,END)
    e=m.board.error_log_timestamp
    assert e.calls==2 and all(set(r)==module.HISTORY for r in e.history)
    # Declare the new task inputs after the first native pair has retired. No
    # clock, history, log record or model owner is reseeded between protocols.
    declare(m);start(m);finish(m)
    assert e.calls==4 and [set(r) for r in e.history]==[module.HISTORY]*2+[module.DRIVER_HISTORY]*2
    before=protected(m);p=tmp_path/'CONTROLLED-legacy-and-generic-log.ppst'
    save_state(m,p);new=load_state(m,p)
    assert new is not m and protected(new)==before and protected(m)==before
    new.board.error_log_timestamp.validate_state()


def test_original_legacy_wrapper_uses_public_abi_after_generic_logging(controlled_library,tmp_path):
    m=seed(controlled_library);start(m);finish(m)
    start(m,1008);enter_original(m);stop(m,LP)
    e=m.board.error_log_timestamp
    assert e.pending['sp']==module.SP and set(e.pending)==module.DRIVER_SCALARS|{'kind','frame'}
    before=protected(m);p=tmp_path/'CONTROLLED-public-then-old-wrapper.ppst'
    save_state(m,p);new=load_state(m,p)
    assert new is not m and protected(new)==before and protected(m)==before
    stop(new,END)
    assert new.board.error_log_timestamp.calls==4
    assert all(set(r)==module.DRIVER_HISTORY for r in new.board.error_log_timestamp.history)


def test_completed_legacy_window_can_enter_public_abi_without_a_call_limit(controlled_library,tmp_path):
    m=seed(controlled_library);start(m,1008)
    # Explicit controlled outer ancestry for the first two legacy receipts.
    # Native public calls still execute every logger/gate/store instruction.
    for offset,value in module.WORDS.items():m.w32(module.SP+offset,value)
    for second in (False,True):enter_original(m,second=second);stop(m,END)
    e=m.board.error_log_timestamp
    assert e.calls==4 and all(set(r)==module.HISTORY for r in e.history)
    enter_original(m);stop(m,END)
    assert e.calls==6 and [set(r) for r in e.history]==[module.HISTORY]*2+[module.DRIVER_HISTORY]*2
    assert [r['sequence'] for r in e.history]==[3,4,5,6]
    before=protected(m);p=tmp_path/'CONTROLLED-completed-legacy-window.ppst'
    save_state(m,p);new=load_state(m,p)
    assert new is not m and protected(new)==before and protected(m)==before


@pytest.mark.parametrize('changed',('metadata-dropped','legacy-stack'))
def test_generic_retired_metadata_cannot_masquerade_as_legacy_record(controlled_library,tmp_path,changed):
    m=seed(controlled_library);start(m);finish(m)
    row=m.board.error_log_timestamp.history[-1]
    if changed=='metadata-dropped':
        for key in module.DRIVER_HISTORY-module.HISTORY:del row[key]
    else:row['sp']=module.SP
    before=protected(m)
    with pytest.raises(ValueError):m.board.error_log_timestamp.validate_state()
    p=tmp_path/f'REJECTED-generic-{changed}.ppst';save_state(m,p)
    with pytest.raises(ValueError):load_state(m,p)
    assert protected(m)==before


def test_generic_high_reads_only_initialized_sparse_owner_words(controlled_library,monkeypatch):
    m=seed(controlled_library);sp=TASKS[1007][-1];high(m)
    original=m.read
    allowed={byte for offset in (0,4,8,0xC,0x10,0x1C,0x20,0x24,0x3C,0x44)
             for byte in range(sp+offset,sp+offset+4)}
    allowed.update(range(TASKS[1007][2],TASKS[1007][2]+4))  # Native task entry.
    def sparse(a,n):
        for byte in range(a,a+n):
            if TASKS[1007][2]<=byte<TASKS[1007][2]+TASKS[1007][3]:
                assert byte in allowed,'opaque task stack sampled'
            if SINGLE<=byte<SINGLE+0x20:
                assert SINGLE+0xA<=byte<SINGLE+0xD,'future primary field sampled'
        return original(a,n)
    # Isolated input read, not a claim that the native LDRH has retired. The
    # original native-high/low/archive tests above cover actual retirement.
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',sparse)
        assert m.board.error_log_timestamp.read(HIGH,2)==0
    assert m.board.error_log_timestamp.pending['frame_number']==1
