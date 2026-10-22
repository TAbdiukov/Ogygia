"""Controlled F804 fixtures, separate from reset and physical hardware evidence.

The optional word and historical native1002 fixture prerequisites are synthetic.
The bounded original fragment stops before allocation/correction/hash work.
"""
from copy import deepcopy
from dataclasses import replace
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import property_word as word_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import until

S, TCB, STACK, SIZE, ENTRY = 0x0314F4C8, 0x1FFC, 0x0314E948, 0xC80, 0x03CD66DB
SITE, ADDRESS, WORD = 0x03CDA1D4, 0x0600F804, 0x1234
WORDS = {4:0,8:0x32EB4,0xC:0x32E40,0x14:0x03CD7ED1,
    0x1C:0x03CD6FBF,0x34:0x32EB4,0x38:0x32E40,0x3C:0x03CD7069}


def architecture(machine):
    result = export_context(machine.cpu.save())
    result['cp15'] = {name: machine.uc.reg_read(UC_ARM_REG_CP_REG, reg) for name, reg in CP15.items()}
    return result


def seed(machine,word=WORD):
    machine.profile=replace(machine.profile,virtual_property_word=word)
    machine.board.property_word=word_module.PropertyWordInput(machine)
    machine.write(TCB,bytes(0x40)); machine.w32(TCB+0x18,STACK); machine.w32(TCB+0x1C,SIZE)
    for address,value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB)):
        machine.w32(address,value)
    machine.write(STACK,bytes(SIZE)); machine.w32(STACK,ENTRY)
    machine.write(S,b'\xA5'*0x40)
    for offset,value in WORDS.items():machine.w32(S+offset,value)
    machine.write(0x2D35,b'\0'); machine.board.interrupts.depth=0
    for register,value in ((0,0x0600F800),(1,0xDEAD),(2,0xBEEF),(3,S),(4,0),
            (5,0x32E40),(6,0x11223344),(7,0x55667788),(10,STACK),(13,S),(14,0x03CD7ED1)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(SITE|1); machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    return machine


def protected(machine):
    return (architecture(machine),machine.read(S,0x40),machine.read(TCB,0x40),
        machine.board.interrupts.snapshot(),machine.board.timers.elapsed_ticks,
        machine.board.timers.epochs,machine.flash.snapshot(),machine.device_transaction,
        deepcopy(machine.rom_library.summary()))


def enter_original(machine):
    # Explicit synthetic outer material frame; both wrapper/leaf PUSHs are native.
    # Opaque r1/r2/r3/r6/r7 intentionally differ from actual M4-001 values.
    for register,value in ((0,0xA5),(1,0xDEAD),(2,0xBEEF),(3,0xCAFEBABE),
            (4,0x32EB4),(5,0x32E40),(6,0x11223344),(7,0x55667788),
            (10,STACK),(13,S+0x20),(14,0x03CD6FBF)):
        machine.cpu.set_reg(register,value)
    machine.write(S,b'\xA5'*0x20)
    machine.cpu.branch(0x03CD7EC9); machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


@pytest.mark.parametrize('value',(0,WORD,0xFFFF))
def test_optional_word_is_idempotent_readonly_data_without_cpu_memory_or_time_work(controlled_library,value):
    machine=seed(controlled_library,value); before=protected(machine)
    assert machine.board.property_word.read(ADDRESS,2)==value
    assert machine.board.property_word.read(ADDRESS,2)==value
    assert protected(machine)==before
    assert vars(machine.board.property_word)=={'machine':machine}
    assert json.loads(json.dumps(machine.board.property_word.summary()))['enabled'] is True


def test_default_disabled_has_no_input_backing(controlled_library):
    machine=seed(controlled_library,None); before=protected(machine)
    with pytest.raises(Trap,match='disabled'):machine.board.property_word.read(ADDRESS,2)
    assert protected(machine)==before
    assert machine.board.property_word.summary()['enabled'] is False


@pytest.mark.parametrize('address,width',((float(ADDRESS),2),(ADDRESS,2.0),(True,2),(ADDRESS,True),
    (ADDRESS,1),(ADDRESS+2,2)))
def test_exact_halfword_extent_types(controlled_library,address,width):
    machine=seed(controlled_library); before=protected(machine)
    with pytest.raises(Trap):machine.board.property_word.read(address,width)
    assert protected(machine)==before


@pytest.mark.parametrize('changed',('pc','sp','return','task','gate','handler','sparse','opcode'))
def test_ordinary_context_changes_do_not_restrict_stateless_data_input(controlled_library,changed):
    machine=seed(controlled_library); endpoint=machine.board.property_word
    assert endpoint.read(ADDRESS,2)==WORD  # exercise identity-cache lifetime as well
    if changed=='pc':machine.cpu.branch((SITE+2)|1)
    elif changed=='sp':machine.cpu.set_reg(13,S+4)
    elif changed=='return':machine.cpu.set_reg(14,0x03CD7EE1)
    elif changed=='task':machine.w32(0x2D30,TCB+0x40)
    elif changed=='gate':machine.board.interrupts.depth=1
    elif changed=='handler':machine.write(0x2D35,b'\1')
    elif changed=='sparse':machine.w32(S+0x1C,0x03CD6FC1)
    elif changed=='opcode':machine.memory.write_code(SITE,b'\0\0')
    before=protected(machine)
    assert endpoint.read(ADDRESS,2)==WORD
    assert protected(machine)==before


def test_active_bus_lease_still_rejects_before_mutation(controlled_library):
    machine=seed(controlled_library)
    machine.device_transaction=(machine.board,ADDRESS,ADDRESS+2)
    before=protected(machine)
    with pytest.raises(Trap):machine.board.property_word.read(ADDRESS,2)
    assert protected(machine)==before


def test_only_sparse_live_frame_words_are_read_and_pending_irq_is_not_absence(controlled_library,monkeypatch):
    machine=seed(controlled_library); read=machine.read
    allowed=set()
    for offset in WORDS:allowed.update(range(S+offset,S+offset+4))
    # A pending cause is compatible with this nonhandler/idempotent task read.
    machine.board.interrupts.causes|=2
    def sparse(address,size):
        if address<S+0x40 and S<address+size:
            assert all(byte in allowed for byte in range(address,address+size)),'opaque saved-register/padding read'
        return read(address,size)
    monkeypatch.setattr(machine,'read',sparse)
    assert machine.board.property_word.read(ADDRESS,2)==WORD


def test_original_ldrh_and_strh_consume_configured_data_without_allocator_or_fake_return(controlled_library):
    machine=seed(controlled_library); enter_original(machine)
    until(machine,SITE); assert machine.u32(S+4)==0
    before=architecture(machine); old=machine.read(S,4)
    until(machine,SITE+2)
    after=architecture(machine); expected=deepcopy(before)
    expected['shared'][0]=WORD; expected['pc']=SITE+2
    assert after==expected and machine.read(S,4)==old
    until(machine,0x03CDA1DC)
    assert machine.read(S,2)==WORD.to_bytes(2,'little')
    assert machine.cpu.reg(6)==0x5F3
    assert machine.cpu.reg(15)==0x03CDA1DC  # before branch/native allocator call


@pytest.mark.parametrize('stop',(SITE,SITE+2))
def test_stateless_archive_before_or_after_native_ldrh_resumes_returned_machine_without_cpu_repair(
        controlled_library,tmp_path,stop):
    machine=seed(controlled_library); enter_original(machine); until(machine,stop)
    path=tmp_path/'property.state'; before=protected(machine); save_state(machine,path)
    restored=load_state(machine,path)
    assert restored is not machine and protected(restored)==before
    until(restored,0x03CDA1DC)
    assert restored.read(S,2)==WORD.to_bytes(2,'little')
    assert restored.cpu.reg(15)==0x03CDA1DC
    assert protected(machine)==before


def test_stateless_state_never_reopens_expired_native_owner_and_rejects_extra_fields(controlled_library,monkeypatch):
    machine=seed(controlled_library); endpoint=machine.board.property_word
    assert endpoint.read(ADDRESS,2)==WORD
    machine.write(S,b'R'*0x40); machine.write(TCB,b'R'*0x40); machine.w32(0x2D30,0)
    monkeypatch.setattr(machine,'read',lambda *args:pytest.fail('stateless validation read expired RAM'))
    endpoint.validate_state()
    endpoint.extra=1
    with pytest.raises(ValueError):endpoint.validate_state()


@pytest.mark.parametrize('value',(-1,65536,True,1.0))
def test_profile_rejects_non_word_values(controlled_library,value):
    with pytest.raises(ValueError):replace(controlled_library.profile,virtual_property_word=value)


def test_writes_are_always_strict(controlled_library):
    machine=seed(controlled_library); before=protected(machine)
    with pytest.raises(Trap):machine.board.property_word.write(ADDRESS,2,WORD)
    assert protected(machine)==before


def test_property_policy_or_value_mismatch_rejects_before_replacement_construction(
        controlled_library,tmp_path,monkeypatch):
    machine=seed(controlled_library)
    policy_path=tmp_path/'old-property-policy.state'
    with monkeypatch.context() as patch:
        patch.setattr(word_module,'POLICY','obsolete-property-input-policy')
        save_state(machine,policy_path)
    value_path=tmp_path/'different-property-value.state'
    save_state(machine,value_path)
    monkeypatch.setattr(state_module,'construct',lambda *a,**k:pytest.fail('incompatible property state adopted'))
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,policy_path)
    assert protected(machine)==before
    machine.profile=replace(machine.profile,virtual_property_word=WORD+1)
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,value_path)
    assert protected(machine)==before
