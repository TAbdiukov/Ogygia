"""Controlled original allocator-slot fill; synthetic outertask, no boot/UI claim."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.errors import Trap
from ot756 import fixed_global_fill as fill
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_fixed_global_fill import seed,protected
from test_ot756_flash_execute import until

SLOT_SP=fill.SP+0x10


def slot_seed(m,index=0):
    seed(m);destination=fill.SLOT_BASE+index*fill.SLOT_SIZE
    m.write(fill.MODULE,b'\1')
    for i in range(index):m.write(fill.SLOT_BASE+i*fill.SLOT_SIZE+0x2B,b'\xA5')
    m.write(destination+0x2B,b'\xA4')  # bit0 clear, other native bits opaque.
    for r,v in ((0,destination),(1,0),(2,fill.SLOT_SIZE),(3,0x0400EC11),
                (4,destination),(5,fill.SLOT_BASE),(13,SLOT_SP),(14,fill.SLOT_CALLER+5)):
        m.cpu.set_reg(r,v)
    return m,destination


@pytest.mark.parametrize('index',(0,34))
def test_original_allocator_scan_fill_divide_and_field_stores_keep_owned_slot_extent(controlled_library,index):
    m,destination=slot_seed(controlled_library,index)
    before=m.read(fill.SLOT_BASE,fill.SLOT_SIZE*fill.SLOT_COUNT)
    # Original allocator PUSH/scan determines first free index. All ancestor
    # frames are explicit synthetic prerequisites, not a native reset claim.
    m.write(SLOT_SP,b'\xA5'*0x10)
    m.cpu.set_reg(13,SLOT_SP+0x10);m.cpu.set_reg(14,fill.SLOT_RETURNS[0])
    m.cpu.branch(0x02ED2229);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(m,0x02ED2274,quantum=1000)
    expected=bytearray(before);start=index*fill.SLOT_SIZE
    expected[start:start+fill.SLOT_SIZE]=bytes(fill.SLOT_SIZE)
    expected[start+0x28:start+0x2D]=b'\1\0\1\3\0'
    assert m.read(fill.SLOT_BASE,len(expected))==bytes(expected)
    assert m.cpu.reg(0)==index and m.cpu.reg(4)==destination and m.cpu.reg(5)==fill.SLOT_BASE
    assert m.cpu.reg(13)==SLOT_SP and m.cpu.reg(15)==0x02ED2274
    assert m.rom_library.calls==1 and m.rom_library.bytes_written==fill.SLOT_SIZE
    assert m.rom_library.history[-1]['caller']==fill.SLOT_CALLER
    assert m.read(fill.MODULE,1)==b'\1'  # Native initialized module untouched.


@pytest.mark.parametrize('changed',('misaligned','count','selected-busy','earlier-free','parent','phase'))
def test_selected_first_free_slot_geometry_flag_and_parent_reject_before_mutation(controlled_library,changed):
    m,destination=slot_seed(controlled_library,2)
    if changed=='misaligned':m.cpu.set_reg(0,destination+4);m.cpu.set_reg(4,destination+4)
    elif changed=='count':m.cpu.set_reg(2,fill.SLOT_SIZE-1)
    elif changed=='selected-busy':m.write(destination+0x2B,b'\xA5')
    elif changed=='earlier-free':m.write(fill.SLOT_BASE+0x2B,b'\xA4')
    elif changed=='parent':m.w32(SLOT_SP+0xC,0x02ECA9E1)
    else:m.write(fill.MODULE,b'\0')
    before=protected(m)
    with pytest.raises(Trap):m.rom_library.prepare(0x10E9A,2)
    assert protected(m)==before


def test_selected_slot_flag_is_revalidated_at_apply_without_partial_clear(controlled_library):
    m,destination=slot_seed(controlled_library,1)
    prepared=m.rom_library.prepare(0x10E9A,2)
    m.write(destination+0x2B,b'\xA5');before=protected(m)
    with pytest.raises(Trap):m.rom_library.apply(prepared)
    assert protected(m)==before
