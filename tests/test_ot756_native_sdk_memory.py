"""Controlled SDK callers with general memory ABI guards; no boot/UI claim."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.errors import Trap
from ot756 import fixed_global_fill as fill
from ot756.machine import MAIN_RAM_END
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_fixed_global_fill import seed,protected
from test_ot756_fixed_module_copy import local
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_flash_execute import until

BASE,SIZE,ENTRY,TCB=0x031524A8,0x2710,0x03CF05EB,0x1B7C


def test_original_second_task_initializer_allocates_two_slots_and_sets_both_name_families(controlled_library):
    m=seed(controlled_library);m.write(fill.MODULE,b'\1')
    for i in range(6):m.write(fill.SLOT_BASE+i*fill.SLOT_SIZE+0x2B,b'\3')
    prefix=m.read(fill.SLOT_BASE,6*fill.SLOT_SIZE)
    m.w32(0x2D30,TCB);m.w32(TCB+0x18,BASE);m.w32(TCB+0x1C,SIZE)
    m.write(BASE,b'\xA5'*SIZE);m.w32(BASE,ENTRY)
    m.write(0x032F538C,bytes(0x20))
    m.cpu.set_reg(10,BASE);m.cpu.set_reg(13,BASE+SIZE-0x10);m.cpu.set_reg(14,0x03CF065B)
    m.cpu.branch(0x02ECB543);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(m,0x02ECB5CC,budget=30,quantum=1000)
    for index,label in ((6,b'Sm_Tx'),(7,b'Sm_Rx')):
        record=fill.SLOT_BASE+index*fill.SLOT_SIZE
        assert m.read(record+0x2D,len(label)+1)==label+b'\0'
        assert m.read(record+0x2B,1)==b'\3'
    assert m.read(fill.SLOT_BASE,len(prefix))==prefix
    assert m.read(0x032F538C,1)==b'\1'  # Original final initializer store.
    assert m.rom_library.calls==6 and m.rom_library.bytes_written==0x7E
    assert [r['operation'] for r in m.rom_library.history]==['fill8','copy8','fill8','copy8','copy8','copy8']
    assert m.cpu.reg(13)==BASE+SIZE-0x18


@pytest.mark.parametrize('changed',('profile-size','entry','nearest','frame-end','ROM-length','heap-source'))
def test_sdk_general_copy_ignores_application_profile_and_caller_metadata(controlled_library,monkeypatch,changed):
    m,record,sp=local(controlled_library)
    if changed=='profile-size':m.w32(0x1B3C+0x1C,fill.STACK_SIZE+4)
    elif changed=='entry':m.w32(fill.STACK_BASE,0x06006001)
    elif changed=='nearest':m.w32(sp+0x14,0x02ED229D)
    elif changed=='frame-end':
        end=fill.STACK_BASE+fill.STACK_SIZE;sp=end-0x1C
        for r,v in ((1,sp+0x18),(6,sp+0x18),(13,sp)):m.cpu.set_reg(r,v)
        m.w32(sp+0x14,0x02ED229B);m.write(sp+0x18,b'00\0')
        read=m.read
        def no_outside_stack(a,n):
            assert not(a<end+0x40 and end<a+n),'SDK read beyond declaredstack'
            return read(a,n)
        monkeypatch.setattr(m,'read',no_outside_stack)
    elif changed=='ROM-length':
        m.w32(sp+0x14,0x02ECA9E5);m.cpu.set_reg(1,0x02ECAA84);m.cpu.set_reg(6,0x02ECAA84)
    else:
        m.w32(sp+0x14,0x02ECA9E5);m.cpu.set_reg(1,0x03006000);m.cpu.set_reg(6,0x03006000)
    # These describe an SDK caller, not permissions for the understood memory
    # import. Only its actual source/destination extents and return are consumed.
    destination,source,count=(m.cpu.reg(n) for n in range(3))
    expected=m.read(source,count)
    edges=m.read(destination-1,count+2)
    before=protected(m)
    assert_success_preserves_call_state(m,0x10E8E)
    assert m.read(destination-1,count+2)==edges[:1]+expected+edges[-1:]
    assert protected(m)[5:]==before[5:]


@pytest.mark.parametrize('changed',('device-source','source-end','device-destination',
    'copied-code-destination','foreign-transaction','foreign-NOR-owner'))
def test_sdk_general_copy_retains_real_extent_and_endpoint_ownership_guards(controlled_library,changed):
    m,record,sp=local(controlled_library)
    if changed=='device-source':m.cpu.set_reg(1,0x0600D000)
    elif changed=='source-end':m.cpu.set_reg(1,MAIN_RAM_END-1)
    elif changed=='device-destination':m.cpu.set_reg(0,0x0600D000)
    elif changed=='copied-code-destination':m.cpu.set_reg(0,0x10E98)
    elif changed=='foreign-transaction':m.device_transaction=(m.flash,0x0600D000,0x0600D002)
    else:
        m.cpu.set_reg(1,0x02800000)
        m.rom_library.nor=object()
    before=protected(m)
    destination=m.read(record+0x2C,4)
    with pytest.raises(Trap,match='ROM HLE guard'):
        m.rom_library.prepare(0x10E8E,2)
    assert protected(m)==before
    assert m.read(record+0x2C,4)==destination


def test_sdk_capped_rom_copy_reads_only_ten_nonzero_payload_bytes(controlled_library,monkeypatch):
    m,record,sp=local(controlled_library);source=0x02ECAA84
    m.w32(sp+0x14,0x02ECA9E5)
    for r,v in ((1,source),(2,10),(4,10),(6,source)):m.cpu.set_reg(r,v)
    read=m.read
    def only_owned_prefix(a,n):
        if a<source+12 and source<a+n:
            assert source<=a and a+n<=source+10,'read past consumed ten-byte ROMprefix'
        return read(a,n)
    monkeypatch.setattr(m,'read',only_owned_prefix)
    packet=m.rom_library.prepare(0x10E8E,2)
    assert packet['count']==10 and packet['source']==source
