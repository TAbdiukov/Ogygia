"""Controlled original menu lookahead; no boot, physical RAM or Menu claim.

TCB/table/selector inputs are declared here. Original E104A2 PUSH and argument
loads construct the frame; original E10508 LDRH and comparisons execute. The
FFFF comparison is an explicitly test-only alternative after the same proof.
"""
import json
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import ui_leaf_type as leaf
from ot756.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401

SITE, AFTER_READ, AFTER_EQUIVALENT = leaf.SITE, leaf.SITE + 2, 0x03E10518
TABLE, TABLE_SIZE, ADDRESS = leaf.TABLE, leaf.TABLE_SIZE, leaf.ADDRESS
TCB = 0x1BBC


def pre_read(m, *, row=1, r10=0, stack_base=0x34CF8, stack_size=0x1F40):
    """Declared native ownership; original prologue builds the real inner frame."""
    assert row in (1, 3)
    original=m.firmware.file_data[0x817B2C:0x817B2C+TABLE_SIZE]
    assert len(original)==TABLE_SIZE
    m.write(TABLE,original)
    # Original record+12 selects this separate 20-byte action record. A low
    # selector is an explicit controlled input, avoiding unrelated app helpers.
    index=int.from_bytes(original[16*row+12:16*row+14],'little')
    m.write(0x032CF5D0+20*index+0x10,b'\0\0')
    for a,v in ((0x660,0x1A3C),(0x664,0x32),(0x668,0x40),(0x2D30,TCB),
                (TCB+0x18,stack_base),(TCB+0x1C,stack_size)):
        m.w32(a,v)
    entry_sp=stack_base+stack_size-0x100
    for r,v in ((0,row),(4,0x12345678),(5,0x22334455),(6,0x55667788),
                (7,0x66778899),(10,r10),(13,entry_sp),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033);m.cpu.branch(0x03E104A3)
    def boundary(uc,pc,width,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=SITE,end=SITE)
    try:m.cpu.run(200)
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==SITE and m.pending is None
    sp=m.cpu.reg(13)
    assert sp==entry_sp-leaf.FRAME_SIZE
    assert m.u32(sp+leaf.ROW_SLOT)==TABLE+16*row
    assert m.cpu.reg(1)==ADDRESS-8 and m.cpu.reg(2)==0xFFFF0 and m.cpu.reg(3)==TABLE
    assert m.cpu.reg(10)==r10
    return m


def finish_prefix(m):
    m.cpu.run(7)
    assert m.cpu.reg(15)==AFTER_EQUIVALENT and m.pending is None
    return m


def protected(m,sp):
    return (architectural_state(m),m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),
        m.read(TCB,0x40),m.read(0x660,12),m.read(0x2D30,4),m.board.interrupts.snapshot(),
        m.flash.snapshot(),m.pending,m.device_transaction,m.quanta,m.requested_instructions,
        m.instruction_entries,m.board.timers.elapsed_ticks,m.board.timers.epochs)


@pytest.mark.parametrize('row,r10',((1,0),(3,0xDEADBEEF)))
def test_original_prologue_and_halfword_load_preserve_opaque_r10(controlled_library,row,r10):
    m=pre_read(controlled_library,row=row,r10=r10);sp=m.cpu.reg(13)
    old=(m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),m.board.interrupts.snapshot(),
         m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.cpu.run(1)
    assert m.cpu.reg(15)==AFTER_READ and m.cpu.reg(1)==0 and m.cpu.reg(10)==r10
    assert old==(m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),m.board.interrupts.snapshot(),
                 m.board.timers.elapsed_ticks,m.board.timers.epochs)


def test_zero_and_ffff_follow_the_same_original_branch_and_converge_after_flag_overwrite(
        controlled_library,tmp_path,monkeypatch):
    m=pre_read(controlled_library,r10=0xDEADBEEF)
    save_state(m,tmp_path/'before-native-leaf-load.ppst');clone=load_state(m,tmp_path/'before-native-leaf-load.ppst')
    original=leaf.read;calls=[]
    def alternative(machine,address,width):
        value=original(machine,address,width)  # Exact normal proof still runs.
        assert value==0
        calls.append((machine is clone,address,width))
        return 0xFFFF if machine is clone else value
    monkeypatch.setattr(leaf,'read',alternative)
    try:
        finish_prefix(m);finish_prefix(clone)
        assert calls==[(False,ADDRESS,2),(True,ADDRESS,2)]
        assert architectural_state(m)==architectural_state(clone)
        assert m.cpu.reg(1)==0x032D267C and m.cpu.cpsr&0xF0000000==0x80000000
        assert protected(m,m.cpu.reg(13))==protected(clone,clone.cpu.reg(13))
    finally:dispose(clone)


def test_idempotent_input_has_no_storage_time_irq_or_cpu_effect(controlled_library):
    m=pre_read(controlled_library);sp=m.cpu.reg(13)
    leaf.read(m,ADDRESS,2)  # Establish only the excluded image cache first.
    before=protected(m,sp)
    assert leaf.read(m,ADDRESS,2)==leaf.read(m,ADDRESS,2)==0
    assert protected(m,sp)==before


def test_sparse_proof_reads_only_initialized_pointer_child_and_native_ownership(controlled_library,monkeypatch):
    m=pre_read(controlled_library);sp=m.cpu.reg(13);seen=[];original=type(m).read
    allowed={*leaf.CODE,(0x660,4),(0x664,4),(0x668,4),(0x2D30,4),
        (TCB+0x18,4),(TCB+0x1C,4),(sp+leaf.ROW_SLOT,4),(TABLE+16+2,2),(TABLE+16+8,4)}
    def sparse(machine,address,size):
        assert machine is m and (address,size) in allowed
        seen.append((address,size));return original(machine,address,size)
    monkeypatch.setattr(type(m),'read',sparse)
    assert leaf.read(m,ADDRESS,2)==0
    assert (sp+leaf.ROW_SLOT,4) in seen and (TABLE+18,2) in seen


@pytest.mark.parametrize('changed',('byte','word','bool-width','float-address','neighbor','pc','ARM','user',
    'r1','r2','r3','row-before','row-end','row-misaligned','child-present','sp-align','sp-outside',
    'tcb','pool','stack-size','record-stack-alias','pending','lease','remap','code','literal','image',
    'loaded-type','loaded-qualifier','static-buffer-permissions'))
def test_real_guard_failures_reject_before_any_input_or_guest_effect(controlled_library,changed):
    m=pre_read(controlled_library);sp=m.cpu.reg(13);address,width=ADDRESS,2
    if changed=='byte':width=1
    elif changed=='word':width=4
    elif changed=='bool-width':width=True
    elif changed=='float-address':address=float(ADDRESS)
    elif changed=='neighbor':address+=2
    elif changed=='pc':m.cpu.branch(SITE+3)
    elif changed=='ARM':m.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='user':m.uc.reg_write(UC_ARM_REG_CPSR,0x30)
    elif changed in ('r1','r2','r3'):m.cpu.set_reg(int(changed[1]),m.cpu.reg(int(changed[1]))+2)
    elif changed=='row-before':m.w32(sp+leaf.ROW_SLOT,TABLE-16)
    elif changed=='row-end':m.w32(sp+leaf.ROW_SLOT,leaf.TABLE_END)
    elif changed=='row-misaligned':m.w32(sp+leaf.ROW_SLOT,TABLE+17)
    elif changed=='child-present':m.write(TABLE+18,b'\0\0')
    elif changed=='sp-align':m.cpu.set_reg(13,sp+2)
    elif changed=='sp-outside':m.cpu.set_reg(13,0x51000)
    elif changed=='tcb':m.w32(0x2D30,TCB+2)
    elif changed=='pool':m.w32(0x664,0x33)
    elif changed=='stack-size':m.w32(TCB+0x1C,4)
    elif changed=='record-stack-alias':
        m.w32(TCB+0x18,TABLE);m.w32(TCB+0x1C,TABLE_SIZE)
        m.cpu.set_reg(13,TABLE+0x100);m.w32(TABLE+0x100+leaf.ROW_SLOT,TABLE+16)
    elif changed=='pending':m.pending=('controlled-foreign-work',)
    elif changed=='lease':m.device_transaction=(m.board,ADDRESS,ADDRESS+2)
    elif changed=='remap':m.remapped=False
    elif changed=='loaded-type':m.cpu.set_reg(5,m.cpu.reg(5)+1)
    elif changed=='loaded-qualifier':m.cpu.set_reg(6,m.cpu.reg(6)+1)
    elif changed=='static-buffer-permissions':
        from dataclasses import replace
        for index,region in enumerate(m.memory.descriptors):
            if region.base<=TABLE<TABLE+TABLE_SIZE<=region.base+region.size:
                m.memory.descriptors[index]=replace(region,permissions='rx');break
        else:raise AssertionError('missing controlled static buffer')
    elif changed in ('code','literal'):
        m.memory.write_code(SITE if changed=='code' else 0x03E10804,b'\0\0')
    else:
        raw=m.firmware.file_data[:-1]+bytes((m.firmware.file_data[-1]^1,))
        object.__setattr__(m.firmware,'data',raw);object.__setattr__(m.firmware,'file_data',raw)
    before=protected(m,sp)
    with pytest.raises(Trap):leaf.read(m,address,width)
    assert protected(m,sp)==before


@pytest.mark.parametrize('address,width,value',((ADDRESS,2,0),(ADDRESS,1,0),
    (leaf.PAGE_BASE,2,0)))
def test_device_page_writes_are_diagnostic_and_never_back_ram(controlled_library,address,width,value):
    m=pre_read(controlled_library);sp=m.cpu.reg(13);before=protected(m,sp)
    with pytest.raises(Trap):leaf.write(m,address,width,value)
    assert protected(m,sp)==before


def test_virtual_page_has_no_ordinary_ram_descriptor_or_guest_storage(controlled_library):
    m=controlled_library
    assert (leaf.PAGE_BASE,leaf.PAGE_SIZE,leaf.PAGE_NAME) in m.memory.regions
    assert not any(r.base<leaf.PAGE_BASE+leaf.PAGE_SIZE and leaf.PAGE_BASE<r.base+r.size
                   for r in m.memory.descriptors)
    with pytest.raises(Trap):m.board.read(leaf.PAGE_BASE,2)
    with pytest.raises(Trap):m.board.write(ADDRESS,2,0)


def test_architectural_store_bridge_keeps_failed_write_lease_owned(controlled_library):
    m=pre_read(controlled_library);sp=m.cpu.reg(13)
    before=(architectural_state(m),m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),
        m.flash.snapshot(),m.board.interrupts.snapshot())
    # Explicit CoreMachine bridge entry, not a claim of executing a STRH.
    m.bus_write(m.board,ADDRESS,2,0x1234)
    assert m.pending[0]=='trap' and m.device_transaction==(m.board,ADDRESS,ADDRESS+2)
    pending,lease=m.pending,m.device_transaction
    with pytest.raises(Trap):leaf.read(m,ADDRESS,2)
    assert (m.pending,m.device_transaction)==(pending,lease)
    assert before==(architectural_state(m),m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),
        m.flash.snapshot(),m.board.interrupts.snapshot())


def test_guest_strh_cannot_create_page_storage_or_clear_its_failed_transaction(controlled_library):
    m=pre_read(controlled_library);sp=m.cpu.reg(13)
    # Controlled test instructions only: STRH r0,[r1]; BX LR. No test code is
    # installed by the production endpoint or represented as original firmware.
    m.memory.write_code(0x51000,bytes.fromhex('08807047'))
    m.cpu.set_reg(0,0x1234);m.cpu.set_reg(1,ADDRESS);m.cpu.branch(0x51001)
    old=(m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),m.flash.snapshot(),
        m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.cpu.run(1)
    assert m.pending[0]=='trap'
    pending,lease=m.pending,m.device_transaction
    with pytest.raises(Trap):leaf.read(m,ADDRESS,2)
    assert (m.pending,m.device_transaction)==(pending,lease)
    assert old==(m.read(sp,leaf.FRAME_SIZE),m.read(TABLE,TABLE_SIZE),m.flash.snapshot(),
        m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks,m.board.timers.epochs)
    assert not any(r.base<=ADDRESS<r.base+r.size for r in m.memory.descriptors)


def test_save_has_no_page_blob_and_never_consumes_the_virtual_input(controlled_library,tmp_path,monkeypatch):
    m=pre_read(controlled_library)
    def forbidden(*args,**kwargs):pytest.fail('save read virtual leaf input')
    monkeypatch.setattr(leaf,'read',forbidden)
    path=tmp_path/'before-leaf-read.ppst';save_state(m,path)
    with zipfile.ZipFile(path) as archive:manifest=json.loads(archive.read('manifest.json'))
    assert not any(r['base']<leaf.PAGE_BASE+leaf.PAGE_SIZE and leaf.PAGE_BASE<r['base']+r['size']
                   for r in manifest['memory'])
