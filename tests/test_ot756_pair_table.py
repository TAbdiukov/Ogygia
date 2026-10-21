"""Exact pair-table zero boundary and controlled native append/growth fixtures."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest
from unicorn import UC_HOOK_CODE

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.rom_library import PAIR_CALLER_RETURNS, PAIR_OWNER, PAIR_ZERO_CALLER
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_rom_library import (architectural_state, controlled_library,
    enter, seed_table_pool)  # noqa: F401
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa: F401

DESTINATION, STACK, ARGUMENTS = 0x03008948, 0x29C4, 0x03140000
KEY, VALUE = 0x80000001, 0x80010000


def enter_pair(machine, caller=0):
    """Synthetic native-boundary ownership metadata, not an allocation/boot."""
    site = enter(machine,'copy8',destination=DESTINATION,source=0,count=0)
    machine.cpu.set_reg(4,PAIR_OWNER)
    machine.cpu.set_reg(5,KEY)
    machine.cpu.set_reg(6,VALUE)
    machine.cpu.set_reg(7,0)
    machine.cpu.set_reg(13,STACK)
    machine.cpu.set_reg(14,PAIR_ZERO_CALLER+5)
    machine.write(STACK,bytes(0x80))
    machine.w32(STACK,DESTINATION)
    machine.w32(STACK+8,PAIR_OWNER if caller == 0 else 0)
    machine.w32(STACK+0x14,PAIR_CALLER_RETURNS[caller])
    machine.w32(STACK+0x58,ARGUMENTS)
    machine.write(PAIR_OWNER,bytes(0x6C))
    machine.w32(PAIR_OWNER+8,0x03B83F1C)
    machine.w32(PAIR_OWNER+0xC,ARGUMENTS)
    machine.write(ARGUMENTS+8,KEY.to_bytes(4,'little')+VALUE.to_bytes(4,'little'))
    allocation = seed_table_pool(machine,DESTINATION)
    assert allocation['capacity'] == 84 and allocation['index'] == 7
    machine.write(DESTINATION,b'P'*84)
    return site,allocation


@pytest.mark.parametrize('caller',(0,1))
def test_pair_initial_zero_preserves_payload_flags_registers_and_no_data_or_cache_access(controlled_library,monkeypatch,caller):
    machine = controlled_library
    site,_ = enter_pair(machine,caller)
    before = architectural_state(machine),machine.read(DESTINATION,84),machine.flash.snapshot()
    original_read = machine.read
    def checked_read(address,size):
        assert size > 0 and address not in (0,DESTINATION), 'zero import data must not be read'
        return original_read(address,size)
    def forbidden(*args,**kwargs): pytest.fail('zero import wrote payload/cache/NOR')
    with monkeypatch.context() as patch:
        patch.setattr(machine,'read',checked_read)
        patch.setattr(machine.memory,'write_code',forbidden)
        patch.setattr(machine.flash,'read',forbidden)
        patch.setattr(machine.flash,'write',forbidden)
        prepared = machine.rom_library.prepare(site,2)
        assert prepared['caller'] == PAIR_ZERO_CALLER and prepared['size'] == 0
        machine.rom_library.apply(prepared)
    expected = deepcopy(before[0]);expected['shared'][0]=0;expected['pc']=PAIR_ZERO_CALLER+4
    assert architectural_state(machine) == expected
    assert machine.read(DESTINATION,84) == before[1] and machine.flash.snapshot() == before[2]
    assert machine.rom_library.calls == 1 and machine.rom_library.bytes_written == 0
    machine.rom_library.validate_state()


@pytest.mark.parametrize('changed',('source','owner-register','old-pointer','old-count',
    'heap','stack-output','old-capacity','saved-return','saved-parent-record','argument-key',
    'argument-value','argument-pointer','argument-overlap','frame-bound','caller-index',
    'code','literal','caller-code','allocator-wrapper','freed','header','descriptor','class-owner'))
def test_pair_zero_general_abi_does_not_require_application_table_or_pool_metadata(controlled_library,changed):
    machine = controlled_library
    site,allocation = enter_pair(machine)
    if changed == 'source': machine.cpu.set_reg(1,0xFFFFFFFF)
    elif changed == 'owner-register': machine.cpu.set_reg(4,PAIR_OWNER+4)
    elif changed == 'old-pointer': machine.w32(PAIR_OWNER,DESTINATION)
    elif changed == 'old-count': machine.w32(PAIR_OWNER+0x68,1)
    elif changed == 'heap': machine.w32(PAIR_OWNER+8,0)
    elif changed == 'stack-output': machine.w32(STACK,DESTINATION+4)
    elif changed == 'old-capacity': machine.w32(STACK+4,84)
    elif changed == 'saved-return': machine.w32(STACK+0x14,PAIR_CALLER_RETURNS[0]+2)
    elif changed == 'saved-parent-record': machine.w32(STACK+8,PAIR_OWNER+4)
    elif changed == 'argument-key': machine.w32(ARGUMENTS+8,KEY+1)
    elif changed == 'argument-value': machine.w32(ARGUMENTS+12,VALUE+1)
    elif changed == 'argument-pointer': machine.w32(PAIR_OWNER+0xC,0x06000000)
    elif changed == 'argument-overlap': machine.w32(PAIR_OWNER+0xC,DESTINATION-8)
    elif changed == 'frame-bound': machine.cpu.set_reg(13,0x5FFC0)
    elif changed == 'caller-index': machine.cpu.set_reg(7,4)
    elif changed in ('code','literal','caller-code','allocator-wrapper'):
        address={'code':0x03B74C98,'literal':0x03B74D08,
            'caller-code':0x03B2FC5A,'allocator-wrapper':0x1B58C}[changed]
        machine.memory.write_code(address,bytes([machine.read(address,1)[0]^1]))
    elif changed == 'freed':
        machine.write(DESTINATION-4,(int.from_bytes(machine.read(DESTINATION-4,2),'little')&~1).to_bytes(2,'little'))
    elif changed == 'header': machine.write(DESTINATION-4,bytes(4))
    elif changed == 'descriptor': machine.w32(allocation['descriptor']+8,80)
    else: machine.w32(0x03169DA0+7*4,allocation['descriptor']+20)
    before=architectural_state(machine),machine.read(DESTINATION,84),machine.rom_library.summary()
    assert_success_preserves_call_state(machine,site)
    assert machine.read(DESTINATION,84)==before[1]
    assert machine.rom_library.bytes_written==0


def test_pair_nonzero_general_copy_supports_disjoint_and_overlapping_ranges(controlled_library):
    # Same generic memory ABI for disjoint and overlapping ordinary ranges.
    machine=controlled_library
    site,_=enter_pair(machine)
    machine.cpu.set_reg(1,0x50100)
    machine.cpu.set_reg(2,8)
    machine.write(0x50100,b'PAIRDATA')
    prepared=machine.rom_library.prepare(site,2)
    machine.rom_library.apply(prepared)
    assert machine.read(DESTINATION,8)==b'PAIRDATA'
    site,_=enter_pair(machine)
    machine.cpu.set_reg(1,DESTINATION+4)
    machine.cpu.set_reg(2,8)
    data=machine.read(DESTINATION+4,8)
    assert_success_preserves_call_state(machine,site)
    assert machine.read(DESTINATION,8)==data


@pytest.mark.parametrize('changed',('freed','owner','frame','arguments'))
def test_zero_completion_does_not_reopen_pair_table_application_metadata(controlled_library,changed):
    machine=controlled_library
    site,_=enter_pair(machine)
    prepared=machine.rom_library.prepare(site,2)
    if changed=='freed':machine.write(DESTINATION-4,bytes(2))
    elif changed=='owner':machine.w32(PAIR_OWNER+0x68,1)
    elif changed=='frame':machine.w32(STACK,DESTINATION+4)
    else:machine.w32(ARGUMENTS+8,KEY+1)
    before=architectural_state(machine),machine.read(DESTINATION,84)
    machine.rom_library.apply(prepared)
    assert machine.read(DESTINATION,84)==before[1]
    assert machine.rom_library.calls==1 and machine.rom_library.bytes_written==0


def test_pair_zero_history_roundtrip_does_not_own_future_global_or_frame(controlled_library,tmp_path):
    machine=controlled_library
    site,_=enter_pair(machine)
    machine.rom_library.apply(machine.rom_library.prepare(site,2))
    machine.w32(PAIR_OWNER,DESTINATION)
    machine.w32(PAIR_OWNER+0x68,1)
    machine.w32(STACK,0)
    saved=tmp_path/'pair-zero.ppst'
    save_state(machine,saved)
    restored=load_state(machine,saved)
    assert restored.rom_library.summary()==machine.rom_library.summary()
    assert restored.u32(PAIR_OWNER)==DESTINATION and restored.u32(PAIR_OWNER+0x68)==1
    restored.rom_library.history[-1]['source']=0xFFFFFFFF
    restored.rom_library.validate_state()  # Any uint32 source is valid for a zero extent.


def test_extended_pair_policy_rejects_previous_memory_abi_before_replacement(controlled_library,tmp_path,monkeypatch):
    machine=controlled_library
    saved=tmp_path/'v5.ppst'
    save_state(machine,saved)
    before=architectural_state(machine),machine.rom_library.summary(),machine.flash.snapshot()
    # Identity is checked before constructing a replacement, regardless of
    # which compatible-looking graph objects the old ABI happens to contain.
    import ot756.state as adapter
    def forbidden(*args,**kwargs):pytest.fail('foreign policy constructed a replacement')
    monkeypatch.setattr(adapter,'construct',forbidden)
    monkeypatch.setattr('ot756.rom_library.POLICY','ot756-memory-imports-thumb-status-nor-array-tablecopy-v4')
    with pytest.raises(ValueError,match='configuration'):load_state(machine,saved)
    assert (architectural_state(machine),machine.rom_library.summary(),machine.flash.snapshot()) == (
        before[0],dict(before[1],policy='ot756-memory-imports-thumb-status-nor-array-tablecopy-v4'),before[2])


def test_original_pair_table_natural_seed_then_controlled_append_growth_and_retirement(firmware,tmp_path):
    """One natural prefix; all subsequent manual entries are routine fixtures."""
    machine=OT756Machine(firmware,OT756Profile(startup_latch=16,hold_startup_contact=True,
        counter_ticks_per_opportunity=32),output=tmp_path/'native-pair',fresh=True)
    entry,returned=[],[]
    def stop_entry(uc,address,width,data):
        assert width==2 and machine.cpu.cpsr&0x3F==0x33
        entry.append(machine.context())
        machine.pending=('stop','CONTROLLED_PAIR_NATURAL_SEED')
        uc.emu_stop()
    hook=machine.uc.hook_add(UC_HOOK_CODE,stop_entry,begin=0x03B74C98,end=0x03B74C98)
    assert machine.run(30000)=='CONTROLLED_PAIR_NATURAL_SEED'
    machine.uc.hook_del(hook)
    assert len(entry)==1 and machine.u32(PAIR_OWNER)==0 and machine.u32(PAIR_OWNER+0x68)==0
    assert machine.u32(PAIR_OWNER+8)==0x03B83F1C
    parent_sp,caller_lr=machine.cpu.reg(13),machine.cpu.reg(14)
    assert caller_lr in PAIR_CALLER_RETURNS
    key,value=machine.cpu.reg(0),machine.cpu.reg(1)
    def stop_return(uc,address,width,data):
        returned.append(machine.context())
        machine.pending=('stop','CONTROLLED_PAIR_RETURN')
        uc.emu_stop()
    machine.uc.hook_add(UC_HOOK_CODE,stop_return,begin=caller_lr&~1,end=caller_lr&~1)
    before_calls,before_bytes=machine.rom_library.calls,machine.rom_library.bytes_written
    class_counters=[machine.read(0x03002324+index*0x14+1,1) for index in range(28)]
    assert machine.run(1000)=='CONTROLLED_PAIR_RETURN'
    assert machine.u32(PAIR_OWNER+0x68)==1 and machine.cpu.reg(13)==parent_sp
    first=machine.u32(PAIR_OWNER)
    assert int.from_bytes(machine.read(first-2,2),'little')==7
    assert machine.read(0x03002324+7*0x14+1,1)[0]==class_counters[7][0]+1
    assert machine.read(first,8)==key.to_bytes(4,'little')+value.to_bytes(4,'little')
    assert machine.rom_library.calls==before_calls+1 and machine.rom_library.bytes_written==before_bytes
    zero=machine.rom_library.history[-1]
    assert zero['caller']==PAIR_ZERO_CALLER and zero['source']==zero['size']==0
    original_nor=machine.flash.snapshot()
    for expected_count in range(2,12):
        returned.clear()
        machine.cpu.set_reg(0,key);machine.cpu.set_reg(1,value)
        machine.cpu.set_reg(13,parent_sp);machine.cpu.set_reg(14,caller_lr)
        machine.cpu.branch(0x03B74C99)
        assert machine.run(1000)=='CONTROLLED_PAIR_RETURN'
        assert len(returned)==1 and machine.u32(PAIR_OWNER+0x68)==expected_count
        table=machine.u32(PAIR_OWNER)
        assert machine.read(table,8*expected_count)==(key.to_bytes(4,'little')+value.to_bytes(4,'little'))*expected_count
    final=machine.u32(PAIR_OWNER)
    assert final!=first and not int.from_bytes(machine.read(first-4,2),'little')&1
    assert any(row['caller']==PAIR_ZERO_CALLER and row['size']==80 for row in machine.rom_library.history)
    # Explicit native free and original initialization-store fragments retire
    # this isolated fixture. This is not a recovered whole shutdown/clear API.
    machine.cpu.set_reg(0,final);machine.cpu.set_reg(14,caller_lr)
    machine.cpu.branch(0x03B6B06D)
    assert machine.run(1000)=='CONTROLLED_PAIR_RETURN'
    assert not int.from_bytes(machine.read(final-4,2),'little')&1
    assert [machine.read(0x03002324+index*0x14+1,1) for index in range(28)]==class_counters
    machine.cpu.set_reg(4,PAIR_OWNER);machine.cpu.branch(0x03B2FA2D)
    machine.cpu.run(3)
    assert machine.u32(PAIR_OWNER)==machine.u32(PAIR_OWNER+0x68)==0
    assert machine.flash.completed_operations==original_nor['completed_operations']
    assert machine.flash.pending==original_nor['pending'] and not machine.flash.path.exists()
    machine.rom_library.validate_state()
    print(json.dumps(dict(scope='CONTROLLED_NATIVE_PAIR_TABLE_FIXTURE',natural_entry=entry[0],
        zero=zero,first=first,final=final,count=11,manual_append_calls=10,
        cleanup='native free and original clear-store fragments; not a whole lifecycle API',
        nor_completed=machine.flash.completed_operations)))
