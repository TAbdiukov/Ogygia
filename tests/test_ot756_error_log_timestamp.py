"""Controlled task1008 mode80 fixtures; never fresh-boot/UI evidence.

The task, outer ancestry and native getter inputs are synthetic prerequisites.
Original B4A254/B4A264 logger calls construct their own three inner frames,
publish both timestamp records and marker, and stop before unrelated B48E7C.
The second caller is controlled/static evidence until separately observed.
"""
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import error_log_timestamp as error_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_frame_clock import seed as seed_clock, due, first_status, retire
from test_ot756_flash_execute import until


BASE, HIGH, LOW = 0x06006000, 0x06006004, 0x06006000
HP, LP = 0x03B72062, 0x03B72064
TCB, STACK, SIZE, ENTRY = 0x1EFC, 0x0314C524, 0x3E8, 0x03B476DD
S, SINGLE, RING, INDEX, COUNT, MARKER = 0x0314C864, 0x503C, 0x5064, 0x5564, 0x5565, 0x556C
OUTERS = (0x03B4A25B, 0x03B4A26D)
SLR, RLR, TAG, EVENT = 0x03B5CF41, 0x03B5CFB5, 0xC009, 0x10
WORDS = {0:1,4:EVENT,8:TAG,0xC:0,0x10:0,0x1C:EVENT,0x20:TAG,
         0x24:0x03B5CC0F,0x3C:0x03B7EB2F,0x54:0x03B47757,0x9C:0x03B80EF3}


def component(machine):
    return machine.board.error_log_timestamp


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def seed_error(machine):
    seed_clock(machine); due(machine); first_status(machine); retire(machine)
    # Keep every independently owned model clock coherent before archive tests.
    for endpoint in (machine.board.source1_sample, machine.board.deadline_timer,
                     machine.board.queued_timer, machine.board.source0_timer):
        endpoint.observe_epoch()
    machine.write(TCB,bytes(0x40)); machine.w32(TCB+0x18,STACK); machine.w32(TCB+0x1C,SIZE)
    machine.write(STACK,bytes(SIZE)); machine.w32(STACK,ENTRY)
    machine.w32(0x2D30,TCB); machine.write(0x2D35,b'\0')
    machine.write(S,b'\xA5'*0xA0)
    for offset,value in WORDS.items():machine.w32(S+offset,value)
    machine.w32(S+0x44,OUTERS[0])
    machine.write(SINGLE,b'P'*0x20); machine.write(RING,b'R'*0x500)
    machine.write(INDEX,bytes((3,7))); machine.w32(MARKER,0xBAD0BAD0)
    # Independent native CC67C2/CC67C8 byte-getter inputs; not host function returns.
    machine.write(0x032966D6,b'\x12'); machine.write(0x032966D8,b'\x34')
    at(machine)
    return machine


@pytest.fixture
def stamp(controlled_library):
    return seed_error(controlled_library)


def at(machine, *, low=False, high=0, ring=False, outer=OUTERS[0]):
    """Declared component-only leaf context, not instruction retirement."""
    for r,v in ((0,BASE),(1,high),(4,0),(5,INDEX if ring else 0),(6,0),
                (7,RING if ring else SINGLE),(10,STACK),(13,S),(14,RLR if ring else SLR)):
        machine.cpu.set_reg(r,v)
    machine.w32(S+0x44,outer); machine.board.interrupts.depth=1
    machine.cpu.branch((LP if low else HP)|1)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def enter_original(machine, *, second=False):
    """Synthetic outer frame; each logger BL/PUSH/store/POP then runs unchanged."""
    machine.board.interrupts.mask|=2
    machine.board.interrupts.depth=0
    for r,v in ((0,0x10004009),(4,0x11223344),(5,0x55667788),(7,0xA5A5A5A5),
                (10,STACK),(13,S+0x48)):
        machine.cpu.set_reg(r,v)
    machine.cpu.branch((0x03B4A264 if second else 0x03B4A254)|1)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def stop_pair(machine, *, ring=False, post_low=False):
    # Reach the second leaf through the original first leaf, merge and marker store.
    if ring:until(machine,0x03B5CF66,budget=20,quantum=1000)
    until(machine,LP+(2 if post_low else 0),budget=20,quantum=1000)


def staged_single(machine):
    """Component-only reads plus explicit synthetic retired CPU results."""
    at(machine); high=machine.board.read(HIGH,2); at(machine,low=True,high=high)
    low=machine.board.read(LOW,2)
    machine.cpu.set_reg(0,low); machine.cpu.branch((LP+2)|1)
    return low


def advance_model(machine,ticks):
    """Explicit model epoch, not a read-time clock or CPU instruction."""
    machine.board.timers.advance(ticks)
    for endpoint in (machine.board.free_counter_alarm,machine.board.frame_clock,
                     machine.board.source1_sample,machine.board.deadline_timer,
                     machine.board.queued_timer,machine.board.source0_timer):
        endpoint.observe_epoch()
    machine.board.card_channel_transport.advance(
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs)
    machine.board.uart.advance(machine.board.timers.elapsed_ticks,machine.board.timers.epochs)


def protected(machine):
    return (architecture(machine),deepcopy(component(machine).summary()),machine.read(S,0xA0),
            machine.read(SINGLE,0x20),machine.read(RING,0x500),machine.read(INDEX,2),
            machine.read(MARKER,4),machine.board.interrupts.snapshot(),
            machine.board.timers.elapsed_ticks,machine.board.timers.epochs,
            machine.flash.snapshot(),machine.device_transaction)


def test_original_two_controlled_callers_publish_all_four_pairs(stamp):
    machine=stamp
    for second,outer in enumerate(OUTERS):
        # Fresh controlled ancestry selects the next known BL; this does not
        # pretend that unrelated B499EC/B4A822 returned during this fixture.
        machine.write(SINGLE,b'P'*0x20); machine.w32(MARKER,0xBAD0BAD0)
        before_index=machine.read(INDEX,1)[0]
        enter_original(machine,second=bool(second))
        until(machine,0x03B5CC0E,budget=20,quantum=1000)
        rows=list(component(machine).history)[2*second:2*second+2]
        assert [(r['kind'],r['outer_return']) for r in rows]==[('single',outer),('ring',outer)]
        assert all(r['frame_number']==1 for r in rows)  # Independently seeded frame1.
        record=RING+before_index*0x20
        assert machine.u32(SINGLE+4)==rows[0]['frame_number']
        assert machine.u32(record+4)==rows[1]['frame_number']
        assert machine.read(SINGLE+0xA,6)==b'\x09\xC0\x10\x12\x34\0'
        assert machine.read(record+0xA,6)==b'\x09\xC0\x10\x12\x34\0'
        assert machine.u32(MARKER)==0xABBA6556
        assert machine.read(INDEX,2)==bytes((before_index+1,8+second))
        assert machine.cpu.reg(13)==S+0x28 and machine.board.interrupts.depth==0
    assert component(machine).calls==4 and component(machine).pending is None


@pytest.mark.parametrize('ring,post_low',((False,False),(False,True),(True,False),(True,True)))
def test_actual64_and66_archives_resume_native_both_record_consumers(stamp,tmp_path,ring,post_low):
    machine=stamp; enter_original(machine); stop_pair(machine,ring=ring,post_low=post_low)
    before=architecture(machine),deepcopy(component(machine).summary())
    if post_low:
        assert component(machine).pending is None and component(machine).owns_post_low()
    else:
        assert component(machine).pending is not None and component(machine).owns_timestamp_low()
    path=tmp_path/'task1008-pair.ppst'; save_state(machine,path); restored=load_state(machine,path)
    assert (architecture(restored),component(restored).summary())==before
    until(restored,0x03B5CC0E,budget=20,quantum=1000)
    assert component(restored).calls==2 and component(restored).pending is None
    assert machine.cpu.reg(15)==LP+(2 if post_low else 0)
    assert restored.u32(SINGLE+4)==component(restored).history[0]['frame_number']
    assert restored.u32(RING+3*0x20+4)==component(restored).history[1]['frame_number']


@pytest.mark.parametrize('changed',('task','caller','width','ancestry'))
def test_exact_current_ownership_rejects_before_any_partial_sample(stamp,changed):
    machine=stamp; machine.write(SINGLE+0xA,b'\x09\xC0\x10'); width=2
    if changed=='task':machine.w32(0x2D30,TCB+0x40)
    elif changed=='caller':machine.cpu.set_reg(14,0x03B7887B)
    elif changed=='width':width=4
    else:machine.w32(S+0x54,0x03B47759)
    before=protected(machine)
    with pytest.raises(Trap):component(machine).read(HIGH,width)
    assert protected(machine)==before


def test_ring_cannot_precede_its_native_primary_publication(stamp):
    machine=stamp; at(machine,ring=True)
    before=protected(machine)
    with pytest.raises(Trap):component(machine).read(HIGH,2)
    assert protected(machine)==before


def test_new_pair_keeps_its_high_latch_across_a_positive_frame_epoch(stamp):
    machine=stamp; machine.write(SINGLE+0xA,b'\x09\xC0\x10')
    high=machine.board.read(HIGH,2)
    assert component(machine).pending['frame_number']==machine.board.frame_clock.frames==1
    # Declare the direct API read retired before advancing shared model time.
    at(machine,low=True,high=high)
    advance_model(machine,1024)
    assert machine.board.frame_clock.frames==2
    cpu_before=architecture(machine)
    assert machine.board.read(LOW,2)==1
    assert architecture(machine)==cpu_before
    record=component(machine).history[-1]
    assert record['frame_count']==record['frame_number']==1
    assert (record['high']<<16)|record['low']==1
    assert record['completed_ticks']>record['sampled_ticks']
    assert record['completed_epoch']>record['sampled_epoch']


@pytest.mark.parametrize('changed',('primary-timestamp','marker'))
def test_ring_high_rechecks_native_primary_publication_atomically(stamp,changed):
    machine=stamp; enter_original(machine)
    until(machine,0x03B5CF66,budget=20,quantum=1000)
    assert component(machine).calls==1 and machine.u32(SINGLE+4)==1
    assert machine.u32(MARKER)==0xABBA6556
    address=SINGLE+4 if changed=='primary-timestamp' else MARKER
    machine.w32(address,machine.u32(address)^1)
    # Ring initialization remains native; stop before the original HIGH LDRH.
    until(machine,HP,budget=20,quantum=1000)
    assert machine.cpu.reg(14)==RLR
    before=protected(machine)
    with pytest.raises(Trap):component(machine).read(HIGH,2)
    assert protected(machine)==before
    assert component(machine).calls==1 and component(machine).pending is None


def test_sparse_pair_never_reads_opaque_stack_or_future_record_fields(stamp,monkeypatch):
    machine=stamp; machine.write(SINGLE+0xA,b'\x09\xC0\x10'); original=machine.read
    allowed={byte for offset in (*WORDS,0x44) for byte in range(S+offset,S+offset+4)}
    def sparse(address,size):
        for byte in range(address,address+size):
            if S<=byte<S+0xA0:assert byte in allowed,'opaque stack sampled'
            if SINGLE<=byte<SINGLE+0x20:assert SINGLE+0xA<=byte<SINGLE+0xD,'unconsumed record field'
        return original(address,size)
    monkeypatch.setattr(machine,'read',sparse)
    assert staged_single(machine)==1
    assert component(machine).calls==1


@pytest.mark.parametrize('unretired',('high','low'))
def test_unretired_host_reads_cannot_be_adopted_as_native_archives(stamp,tmp_path,unretired):
    machine=stamp; machine.write(SINGLE+0xA,b'\x09\xC0\x10')
    high=machine.board.read(HIGH,2)
    if unretired=='low':at(machine,low=True,high=high); machine.board.read(LOW,2)
    with pytest.raises(ValueError):component(machine).validate_state()
    path=tmp_path/'unretired.ppst'; save_state(machine,path); before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


@pytest.mark.parametrize('address',(0x03B5D0E0,0x03B5D0E4,0x03B5D0E8))
def test_original_primary_and_marker_literals_are_pinned_before_sampling(stamp,address):
    machine=stamp; machine.write(SINGLE+0xA,b'\x09\xC0\x10')
    raw=machine.read(address,4)
    machine.memory.write_code(address,bytes((raw[0]^1,))+raw[1:])
    before=protected(machine)
    with pytest.raises(Trap):component(machine).read(HIGH,2)
    assert protected(machine)==before


def test_ring_post_low_wrong_result_rejects_overlapping_old_log_archive(stamp,tmp_path):
    machine=stamp; enter_original(machine); stop_pair(machine,ring=True,post_low=True)
    assert machine.cpu.reg(14)==RLR and component(machine).owns_post_low()
    machine.cpu.set_reg(0,machine.cpu.reg(0)^1)
    assert not component(machine).owns_post_low()
    path=tmp_path/'bad-post-low.ppst'; save_state(machine,path); before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


def test_retired_pairs_never_reopen_expired_frame_record_or_task(stamp,monkeypatch):
    machine=stamp; enter_original(machine); until(machine,0x03B5CC0E,budget=20,quantum=1000)
    machine.cpu.branch(0x50001); machine.write(S,b'X'*0xA0); machine.write(TCB,b'X'*0x40)
    machine.w32(0x2D30,0); machine.write(SINGLE,b'X'*0x20); machine.write(RING,b'X'*0x500)
    machine.write(INDEX,b'\xFF\xFF'); machine.w32(MARKER,0)
    original=machine.read
    def no_expired(address,size):
        assert not any(address<end and start<address+size for start,end in
                       ((S,S+0xA0),(TCB,TCB+0x40),(SINGLE,SINGLE+0x20),
                        (RING,RING+0x500),(INDEX,COUNT+1),(MARKER,MARKER+4)))
        return original(address,size)
    monkeypatch.setattr(machine,'read',no_expired)
    component(machine).validate_state(); json.dumps(component(machine).summary())


def test_new_owner_policy_mismatch_rejects_before_construct(stamp,tmp_path,monkeypatch):
    machine=stamp; enter_original(machine); until(machine,0x03B5CC0E,budget=20,quantum=1000)
    path=tmp_path/'old-owner-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(error_module,'POLICY','obsolete-task1008-error-log-policy'); save_state(machine,path)
    monkeypatch.setattr(state_module,'construct',lambda *a,**k:pytest.fail('old owner policy adopted'))
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before
