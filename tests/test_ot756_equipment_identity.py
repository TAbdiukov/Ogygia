"""Original identity getter/formatter fragments, not a handset/UI boot.

The entry starts at the original D060C4 public getter with declared ordinary
stack and output. The eight configured bytes enter only at the existing NOR
boundary. Checksum, low-first conversion, copy and return execute native code.
"""
from dataclasses import replace
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756.equipment_identity import PACKED_IMEI, VIRTUAL_IMEI
from ot756.profile import load_profile, load_runtime_profile
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_flash_execute import until
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


STACK, OUTPUT, RETURN = 0x58000, 0x50101, 0x52000
OLD_INPUT = '0900170810131b0f'


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def enter(m, value=PACKED_IMEI.hex(), fill=0xA5):
    m.profile = replace(m.profile, virtual_nor_property=value)
    m.memory.write_code(RETURN, bytes.fromhex('fee7'))
    m.write(STACK-0x100, bytes([fill])*0x100)
    m.write(OUTPUT-4, b'\xC9'*24)
    for reg, word in ((0,0x11223344),(1,OUTPUT),(4,0x22334455),
                      (5,0x33445566),(6,0x44556677),(7,0x55667788),
                      (10,0x12345678),(13,STACK),(14,RETURN|1)):
        m.cpu.set_reg(reg, word)
    m.cpu.branch(0x03D060C5)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    return m


def finish(m):
    until(m, RETURN, budget=1000, quantum=100)
    m.pending = None  # Only the controlled return observer's stop.
    return m.read(OUTPUT, 16)


@pytest.mark.parametrize('fill', [0x00,0xA5,0xFF])
def test_original_getter_computes_decimal_identity_from_default_input(controlled_library, fill):
    m=enter(controlled_library, fill=fill)
    before=m.flash.snapshot()
    assert finish(m)==b'\x0F'+VIRTUAL_IMEI.encode('ascii')
    assert m.read(OUTPUT-4,4)==b'\xC9'*4
    assert m.read(OUTPUT+16,4)==b'\xC9'*4
    assert (m.cpu.reg(0),m.cpu.reg(4),m.cpu.reg(5),m.cpu.reg(6),m.cpu.reg(7),m.cpu.reg(10),m.cpu.reg(13)) == (
        15,0x22334455,0x33445566,0x44556677,0x55667788,0x12345678,STACK)
    assert m.nor_property.history[-1]['data_hex']==PACKED_IMEI.hex()
    after=m.flash.snapshot();before.pop('elapsed_ticks');after.pop('elapsed_ticks')
    assert after==before


def test_native_check_digit_ignores_supplied_last_nibble(controlled_library):
    # The original D06070 computes the last digit from the fourteen body digits.
    value=PACKED_IMEI[:-1]+bytes([PACKED_IMEI[-1]&0x0F])
    assert finish(enter(controlled_library,value.hex()))==b'\x0F'+VIRTUAL_IMEI.encode()


def test_prior_default_reproduces_non_decimal_output_in_original_consumer(controlled_library):
    result=finish(enter(controlled_library,OLD_INPUT))
    assert result[0]==15
    assert b'#' in result[1:15]
    assert not result[1:].isdigit()


def test_repeated_original_requests_have_identical_full_output(controlled_library):
    m=enter(controlled_library)
    assert finish(m)==b'\x0F'+VIRTUAL_IMEI.encode()
    calls=m.nor_property.calls
    assert finish(enter(m,fill=0xFF))==b'\x0F'+VIRTUAL_IMEI.encode()
    assert m.nor_property.calls==calls+1


def test_current_archive_replacement_repeats_getter_without_rewriting_source(controlled_library,tmp_path):
    m=enter(controlled_library)
    assert finish(m)==b'\x0F'+VIRTUAL_IMEI.encode()
    before=(architecture(m),m.read(OUTPUT-4,24),m.flash.snapshot(),deepcopy(m.nor_property.history))
    path=tmp_path/'identity.ppst';save_state(m,path)
    clone=load_state(m,path)
    assert clone is not m and clone.profile==m.profile
    assert (architecture(m),m.read(OUTPUT-4,24),m.flash.snapshot(),m.nor_property.history)==before
    assert finish(enter(clone))==b'\x0F'+VIRTUAL_IMEI.encode()


def test_default_is_synthetic_and_explicit_old_input_remains_exact(tmp_path):
    assert load_runtime_profile().virtual_nor_property==PACKED_IMEI.hex()
    assert load_profile().virtual_nor_property is None
    path=tmp_path/'old.json';path.write_text('{"virtual_nor_property":"'+OLD_INPUT+'"}',encoding='utf-8')
    assert load_runtime_profile(path).virtual_nor_property==OLD_INPUT
    assert load_runtime_profile(virtual_nor_property='00'*8).virtual_nor_property=='00'*8
    assert VIRTUAL_IMEI.startswith('990756') and len(VIRTUAL_IMEI)==15
