"""Finite two-pass fixtures; second pass has no reset-run claim.

Requires the companion minimal existing-fixture update before promotion. Unit
helpers explicitly synthesize outer ancestry/retirement; original-word fixtures
execute both real B4/B2 services. No digest or initializer result is supplied.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import serial_material_reply as reply_module
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_serial_material_reply import (seed,at,select,complete_unit,pending,
    advance,protected,enter_original,S,STACK,SIZE,TCB,BASE,D,PAIR,OUTPUT)
from test_ot756_flash_execute import until

CALLS=(0x03CD7166,0x03CD7180)
RETURNS=(0x03CD716B,0x03CD7185)


def next_query(machine,command,pass_index):
    # Explicit controlled outer ancestry. Native CD7000 entry construction is
    # separately checked below; this helper does not claim to execute it.
    machine.w32(S+0xB4,RETURNS[pass_index])
    machine.w32(D,S+4)
    machine.board.configuration[0x060080AC]=3
    select(machine,command)
    at(machine,0x1632A)


def first_pass_units(machine):
    for command in (0xB4,0xB2):
        next_query(machine,command,0)
        complete_unit(machine)
    assert machine.board.serial.material_reply.calls==2


def all_units(machine):
    values=[]
    for index in range(4):
        next_query(machine,0xB4 if index%2==0 else 0xB2,index//2)
        values.append(complete_unit(machine))
    return values


def test_exact_two_passes_return_same_external_word_and_retire_four_typed_records(controlled_library):
    machine=seed(controlled_library)
    values=all_units(machine); endpoint=machine.board.serial.material_reply
    assert values==[(PAIR>>16).to_bytes(2,'big'),(PAIR&0xffff).to_bytes(2,'big')]*2
    assert endpoint.calls==4 and endpoint.phase=='idle'
    assert endpoint.owner is endpoint.pending is None
    assert [r['pass_index'] for r in endpoint.history]==[0,0,1,1]
    assert [r['initializer_call'] for r in endpoint.history]==[CALLS[0]]*2+[CALLS[1]]*2
    assert [r['initializer_return'] for r in endpoint.history]==[RETURNS[0]]*2+[RETURNS[1]]*2
    assert [r['request'] for r in endpoint.history]==[0xB4,0xB2,0xB4,0xB2]
    assert len({(r['sp'],r['tcb'],r['descriptor'],r['handle'],r['source']) for r in endpoint.history})==1
    endpoint.validate_state()


@pytest.mark.parametrize('pass_index',(0,1))
def test_original_initializer_bl_and_callee_push_construct_exact_saved_return(controlled_library,pass_index):
    machine=seed(controlled_library)
    machine.w32(S+0xB4,0xA5A5A5A5)
    # The original BL then PUSH{r2,r3,r4,r5,r6,lr} are the only guest work.
    # Stop before the original expected-record lookup; no library result seeded.
    machine.cpu.set_reg(13,S+0xB8)
    machine.cpu.branch(CALLS[pass_index]|1)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(machine,0x03CD7002,budget=10,quantum=10)
    assert machine.cpu.reg(13)==S+0xA0
    assert machine.cpu.reg(14)==RETURNS[pass_index]
    assert machine.u32(S+0xB4)==RETURNS[pass_index]
    assert machine.board.serial.material_reply.calls==0


def test_original_second_word_call_runs_both_services_after_retired_first_pass(controlled_library):
    machine=seed(controlled_library)
    enter_original(machine)
    until(machine,0x03CDA748,budget=1000,quantum=100)
    assert machine.board.serial.material_reply.calls==2
    # Second initialized ancestor is controlled; inner queue/clocks/read/merge/
    # release/cleanup/POP execute from the unchanged original B4A62E routine.
    machine.w32(S+0xB4,RETURNS[1]);enter_original(machine)
    until(machine,0x03CDA748,budget=1000,quantum=100)
    endpoint=machine.board.serial.material_reply
    assert endpoint.calls==4 and endpoint.owner is endpoint.pending is None
    assert machine.read(OUTPUT,4)==PAIR.to_bytes(4,'little')
    assert machine.cpu.reg(0)==0 and machine.cpu.reg(13)==S+0x50
    assert machine.board.interrupts.depth==0 and not machine.board.requested_clock_mask&0x10
    assert [r['initializer_return'] for r in endpoint.history]==[RETURNS[0]]*2+[RETURNS[1]]*2
    assert machine.board.serial.receive_error.attempt_count==0
    endpoint.validate_state()


@pytest.mark.parametrize('boundary',(0x16378,0x163D2,0x163F0))
def test_native_second_pass_archives_resume_replacement_without_cpu_repair(controlled_library,tmp_path,boundary):
    machine=seed(controlled_library);first_pass_units(machine)
    machine.w32(S+0xB4,RETURNS[1]);enter_original(machine)
    until(machine,boundary,budget=1000,quantum=20)
    endpoint=machine.board.serial.material_reply
    assert (endpoint.owner or endpoint.history[-1])['pass_index']==1
    state=tmp_path/'second-pass.ppst';save_state(machine,state);before=protected(machine)
    restored=load_state(machine,state)
    assert restored is not machine and protected(restored)==before
    until(restored,0x03CDA748,budget=1000,quantum=100)
    assert restored.board.serial.material_reply.calls==4
    assert restored.read(OUTPUT,4)==PAIR.to_bytes(4,'little')
    assert protected(machine)==before


@pytest.mark.parametrize('changed',('early-second-return','repeated-first-return','maintenance-return',
    'context','skipped-b2','different-handle'))
def test_second_pass_requires_exact_order_initialized_context_return_and_first_lineage(controlled_library,changed):
    machine=seed(controlled_library)
    if changed=='early-second-return':
        machine.w32(S+0xB4,RETURNS[1])
    elif changed=='skipped-b2':
        complete_unit(machine)
        next_query(machine,0xB4,1)
    else:
        first_pass_units(machine);next_query(machine,0xB4,1)
        if changed=='repeated-first-return':machine.w32(S+0xB4,RETURNS[0])
        elif changed=='maintenance-return':machine.w32(S+0xB4,0x03CD69BF)
        elif changed=='context':machine.w32(S+0x64,0x32ED8)
        else:
            other=D+0x10
            for offset,value in ((0,S+4),(4,0x03BBA965),(8,0x03BBA983),(0xC,0x70001)):
                machine.w32(other+offset,value)
            machine.w32(D+0x20,other);machine.w32(0x03168244,2)
            machine.w32(S+0x14,2);machine.cpu.set_reg(4,other)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.serial.write(BASE,2,0)
    assert protected(machine)==before


def test_fifth_query_is_strict_even_with_valid_initializer_return_and_old_frame(controlled_library):
    machine=seed(controlled_library);all_units(machine)
    next_query(machine,0xB4,1);before=protected(machine)
    with pytest.raises(Trap):machine.board.serial.write(BASE,2,0)
    assert protected(machine)==before


@pytest.mark.parametrize('changed',('pass-bool','call','return','request','previous-cleanup'))
def test_retired_pass_provenance_is_typed_ordered_and_monotonic(controlled_library,changed):
    machine=seed(controlled_library);all_units(machine)
    endpoint=machine.board.serial.material_reply;record=endpoint.history[2]
    if changed=='pass-bool':record['pass_index']=True
    elif changed=='call':record['initializer_call']=CALLS[0]
    elif changed=='return':record['initializer_return']=RETURNS[0]
    elif changed=='request':record['request']=0xB2
    else:
        record['started_ticks']=endpoint.history[0]['cleanup_ticks']
        record['started_epoch']=endpoint.history[0]['cleanup_epoch']
    before=deepcopy(endpoint.history)
    with pytest.raises(ValueError):endpoint.validate_state()
    assert endpoint.history==before


@pytest.mark.parametrize('changed',('pass','return','context'))
def test_pending_second_pass_rechecks_return_and_context_without_completing_on_change(controlled_library,changed):
    machine=seed(controlled_library);first_pass_units(machine);next_query(machine,0xB4,1)
    pending(machine);endpoint=machine.board.serial.material_reply
    if changed=='pass':endpoint.owner['pass_index']=0
    elif changed=='return':machine.w32(S+0xB4,RETURNS[0])
    else:machine.w32(S+0x64,0x32ED8)
    before=deepcopy((endpoint.owner,endpoint.pending,endpoint.tx_bytes,endpoint.rx_bytes,endpoint.history))
    with pytest.raises(Trap):advance(machine)
    assert (endpoint.owner,endpoint.pending,endpoint.tx_bytes,endpoint.rx_bytes,endpoint.history)==before


def test_all_retired_frames_descriptors_and_tcb_expire_without_ram_reads(controlled_library,monkeypatch):
    machine=seed(controlled_library);all_units(machine)
    machine.cpu.branch(0x03CD7001)
    machine.write(S,b'\xCC'*0xB8);machine.write(D,b'\xEE'*0x2C);machine.write(TCB,b'\xDD'*0x40)
    machine.w32(0x2D30,0)
    def forbidden(*args):pytest.fail('retired two-pass history reopened expired ownership')
    monkeypatch.setattr(machine,'read',forbidden)
    endpoint=machine.board.serial.material_reply
    endpoint.validate_state();assert len(endpoint.summary()['history'])==4


def test_v1_archive_policy_rejects_before_constructing_replacement(controlled_library,tmp_path,monkeypatch):
    machine=seed(controlled_library)
    with monkeypatch.context() as patch:
        patch.setattr(reply_module,'POLICY','ot756-task1002-native-b4-b2-material-replies-v1')
        state=tmp_path/'old-serial-policy.ppst';save_state(machine,state)
    before=protected(machine)
    def forbidden(*args,**kwargs):pytest.fail('old policy constructed replacement')
    monkeypatch.setattr('ot756.state.construct',forbidden)
    with pytest.raises(ValueError,match='different device'):load_state(machine,state)
    assert protected(machine)==before
