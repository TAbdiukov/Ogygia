"""Controlled task1002 log timestamp fixtures; never boot evidence.

Task, sparse ancestry, initialized ring header and initial gate are synthetic.
The native fixture executes only B5CFAA through the CF04 return."""
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import log_timestamp as log_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_frame_clock import seed as seed_clock, due, first_status, retire
from test_ot756_flash_execute import until


HIGH, LOW, BASE = 0x06006004, 0x06006000, 0x06006000
HIGH_PC, LOW_PC, LR = 0x03B72062, 0x03B72064, 0x03B5CFB5
TCB, STACK, SIZE, ENTRY = 0x1FFC, 0x0314E948, 0xC80, 0x03CD66DB
S, INDEX, COUNT, RING, STRIDE = 0x0314F538, 0x5564, 0x5565, 0x5064, 0x20
TAG, EVENT, ARGUMENT, MODULUS = 0xC00, 0x14, 0x14000C00, 0x297000
WORDS = {0:1, 4:EVENT, 8:TAG, 0xC:0, 0x10:0, 0x1C:EVENT, 0x20:TAG,
    0x24:0x03B5CC0F, 0x34:0x03162BD4, 0x38:ARGUMENT, 0x3C:0x03B7EB2F,
    0x40:ARGUMENT, 0x44:0x03CD6753}
CONSUMED_WORDS = frozenset(WORDS)-{0x38,0x40}


def component(machine):
    return machine.board.log_timestamp


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def advance(machine, ticks):
    machine.board.timers.advance(ticks)
    machine.board.free_counter_alarm.observe_epoch()
    machine.board.frame_clock.observe_epoch()
    machine.board.queued_timer.observe_epoch()
    machine.board.source0_timer.observe_epoch()
    machine.board.card_channel_transport.advance(
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs)
    machine.board.uart.advance(machine.board.timers.elapsed_ticks,machine.board.timers.epochs)


def at(machine, *, low=False, high=0):
    """Explicit synthetic leaf context; this does not retire an instruction."""
    for register, value in ((0,BASE), (1,high), (4,0), (5,INDEX), (6,0),
            (7,RING), (10,STACK), (13,S), (14,LR)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch((LOW_PC if low else HIGH_PC)|1)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x60000033)


def seed_log(machine):
    # Existing source1 protocol-only helpers supply a valid retired generation.
    seed_clock(machine); due(machine); first_status(machine); retire(machine)
    machine.board.queued_timer.observe_epoch(); machine.board.source0_timer.observe_epoch()
    machine.write(TCB,bytes(0x40)); machine.w32(TCB+0x18,STACK); machine.w32(TCB+0x1C,SIZE)
    machine.write(STACK,bytes(SIZE)); machine.w32(STACK,ENTRY)
    machine.w32(0x2D30,TCB); machine.write(0x2D35,b'\0')
    machine.board.interrupts.depth=1
    machine.write(S,b'\xA5'*0x48)
    for offset,value in WORDS.items():machine.w32(S+offset,value)
    machine.write(RING,b'R'*(40*STRIDE)); machine.write(INDEX,bytes((3,7)))
    record=RING+3*STRIDE
    machine.write(record+0xA,TAG.to_bytes(2,'little')); machine.write(record+0xC,bytes((EVENT,)))
    at(machine)
    return machine


@pytest.fixture
def stamp(controlled_library):
    return seed_log(controlled_library)


def protected(machine):
    return (architecture(machine),deepcopy({k:v for k,v in vars(component(machine)).items()
            if k not in ('machine','firmware')}),
        machine.read(S,0x48),machine.read(RING,40*STRIDE),machine.read(INDEX,2),
        machine.board.interrupts.snapshot(),machine.board.timers.elapsed_ticks,
        machine.board.timers.epochs,machine.flash.snapshot(),machine.device_transaction)


def staged_pair(machine):
    """Direct component reads plus declared synthetic retired CPU results."""
    at(machine); high=machine.board.read(HIGH,2); at(machine,low=True,high=high)
    low=machine.board.read(LOW,2)
    machine.cpu.set_reg(0,low); machine.cpu.branch((LOW_PC+2)|1)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x60000033)
    return (high<<16)|low


def enter_original_remainder(machine):
    # Isolation prerequisite, not a claim that this task is an IRQ handler.
    machine.board.interrupts.mask|=2
    for register,value in ((0,0x12345678),(4,0),(5,INDEX),(6,0),(7,RING),(10,STACK),(13,S)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(0x03B5CFAB)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def coherent_arguments(machine, *, tag, event, caller_return):
    """Synthetic mode0 argument/record relationship, not a new native call."""
    for offset,value in ((4,event),(8,tag),(0x1C,event),(0x20,tag),(0x44,caller_return)):
        machine.w32(S+offset,value)
    record=RING+machine.read(INDEX,1)[0]*STRIDE
    machine.write(record+0xA,tag.to_bytes(2,'little'))
    machine.write(record+0xC,bytes((event,)))


def test_reads_return_only_latched_input_without_cpu_ring_time_or_nor_writes(stamp):
    machine=stamp
    # Application metadata is coherent ownership data, not a hardware-ready ID.
    coherent_arguments(machine,tag=0x1234,event=7,caller_return=0x03CD6793)
    machine.w32(S+0x38,0x76543210); machine.w32(S+0x40,0xFEDCBA98)
    before=architecture(machine),machine.read(RING,0x500),machine.read(INDEX,2)
    clock_before=machine.board.timers.elapsed_ticks,machine.board.timers.epochs,machine.flash.snapshot()
    high=machine.board.read(HIGH,2)
    assert high==0 and component(machine).calls==0
    assert (architecture(machine),machine.read(RING,0x500),machine.read(INDEX,2))==before
    at(machine,low=True,high=high)
    cpu_before=architecture(machine)
    assert machine.board.read(LOW,2)==1
    assert architecture(machine)==cpu_before and component(machine).calls==1
    record=component(machine).history[-1]
    assert (record['tag'],record['event'],record['caller_return'])==(0x1234,7,0x03CD6793)
    assert (machine.board.timers.elapsed_ticks,machine.board.timers.epochs,machine.flash.snapshot())==clock_before
    json.dumps(component(machine).summary())


def test_original_leaf_merge_and_caller_publish_timestamp_and_retire_native_frame(stamp):
    machine=stamp; record=RING+3*STRIDE
    before=machine.read(RING,0x500); flash=machine.flash.snapshot()
    enter_original_remainder(machine)
    until(machine,0x03B5CC0E,budget=80,quantum=8)
    result=component(machine).history[-1]['frame_number']
    expected=bytearray(before)
    expected[3*STRIDE:3*STRIDE+4]=(0x12345678).to_bytes(4,'little')
    expected[3*STRIDE+4:3*STRIDE+8]=result.to_bytes(4,'little')
    expected[3*STRIDE+0xF]=0
    assert machine.read(RING,0x500)==bytes(expected)
    assert machine.u32(record+4)==result and machine.read(INDEX,2)==bytes((4,8))
    assert component(machine).calls==1 and component(machine).pending is None
    assert machine.cpu.reg(13)==S+0x28 and machine.board.interrupts.depth==0
    assert machine.cpu.reg(4)==0xA5A5A5A5 and machine.cpu.reg(5)==0xA5A5A5A5
    assert machine.cpu.reg(6)==EVENT and machine.cpu.reg(7)==TAG
    after=machine.flash.snapshot()
    assert {k:v for k,v in after.items() if k!='elapsed_ticks'}=={k:v for k,v in flash.items() if k!='elapsed_ticks'}


@pytest.mark.parametrize('boundary',(LOW_PC,LOW_PC+2))
def test_actual_post_read_archive_resumes_original_consumer_without_cpu_repair(stamp,tmp_path,boundary):
    machine=stamp; enter_original_remainder(machine)
    until(machine,boundary,budget=80,quantum=8)
    before=architecture(machine),deepcopy(component(machine).summary())
    if boundary==LOW_PC:
        assert component(machine).pending is not None and machine.cpu.reg(1)==component(machine).pending['high']
    else:
        assert component(machine).pending is None and machine.cpu.reg(0)==component(machine).history[-1]['low']
    path=tmp_path/'native-log-read.ppst'; save_state(machine,path); restored=load_state(machine,path)
    assert (architecture(restored),component(restored).summary())==before
    until(restored,0x03B5CC0E,budget=80,quantum=8)
    assert component(restored).calls==1
    assert restored.u32(RING+3*STRIDE+4)==component(restored).history[-1]['frame_number']


@pytest.mark.parametrize('frame_count',(0xFFFF,MODULUS-1))
def test_latched_words_remain_coherent_across_epoch_and_modulo_wrap(stamp,frame_count):
    machine=stamp; clock=machine.board.frame_clock
    advance(machine,(frame_count-clock.frames)*1024)
    at(machine); high=machine.board.read(HIGH,2); at(machine,low=True,high=high)
    advance(machine,1024)
    assert machine.board.read(LOW,2)==(frame_count%MODULUS)&0xFFFF
    record=component(machine).history[-1]
    assert record['frame_number']==frame_count%MODULUS
    assert (record['high']<<16)|record['low']==frame_count%MODULUS
    assert record['completed_ticks']>record['sampled_ticks']


@pytest.mark.parametrize('changed',('caller','task','frame','ring-index','tag','width','foreign-lease','image'))
def test_live_logger_ownership_rejects_before_guest_or_component_mutation(stamp,changed):
    machine=stamp; address,width=HIGH,2
    if changed=='caller':machine.cpu.set_reg(14,0x03B7887B)
    elif changed=='task':
        other=TCB+0x40; machine.write(other,bytes(0x40))
        machine.w32(other+0x18,0x38000); machine.w32(other+0x1C,0x1000); machine.w32(0x2D30,other)
    elif changed=='frame':machine.w32(S+0x44,0x03CD6755)
    elif changed=='ring-index':machine.write(INDEX,bytes((40,)))
    elif changed=='tag':machine.write(RING+3*STRIDE+0xA,b'\x01\x0C')
    elif changed=='width':width=4
    elif changed=='foreign-lease':machine.device_transaction=(machine.board,HIGH,HIGH+2)
    else:
        image=machine.firmware; raw=image.data[:-1]+bytes((image.data[-1]^1,))
        object.__setattr__(image,'data',raw); object.__setattr__(image,'file_data',raw)
    before=protected(machine)
    with pytest.raises(Trap):component(machine).read(address,width)
    assert protected(machine)==before


@pytest.mark.parametrize('changed',('high-result','ring-index','frame'))
def test_pending_low_rechecks_latched_owner_without_partial_retirement(stamp,changed):
    machine=stamp; high=machine.board.read(HIGH,2); at(machine,low=True,high=high)
    if changed=='high-result':machine.cpu.set_reg(1,high^1)
    elif changed=='ring-index':machine.write(INDEX,bytes((4,)))
    else:machine.w32(S+0x24,0x03B5CC11)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.read(LOW,2)
    assert protected(machine)==before and component(machine).calls==0


def test_sparse_owner_does_not_read_opaque_frame_or_ring_fields(stamp,monkeypatch):
    machine=stamp; read=machine.read; allowed=set()
    for offset in CONSUMED_WORDS:allowed.update(range(S+offset,S+offset+4))
    allowed.update(range(INDEX,COUNT+1)); allowed.update(range(RING+3*STRIDE+0xA,RING+3*STRIDE+0xD))
    def sparse(address,width):
        for byte in range(address,address+width):
            if S<=byte<S+0x48 or RING<=byte<RING+0x500 or INDEX<=byte<=COUNT:
                assert byte in allowed,'opaque log frame/ring read'
        return read(address,width)
    monkeypatch.setattr(machine,'read',sparse)
    assert staged_pair(machine)==1


@pytest.mark.parametrize('unretired',('high','low'))
def test_unretired_host_reads_are_not_resumable_archives(stamp,tmp_path,unretired):
    machine=stamp; high=machine.board.read(HIGH,2)
    if unretired=='low':at(machine,low=True,high=high); machine.board.read(LOW,2)
    with pytest.raises(ValueError):component(machine).validate_state()
    path=tmp_path/'unretired-log.ppst'; save_state(machine,path); before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


def test_retired_scalar_history_never_reopens_log_frame_ring_or_task(stamp,monkeypatch):
    machine=stamp; staged_pair(machine); machine.cpu.branch(0x50001)
    machine.write(S,b'R'*0x48); machine.write(RING,b'R'*0x500); machine.write(INDEX,b'\xFF\xFF')
    machine.write(TCB,b'R'*0x40); machine.w32(0x2D30,0)
    read=machine.read
    def no_expired(address,width):
        assert not any(address<end and start<address+width for start,end in (
            (S,S+0x48),(RING,RING+0x500),(INDEX,COUNT+1),(TCB,TCB+0x40)))
        return read(address,width)
    monkeypatch.setattr(machine,'read',no_expired)
    component(machine).validate_state(); json.dumps(component(machine).summary())


def test_old_policy_rejects_before_replacement_construction(stamp,tmp_path,monkeypatch):
    machine=stamp; staged_pair(machine); path=tmp_path/'old-log-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(log_module,'POLICY','obsolete-log-policy'); save_state(machine,path)
    monkeypatch.setattr(state_module,'construct',lambda *a,**k:pytest.fail('old policy adopted'))
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


def test_retired_record_cannot_forge_frame_count_with_matching_split_words(stamp):
    machine=stamp; staged_pair(machine); advance(machine,1024)
    record=component(machine).history[-1]; record['frame_count']+=1; record['frame_number']+=1
    record['high']=record['frame_number']>>16; record['low']=record['frame_number']&0xFFFF
    before=protected(machine)
    with pytest.raises(ValueError):component(machine).validate_state()
    assert protected(machine)==before


@pytest.mark.parametrize('sequence',('low-without-high','repeat-high'))
def test_read_protocol_has_no_unowned_or_repeated_partial_success(stamp,sequence):
    machine=stamp
    if sequence=='repeat-high':machine.board.read(HIGH,2)
    else:at(machine,low=True)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.read(HIGH if sequence=='repeat-high' else LOW,2)
    assert protected(machine)==before
