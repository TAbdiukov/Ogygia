"""Controlled original Source1/logger fragments; native boot is separate.

Task/dispatcher installation and two unrelated housekeeping calls are declared
prerequisites. Source1 PUSH/FIRST, helper PUSH/BL, zero-counter branch, native
logger stores and both HIGH/LOW pairs execute their original instructions.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import error_log_timestamp as e
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_error_log_timestamp import seed_error, advance_model
from test_ot756_flash_execute import until


TCB, BASE, SIZE, ENTRY, PROFILE = 0x1B7C, 0x031524A8, 10000, 0x03CF05EB, 23
INTERRUPTED = BASE+SIZE-0x200
SOURCE_SP, SP, FIRST = 0x3C2E8, 0x3C290, 0x16E3A
END, RING_START = 0x03B5CC0E, 0x03B5CF66


def stop(m, pc):
    until(m, pc, budget=50, quantum=1000)


def seed(m, grid='legacy1024'):
    m.profile=replace(m.profile, virtual_frame_timebase=grid)
    seed_error(m)
    m.write(TCB, bytes(0x40));m.w32(TCB+0x18, BASE);m.w32(TCB+0x1C, SIZE)
    m.write(BASE, bytes(SIZE));m.w32(BASE, ENTRY)
    m.w32(e.TASK_RECORDS+24*PROFILE+8, TCB)
    m.write(INTERRUPTED, bytes(0x34));m.w32(INTERRUPTED,0x33)
    m.w32(INTERRUPTED+0x30,0x03B5E5E8);m.w32(0x3C3F8,INTERRUPTED)
    m.w32(0x2D30,TCB);m.write(0x2D34,b'\0\1')
    advance_model(m,m.board.frame_clock.next_due-m.board.timers.elapsed_ticks)
    m.board.interrupts.depth=0;m.board.interrupts.mask|=2
    assert m.board.interrupts.causes&2 and not m.board.interrupts.pending_irq
    m.write(0x5020,b'\1\0')  # Declared native countdown input; original SUB/STR makes zero.
    for r,v in ((4,0x2D35),(5,0),(7,0x06002800),(8,0x3C2FC),
                (10,BASE),(13,SOURCE_SP+16),(14,0x214)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x16E35)
    stop(m,FIRST);m.cpu.run(1)
    assert m.cpu.reg(15)==FIRST+2 and m.board.frame_clock.handler['sp']==SOURCE_SP
    stop(m,0x16E46)
    # Explicit component prerequisite: the unrelated 12060 housekeeping call.
    m.cpu.branch(0x16E4B)
    stop(m,0x16ECE)
    # Explicit component prerequisite: the unrelated 120C0 housekeeping call.
    m.cpu.branch(0x16ED3)
    return m


def at_high(m, *, ring=False):
    if ring:stop(m,RING_START)
    stop(m,e.HIGH_PC)
    assert m.cpu.reg(13)==SP and m.read(0x5020,2)==b'\0\0'


def protected(m):
    return (export_context(m.cpu.save(),m.cpu),deepcopy(m.board.error_log_timestamp.summary()),
            deepcopy(m.board.frame_clock.summary()),deepcopy(m.board.source0_timer.summary()),
            deepcopy({k:v for k,v in vars(m.board.timers).items() if k not in ('trace','_machine')}),
            deepcopy(m.board.interrupts.snapshot()),
            m.read(0x3BEFC,0x400),m.read(INTERRUPTED,0x34),m.read(TCB,0x40),
            m.read(BASE,SIZE),m.read(e.TASK_RECORDS+24*PROFILE+8,4),
            m.read(e.SINGLE,0x20),m.read(e.RING,0x500),m.read(e.INDEX,2),m.read(e.MARKER,4),
            m.read(0x5020,2),m.flash.snapshot(),m.instruction_entries,m.irq_entries,
            m.pending,m.device_transaction)


@pytest.mark.parametrize('grid',('legacy1024','counter32768'))
def test_original_source1_zero_counter_publishes_both_native_pairs(controlled_library,grid):
    m=seed(controlled_library,grid);index=m.read(e.INDEX,1)[0]
    stop(m,END)
    owner=m.board.error_log_timestamp;rows=list(owner.history)
    assert owner.calls==2 and owner.pending is None
    assert [r['kind']for r in rows]==['single','ring']
    assert all(set(r)==e.IRQ_HISTORY for r in rows)
    assert all((r['tcb'],r['sp'],r['profile_index'],r['entry'],r['source1_sp'],r['source1_depth'],
                r['event'],r['tag'],r['outer_return'])==
               (TCB,SP,PROFILE,ENTRY,SOURCE_SP,1,0x10,0xAC20,0x03B476CD)for r in rows)
    assert m.u32(e.SINGLE+4)==rows[0]['frame_number']
    assert m.u32(e.RING+index*e.STRIDE+4)==rows[1]['frame_number']
    assert m.u32(e.MARKER)==e.MARKER_VALUE and m.read(e.INDEX,2)==bytes((index+1,8))
    assert m.read(0x5020,2)==b'\0\0' and m.board.interrupts.depth==0
    owner.validate_state()


@pytest.mark.parametrize('ring,boundary',((False,e.HIGH_PC),(False,e.LOW_PC),(False,e.POST_LOW),
                                        (True,e.HIGH_PC),(True,e.LOW_PC),(True,e.POST_LOW)))
def test_irq_native_high_low_boundaries_restore_exact_replacement(controlled_library,tmp_path,ring,boundary):
    m=seed(controlled_library,'counter32768')
    if ring:stop(m,RING_START)
    stop(m,boundary)
    before=protected(m);path=tmp_path/f'CONTROLLED-irq-log-{ring}-{boundary:x}.ppst'
    save_state(m,path);new=load_state(m,path)
    assert new is not m and protected(new)==before and protected(m)==before
    stop(new,END)
    assert new.board.error_log_timestamp.calls==2 and new.board.error_log_timestamp.pending is None


def test_irq_high_latches_through_later_ack_epoch_without_servicing_parent(controlled_library):
    m=seed(controlled_library,'counter32768');at_high(m);stop(m,e.LOW_PC)
    owner=m.board.error_log_timestamp;latched=deepcopy(owner.pending)
    parent_generation=m.board.frame_clock.handler['generation']
    advance_model(m,1024)
    assert m.board.frame_clock.phase=='ack-ready'
    assert m.board.frame_clock.handler['generation']==parent_generation
    stop(m,e.POST_LOW)
    assert owner.history[-1]['frame_number']==latched['frame_number']
    assert m.cpu.reg(0)==latched['frame_number']&0xFFFF and m.cpu.reg(1)==latched['high']
    assert m.board.frame_clock.handler is not None


CHANGES=('pc','mode','lr','sp','r10','tcb','depth','scheduler','counter','attachment',
         'task-entry','parent-push','interrupted-frame','helper-lr','helper-r7','tag','payload')


@pytest.mark.parametrize('changed',CHANGES)
def test_irq_high_rejects_changed_owner_ancestry_or_arguments_atomically(controlled_library,changed):
    m=seed(controlled_library);at_high(m)
    owner=m.board.error_log_timestamp;owner._irq_hardware()  # Warm only immutable identity caches.
    if changed=='pc':m.cpu.branch((e.HIGH_PC+2)|1)
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='lr':m.cpu.set_reg(14,0x03B5CF43)
    elif changed=='sp':m.cpu.set_reg(13,SP+4)
    elif changed=='r10':m.cpu.set_reg(10,BASE+4)
    elif changed=='tcb':m.w32(0x2D30,TCB+0x40)
    elif changed=='depth':m.write(0x2D35,b'\2')
    elif changed=='scheduler':m.write(0x2D34,b'\1')
    elif changed=='counter':m.write(0x5020,b'\1\0')
    elif changed=='attachment':m.w32(e.TASK_RECORDS+24*PROFILE+8,TCB+0x40)
    elif changed=='task-entry':m.w32(BASE,0x03005001)
    elif changed=='parent-push':m.w32(SOURCE_SP+12,0x216)
    elif changed=='interrupted-frame':m.w32(INTERRUPTED+0x30,0x03B5E5EA)
    elif changed=='helper-lr':m.w32(SP+0x54,0x16E59)
    elif changed=='helper-r7':m.w32(SP+0x48,m.u32(SP+0x48)^1)
    elif changed=='tag':m.w32(SP+8,0xAC21)
    elif changed=='payload':m.w32(SP+0xC,BASE+0x100)
    before=protected(m)
    with pytest.raises((Trap,ValueError)):owner.read(e.HIGH,2)
    assert protected(m)==before


@pytest.mark.parametrize('address',(0x16ECC,0x120D0,0x03B476B4,0x03B47790))
def test_irq_extra_original_code_and_literal_guards_remain_live(controlled_library,address):
    m=seed(controlled_library);at_high(m)
    owner=m.board.error_log_timestamp;owner._irq_hardware()
    m.memory.write_code(address,bytes((m.read(address,1)[0]^1,)))
    before=protected(m)
    # Existing Source1 state validation wraps its own code-identity Trap.
    # IRQ-only extra spans reject directly; both retain the original guard.
    with pytest.raises((Trap,ValueError)):owner.read(e.HIGH,2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('timestamp','marker','tag'))
def test_irq_ring_requires_original_primary_publication(controlled_library,changed):
    m=seed(controlled_library);at_high(m,ring=True)
    address=e.SINGLE+4 if changed=='timestamp' else e.MARKER if changed=='marker' else e.SINGLE+0xA
    m.write(address,bytes((m.read(address,1)[0]^1,)))
    before=protected(m)
    with pytest.raises(Trap):m.board.error_log_timestamp.read(e.HIGH,2)
    assert protected(m)==before


def test_irq_pending_high_and_parent_cannot_be_replaced_or_replayed(controlled_library,tmp_path):
    m=seed(controlled_library);stop(m,e.LOW_PC)
    m.cpu.set_reg(1,m.cpu.reg(1)^1);before=protected(m)
    path=tmp_path/'REJECTED-irq-high-register.ppst';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_irq_pending_sample_cannot_be_relabelled_to_another_parent_generation(controlled_library,tmp_path):
    m=seed(controlled_library);stop(m,e.LOW_PC)
    owner=m.board.error_log_timestamp
    assert owner.pending['generation']>1
    owner.pending['generation']-=1
    before=protected(m)
    with pytest.raises(Trap):owner.read(e.LOW,2)
    assert protected(m)==before
    path=tmp_path/'REJECTED-irq-parent-generation.ppst';save_state(m,path)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_retired_irq_history_does_not_reopen_old_frames_or_records(controlled_library,monkeypatch):
    m=seed(controlled_library);stop(m,END)
    before=deepcopy(m.board.error_log_timestamp.summary());read=m.read
    forbidden=((0x3BEFC,0x3C2FC),(INTERRUPTED,INTERRUPTED+0x34),(BASE,BASE+SIZE),
               (TCB,TCB+0x40),(e.SINGLE,e.MARKER+4),(0x2D30,0x2D36),
               (e.TASK_RECORDS,e.TASK_RECORDS+42*24))
    def guarded(a,n):
        assert not any(a<end and begin<a+n for begin,end in forbidden)
        return read(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',guarded)
        m.board.error_log_timestamp.validate_state()
    assert m.board.error_log_timestamp.summary()==before
