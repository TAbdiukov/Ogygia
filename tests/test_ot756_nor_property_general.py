"""Controlled original eight-byte wrapper; arbitrary caller buffers, not boot.

No task, heap-allocation ancestry or hardware identity is synthesized. Native
PUSH, entry BL, length-byte store, memcpy and POP execute. Only the configured
eight property bytes and HLE return16 are virtual; no unused tail is supplied.
"""
from copy import deepcopy
from dataclasses import replace
from struct import pack

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import nor_property as prop
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_flash_execute import until
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


SITE, RETURN, OUTER = 0x03B4D664, 0x03D47E22, 0x52000
WIRE = '0123456789abcdef'
# First pair is native093's real SP/unaligned material. The second is an
# unrelated controlled low-RAM stack/buffer with no native task declaration.
CASES = ((0x03154A80,0x030063FB,0x031524A8,0),
         (0x58000,0x50103,0xDEADBEEF,3))


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def fragment(m, case=CASES[0], value=WIRE):
    sp,material,r10,depth=case
    m.profile=replace(m.profile,virtual_nor_property=value)
    m.nor_property=prop.NorPropertyService(m)
    m.memory.write_code(OUTER,bytes.fromhex('fee7'))
    m.write(sp-8,b'\xA5'*0x28)
    m.write(material-4,b'\xC9'*17)
    # Descriptive current-task metadata is intentionally not a valid TCB.
    m.w32(0x2D30,0xCAFE0001)
    m.board.interrupts.depth=depth
    for register,word in ((0,material),(1,0x11223344),(2,0x55667788),
                         (3,0x99AABBCC),(4,0x12345678),(6,0x76543210),
                         (10,r10),(13,sp+0x18),(14,OUTER|1)):
        m.cpu.set_reg(register,word)
    m.cpu.branch(0x03D47E19)
    m.uc.reg_write(UC_ARM_REG_CPSR,0xF0000033)
    return m


def before_entry(m):
    until(m,0x03D47E1E,budget=10,quantum=10)
    m.pending=None  # Only the controlled before-BL boundary.
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert (m.cpu.reg(15),m.cpu.reg(14),m.cpu.reg(0))==(SITE,0x03D47E23,m.cpu.reg(13))
    assert m.pending is None and m.nor_property.calls==0


def finish(m,case=CASES[0],value=WIRE):
    sp,material,_,depth=case
    m.pending=None  # Only a preceding controlled stop.
    until(m,OUTER,budget=40,quantum=20)
    assert m.read(material-1,11)==b'\xC9\x08'+bytes.fromhex(value)+b'\xC9'
    assert (m.cpu.reg(0),m.cpu.reg(4),m.cpu.reg(13))==(1,0x12345678,sp+0x18)
    assert m.nor_property.calls==1 and m.board.interrupts.depth==depth
    assert m.rom_library.history[-1]['operation']=='copy8'
    m.pending=None


def protected(m,case=CASES[0]):
    sp,material,_,_=case
    return (architecture(m),m.read(sp-8,0x28),m.read(material-4,17),
            m.flash.snapshot(),deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,
            deepcopy(m.nor_property.history),m.nor_property.calls,
            deepcopy(m.rom_library.summary()),m.device_transaction,m.pending)


@pytest.mark.parametrize('case',CASES)
@pytest.mark.parametrize('value',[WIRE,'00'*8,'FF'*8])
def test_original_wrapper_general_caller_unaligned_output_and_gate_independence(controlled_library,case,value):
    m=fragment(controlled_library,case,value);before_entry(m)
    sp,material,_,_=case
    before=protected(m,case);packet=m.nor_property.prepare(SITE,2)
    assert protected(m,case)==before
    m.nor_property.finish(packet)
    expected=deepcopy(before[0]);expected['shared'][0]=16;expected['pc']=RETURN
    assert architecture(m)==expected
    assert m.read(sp,8)==bytes.fromhex(value)
    assert m.read(sp+8,0x10)==before[1][16:32]
    assert m.read(material-4,17)==before[2]
    assert protected(m,case)[3:7]==before[3:7]
    assert m.nor_property.history[-1]['tcb']==0xCAFE0001
    assert m.nor_property.history[-1]['material']==material
    finish(m,case,value)


@pytest.mark.parametrize('boundary',[SITE,RETURN,0x03D47E30])
def test_real_pre_post_query_and_copy_archives_resume_returned_replacement(controlled_library,tmp_path,boundary):
    m=fragment(controlled_library);before_entry(m)
    if boundary!=SITE:until(m,boundary,budget=40,quantum=20)
    m.pending=None
    before=protected(m);old=m;path=tmp_path/'general-nor.ppst'
    save_state(m,path);m=load_state(m,path)
    assert m is not old and protected(m)==protected(old)==before
    finish(m)
    assert protected(old)==before


def test_no_old_scratch_material_tcb_or_ancestry_reads(controlled_library,monkeypatch):
    m=fragment(controlled_library);before_entry(m)
    sp,material,_,_=CASES[0];read=m.read
    def checked(address,size):
        assert not(address<sp+0x18 and sp<address+size),'opaque scratch/control read'
        assert not(address<material+9 and material<address+size),'future output read'
        assert not(address<0x32F44 and 0x32E40<address+size),'old task1002 globals'
        return read(address,size)
    with monkeypatch.context() as p:
        p.setattr(m,'read',checked)
        m.nor_property.finish(m.nor_property.prepare(SITE,2))
    finish(m)


@pytest.mark.parametrize('changed',['width','mode','return','argument','scratch-bounds',
    'material-bounds','material-overlap','scratch-code','material-code','code','bus','nor-pending'])
def test_actual_unsafe_contexts_reject_before_effects(controlled_library,changed):
    m=fragment(controlled_library);before_entry(m);width=2
    if changed=='width':width=4
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0x32)
    elif changed=='return':m.cpu.set_reg(14,0x03D47E25)
    elif changed=='argument':m.cpu.set_reg(0,m.cpu.reg(13)+4)
    elif changed=='scratch-bounds':
        m.cpu.set_reg(13,0x5FFF0);m.cpu.set_reg(0,0x5FFF0)
    elif changed=='material-bounds':m.cpu.set_reg(4,0x033CEBB4)
    elif changed=='material-overlap':m.cpu.set_reg(4,m.cpu.reg(13)-1)
    elif changed=='scratch-code':m.cpu.set_reg(13,0x18000);m.cpu.set_reg(0,0x18000)
    elif changed=='material-code':m.cpu.set_reg(4,0x18001)
    elif changed=='code':m.memory.write_code(0x03D47E24,bytes(2))
    elif changed=='bus':m.device_transaction=('unowned',)
    else:m.flash.phase='program'
    before=protected(m)
    with pytest.raises(Trap):m.nor_property.prepare(SITE,width)
    assert protected(m)==before


@pytest.mark.parametrize('changed',['cpu','configuration','protection','typed-packet'])
def test_prepare_finish_reproof_is_atomic(controlled_library,changed):
    m=fragment(controlled_library);before_entry(m);packet=m.nor_property.prepare(SITE,2)
    if changed=='cpu':m.cpu.set_reg(4,m.cpu.reg(4)+1)
    elif changed=='configuration':m.profile=replace(m.profile,virtual_nor_property='ff'*8)
    elif changed=='protection':m.flash.unlocked.add(0)
    else:packet['cpu']['registers'][8]=False
    before=protected(m)
    with pytest.raises(Trap):m.nor_property.finish(packet)
    assert protected(m)==before


def test_disabled_input_and_foreign_entry_do_not_claim_success(controlled_library):
    m=fragment(controlled_library,value=None);before_entry(m);before=protected(m)
    assert m.nor_property.prepare(SITE,2) is None
    assert m.nor_property.prepare(SITE+2,2) is None
    assert protected(m)==before


def test_retired_history_keeps_scalar_bounds_without_reopening_guest_lifetimes(controlled_library,monkeypatch):
    m=fragment(controlled_library);before_entry(m)
    m.nor_property.finish(m.nor_property.prepare(SITE,2))
    m.write(CASES[0][0],b'R'*0x18);m.w32(0x2D30,0)
    with monkeypatch.context() as p:
        p.setattr(m,'read',lambda *args:pytest.fail('retired frame/code/TCB reopened'))
        m.nor_property.validate_state()
        for key,value in [('tcb',True),('material',m.nor_property.history[-1]['sp']),
                          ('sp',0xFFFFFFFC),('output',1)]:
            old=m.nor_property.history[-1][key];m.nor_property.history[-1][key]=value
            with pytest.raises(ValueError):m.nor_property.validate_state()
            m.nor_property.history[-1][key]=old
