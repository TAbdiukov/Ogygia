"""Controlled task1002 hash-tail fixtures, separate from native boot evidence.

Current-task ancestry and three property results are explicitly synthetic.
The bounded native fixture executes reset, updates, finalization and wipe."""
from collections import deque
from copy import deepcopy
from hashlib import sha1
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import rom_library as library_module
from ot756 import state as state_module
from ot756 import task1002_hash_tail as material_module
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_rom_library import architectural_state, controlled_library, enter  # noqa: F401
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_flash_execute import until


S, TCB, STACK, SIZE, ENTRY = 0x0314F4B8, 0x1FFC, 0x0314E948, 0xC80, 0x03CD66DB
OBJECT, EXPECTED, OUTPUT, CONTEXT, BLOCK = 0x32E40, 0x32EB4, 0x32EC8, 0x32EDC, 0x32EF8
CALLER, SITE, MATERIAL = 0x03CEEA9A, 0x10E8E, bytes(range(1,16))
WORDS = {4:CONTEXT,8:3,0xC:OUTPUT,0x14:0x03CEEAF3,0x20:CONTEXT,0x24:OBJECT,
    0x2C:0x03CD6FFD,0x44:EXPECTED,0x48:OBJECT,0x4C:0x03CD7069,
    0x58:OBJECT,0x64:0x03CD716B,0xB0:0x0BABE000,0xC4:0x03CD6835,0x104:0x03B80EF3}


def completed(caller,destination,source,size):
    return dict(operation='copy8',destination=destination,source=source,count=size,
        size=size,caller=caller,return_address=caller+4,status=0)


def seed_owner(machine):
    """Synthetic ordinary task and native fixed-object ownership, not a boot."""
    machine.write(TCB,bytes(0x40)); machine.w32(TCB+0x18,STACK); machine.w32(TCB+0x1C,SIZE)
    for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB)):
        machine.w32(address,value)
    machine.write(STACK,bytes(SIZE)); machine.w32(STACK,ENTRY)
    machine.write(S-0x70,b'\xA5'*0x178)
    for offset,value in WORDS.items():machine.w32(S+offset,value)
    machine.write(OBJECT,b'\x5A'*0xFC)
    for offset in (0,0x70,0xF8):machine.w32(OBJECT+offset,0x55555555)
    machine.write(EXPECTED,b'\xC3'*20)
    machine.cpu.set_reg(10,STACK)
    return machine


def seed_tail(machine,initializer_return=0x03CD716B):
    seed_owner(machine)
    enter(machine,'copy8',destination=BLOCK,source=S+0x20,count=0)
    for register,value in ((4,8),(5,CONTEXT),(6,8),(7,S+0x18),(10,STACK),(13,S),(14,CALLER+5)):
        machine.cpu.set_reg(register,value)
    machine.w32(S+0x64,initializer_return)
    machine.write(S+0x40,MATERIAL[:2]); machine.write(S+0x3C,MATERIAL[2:6])
    machine.write(S+0x30,MATERIAL[6:])
    encoded=(120).to_bytes(8,'big'); machine.write(S+0x18,encoded)
    machine.w32(CONTEXT+0x14,0x200); machine.w32(CONTEXT+0x18,0)
    machine.write(BLOCK,MATERIAL+b'\x80'+bytes(40)+encoded)
    library=machine.rom_library; library.calls=2; library.bytes_written=72
    library.history=deque((completed(0x03CEEA6A,CONTEXT+0x54,S+0x18,8),
        completed(0x03CEE992,S-0x60,BLOCK,64)),maxlen=32)
    return machine


def protected(machine):
    return (architectural_state(machine),machine.read(S-0x70,0x178),machine.read(OBJECT,0xFC),
        machine.read(TCB,0x40),deepcopy(machine.rom_library.summary()),machine.flash.snapshot(),
        machine.board.interrupts.snapshot(),machine.board.timers.elapsed_ticks,
        machine.board.timers.epochs,machine.device_transaction)


@pytest.mark.parametrize('initializer_return',(0x03CD716B,0x03CD7185))
def test_owned_zero_completes_only_existing_abi_without_memory_cache_nor_or_time_work(
        controlled_library,monkeypatch,initializer_return):
    machine=seed_tail(controlled_library,initializer_return); before=protected(machine)
    def forbidden(*args,**kwargs):pytest.fail('zero import performed memory/cache/NOR work')
    with monkeypatch.context() as patch:
        for owner,name in ((machine.memory,'write'),(machine.memory,'write_code'),
                (machine.uc,'ctl_remove_cache'),(machine.flash,'read'),(machine.flash,'write')):
            patch.setattr(owner,name,forbidden)
        prepared=machine.rom_library.prepare(SITE,2)
        assert prepared['operation']=='copy8' and prepared['size']==0
        assert protected(machine)==before
        machine.rom_library.apply(prepared)
    expected=deepcopy(before[0]); expected['shared'][0]=0; expected['pc']=CALLER+4
    after=protected(machine)
    assert after[0]==expected and after[1:4]==before[1:4] and after[5:]==before[5:]
    assert machine.rom_library.calls==3 and machine.rom_library.bytes_written==72
    assert machine.rom_library.history[-1]==completed(CALLER,BLOCK,S+0x20,0)


@pytest.mark.parametrize('changed',('task','public-return','encoded-length','material',
    'history-type','foreign-lease','copy-thunk','context'))
def test_zero_material_tail_ignores_application_context_but_keeps_real_service_guards(controlled_library,changed):
    machine=seed_tail(controlled_library)
    if changed=='task':machine.w32(0x2D30,TCB+0x40)
    elif changed=='public-return':machine.w32(S+0xC4,0x03CD6837)
    elif changed=='encoded-length':machine.write(S+0x18,(128).to_bytes(8,'big'))
    elif changed=='material':machine.write(S+0x30,b'!')
    elif changed=='history-type':machine.rom_library.history[-1]['count']=64.0
    elif changed=='foreign-lease':machine.device_transaction=(machine.board,SITE,SITE+2)
    elif changed=='copy-thunk':machine.memory.write_code(0x10E8C,b'\0\0')
    else:machine.cpu.set_reg(5,CONTEXT+4)
    before=protected(machine)
    if changed in ('foreign-lease','copy-thunk'):
        with pytest.raises(Trap):machine.rom_library.prepare(SITE,2)
        assert protected(machine)==before
    elif changed=='history-type':
        with pytest.raises(ValueError):machine.rom_library.validate_state()
        assert protected(machine)==before
    else:
        assert_success_preserves_call_state(machine,SITE)
        after=protected(machine)
        assert after[1:4]==before[1:4] and after[5:]==before[5:]


def test_sparse_ownership_never_reads_digest_words_retired_compressor_or_stack_padding(
        controlled_library,monkeypatch):
    machine=seed_tail(controlled_library); read=machine.read
    allowed=set()
    for offset in WORDS:allowed.update(range(S+offset,S+offset+4))
    for start,size in ((S+0x18,8),(S+0x30,9),(S+0x3C,4),(S+0x40,2)):
        allowed.update(range(start,start+size))
    object_allowed=set(range(EXPECTED,EXPECTED+20))|set(range(CONTEXT+0x14,CONTEXT+0x5C))
    for offset in (0,0x70,0xF8):object_allowed.update(range(OBJECT+offset,OBJECT+offset+4))
    def sparse(address,size):
        assert size>0
        for byte in range(address,address+size):
            if S-0x70<=byte<S+0x108:assert byte in allowed,'retired frame/opaque stack read'
            if OBJECT<=byte<OBJECT+0xFC:assert byte in object_allowed,'digest/output word read'
        return read(address,size)
    monkeypatch.setattr(machine,'read',sparse)
    prepared=machine.rom_library.prepare(SITE,2); machine.rom_library.apply(prepared)


@pytest.mark.parametrize('changed',('frame','block'))
def test_zero_completion_does_not_reopen_task_or_hash_block_metadata(controlled_library,changed):
    machine=seed_tail(controlled_library); prepared=machine.rom_library.prepare(SITE,2)
    if changed=='frame':machine.w32(S+0x2C,0x03CD6FFF)
    else:machine.write(BLOCK,b'!')
    before=protected(machine)
    machine.rom_library.apply(prepared)
    after=protected(machine)
    assert after[1:4]==before[1:4] and after[5:]==before[5:]
    assert machine.rom_library.bytes_written==72


def test_completed_scalar_history_survives_expired_object_stack_and_task(controlled_library,monkeypatch):
    machine=seed_tail(controlled_library); machine.rom_library.apply(machine.rom_library.prepare(SITE,2))
    machine.write(S-0x70,b'R'*0x178); machine.write(OBJECT,b'R'*0xFC)
    machine.write(TCB,b'R'*0x40); machine.w32(0x2D30,0)
    read=machine.read
    def no_expired(address,size):
        assert not any(address<end and start<address+size for start,end in (
            (S-0x70,S+0x108),(OBJECT,OBJECT+0xFC),(TCB,TCB+0x40)))
        return read(address,size)
    monkeypatch.setattr(machine,'read',no_expired)
    machine.rom_library.validate_state(); json.dumps(machine.rom_library.summary())


def test_pending_import_remains_unserializable(controlled_library,tmp_path):
    machine=seed_tail(controlled_library)
    machine.pending=('rom_hle',machine.rom_library.prepare(SITE,2))
    with pytest.raises(ValueError):save_state(machine,tmp_path/'pending.ppst')


def test_previous_library_policy_rejects_before_replacement_construction(controlled_library,tmp_path,monkeypatch):
    machine=seed_tail(controlled_library); machine.rom_library.apply(machine.rom_library.prepare(SITE,2))
    path=tmp_path/'old-material-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(library_module,'POLICY','obsolete-pre-material-policy'); save_state(machine,path)
    monkeypatch.setattr(state_module,'construct',lambda *a,**k:pytest.fail('old policy adopted'))
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


@pytest.mark.parametrize('material',(bytes(range(15)),bytes.fromhex('a55aff00017e123456789abcdef011')))
def test_original_reset_updates_finalizer_and_wipe_with_synthetic_property_results(controlled_library,material):
    assert len(material)==15
    machine=seed_owner(controlled_library)
    for register,value in ((4,EXPECTED),(5,OBJECT),(10,STACK),(13,S+0x50)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(0x03CD705D); machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(machine,0x03CD6FBA,budget=500,quantum=1000)
    # The actual property APIs remain unexecuted; only their declared results
    # are supplied at original return boundaries in this controlled fixture.
    machine.cpu.set_reg(0,int.from_bytes(material[:2],'little')); machine.cpu.branch(0x03CD6FBF)
    until(machine,0x03CD6FD2,budget=500,quantum=1000)
    machine.cpu.set_reg(0,int.from_bytes(material[2:6],'little')); machine.cpu.branch(0x03CD6FD7)
    until(machine,0x03CD6FE4,budget=500,quantum=1000)
    machine.write(S+0x30,material[6:]); machine.cpu.branch(0x03CD6FE9)
    # Updates and padding use this same copy return. Observe only the native
    # finalizer's zero-tail return, allowing earlier positive copies to retire.
    def zero_return_boundary(uc,pc,width,data):
        if (machine.cpu.reg(13)==S and machine.rom_library.history
                and machine.rom_library.history[-1]==completed(CALLER,BLOCK,S+0x20,0)):
            machine.pending=('stop','CONTROLLED_TASK1002_HASH_ZERO_RETURN')
            uc.emu_stop()
    hook=machine.uc.hook_add(UC_HOOK_CODE,zero_return_boundary,begin=CALLER+4,end=CALLER+4)
    try:
        assert machine.run(500,quantum=1000)=='CONTROLLED_TASK1002_HASH_ZERO_RETURN'
    finally:
        machine.uc.hook_del(hook)
    assert machine.rom_library.history[-1]==completed(CALLER,BLOCK,S+0x20,0)
    assert machine.read(BLOCK,64)==material+b'\x80'+bytes(40)+(120).to_bytes(8,'big')
    assert machine.u32(CONTEXT+0x14)==0x200 and machine.u32(CONTEXT+0x18)==0
    until(machine,0x03CD7068,budget=500,quantum=1000)
    # Independent expected value is compared only after original native SHA;
    # no digest/context/output was injected into the machine.
    assert machine.read(OUTPUT,20)==sha1(material).digest()
    assert machine.read(CONTEXT,0x5C)==bytes(0x5C) and machine.cpu.reg(13)==S+0x50
    assert machine.flash.completed_operations==0
