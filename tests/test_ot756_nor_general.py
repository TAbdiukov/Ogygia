"""Controlled copied FT17 calls: ABI compatibility, not a complete phone boot."""
from collections import deque
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import nor_byte_tail as lanes
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library, architectural_state
from test_ot756_nor_byte_tail import seed
from test_ot756_ft17_lanes import unlock_original
from test_ot756_flash_execute import until

SP, SOURCE, TARGET, RETURN = 0x48000, 0x49000, 0x02E2881C, 0x50100
DATA = b'\x36\xA5\x72\x19'


def entered(m, pc=lanes.PC, *, count=1, source=SOURCE, target=TARGET, mode=0x13):
    """Declare four inner arguments; no TCB, caller ancestry or queue lease."""
    seed(m)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000020 | mode)
    m.write(SP, b'\xA5'*0x44)
    if SOURCE <= source < SOURCE+4:
        m.write(SOURCE, DATA)
    original = target+1 if pc in (lanes.PREFIX_PC, lanes.FIRST_PC) else target
    for offset, value in ((0x1C, original), (0x24, source), (0x28, count), (0x40, 1)):
        m.w32(SP+offset, value)
    values = {0:source if pc==lanes.FIRST_PC else source+1 if pc==lanes.PC else
                 0x3600 if pc==lanes.PREFIX_PC else 0xA5000000,
              1:(source-0x1F)&0xFFFFFFFF if pc==lanes.PREFIX_PC else source,
              5:target, 6:1, 10:0x11223344, 13:SP, 14:RETURN|1}
    for register,value in values.items():m.cpu.set_reg(register,value)
    # Old application records deliberately have no meaningful ownership here.
    m.w32(0x2D30, 0);m.w32(0x502C, 0)
    m.cpu.branch(pc|1)
    return m


def protected(m):
    return (architectural_state(m),m.read(SP,0x44),m.read(SOURCE,4),
            deepcopy(m.flash.snapshot()),deepcopy(m.nor_byte_tail.summary()),
            m.pending,m.device_transaction)


@pytest.mark.parametrize('mode',(0x10,0x11,0x12,0x13,0x17,0x1B,0x1F))
def test_normal_architectural_modes_and_unlisted_frames_are_available(controlled_library,mode):
    m=entered(controlled_library,mode=mode);before=protected(m)
    packet=m.nor_byte_tail.prepare(lanes.PC,2)
    m.nor_byte_tail.apply(packet)
    expected=deepcopy(before[0]);expected['pc']=lanes.PC+2
    expected['shared'][0]=0
    # FIQ's r0 remains shared, while its banked r8..r14 stay untouched.
    assert architectural_state(m)==expected
    assert protected(m)[1:4]==before[1:4]
    assert set(m.nor_byte_tail.history[-1])==lanes.GENERAL_HISTORY_KEYS
    assert m.nor_byte_tail.history[-1]['payload'] is None
    m.nor_byte_tail.validate_state()


@pytest.mark.parametrize('program_mode',(3,0xFFFFFFFF))
def test_other_native_common_branch_modes_preserve_later_guest_error_handling(controlled_library,program_mode):
    m=entered(controlled_library)
    m.w32(SP+0x40,program_mode);m.cpu.set_reg(6,program_mode)
    before=protected(m)
    m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PC,2))
    assert m.nor_byte_tail.history[-1]['program_mode']==program_mode
    expected=deepcopy(before[0]);expected['pc']=lanes.PC+2;expected['shared'][0]=0
    assert architectural_state(m)==expected and protected(m)[1:4]==before[1:4]


@pytest.mark.parametrize('pc,count,source,result',(
    (0x3C540,3,SOURCE+1,0xA5),(0x3C54A,3,SOURCE,0),
    (0x3C57A,1,SOURCE,0),(0x3C57A,3,SOURCE,0xA5),
    (0x3C580,2,SOURCE+1,0xA5)))
def test_only_the_actual_consumed_byte_is_read(controlled_library,monkeypatch,pc,count,source,result):
    m=entered(controlled_library,pc,count=count,source=source)
    before=protected(m);read=m.read;seen=[]
    byte_at=None if pc==0x3C54A or pc==0x3C57A and count==1 else source+(pc==0x3C57A)
    def bounded(address,size):
        if address<SOURCE+8 and SOURCE-4<address+size:
            assert (address,size)==(byte_at,1)
            seen.append((address,size))
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        p=m.nor_byte_tail.prepare(pc,2);m.nor_byte_tail.apply(p)
    assert bool(seen)==(byte_at is not None)
    expected=deepcopy(before[0]);expected['pc']=pc+2
    expected['shared'][lanes.CASES[pc][2]]=result
    assert architectural_state(m)==expected and protected(m)[1:4]==before[1:4]


@pytest.mark.parametrize('source_parity,target_parity,count',(
    (a,b,n) for a in (0,1) for b in (0,1) for n in (1,4)))
def test_full_native_writer_programs_bytes_status_and_return_for_all_parities(
        controlled_library,source_parity,target_parity,count):
    m=controlled_library;unlock_original(m)
    source,target=SOURCE+source_parity,TARGET+target_parity
    m.write(SOURCE,DATA+b'\x63')
    data=m.read(source,count);before=m.flash._array(target-1,count+2)
    outer=SP+0x100
    m.w32(outer,1)  # Declared fifth mode argument; PUSH constructs inner frame.
    for r,v in ((0,target),(1,0),(2,source),(3,count),(10,0x12345678),(13,outer),(14,RETURN|1)):
        m.cpu.set_reg(r,v)
    m.w32(0x2D30,0);m.w32(0x502C,0)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x3C501)
    until(m,RETURN,budget=2500,quantum=20)
    expected=bytearray(before)
    for i,byte in enumerate(data):expected[i+1]&=byte
    assert m.flash._array(target-1,count+2)==bytes(expected)
    assert m.cpu.reg(0)==0 and m.cpu.reg(13)==outer
    assert m.flash.mode=='array' and m.flash.pending is None
    assert m.flash.completed_operations==(count+target_parity+1)//2
    assert all(row['family']==lanes.GENERAL_FAMILY for row in m.nor_byte_tail.history)
    m.nor_byte_tail.validate_state()


def test_readonly_rom_is_a_valid_consumed_source(controlled_library):
    source=0x03B70305;m=entered(controlled_library,lanes.PAYLOAD_PC,count=2,source=source)
    expected=m.read(source,1)[0]
    m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PAYLOAD_PC,2))
    assert m.cpu.reg(1)==expected


@pytest.mark.parametrize('target',(0x02EC0000,0x02FEFFFE))
def test_protected_bank_writer_reaches_native_error_return_without_mutation(controlled_library,target):
    m=controlled_library;unlock_original(m)
    m.write(SOURCE,DATA)
    before=m.flash._array(target,2),deepcopy(m.flash.sectors),m.flash.completed_operations
    outer=SP+0x100
    m.w32(outer,1)
    for r,v in ((0,target),(1,0),(2,SOURCE),(3,2),(13,outer),(14,RETURN|1)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x3C501)
    until(m,RETURN,budget=2500,quantum=20)
    assert m.cpu.reg(0)!=0 and m.cpu.reg(13)==outer
    assert (m.flash._array(target,2),m.flash.sectors,m.flash.completed_operations)==before
    assert m.flash.pending is None and m.flash.mode=='array'
    assert m.nor_byte_tail.history[-1]['target']==target
    m.nor_byte_tail.validate_state()


def test_protected_bank_retired_lane_roundtrips_without_authorizing_writes(controlled_library,tmp_path):
    m=entered(controlled_library,count=2,target=0x02FEFFFE)
    before=deepcopy(m.flash.snapshot())
    m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PC,2))
    assert m.cpu.reg(0)==DATA[1] and m.flash.snapshot()==before
    archive=tmp_path/'protected-lane.ppst'
    save_state(m,archive);restored=load_state(m,archive)
    try:
        assert restored.nor_byte_tail.summary()==m.nor_byte_tail.summary()
        assert restored.flash.snapshot()==before
    finally:
        from ot756.state import dispose
        dispose(restored)


@pytest.mark.parametrize('stage',('pre','post'))
def test_current_archive_replacement_preserves_new_retired_scalars(controlled_library,tmp_path,stage):
    m=entered(controlled_library,lanes.PAYLOAD_PC,count=2,source=SOURCE+1)
    if stage=='post':m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PAYLOAD_PC,2))
    before=protected(m);old=m;path=tmp_path/f'CONTROLLED-general-tail-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage=='pre':m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PAYLOAD_PC,2))
    assert m.nor_byte_tail.calls==1 and protected(old)==before


@pytest.mark.parametrize('changed',('width','arm','operand','mode0','mode2','buffer','count','target',
    'copy','pending','lease','nor-status','source-mmio','source-overflow'))
def test_real_unsafe_or_unknown_arguments_reject_atomically(controlled_library,changed):
    m=entered(controlled_library);width=2
    if changed=='width':width=True
    elif changed=='arm':m.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='operand':m.cpu.set_reg(0,SOURCE+3)
    elif changed in ('mode0','mode2'):m.w32(SP+0x40,int(changed[-1]))
    elif changed=='buffer':m.w32(SP+0x24,SOURCE+2)
    elif changed=='count':m.w32(SP+0x28,0)
    elif changed=='target':m.cpu.set_reg(5,0x03000000)
    elif changed=='copy':m.memory.write_code(0x3C590,b'\0\0')
    elif changed=='pending':m.pending=('foreign',)
    elif changed=='lease':m.device_transaction=(m.board,TARGET,TARGET+2)
    elif changed=='nor-status':m.flash.write(TARGET,2,0x70)
    elif changed=='source-mmio':m.w32(SP+0x24,0x06000000);m.cpu.set_reg(0,0x06000001)
    else:m.w32(SP+0x24,0xFFFFFFFE);m.w32(SP+0x28,4);m.cpu.set_reg(0,0xFFFFFFFF)
    before=protected(m)
    with pytest.raises(Trap):m.nor_byte_tail.prepare(lanes.PC,width)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('byte','frame','cpu','protection','code','packet'))
def test_prepare_apply_reproves_actual_consumed_state(controlled_library,changed):
    m=entered(controlled_library,count=3);p=m.nor_byte_tail.prepare(lanes.PC,2)
    if changed=='byte':m.write(SOURCE+1,b'\x17')
    elif changed=='frame':m.w32(SP+0x28,2)
    elif changed=='cpu':m.cpu.set_reg(7,m.cpu.reg(7)^1)
    elif changed=='protection':m.flash.read_only=False
    elif changed=='code':m.memory.write_code(0x3C590,b'\0\0')
    else:p['record']['remaining']=True
    before=protected(m)
    with pytest.raises(Trap):m.nor_byte_tail.apply(p)
    assert protected(m)==before


def test_retired_general_journal_never_reopens_expired_frame_or_mapping(controlled_library,monkeypatch):
    m=entered(controlled_library);m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PC,2))
    m.write(SP,b'\0'*0x44)
    def forbidden(*args,**kwargs):pytest.fail('retired validation read live data/code')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden)
        patch.setattr(type(m.nor_byte_tail),'_mapped_span',forbidden)
        m.nor_byte_tail.validate_state()


def test_legacy_scalar_journal_and_new_record_can_coexist(controlled_library):
    m=entered(controlled_library)
    old=dict(kind=lanes.TAIL_KIND,family=lanes.LEGACY_FAMILY,pc=lanes.PC,next_pc=lanes.PC+2,
        caller=lanes.CALLER,sp=0x0314DCD8,tcb=0x1DFC,target=TARGET,
        buffer=0x0314DD9C,payload=0x7F,result=0)
    m.nor_byte_tail.calls=1;m.nor_byte_tail.history=deque((old,),maxlen=32)
    m.nor_byte_tail.apply(m.nor_byte_tail.prepare(lanes.PC,2))
    assert m.nor_byte_tail.history[0] is old and m.nor_byte_tail.calls==2
    m.nor_byte_tail.validate_state()
    with pytest.raises(ValueError):m.nor_byte_tail._legacy_validate_state()
