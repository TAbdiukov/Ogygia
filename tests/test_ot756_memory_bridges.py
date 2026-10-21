"""Controlled three-primitive bridge ABI fragments and direct virtual-contract units.

The two original E832 fragments and new E821 fragment execute original argument
setup/BL/veneer; the intervening allocation/message protocol is not simulated.
Direct ABI units deliberately vary arguments within the existing virtual import contract.
This supersedes the uncommitted fixed-global module/test argument restrictions;
its original fragment/archive positives are retained here without those guesses.
No full native task, GUI initialization or physical return-value claim is made.
"""
from copy import deepcopy
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from ot756.rom_library import IMPORT_BRIDGES
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library,enter,DESTINATION  # noqa:F401
from test_ot756_flash_execute import until

SITE,SP=0x10E9A,0x39E00
FIRST,SECOND,THIRD=0x03E83230,0x03E8325E,0x03E821A2
# Fixture catalog of three observed original setups, never an authorization list.
CALLS={FIRST:(0x032FC408,0x38),SECOND:(0x032FC0FE,8),THIRD:(0x032FC0EC,8)}
ALTERNATE=0x03EA5748


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def protected(m):
    return (architecture(m),tuple(m.read(d-4,n+8) for d,n in CALLS.values()),
        m.read(DESTINATION-8,0x200),m.rom_library.calls,m.rom_library.bytes_written,
        deepcopy(m.rom_library.history),m.pending,m.device_transaction,
        m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks,m.board.timers.epochs)


def first_fragment(m):
    # Explicit synthetic outer stack/global input; original PUSH and field stores.
    for destination,count in CALLS.values():m.write(destination-4,b'\xA5'*(count+8))
    m.write(SP,b'\xCC'*0x20)
    m.cpu.set_reg(3,0xA5A5A5A5);m.cpu.set_reg(13,SP+0x10);m.cpu.set_reg(14,0x50101)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033);m.cpu.branch(0x03E83209)
    until(m,FIRST,quantum=1000)
    assert m.cpu.reg(13)==SP and (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(0x032FC408,0,0x38)
    return m


def finish(m,caller):
    until(m,caller+4,quantum=1000)
    destination,count=CALLS[caller]
    assert m.read(destination,count)==bytes(count)
    assert (m.cpu.reg(15),m.cpu.reg(0),m.cpu.reg(13))==(caller+4,0,SP)
    assert m.rom_library.history[-1]['caller']==caller


def second_fragment(m):
    # Explicit fragment entry skips unexecuted allocation/message protocol.
    m.cpu.branch(0x03E83257);until(m,SECOND,quantum=1000)
    assert (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(0x032FC0FE,0,8)


def third_fragment(m):
    # Explicit current frame; original literal load, field store, args and BL.
    for destination,count in CALLS.values():m.write(destination-4,b'\xA5'*(count+8))
    m.cpu.set_reg(13,SP);m.cpu.set_reg(14,0x50101)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033);m.cpu.branch(0x03E82197)
    until(m,THIRD,quantum=1000)
    assert (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(0x032FC0EC,0,8)
    return m


def test_original_two_fragments_fill_exact_extents(controlled_library):
    m=first_fragment(controlled_library);first_guard=m.read(0x032FC404,0x40)
    finish(m,FIRST)
    assert m.read(0x032FC404,0x40)==first_guard[:4]+bytes(0x38)+first_guard[-4:]
    second_fragment(m);second_guard=m.read(0x032FC0FA,16);finish(m,SECOND)
    assert m.read(0x032FC0FA,16)==second_guard[:4]+bytes(8)+second_guard[-4:]
    assert m.rom_library.calls==2 and m.rom_library.bytes_written==0x40
    assert [r['caller'] for r in m.rom_library.history]==[FIRST,SECOND]


def test_new_original_literal_and_eight_byte_fill_fragment(controlled_library):
    m=third_fragment(controlled_library);before=m.read(0x032FC0E8,16)
    finish(m,THIRD)
    assert m.read(0x032FC0E8,16)==before[:4]+bytes(8)+before[-4:]
    assert m.rom_library.calls==1 and m.rom_library.bytes_written==8


@pytest.mark.parametrize('caller,after',[(c,a) for c in CALLS for a in (False,True)])
def test_actual_pre_bl_and_post_fill_archives_resume_returned_replacement(controlled_library,tmp_path,caller,after):
    m=third_fragment(controlled_library) if caller==THIRD else first_fragment(controlled_library)
    if caller==SECOND:finish(m,FIRST);second_fragment(m)
    if after:finish(m,caller)
    before=protected(m);path=tmp_path/'CONTROLLED-original-fill-bridge.ppst'
    save_state(m,path);old=m;m=load_state(old,path)
    assert m is not old and protected(m)==before and protected(old)==before
    if not after:finish(m,caller)
    destination,count=CALLS[caller]
    assert m.read(destination,count)==bytes(count)
    assert m.rom_library.calls==(2 if caller==SECOND else 1)
    assert protected(old)==before


def direct_site(m,byte=0,count=7):
    # Host ABI entry, not a fabricated application function return.
    enter(m,'fill8',destination=DESTINATION+3,source=byte,count=count)
    m.cpu.set_reg(13,SP);m.cpu.set_reg(14,THIRD+5)
    return m


@pytest.mark.parametrize('byte,count',((1,1),(0x80,0x25),(0xFF,0x11)))
def test_alternate_bridge_uses_same_bounded_argument_abi_as_canonical(controlled_library,byte,count):
    m=direct_site(controlled_library,byte,count);destination=m.cpu.reg(0)
    assert IMPORT_BRIDGES['fill8']==(0x03AEEF50,ALTERNATE)
    before=architecture(m);prepared=m.rom_library.prepare(SITE,2)
    assert architecture(m)==before
    m.rom_library.apply(prepared)
    expected=deepcopy(before);expected['shared'][0]=0;expected['pc']=THIRD+4
    assert architecture(m)==expected
    assert m.read(destination-1,count+2)==b'G'+bytes([byte])*count+b'G'


@pytest.mark.parametrize('changed',('device-destination','wrapped-count','copied-code','width','canonical-bridge'))
def test_real_abi_and_original_code_guards_reject_before_mutation(controlled_library,changed):
    m=direct_site(controlled_library);width=2
    if changed=='device-destination':m.cpu.set_reg(0,0x0600D000)
    elif changed=='wrapped-count':m.cpu.set_reg(2,0xFFFFFFFF)
    elif changed=='copied-code':m.cpu.set_reg(0,0x10E98)
    elif changed=='stack-overlap':m.cpu.set_reg(0,SP)
    elif changed=='wide-byte':m.cpu.set_reg(1,256)
    elif changed=='zero-count':m.cpu.set_reg(2,0)
    elif changed=='width':width=4
    elif changed=='unknown-caller':m.cpu.set_reg(14,0x03E82197)  # Original BL to another service.
    elif changed=='protected-lower':m.cpu.set_reg(14,0x02ED2205)
    elif changed=='caller-code':m.memory.write_code(THIRD,b'\0'*4)
    elif changed=='canonical-bridge':m.memory.write_code(IMPORT_BRIDGES['fill8'][0]+12,b'\0'*4)
    else:m.memory.write_code(ALTERNATE+12,b'\0'*4)
    before=protected(m)
    with pytest.raises(Trap):m.rom_library.prepare(SITE,width)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('canonical-bridge','cpu'))
def test_apply_reproves_bridge_and_prepared_cpu_before_any_fill(controlled_library,changed):
    m=direct_site(controlled_library);prepared=m.rom_library.prepare(SITE,2)
    if changed=='bridge':m.memory.write_code(ALTERNATE+12,b'\0'*4)
    elif changed=='canonical-bridge':m.memory.write_code(IMPORT_BRIDGES['fill8'][0]+12,b'\0'*4)
    else:m.cpu.set_reg(2,m.cpu.reg(2)+1)
    before=protected(m)
    with pytest.raises(Trap):m.rom_library.apply(prepared)
    assert protected(m)==before


def test_retired_history_does_not_reopen_fragment_stack_or_globals(controlled_library,monkeypatch):
    m=first_fragment(controlled_library);finish(m,FIRST)
    m.write(SP,b'R'*0x20);m.write(0x032FC408,b'R'*0x38)
    def expired(*args):pytest.fail('retired fill history reopened guest memory')
    monkeypatch.setattr(m,'read',expired);m.rom_library.validate_state()


# Each separate entry is an original argument-setup fragment. The surrounding
# application parser/character conversion is not replaced or claimed executed.
OTHER={'copy8':(0x03E70542,0x03E70548,0x21),'move16':(0x03E79458,0x03E7945E,7)}


def other_fragment(m,operation):
    entry,caller,count=OTHER[operation]
    source=0x50100;destination=DESTINATION
    m.cpu.set_reg(13,SP);m.cpu.set_reg(14,0x50101)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033)
    if operation=='copy8':
        source=SP+4;m.write(source,bytes(range(count)));m.cpu.set_reg(4,destination)
    else:
        m.write(SP,source.to_bytes(4,'little'));m.write(SP+0x14,destination.to_bytes(4,'little'))
        m.cpu.set_reg(5,count)
    m.cpu.branch(entry|1);until(m,caller,quantum=1000)
    assert (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(destination,source,count)
    size=count*(2 if operation=='move16' else 1)
    return caller,destination,m.read(source,size)


def finish_other(m,operation,caller,destination,expected):
    until(m,caller+4,quantum=1000)
    assert m.read(destination-1,len(expected)+2)==b'G'+expected+b'G'
    assert (m.cpu.reg(15),m.cpu.reg(0),m.cpu.reg(13))==(caller+4,0,SP)
    assert m.rom_library.history[-1]['operation']==operation
    assert m.rom_library.bytes_written==len(expected)


@pytest.mark.parametrize('operation',('copy8','move16'))
def test_original_copy_and_move_argument_setups_use_verified_alternate_bridges(controlled_library,operation):
    m=controlled_library;caller,destination,expected=other_fragment(m,operation)
    finish_other(m,operation,caller,destination,expected)


@pytest.mark.parametrize('operation,after',[(op,a) for op in OTHER for a in (False,True)])
def test_copy_and_move_original_pre_bl_post_import_archives(controlled_library,tmp_path,operation,after):
    m=controlled_library;caller,destination,expected=other_fragment(m,operation)
    if after:finish_other(m,operation,caller,destination,expected)
    before=protected(m);path=tmp_path/'CONTROLLED-original-memory-bridge.ppst'
    save_state(m,path);old=m;m=load_state(old,path)
    assert m is not old and protected(m)==before and protected(old)==before
    if not after:finish_other(m,operation,caller,destination,expected)
    assert m.read(destination,len(expected))==expected and protected(old)==before


@pytest.mark.parametrize('operation,changed',(('copy8','device-source'),('move16','alignment')))
def test_copy_device_and_move_alignment_guards_remain_strict(controlled_library,operation,changed):
    m=controlled_library;site=enter(m,operation,destination=DESTINATION,source=0x50100,count=7)
    m.cpu.set_reg(13,SP);m.cpu.set_reg(14,OTHER[operation][1]+5)
    if changed=='overlap':m.cpu.set_reg(1,DESTINATION+1)
    elif changed=='device-source':m.cpu.set_reg(1,0x0600D000)
    elif changed=='alignment':m.cpu.set_reg(0,DESTINATION+1)
    elif changed=='wrong-operation':m.cpu.set_reg(14,OTHER['move16'][1]+5)
    else:m.memory.write_code(IMPORT_BRIDGES[operation][1]+12,b'\0'*4)
    before=protected(m)
    with pytest.raises(Trap):m.rom_library.prepare(site,2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('stack-overlap','wide-byte','zero-count','unknown-caller',
    'protected-lower','caller-code','bridge'))
def test_general_abi_does_not_authorize_by_prior_caller_or_bridge_route(controlled_library,changed):
    m=direct_site(controlled_library);width=2
    if changed=='device-destination':m.cpu.set_reg(0,0x0600D000)
    elif changed=='wrapped-count':m.cpu.set_reg(2,0xFFFFFFFF)
    elif changed=='copied-code':m.cpu.set_reg(0,0x10E98)
    elif changed=='stack-overlap':m.cpu.set_reg(0,SP)
    elif changed=='wide-byte':m.cpu.set_reg(1,256)
    elif changed=='zero-count':m.cpu.set_reg(2,0)
    elif changed=='width':width=4
    elif changed=='unknown-caller':m.cpu.set_reg(14,0x03E82197)  # Original BL to another service.
    elif changed=='protected-lower':m.cpu.set_reg(14,0x02ED2205)
    elif changed=='caller-code':m.memory.write_code(THIRD,b'\0'*4)
    elif changed=='canonical-bridge':m.memory.write_code(IMPORT_BRIDGES['fill8'][0]+12,b'\0'*4)
    else:m.memory.write_code(ALTERNATE+12,b'\0'*4)
    destination,count,byte=(m.cpu.reg(i) for i in (0,2,1))
    before=architecture(m);prepared=m.rom_library.prepare(SITE,width);m.rom_library.apply(prepared)
    expected=deepcopy(before);expected['shared'][0]=0;expected['pc']=m.cpu.reg(14)&~1
    assert architecture(m)==expected and m.read(destination,count)==bytes((byte&255,))*count


def test_completion_does_not_reopen_an_unused_alternate_bridge(controlled_library):
    m=direct_site(controlled_library);prepared=m.rom_library.prepare(SITE,2)
    m.memory.write_code(ALTERNATE+12,b'\0'*4)
    m.rom_library.apply(prepared)
    assert m.read(prepared['destination'],prepared['size'])==bytes(prepared['size'])


@pytest.mark.parametrize('operation,changed',(('copy8','overlap'),('copy8','wrong-operation'),('move16','bridge')))
def test_memory_operation_is_bound_to_current_veneer_not_prior_caller_route(controlled_library,operation,changed):
    m=controlled_library;site=enter(m,operation,destination=DESTINATION,source=0x50100,count=7)
    m.cpu.set_reg(13,SP);m.cpu.set_reg(14,OTHER[operation][1]+5)
    if changed=='overlap':m.cpu.set_reg(1,DESTINATION+1)
    elif changed=='device-source':m.cpu.set_reg(1,0x0600D000)
    elif changed=='alignment':m.cpu.set_reg(0,DESTINATION+1)
    elif changed=='wrong-operation':m.cpu.set_reg(14,OTHER['move16'][1]+5)
    else:m.memory.write_code(IMPORT_BRIDGES[operation][1]+12,b'\0'*4)
    source,destination,count=(m.cpu.reg(i) for i in (1,0,2))
    size=count*(2 if operation=='move16' else 1);data=m.read(source,size)
    m.rom_library.apply(m.rom_library.prepare(site,2))
    assert m.read(destination,size)==data
