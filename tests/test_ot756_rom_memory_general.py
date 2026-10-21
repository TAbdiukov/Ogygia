"""General memory ABI units; synthetic caller code is not boot evidence."""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state,save_state
from ot756.machine import LOW_RAM_END,MAIN_RAM_END
from ot756.rom_library import VENEER_START,VENEER_SIZE
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import (controlled_library,enter,architectural_state,
    DESTINATION,SOURCE,STACK,CALLS,assert_success_preserves_call_state)  # noqa:F401
from test_ot756_flash_execute import until

RETURN=0x50200


def abi(m,operation='fill8',*,mode=0x13,arm_return=False,destination=DESTINATION,source=0xA5,count=7,sp=STACK):
    site=enter(m,operation,destination,source,count)
    m.uc.reg_write(UC_ARM_REG_CPSR,0xA0000020|mode)
    m.cpu.set_reg(13,sp);m.cpu.set_reg(14,RETURN if arm_return else RETURN|1)
    m.memory.write_code(RETURN,b'\x00\x00\xA0\xE1')  # Mapped ARM NOP; Thumb bytes are also mapped.
    return site


def protected(m):
    return (architectural_state(m),m.read(DESTINATION-8,0x200),deepcopy(m.rom_library.summary()),
            m.pending,m.device_transaction,deepcopy(m.flash.snapshot()),list(m.board.transactions))


@pytest.mark.parametrize('mode',(0x10,0x11,0x12,0x13,0x17,0x1B,0x1F))
def test_normal_modes_preserve_banked_architecture_and_use_no_task_or_caller_catalog(controlled_library,mode):
    m=controlled_library;site=abi(m,mode=mode)
    before=architectural_state(m);prepared=m.rom_library.prepare(site,2)
    m.rom_library.apply(prepared)
    expected=deepcopy(before);expected['shared'][0]=0;expected['pc']=RETURN
    assert architectural_state(m)==expected and m.read(DESTINATION,7)==b'\xA5'*7
    assert m.rom_library.history[-1]['caller']==RETURN-4


@pytest.mark.parametrize('operation',('copy8','fill8','move16'))
def test_general_return_can_interwork_to_arm_without_changing_mode_or_spsr(controlled_library,operation):
    m=controlled_library
    site=abi(m,operation,mode=0x12,arm_return=True,source=0x1FF if operation=='fill8' else SOURCE,count=3)
    before=architectural_state(m);m.rom_library.apply(m.rom_library.prepare(site,2))
    expected=deepcopy(before);expected['shared'][0]=0;expected['pc']=RETURN;expected['cpsr']&=~0x20
    assert architectural_state(m)==expected


def test_actual_new_ram_bl_runs_original_veneer_and_returns_normally(controlled_library):
    m=controlled_library;caller=0x50300;entry=0x10E98
    offset=entry-caller-4
    bl=(0xF000|((offset>>12)&0x7FF)).to_bytes(2,'little')+(0xF800|((offset>>1)&0x7FF)).to_bytes(2,'little')
    m.memory.write_code(caller,bl+b'\x00\xBF')
    abi(m,count=5,source=0x12);m.cpu.branch(caller|1)
    until(m,caller+4,quantum=1000)
    assert m.read(DESTINATION,5)==b'\x12'*5 and m.cpu.reg(0)==0
    assert m.rom_library.history[-1]['caller']==caller


@pytest.mark.parametrize('sp',(LOW_RAM_END,MAIN_RAM_END))
def test_aligned_top_of_ordinary_stack_is_a_valid_leaf_context(controlled_library,sp):
    m=controlled_library;site=abi(m,sp=sp)
    assert_success_preserves_call_state(m,site)


def test_fill_can_target_the_callers_buffer_at_sp(controlled_library):
    m=controlled_library;site=abi(m,sp=DESTINATION,destination=DESTINATION,count=11)
    assert_success_preserves_call_state(m,site)
    assert m.read(DESTINATION,11)==b'\xA5'*11


@pytest.mark.parametrize('operation',('copy8','fill8','move16'))
def test_zero_extent_does_not_touch_any_data_pointer_or_cache(controlled_library,monkeypatch,operation):
    m=controlled_library;site=abi(m,operation,destination=0xFFFFFFFF,source=0xFFFFFFFF,count=0)
    before=m.memory.host_write_generation;read=m.read
    def observed(a,n):
        assert a<0x04000000 and a+n<=0x04000000
        return read(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',observed)
        patch.setattr(m.memory,'write_code',lambda *args:pytest.fail('zero extent wrote memory/cache'))
        assert_success_preserves_call_state(m,site)
    assert m.memory.host_write_generation==before and m.rom_library.bytes_written==0
    m.rom_library.validate_state()


@pytest.mark.parametrize('value',(0x100,0x12345678,0xFFFFFFFF))
def test_full_register_fill_argument_uses_low_byte_as_virtual_abi(controlled_library,value):
    m=controlled_library;site=abi(m,source=value,count=9)
    assert_success_preserves_call_state(m,site)
    assert m.read(DESTINATION,9)==bytes((value&255,))*9
    assert m.rom_library.history[-1]['source']==value


@pytest.mark.parametrize('delta',(-3,0,3))
def test_byte_copy_snapshots_overlap_in_both_directions_without_pool_metadata(controlled_library,monkeypatch,delta):
    m=controlled_library;start=DESTINATION+16;data=bytes(range(32));m.write(start,data)
    site=abi(m,'copy8',destination=start+delta,source=start,count=20)
    initial=m.read(start-4,40);expected=bytearray(initial);expected[4+delta:24+delta]=data[:20]
    original=m.read
    def read(a,n):
        assert not (a<0x03169E00 and 0x03169D00<a+n)  # Old table-pool ownership is irrelevant.
        return original(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read);assert_success_preserves_call_state(m,site)
    assert m.read(start-4,40)==expected


def test_initialized_scatter_data_is_mutable_ordinary_memory(controlled_library):
    m=controlled_library;destination=0x033C9B00
    site=abi(m,'copy8',destination=destination,source=SOURCE,count=13)
    assert_success_preserves_call_state(m,site)
    assert m.read(destination,13)==m.read(SOURCE,13)


def test_read_only_ordinary_ram_is_a_valid_source(controlled_library):
    m=controlled_library;source=0x5E000;m.write(source,b'read-only bytes')
    index=next(i for i,r in enumerate(m.memory.descriptors) if r.base<=source<r.base+r.size)
    region=m.memory.descriptors[index];end=region.base+region.size
    m.memory.descriptors[index:index+1]=[
        replace(region,size=source-region.base),MemoryRegion(source,0x1000,'read-only test source','r'),
        replace(region,base=source+0x1000,size=end-source-0x1000)]
    site=abi(m,'copy8',source=source,count=15)
    assert_success_preserves_call_state(m,site);assert m.read(DESTINATION,15)==b'read-only bytes'


@pytest.mark.parametrize('changed',('pending','lease','target','veneer','copied-code','device-source',
    'device-destination','wrapped-destination','odd-move','return-device','return-arm-alignment','stack-device','stack-alignment'))
def test_actual_unsafe_contexts_remain_atomic_rejections(controlled_library,changed):
    m=controlled_library;site=abi(m,'copy8',source=SOURCE)
    if changed=='pending':m.pending=('stop','unrelated')
    elif changed=='lease':m.device_transaction=(object(),0x06000000,0x06000002)
    elif changed=='target':m.cpu.set_reg(3,0x04000001)
    elif changed=='veneer':m.write(VENEER_START,b'\0\0')
    elif changed=='copied-code':m.cpu.set_reg(0,0x10E98)
    elif changed=='device-source':m.cpu.set_reg(1,0x06000000)
    elif changed=='device-destination':m.cpu.set_reg(0,0x06000000)
    elif changed=='wrapped-destination':m.cpu.set_reg(0,0xFFFFFFFE)
    elif changed=='odd-move':site=abi(m,'move16',source=SOURCE+1)
    elif changed=='return-device':m.cpu.set_reg(14,0x06000001)
    elif changed=='return-arm-alignment':m.cpu.set_reg(14,RETURN+2)
    elif changed=='stack-device':m.cpu.set_reg(13,0x06000004)
    else:m.cpu.set_reg(13,STACK+1)
    before=protected(m)
    with pytest.raises(Trap):m.rom_library.prepare(site,2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('pending','return','veneer','prepared'))
def test_general_completion_reproves_context_before_any_effect(controlled_library,changed):
    m=controlled_library;site=abi(m);prepared=m.rom_library.prepare(site,2)
    if changed=='pending':m.pending=('stop','unrelated')
    elif changed=='return':m.cpu.set_reg(14,0x06000001)
    elif changed=='veneer':m.write(VENEER_START,b'\0\0')
    else:prepared['count']+=1
    before=protected(m)
    with pytest.raises(Trap):m.rom_library.apply(prepared)
    assert protected(m)==before


def test_general_zero_overlap_and_fill_records_roundtrip_without_callers_live_metadata(controlled_library,tmp_path):
    m=controlled_library
    for op,dst,src,count in (('fill8',DESTINATION,0x12345678,7),('copy8',DESTINATION+1,DESTINATION,6),
                             ('move16',0xFFFFFFFF,0xFFFFFFFF,0)):
        site=abi(m,op,destination=dst,source=src,count=count);assert_success_preserves_call_state(m,site)
    before=protected(m);path=tmp_path/'CONTROLLED-general-memory-ABI.ppst'
    save_state(m,path);new=load_state(m,path)
    assert new is not m and protected(new)==protected(m)==before
    new.rom_library.validate_state()
