"""Controlled NOR-property entry ownership and native wrapper checks.

The task allocation, sparse material ancestry and explicit eight wire bytes are
controlled prerequisites. These are neither a recovered physical identity nor
boot evidence. Native003 confirms the entry gate/ABI; controlled fixtures are not boot evidence.
"""
from copy import deepcopy
from dataclasses import replace
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import nor_property as property_module
from ot756 import state as state_module
from ot756.flash import NorFlash
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import until


# Original caller map; entry P/gate independently captured in native003.
P, H, TCB = 0x0314F4A8, 0x0314F4E8, 0x1FFC
STACK, SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
SITE, RETURN, LR = 0x03B4D664, 0x03D47E22, 0x03D47E23
WIRE = '0123456789abcdef'  # Arbitrary controlled bytes; no identity claim.
WORDS = {0x10:H,0x14:0x03CDA4D9,0x18:0,0x20:0,0x24:0x32EDC,
    0x28:0x32E40,0x34:0x03CD7EDD,0x3C:0x03CD6FE9,
    0x54:0x32EB4,0x58:0x32E40,0x5C:0x03CD7069}


def architecture(machine):
    result=export_context(machine.cpu.save())
    result['cp15']={name:machine.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def seed(machine,value=WIRE):
    machine.profile=replace(machine.profile,virtual_nor_property=value)
    machine.nor_property=property_module.NorPropertyService(machine)
    machine.write(TCB,bytes(0x40)); machine.w32(TCB+0x18,STACK); machine.w32(TCB+0x1C,SIZE)
    for address,word in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB)):
        machine.w32(address,word)
    machine.write(STACK,bytes(SIZE)); machine.w32(STACK,ENTRY)
    machine.write(P,b'\xA5'*0x60)
    for offset,word in WORDS.items():machine.w32(P+offset,word)
    machine.write(H,b'\xC9'*9)
    machine.write(0x2D35,b'\0'); machine.board.interrupts.depth=0
    # Preserve distinct opaque volatile registers and every non-current CPU bank.
    for register,word in ((0,P),(1,0xDEADBEEF),(2,0x10203040),(3,0x55667788),
            (4,H),(5,0x32E40),(6,0),(7,0xABCDEF01),(10,STACK),
            (12,0x60002800),(13,P),(14,LR)):
        machine.cpu.set_reg(register,word)
    machine.cpu.branch(SITE|1); machine.uc.reg_write(UC_ARM_REG_CPSR,0xF0000033)
    return machine


def protected(machine):
    return (architecture(machine),machine.read(P,0x60),machine.read(TCB,0x40),
        machine.read(0x32EB4,0x88),machine.board.interrupts.snapshot(),
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs,
        machine.flash.snapshot(),machine.device_transaction,machine.pending,
        machine.nor_property.calls,deepcopy(list(machine.nor_property.history)),
        deepcopy(machine.rom_library.summary()))


def enter_original_wrapper(machine,flags=0xF0000033):
    # Synthetic outer material ancestry only. Three original PUSHs, explicit
    # MOV r1,0/saved argument, STR-zero local and MOV r6,r1 execute natively.
    # The original hardware-entry handoff, prefix/copy/POP follow through run().
    machine.write(P,b'\xA5'*0x40)
    for register,value in ((0,H),(4,0x32EDC),(5,0x32E40),(6,0x76543210),
            (13,H),(14,0x03CD6FE9)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(0x03CD7ED5); machine.uc.reg_write(UC_ARM_REG_CPSR,flags)


@pytest.mark.parametrize('value',('0000000000000000',WIRE,'FFFFFFFFFFFFFFFF'))
def test_exact_external_eight_bytes_and_bounded_hle_abi_preserve_cpu_neighbors_and_board(
        controlled_library,value):
    machine=seed(controlled_library,value); endpoint=machine.nor_property
    before=protected(machine); prepared=endpoint.prepare(SITE,2)
    assert protected(machine)==before
    endpoint.finish(prepared)
    expected=deepcopy(before[0]); expected['shared'][0]=16; expected['pc']=RETURN
    assert architecture(machine)==expected
    assert machine.read(P,8)==bytes.fromhex(value)
    assert machine.read(P+8,0x58)==before[1][8:]
    assert machine.read(0x32EB4,0x88)==before[3]
    assert (machine.board.interrupts.snapshot(),machine.board.timers.elapsed_ticks,
        machine.board.timers.epochs,machine.flash.snapshot())==before[4:8]
    assert endpoint.calls==1 and machine.rom_library.calls==0
    assert endpoint.history[-1]==dict(sequence=1,pc=SITE,caller=0x03D47E1E,
        return_address=RETURN,sp=P,output=P,material=H,tcb=TCB,count=8,
        native_capacity=16,result=16,data_hex=bytes.fromhex(value).hex())
    assert json.loads(json.dumps(endpoint.summary()))['calls']==1


def test_default_disabled_leaves_original_hardware_reader_available_without_partial_success(controlled_library):
    machine=seed(controlled_library,None); before=protected(machine)
    assert machine.nor_property.prepare(SITE,2) is None
    assert machine.nor_property.prepare(SITE+2,2) is None
    assert protected(machine)==before and machine.nor_property.summary()['enabled'] is False


@pytest.mark.parametrize('address,width',((float(SITE),2),(SITE,2.0),(SITE,True),(SITE,4)))
def test_exact_entry_width_and_types_reject_without_guest_mutation(controlled_library,address,width):
    machine=seed(controlled_library); before=protected(machine)
    with pytest.raises(Trap):machine.nor_property.prepare(address,width)
    assert protected(machine)==before


@pytest.mark.parametrize('changed',('return','gate','task','stack-allocation','entry-word',
    'material','factory-argument','sparse-frame','code','lease','nor-owner','raw-backing'))
def test_general_callers_are_available_while_actual_code_and_transaction_guards_remain(controlled_library,changed):
    machine=seed(controlled_library); endpoint=machine.nor_property
    assert endpoint.prepare(SITE,2)  # Also prove cached immutable ownership rechecks.
    if changed=='return':machine.cpu.set_reg(14,LR+2)
    elif changed=='gate':machine.board.interrupts.depth=1
    elif changed=='task':machine.w32(0x2D30,TCB+0x40)
    elif changed=='stack-allocation':machine.w32(TCB+0x1C,SIZE+4)
    elif changed=='entry-word':machine.w32(STACK,ENTRY+2)
    elif changed=='material':machine.cpu.set_reg(4,H+4)
    elif changed=='factory-argument':machine.cpu.set_reg(6,0x50000)
    elif changed=='sparse-frame':machine.w32(P+0x3C,0x03CD6FD7)
    elif changed=='code':machine.memory.write_code(0x03D47E2C,b'\0\0')
    elif changed=='lease':machine.device_transaction=(machine.board,SITE,SITE+2)
    elif changed=='nor-owner':
        machine.flash=NorFlash(machine.firmware.data,machine.flash.path,read_only=True,fresh=True)
    else:
        raw=machine.firmware.file_data; changed_raw=raw[:-1]+bytes((raw[-1]^1,))
        object.__setattr__(machine.firmware,'data',changed_raw)
        object.__setattr__(machine.firmware,'file_data',changed_raw)
    before=protected(machine)
    if changed in ('gate','task','stack-allocation','entry-word','material','factory-argument','sparse-frame'):
        packet=endpoint.prepare(SITE,2)
        assert protected(machine)==before
        endpoint.finish(packet)
        expected=deepcopy(before[0]);expected['shared'][0]=16;expected['pc']=RETURN
        assert architecture(machine)==expected
        assert machine.read(P,8)==bytes.fromhex(WIRE)
        assert machine.read(P+8,0x58)==before[1][8:]
        assert (machine.board.interrupts.snapshot(),machine.board.timers.elapsed_ticks,
                machine.board.timers.epochs,machine.flash.snapshot())==before[4:8]
    else:
        with pytest.raises(Trap):endpoint.prepare(SITE,2)
        assert protected(machine)==before


@pytest.mark.parametrize('changed',('frame','profile','protection'))
def test_finish_rechecks_inputs_and_protection_without_opaque_ancestry_dependency(controlled_library,changed):
    machine=seed(controlled_library); endpoint=machine.nor_property
    prepared=endpoint.prepare(SITE,2)
    if changed=='frame':machine.w32(P+0x34,0x03CD7EEF)
    elif changed=='profile':machine.profile=replace(machine.profile,virtual_nor_property='ff'*8)
    else:machine.flash.unlocked.add(0)
    before=protected(machine)
    if changed=='frame':
        # This old ancestor return is opaque to a pure eight-byte query.
        endpoint.finish(prepared)
        expected=deepcopy(before[0]);expected['shared'][0]=16;expected['pc']=RETURN
        assert architecture(machine)==expected and machine.read(P,8)==bytes.fromhex(WIRE)
        assert machine.read(P+8,0x58)==before[1][8:]
    else:
        with pytest.raises(Trap):endpoint.finish(prepared)
        assert protected(machine)==before


@pytest.mark.parametrize('changed',('bool-register','list-protection','forged-data'))
def test_prepared_packets_require_recursive_exact_types(controlled_library,changed):
    machine=seed(controlled_library); prepared=machine.nor_property.prepare(SITE,2)
    if changed=='bool-register':prepared['cpu']['registers'][6]=False
    elif changed=='list-protection':prepared['protection']['unlocked']=[]
    else:prepared['data']=bytes.fromhex('ff'*8)
    before=protected(machine)
    with pytest.raises(Trap):machine.nor_property.finish(prepared)
    assert protected(machine)==before


def test_ownership_does_not_read_old_scratch_unused_tail_future_material_or_padding(controlled_library,monkeypatch):
    machine=seed(controlled_library); read=machine.read
    allowed={P+offset+byte for offset in WORDS for byte in range(4)}
    machine.board.interrupts.causes|=2  # Pending cause is not an absent/ready rule.
    def sparse(address,size):
        if address<P+0x60 and P<address+size:
            assert all(byte in allowed for byte in range(address,address+size)), 'opaque/scratch read'
        return read(address,size)
    monkeypatch.setattr(machine,'read',sparse)
    machine.nor_property.finish(machine.nor_property.prepare(SITE,2))


@pytest.mark.parametrize('flags',(0x33,0xF0000033))
def test_original_prefix_copy_and_pop_construct_nine_bytes_and_converge_flags(controlled_library,flags):
    machine=seed(controlled_library); enter_original_wrapper(machine,flags)
    flash_before=machine.flash.snapshot()
    unused=b''.join(machine.cpu.reg(register).to_bytes(4,'little') for register in (2,3))
    until(machine,0x03D47E2A,quantum=1000)
    assert machine.cpu.cpsr==0x33  # Original ADDS H+1 resets NZCV.
    assert machine.cpu.reg(0)==H+1 and machine.cpu.reg(2)==8
    assert machine.read(P,8)==bytes.fromhex(WIRE)
    assert machine.u32(P+0x18)==machine.u32(P+0x20)==machine.cpu.reg(6)==0
    # Native PUSH saved r2/r3 here; HLE did not manufacture a query tail.
    assert machine.read(P+8,8)==unused
    until(machine,0x03CDA4D8,quantum=1000)
    assert machine.read(H,9)==b'\x08'+bytes.fromhex(WIRE)
    assert machine.cpu.reg(0)==1 and machine.cpu.reg(13)==P+0x18
    assert machine.nor_property.calls==1 and machine.rom_library.calls==1
    record=machine.rom_library.history[-1]
    assert (record['operation'],record['destination'],record['source'],record['count'],record['caller'])==(
        'copy8',H+1,P,8,0x03D47E2C)
    flash_after=machine.flash.snapshot(); flash_before.pop('elapsed_ticks'); flash_after.pop('elapsed_ticks')
    assert flash_after==flash_before
    assert machine.board.interrupts.depth==0


@pytest.mark.parametrize('boundary',(SITE,RETURN))
def test_native_before_or_after_hle_archive_resumes_returned_replacement_without_cpu_repair(
        controlled_library,tmp_path,boundary):
    machine=seed(controlled_library); enter_original_wrapper(machine)
    if boundary == SITE:
        # The model stops at SITE before later code observers run. Retire the
        # original caller BL with one instruction, then save before the entry
        # has prepared any host work; no register or PC repair is needed.
        until(machine,0x03D47E1E,quantum=1000)
        assert machine.run(1,quantum=1)=='budget_exhausted'
        assert machine.cpu.reg(15)==SITE and machine.pending is None
        assert machine.nor_property.calls==0
    else:
        until(machine,boundary,quantum=1000)
    before=protected(machine); path=tmp_path/'nor-property.state'; save_state(machine,path)
    restored=load_state(machine,path)
    assert restored is not machine and protected(restored)==before
    until(restored,0x03CDA4D8,quantum=1000)
    assert restored.read(H,9)==b'\x08'+bytes.fromhex(WIRE)
    assert restored.nor_property.calls==1 and protected(machine)==before


def test_public_run_handoff_and_unsaveable_prepared_interval(controlled_library,tmp_path):
    machine=seed(controlled_library); before=architecture(machine)
    machine.cpu.run(1)
    assert machine.pending[0]=='nor_property' and architecture(machine)==before
    assert machine.nor_property.calls==0
    with pytest.raises(ValueError):save_state(machine,tmp_path/'pending.state')
    # A fresh run re-prepares this still-unexecuted entry, retires only the HLE.
    assert machine.run(1,quantum=1)=='budget_exhausted'
    expected=deepcopy(before); expected['shared'][0]=16; expected['pc']=RETURN
    assert architecture(machine)==expected and machine.nor_property.calls==1


def test_retired_scalar_history_has_no_expired_frame_or_tcb_dependency(controlled_library,monkeypatch):
    machine=seed(controlled_library); endpoint=machine.nor_property
    endpoint.finish(endpoint.prepare(SITE,2))
    machine.write(P,b'R'*0x60); machine.write(TCB,b'R'*0x40); machine.w32(0x2D30,0)
    monkeypatch.setattr(machine,'read',lambda *args:pytest.fail('retired history reopened old RAM/code'))
    endpoint.validate_state(); json.dumps(endpoint.summary())
    endpoint.history[-1]['sequence']=True
    with pytest.raises(ValueError):endpoint.validate_state()


def test_policy_and_external_value_mismatch_reject_before_replacement_construction(
        controlled_library,tmp_path,monkeypatch):
    machine=seed(controlled_library); policy_path=tmp_path/'old-policy.state'
    with monkeypatch.context() as patch:
        patch.setattr(property_module,'POLICY','obsolete-property-entry-policy'); save_state(machine,policy_path)
    value_path=tmp_path/'other-value.state'; save_state(machine,value_path)
    monkeypatch.setattr(state_module,'construct',lambda *a,**k:pytest.fail('incompatible archive adopted'))
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,policy_path)
    assert protected(machine)==before
    machine.profile=replace(machine.profile,virtual_nor_property='ff'*8); before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,value_path)
    assert protected(machine)==before


@pytest.mark.parametrize('value',('', '0'*15,'0'*17,'g'*16,bytes(8),True))
def test_profile_requires_exact_eight_wire_bytes_as_hex(controlled_library,value):
    with pytest.raises(ValueError):replace(controlled_library.profile,virtual_nor_property=value)
