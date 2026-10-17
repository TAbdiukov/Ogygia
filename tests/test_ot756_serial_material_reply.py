"""Controlled serial material fixtures, separate from original-reset evidence.

Optional data, native1002 TCB/stack, descriptor and upper caller ancestry are
explicitly synthetic. Native fixtures execute original B4A62E and both B4/B2
services through their actual return, stopping before allocation/correction/hash.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import serial_material_reply as reply_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import until
from test_ot756_serial_rx_error import e0 as e0_fixture, drained as drain_e0, at as at_e0

S, STACK, SIZE, TCB, ENTRY = 0x0314F468, 0x0314E948, 0xC80, 0x1FFC, 0x03CD66DB
BASE, D, SOURCE, OUTPUT = 0x06009800, 0x03168314, S+0x38, S+0x5C
PAIR = 0xA1B2C3D4
FIXED = {0xC:1,0x10:2,0x14:1,0x1C:1,0x20:2,0x34:0x03B4A617,
    0x3C:OUTPUT,0x4C:0x03CDA749,0x60:0,0x74:0x03CD7EE9,
    0x64:0x32EDC,0x7C:0x03CD6FD7,0x94:0x32EB4,0x98:0x32E40,0x9C:0x03CD7069,
    0xB4:0x03CD716B}


def architecture(m):return export_context(m.cpu.save(),m.cpu)


def at(m,pc):
    e=m.board.serial.material_reply
    request=0xB4 if e.calls%2==0 else 0xB2
    remaining=len(e.rx_bytes)
    for r,v in ((0,0x200 if pc==0x163EE else 0 if pc==0x1632A else BASE+0x10),
            (1,SOURCE+3-remaining if pc==0x163D0 else BASE),(2,3),
            (3,request if pc==0x16344 else 1),(4,D),
            (5,SOURCE+1 if pc==0x16344 else 0 if pc in (0x1635E,0x163EE) else
               2 if pc==0x163BE else remaining if pc in (0x163DA,0x163D0) else D),
            (6,BASE if pc in (0x163DA,0x163D0,0x163EE) else 1),(7,2),(10,STACK),
            (13,S),(14,0x163E7 if pc==0x163EE else 0x16327)):
        m.cpu.set_reg(r,v)
    if pc==0x16344:m.cpu.set_reg(2,1)
    if pc==0x1635E:m.cpu.set_reg(2,3-len(e.tx_bytes))
    pointer=SOURCE if pc in (0x1632A,0x16330,0x16332,0x1634C) else (
        SOURCE+4-remaining if pc==0x163D0 else SOURCE+3-remaining if pc==0x163DA else
        SOURCE+3 if pc==0x163EE else SOURCE+1)
    m.w32(S+0x18,pointer)
    m.board.interrupts.depth=0 if pc in (0x16394,0x1639A) else 1
    m.cpu.branch(pc|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)


def seed(m,pair=PAIR):
    m.profile=replace(m.profile,virtual_property_pair=pair)
    serial=m.board.serial
    serial.initialized=True;serial.phase='idle'
    serial.material_reply=reply_module.SerialMaterialReply(m,serial)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB)):
        m.w32(address,value)
    m.write(0x2D35,b'\0')
    # Native continuation002 has completed interrupt setup with control0.
    # 0x14 is not a valid archived interrupt-control value.
    m.board.interrupts.initialization_control=0
    m.board.requested_clock_mask=0x10
    m.board.configuration.update({0x06002024:0x8A6A,0x060080AC:3})
    m.write(D,bytes(0x2C))
    for offset,value in ((0,S+4),(4,0x03BBA965),(8,0x03BBA983),(0xC,0x70001),
            (0x20,D),(0x24,0x8000)):
        m.w32(D+offset,value)
    m.w32(0x03168244,1)
    for offset,value in FIXED.items():m.w32(S+offset,value)
    select(m,0xB4);at(m,0x1632A)
    return m


def select(m,command):
    m.write(SOURCE,bytes((command,0x91,0xE7)))
    m.w32(S+0x24,OUTPUT+(2 if command==0xB4 else 0))
    m.w32(S+0x44,0x03B4A63B if command==0xB4 else 0x03B4A647)


def begin(m):
    at(m,0x1632A);m.board.serial.write(BASE,2,0)


def pending(m):
    begin(m);at(m,0x16344)
    m.board.serial.write(BASE+8,2,m.read(SOURCE,1)[0])
    for _ in range(2):
        at(m,0x1635E);m.board.serial.write(BASE+8,2,0)
    m.w32(D+0x28,3);at(m,0x16378)
    m.board.serial.write(BASE,2,1)
    # Unit-only synthetic retired STRH boundary; archive positives below execute it.
    m.cpu.branch(0x1637B)


def advance(m):m.board.serial.advance(1)


def cleanup(m,*,retire=True):
    m.w32(D,0);m.board.configuration[0x060080AC]=0x8003
    at(m,0x163EE);m.board.serial.write(BASE,2,0x200)
    if retire:m.cpu.branch(0x163F1)


def complete_unit(m,*,retire=True):
    pending(m);e=m.board.serial.material_reply
    before=architecture(m),m.read(SOURCE,3),m.read(OUTPUT,4)
    at(m,0x16394);assert m.board.serial.read(BASE+4,2)==0
    m.board.serial.advance(0);assert e.phase=='busy'
    advance(m);assert m.board.serial.read(BASE+4,2)==3
    e.observe_epoch();assert m.board.serial.read(BASE+4,2)==3
    at(m,0x163BE);assert m.board.serial.read(BASE+0x14,1)==0
    values=[]
    for remaining in (2,1):
        at(m,0x163DA);assert m.board.serial.read(BASE+4,2)==remaining
        at(m,0x163D0);values.append(m.board.serial.read(BASE+0x14,1))
    # API calls return bytes only. The actual STRBs/BE word merge are tested natively.
    assert m.read(SOURCE,3)==before[1] and m.read(OUTPUT,4)==before[2]
    cleanup(m,retire=retire)
    return bytes(values)


def protected(m):
    return (architecture(m),m.read(S,0xB8),m.read(D,0x2C),m.read(TCB,0x40),
        m.board.interrupts.snapshot(),m.board.requested_clock_mask,m.device_transaction,
        deepcopy(m.board.serial.material_reply.summary()),deepcopy(m.board.serial.receive_error.summary()),
        m.flash.snapshot())


def enter_original(m):
    # Only outer ancestry/descriptor/task are supplied. Original B4A62E/B4A5FC/
    # copied162D8 PUSHs and command stores must reconstruct all inner frames.
    m.write(S,b'\xA5'*0x50)
    m.w32(D,0);m.w32(D+0x20,0);m.w32(D+0x28,0)
    m.board.configuration[0x060080AC]=0x8003
    m.board.requested_clock_mask=0;m.board.interrupts.depth=0
    for r,v in ((0,OUTPUT),(1,0x12345678),(2,0x55),(3,0xA5A5A599),(4,0xDEAD1234),
            (5,0),(6,0x11223344),(7,0x55667788),(10,STACK),(13,S+0x50),(14,0x03CDA749)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x03B4A62F);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)


@pytest.mark.parametrize('pair',(0,PAIR))
def test_explicit_word_pair_uses_three_clocks_then_two_be_bytes_without_guest_writes(controlled_library,pair):
    m=seed(controlled_library,pair);e=m.board.serial.material_reply
    assert complete_unit(m)==(pair>>16).to_bytes(2,'big')
    m.w32(D,S+4);m.board.configuration[0x060080AC]=3;select(m,0xB2)
    assert complete_unit(m)==(pair&0xFFFF).to_bytes(2,'big')
    assert e.calls==2 and e.owner is e.pending is None
    assert [r['request'] for r in e.history]==[0xB4,0xB2]
    assert [r['reply'] for r in e.history]==[pair>>16,pair&0xFFFF]
    assert m.board.serial.transfer_count==m.board.serial.total_bytes==0
    assert m.board.serial.receive_error.attempt_count==0


@pytest.mark.parametrize('value',(True,1.0,-1,1<<32))
def test_profile_pair_requires_optional_exact_u32(controlled_library,value):
    with pytest.raises(ValueError):replace(controlled_library.profile,virtual_property_pair=value)


def test_default_disabled_has_no_reply_input(controlled_library):
    m=seed(controlled_library,None);before=protected(m)
    with pytest.raises(Trap,match='disabled'):m.board.serial.write(BASE,2,0)
    assert protected(m)==before


@pytest.mark.parametrize('pair',(PAIR,0x000100FE))
def test_original_two_query_word_function_constructs_clocks_drains_merges_cleans_and_returns(controlled_library,pair):
    m=seed(controlled_library,pair);enter_original(m)
    before_flash=m.flash.snapshot();saved_r4=m.cpu.reg(4)
    neighbors=m.read(OUTPUT-1,1),m.read(OUTPUT+4,1)
    until(m,0x03CDA748,budget=1000,quantum=100)
    e=m.board.serial.material_reply
    assert m.cpu.reg(0)==0 and m.cpu.reg(13)==S+0x50 and m.cpu.reg(4)==saved_r4
    assert m.read(OUTPUT,4)==pair.to_bytes(4,'little')
    assert (m.read(OUTPUT-1,1),m.read(OUTPUT+4,1))==neighbors
    assert e.calls==2 and e.phase=='idle' and e.owner is e.pending is None
    assert [r['request'] for r in e.history]==[0xB4,0xB2]
    assert m.u32(D)==m.u32(D+0x20)==0 and m.u32(D+0x28)==3
    assert not m.board.requested_clock_mask&0x10
    assert m.board.configuration[0x060080AC]==0x8003 and m.board.interrupts.depth==0
    assert m.board.serial.transfer_count==m.board.serial.receive_error.attempt_count==0
    after_flash=m.flash.snapshot()
    assert {k:v for k,v in after_flash.items() if k!='elapsed_ticks'}=={
        k:v for k,v in before_flash.items() if k!='elapsed_ticks'}
    e.validate_state()


@pytest.mark.parametrize('boundary',(0x16378,0x163D2,0x163F0))
def test_actual_original_queue_mid_fifo_and_cleanup_archives_resume_replacement_only(controlled_library,tmp_path,boundary):
    m=seed(controlled_library);enter_original(m)
    until(m,boundary,budget=1000,quantum=20)
    if boundary==0x163D2:
        assert m.cpu.reg(2)==PAIR>>24 and m.board.serial.material_reply.rx_bytes==[(PAIR>>16)&255]
        assert m.read(SOURCE+1,1)==b'\xA5'  # Original following STRB has not run.
    if boundary==0x16378:assert m.board.serial.material_reply.tx_bytes==[0xB4,0,0]
    path=tmp_path/'material.ppst';save_state(m,path);old=protected(m)
    restored=load_state(m,path);assert protected(restored)==old
    assert restored.board.serial.material_reply.transport is restored.board.serial
    until(restored,0x03CDA748,budget=1000,quantum=100)
    assert restored.read(OUTPUT,4)==PAIR.to_bytes(4,'little') and restored.cpu.reg(0)==0
    assert restored.board.serial.material_reply.calls==2 and protected(m)==old


def test_sparse_owner_never_reads_future_reply_padding_or_opaque_saved_fields(controlled_library,monkeypatch):
    m=seed(controlled_library);read=m.read
    offsets=(0xC,0x10,0x14,0x18,0x1C,0x20,0x24,0x34,0x3C,0x44,0x4C,
             0x60,0x64,0x74,0x7C,0x94,0x98,0x9C,0xB4)
    allowed={S+0x38}
    for offset in offsets:allowed.update(range(S+offset,S+offset+4))
    def sparse(address,size):
        if address<S+0xB8 and S<address+size:
            assert all(x in allowed for x in range(address,address+size)),'uninitialized or opaque ownership read'
        return read(address,size)
    monkeypatch.setattr(m,'read',sparse)
    begin(m);at(m,0x16344);m.board.serial.write(BASE+8,2,0xB4)


@pytest.mark.parametrize('changed',('caller','parent','word-return','material-return','tcb',
    'descriptor','pointer','clock','gate','code'))
def test_exact_live_ownership_guards_reject_before_queue_mutation(controlled_library,changed):
    m=seed(controlled_library)
    if changed=='caller':m.w32(S+0x34,0x03B4A5B3)
    elif changed=='parent':m.w32(S+0x44,0x03B4A647)
    elif changed=='word-return':m.w32(S+0x4C,0x03CDA74B)
    elif changed=='material-return':m.w32(S+0x7C,0x03CD6FBF)
    elif changed=='tcb':m.w32(0x2D30,TCB+0x40)
    elif changed=='descriptor':m.w32(D,S)
    elif changed=='pointer':m.w32(S+0x18,SOURCE+1)
    elif changed=='clock':m.board.requested_clock_mask=0
    elif changed=='gate':m.board.interrupts.depth=0
    else:m.memory.write_code(0x1632A,b'\0\0')
    before=protected(m)
    with pytest.raises(Trap):m.board.serial.write(BASE,2,0)
    assert protected(m)==before


@pytest.mark.parametrize('address,width',((BASE,1),(BASE,2.0),(float(BASE),2),(BASE+2,2)))
def test_unknown_extent_or_type_is_not_a_reply_route(controlled_library,address,width):
    m=seed(controlled_library);before=protected(m)
    with pytest.raises(Trap):m.board.serial.material_reply.write(address,width,0)
    assert protected(m)==before


@pytest.mark.parametrize('kind',('foreign-board','wrong-end','bool-bound','read-lease'))
def test_only_exact_native_board_halfword_write_lease_is_admissible(controlled_library,kind):
    m=seed(controlled_library)
    if kind=='foreign-board':m.device_transaction=(object(),BASE,BASE+2)
    elif kind=='wrong-end':m.device_transaction=(m.board,BASE,BASE+4)
    elif kind=='bool-bound':m.device_transaction=(m.board,True,BASE+2)
    else:
        begin(m);at(m,0x16332);m.device_transaction=(m.board,BASE+4,BASE+6)
    before=protected(m)
    with pytest.raises(Trap):
        if kind=='read-lease':m.board.serial.read(BASE+4,2)
        else:m.board.serial.write(BASE,2,0)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('command','frame','configured-pair'))
def test_pending_positive_epoch_rechecks_live_inputs_without_completion_on_toctou(controlled_library,changed):
    m=seed(controlled_library);pending(m)
    if changed=='command':m.write(SOURCE,b'\xB2')
    elif changed=='frame':m.w32(S+0x94,0x32EB8)
    else:m.profile=replace(m.profile,virtual_property_pair=PAIR^0x10000)
    e=m.board.serial.material_reply;old=deepcopy((e.pending,e.tx_bytes,e.rx_bytes,e.calls,e.history))
    with pytest.raises(Trap):advance(m)
    assert (e.pending,e.tx_bytes,e.rx_bytes,e.calls,e.history)==old


@pytest.mark.parametrize('changed',('bool-byte','overdue','wrong-reply','receipt-value'))
def test_malformed_protocol_states_reject_without_live_adoption(controlled_library,tmp_path,changed):
    m=seed(controlled_library);pending(m);e=m.board.serial.material_reply
    if changed=='bool-byte':e.tx_bytes[1]=False
    elif changed=='overdue':e.pending['due_ticks']=e.last_ticks
    elif changed=='wrong-reply':advance(m);e.rx_bytes[2]^=1
    else:e.receipt['value']=True
    with pytest.raises(ValueError):e.validate_state()
    path=tmp_path/'invalid.ppst';save_state(m,path);old=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==old


@pytest.mark.parametrize('site',(0x163BE,0x163D0))
def test_unretired_host_fifo_read_cannot_be_archived_as_native_consumption(controlled_library,tmp_path,site):
    m=seed(controlled_library);pending(m);advance(m)
    at(m,0x163BE);m.board.serial.read(BASE+0x14,1)
    if site==0x163D0:
        at(m,site);m.board.serial.read(BASE+0x14,1)
    e=m.board.serial.material_reply
    with pytest.raises(ValueError):e.validate_state()
    path=tmp_path/'unretired.ppst';save_state(m,path);old=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==old


def test_retired_history_does_not_reopen_expired_descriptor_frame_or_reply_bytes(controlled_library,monkeypatch):
    m=seed(controlled_library);complete_unit(m);e=m.board.serial.material_reply
    m.cpu.branch(0x03CD7001);m.write(S,b'\xCC'*0xA0);m.write(D,b'\xEE'*0x2C)
    read=m.read
    def expired(address,size):
        assert not (address<S+0xA0 and S<address+size),'retired frame reread'
        assert not (address<D+0x2C and D<address+size),'retired descriptor reread'
        return read(address,size)
    monkeypatch.setattr(m,'read',expired)
    e.validate_state();assert e.history[-1]['reply']==PAIR>>16


def test_policy_incompatibility_rejects_before_constructing_replacement(controlled_library,tmp_path,monkeypatch):
    m=seed(controlled_library);enter_original(m);until(m,0x16378,budget=1000)
    path=tmp_path/'policy.ppst';save_state(m,path)
    monkeypatch.setattr(reply_module,'POLICY',reply_module.POLICY+'-foreign')
    old=protected(m)
    def forbidden(*args,**kwargs):pytest.fail('incompatible policy constructed a machine')
    monkeypatch.setattr('ot756.state.construct',forbidden)
    with pytest.raises(ValueError,match='different device'):load_state(m,path)
    assert protected(m)==old


@pytest.mark.parametrize('boundary',('unretired','post-result'))
def test_immediate_cleanup_receipt_requires_actual_native_retirement(controlled_library,tmp_path,boundary):
    m=seed(controlled_library);complete_unit(m,retire=False)
    if boundary=='post-result':
        # Explicit malformed synthetic post-store context; positive actual F0
        # execution/save/load is covered by the original archive test above.
        m.cpu.branch(0x163F1);m.cpu.set_reg(0,0)
    e=m.board.serial.material_reply
    with pytest.raises(ValueError):e.validate_state()
    path=tmp_path/'cleanup-not-retired.ppst';save_state(m,path);old=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==old


@pytest.mark.parametrize('boundary',(0x163EE,0x163F0))
def test_later_original_error_cleanup_sites_do_not_reopen_retired_material_receipt(controlled_library,tmp_path,boundary):
    m=seed(controlled_library);complete_unit(m);e=m.board.serial.material_reply
    receipt=deepcopy(e.receipt)
    # Execute two ordinary synthetic Thumb instructions. This is real guest
    # instruction progress, never a host assignment to the instruction counter.
    progress=0x50000
    m.memory.write_code(progress,bytes.fromhex('c046c046fee7'))
    m.cpu.branch(progress|1)
    until(m,progress+4,budget=5,quantum=10)
    assert m.instruction_entries>receipt['instruction_entries']+1
    # Arrange the existing, separately controlled E0 fixture and its valid
    # error/drain state. Material history is already retired and its old frame
    # can be overwritten; the later route owns a different native stack.
    e0_fixture.__wrapped__(m);drain_e0(m)
    m.write(S,b'\xCC'*0xA0)
    m.w32(D,0);m.board.configuration[0x060080AC]=0x8003
    at_e0(m,0x163EE);m.cpu.set_reg(0,0x200)
    if boundary==0x163F0:
        # Execute the original old-owner cleanup STRH. No CPU retirement fixup.
        until(m,boundary,budget=5,quantum=10)
    e.validate_state();assert e.receipt==receipt
    path=tmp_path/'later-old-cleanup.ppst';save_state(m,path);old=protected(m)
    restored=load_state(m,path)
    assert protected(restored)==old and protected(m)==old
    assert restored.board.serial.material_reply.receipt==receipt
