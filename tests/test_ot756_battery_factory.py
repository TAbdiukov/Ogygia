"""Virtual calibration overlay; native checksum/conversion/gauge remain instructions.

Post-resource-lookup fragments declare their original inputs explicitly. They
prove algorithms and stores, not a complete analog initializer or handset boot.
"""
from struct import pack,unpack_from

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import battery_factory as battery
from ot756.flash import BASE,BANK_SIZE,SECTOR_SIZE,PROGRAM_TICKS,NorFlash
from ot756.machine import COPY_RANGES,OT756Machine
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from test_ot756_flash_execute import until
from test_ot756_machine import firmware  # noqa:F401


RETURN,STACK,CODE=0x52000,0x58000,0x52100


@pytest.fixture
def battery_machine(firmware,tmp_path):
    # Dedicated full-policy constructor; the shared legacy fixture intentionally
    # selects False. No overlay/profile is switched on an existing machine.
    m=OT756Machine(firmware,output=tmp_path,fresh=True,read_only=True,
                   profile=OT756Profile(virtual_full_battery=True))
    m.remap()
    for destination,source,size in COPY_RANGES:
        m.memory.write_code(destination,m.firmware.data[source:source+size])
    return m


def call(m,pc,registers=(),stop=RETURN,budget=1000):
    m.pending=None  # Only the previous controlled fragment boundary.
    m.memory.write_code(RETURN,bytes.fromhex('fee7'))
    m.cpu.set_reg(13,STACK);m.cpu.set_reg(14,RETURN|1)
    for reg,value in registers:m.cpu.set_reg(reg,value)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(pc|1)
    until(m,stop,budget=budget,quantum=100)
    m.pending=None
    return m.cpu.reg(0)


def test_overlay_changes_only_two_protected_halfwords_and_preserves_external_image(firmware,tmp_path):
    raw=firmware.read_bytes();overlay=battery.build_overlay(raw,True)
    assert overlay==battery.PATCHES and battery.build_overlay(raw,False)==()
    flash=NorFlash(raw,tmp_path/'physical.nv',factory_overlay=overlay)
    before=flash.snapshot();physical=flash._baseline
    projected=flash.read_array_bytes(BASE,BANK_SIZE)
    changed={i for i,(a,b) in enumerate(zip(physical,projected)) if a!=b}
    assert changed=={0x7FC00E,0x7FC00F,0x7FCF42,0x7FCF43}
    assert physical==raw[:BANK_SIZE] and firmware.read_bytes()==raw
    assert flash.read(battery.ROW1_HIGH,2)==1785
    assert unpack_from('<4H',projected,0x7FCF40)==(1785,1785,1418,1418)
    payload=projected[0x7FC034:0x7FE8A4]
    assert unpack_from('<H',projected,0x7FC00E)[0]==(~sum(payload))&0xFFFF==0x20DA
    assert flash.snapshot()==before and not (tmp_path/'physical.nv').exists()


@pytest.mark.parametrize('address,width',[(0x02FFCF41,1),(0x02FFCF42,1),(0x02FFCF43,1),
                                         (0x02FFCF42,2),(0x02FFCF40,4),(0x02FFC00C,4)])
def test_bus_span_and_protected_mapping_share_identical_projection(battery_machine,address,width):
    m=battery_machine
    assert m.flash._factory_overlay==battery.PATCHES
    expected=m.flash.read_array_bytes(address,width)
    assert m.flash.read(address,width)==int.from_bytes(expected,'little')
    assert m.cpu.memory_read(address,width)==expected
    assert m.read(address,width)==expected
    m.flash_execute.validate_state()


def test_original_factory_validator_sets_its_own_validity_byte(battery_machine):
    m=battery_machine
    assert m.read(0x03167FE4,1)==b'\0'
    flash=m.flash.snapshot()
    call(m,0x03B4766C,budget=2500)
    assert m.read(0x03167FE4,1)==b'\1'
    assert m.cpu.reg(0)==1
    after=m.flash.snapshot();flash.pop('elapsed_ticks');after.pop('elapsed_ticks')
    assert after==flash


def converted_fragments(m):
    # Declared post-lookup inputs: anchor1300=529/1301=179, native scale358.
    # Each LDRH, inverse function, divide and STRH executes original bytes.
    common=((4,350),(5,358),(6,189382),(7,2))
    m.w32(STACK+0x18,0x5850)
    call(m,0x03B3FA02,((0,0x02FFCF40),*common),stop=0x03B3FA12)
    assert m.u32(0x5868)&0xFFFF==940
    # Native1353 low threshold, row1; original store is [SP14]+8.
    m.w32(STACK+0x14,0x5870)
    call(m,0x03B3FA36,((0,0x02FFCF50),*common),stop=0x03B3FA48)
    # Native135F row1 endpoint, index6: original store writes5898.
    m.w32(STACK+8,12);m.w32(STACK+0x10,0x581C)
    observed=[]
    def probe(uc,pc,width,data):
        observed.append((hex(pc),tuple(m.cpu.reg(i) for i in range(8))))
    hooks=[m.uc.hook_add(UC_HOOK_CODE,probe,begin=pc,end=pc)
           for pc in (0x03B3FA68,0x03B3FA6A,0x03B3F87C,0x03B3FA72)]
    try:
        call(m,0x03B3FA68,((0,0x02FFCF84),(1,12),(2,189382),(4,350),(5,358),(6,189382),(7,6)),stop=0x03B3FA84)
    finally:
        for hook in hooks:m.uc.hook_del(hook)
    # FA60 initialized R2 before this post-lookup entry; it is an explicit
    # consumed argument, not inherited residue from the previous fragment.
    assert observed[1][1][3]==1612
    assert observed[2][1][:4]==(350,358,189382,1612)
    assert int.from_bytes(m.read(0x5898,2),'little')==771, observed
    return m


def test_original_conversion_stores_then_native_gauge_reports_full_without_overvoltage(battery_machine):
    m=converted_fragments(battery_machine)
    # Battery type1 is a declared fragment prerequisite; production B47CEC sets it.
    m.write(0x03163D6A,b'\1')
    assert call(m,0x03B3FF38,((0,771),))==100
    high=int.from_bytes(m.read(0x5868,2),'little')
    low=int.from_bytes(m.read(0x5878,2),'little')
    assert low<771<high
    # Explicit post-second-lookup frame of B4003C. No native lookup, sampling,
    # status store or full initializer is claimed by this small fragment.
    m.write(STACK,pack('<6I',low+64,0x11,0x22,0x33,0x44,RETURN|1))
    assert call(m,0x03B40074,((0,0x02FFCF34),(4,0),(5,771),(6,high),(7,low)))==0
    assert m.read(0x03163D64,2)==b'\0\0'  # No report/percentage cache write by host/service.


def test_native_protected_store_repairs_to_projected_bytes_not_physical_raw(battery_machine):
    m=battery_machine
    m.memory.write_code(CODE,bytes.fromhex('01807047'))  # STRH r1,[r0]; BX lr.
    before=m.flash._baseline
    call(m,CODE,((0,battery.ROW1_HIGH),(1,0xFF)))
    assert m.read(battery.ROW1_HIGH,2)==pack('<H',1785)
    assert m.flash.read(battery.ROW1_HIGH,2)==1785
    assert m.flash._baseline is before and not m.flash.sectors
    m.flash_execute.validate_state()


def test_protected_factory_program_stays_error_status_without_persisted_overlay(firmware,tmp_path):
    path=tmp_path/'physical.nv';flash=NorFlash(firmware.read_bytes(),path,factory_overlay=battery.build_overlay(firmware.read_bytes(),True))
    flash.write(battery.ROW1_HIGH,2,0x40);flash.write(battery.ROW1_HIGH,2,0)
    assert flash.pending is None and flash.read(battery.ROW1_HIGH,2)==0x92
    flash.write(battery.ROW1_HIGH,2,0xFF)
    assert flash.read(battery.ROW1_HIGH,2)==1785 and not flash.sectors and not path.exists()
    assert flash._document({})['sectors']==[]


@pytest.mark.parametrize('enabled',[None,0,1,'true'])
def test_overlay_policy_requires_exact_boolean(firmware,enabled):
    with pytest.raises(ValueError):battery.build_overlay(firmware.read_bytes(),enabled)


@pytest.mark.parametrize('bad',[[],((0x7FCF42,b'\xF9\x06'),),
                              ((0x7FC00E,b'\xDA\x20'),(0x7FCF42,bytearray(b'\xF9\x06')))])
def test_noncanonical_mutable_overlay_rejected_without_array_or_delta_changes(firmware,bad):
    with pytest.raises(ValueError):NorFlash(firmware.read_bytes(),factory_overlay=bad)


def test_archive_replacement_keeps_overlay_derived_and_all_physical_storage_unmodified(battery_machine,tmp_path):
    m=battery_machine;before=m.flash.snapshot();path=tmp_path/'battery.ppst'
    save_state(m,path);clone=load_state(m,path)
    assert clone is not m and clone.flash.snapshot()==before
    assert clone.flash._factory_overlay==m.flash._factory_overlay==battery.PATCHES
    assert clone.read(battery.ROW1_HIGH,2)==pack('<H',1785)
    clone.flash_execute.validate_state()
    assert clone.flash._baseline==m.flash._baseline


def test_explicit_disabled_policy_preserves_every_physical_array_byte(firmware,tmp_path):
    m=OT756Machine(firmware,output=tmp_path,fresh=True,read_only=True,
                   profile=OT756Profile(virtual_full_battery=False))
    assert m.flash._factory_overlay==()
    assert m.flash.read_array_bytes(BASE,BANK_SIZE)==m.flash._baseline
    assert m.read(battery.ROW1_HIGH,2)==pack('<H',1418)
    m.flash_execute.validate_state()
