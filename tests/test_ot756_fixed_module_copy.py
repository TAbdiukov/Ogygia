"""Controlled native allocated-object setter; no startup/UI claim."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from ot756 import fixed_global_fill as fill,fixed_module_copy as copy
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_fixed_global_fill import seed,protected
from test_ot756_flash_execute import until


def local(m,index=0):
    seed(m);record=fill.SLOT_BASE+index*fill.SLOT_SIZE;s=fill.SP-8
    m.write(fill.MODULE,b'\1');m.write(record+0x2B,b'\3')
    m.write(s+0x18,bytes((0x30+index//10,0x30+index%10,0)))
    for o,v in ((0x14,0x02ED229B),(0x24,fill.SLOT_RETURNS[0]),(0x34,0x03C8371B),
                (0x3C,0x03C60BF9),(0x44,0x03B80EF3)):m.w32(s+o,v)
    for r,v in ((0,record+0x2D),(1,s+0x18),(2,2),(3,0x0400E769),(4,2),(5,record),
                (6,s+0x18),(7,fill.MODULE+8),(12,0x10E8D),(13,s),(14,copy.CALLER+5)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x10E8F);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m,record,s


@pytest.mark.parametrize('index,archive',((0,False),(34,True)))
def test_original_allocator_digits_setter_strlen_copy_and_native_terminator(controlled_library,tmp_path,index,archive):
    m,record,s=local(controlled_library,index);m.write(s+0x18,b'\xA5'*3)
    before=m.read(record,fill.SLOT_SIZE)
    # Original allocator helper writes both decimal digits and NUL, then its
    # real BL builds the setter PUSH. Only outer task/frame metadata is seeded.
    # The preceding native allocation-field stores leave R2=0 for the
    # original STRB terminator at227A; the import-shaped seed used R2=2.
    m.cpu.set_reg(0,index);m.cpu.set_reg(2,0);m.cpu.set_reg(4,record);m.cpu.set_reg(5,fill.SLOT_BASE)
    m.cpu.set_reg(13,s+0x18);m.cpu.branch(0x02ED2275)
    if archive:
        until(m,copy.CALLER,quantum=1000);old=m;stopped=protected(old)
        path=tmp_path/'CONTROLLED-setter-before-BL.state';save_state(old,path);m=load_state(old,path)
        assert m is not old and protected(m)==stopped
    until(m,0x02ED240C,quantum=1000)
    data=bytes((0x30+index//10,0x30+index%10))
    expected=bytearray(before);expected[0x1C:0x20]=(0x02ED2049).to_bytes(4,'little')
    expected[0x2D:0x30]=data+b'\0'
    assert m.read(record,fill.SLOT_SIZE)==bytes(expected)
    assert m.read(s+0x18,3)==data+b'\0' and m.cpu.reg(13)==s
    assert m.rom_library.calls==1 and m.rom_library.history[-1]['caller']==copy.CALLER
    assert m.rom_library.bytes_written==2 and m.read(fill.MODULE+8,1)==b'\x14'
    if archive:assert protected(old)==stopped


@pytest.mark.parametrize('saved_return',(0x02ECA9E5,0x02ECAA17))
def test_original_parent_adr_field_load_and_name_setter_truncate_only_at_ten(controlled_library,saved_return):
    m,record,_=local(controlled_library,1);s=fill.SP+8
    source,count,field=copy.ROM_NAMES[saved_return]
    m.w32(copy.PARENT+0x18,copy.PARENT+4);m.w32(copy.PARENT+0x2C,copy.PARENT+0x1C)
    m.w32(field,record)
    before=m.read(record,fill.SLOT_SIZE);data=m.read(source,count)
    # Start at original parent LDR/ADR, before the argument-forwarding BL.
    m.cpu.set_reg(4,copy.PARENT);m.cpu.set_reg(13,s+0x18)
    m.cpu.branch((0x02ECA9DA if saved_return==0x02ECA9E5 else 0x02ECAA0C)|1)
    until(m,0x02ED240C,quantum=1000)
    expected=bytearray(before);expected[0x2D:0x2D+count+1]=data+b'\0'
    assert m.read(record,fill.SLOT_SIZE)==bytes(expected)
    assert m.rom_library.history[-1]['source']==source and m.rom_library.bytes_written==count
    assert m.u32(s+0x14)==saved_return and m.cpu.reg(13)==s


@pytest.mark.parametrize('changed',('unallocated','source','count','parent','digits'))
def test_general_copy_does_not_validate_application_setter_metadata(controlled_library,changed):
    m,record,s=local(controlled_library)
    if changed=='unallocated':m.write(record+0x2B,b'\2')
    elif changed=='source':m.cpu.set_reg(1,s+0x19);m.cpu.set_reg(6,s+0x19)
    elif changed=='count':m.cpu.set_reg(2,3);m.cpu.set_reg(4,3)
    elif changed=='parent':m.w32(s+0x14,0x02ED229D)
    else:m.write(s+0x18,b'\x31')
    before=protected(m)
    destination,source,count=(m.cpu.reg(i) for i in range(3));expected=m.read(source,count)
    assert_success_preserves_call_state(m,0x10E8E)
    assert m.read(destination,count)==expected and protected(m)[5:]==before[5:]


def test_completion_uses_memory_ownership_without_application_allocation_lease(controlled_library):
    m,record,s=local(controlled_library);prepared=m.rom_library.prepare(0x10E8E,2)
    m.write(record+0x2B,b'\2');before=protected(m)
    expected=m.read(prepared['source'],prepared['size'])
    m.rom_library.apply(prepared)
    assert m.read(record+0x2D,len(expected))==expected
    assert m.read(record+0x2B,1)==b'\2' and protected(m)[5:]==before[5:]
