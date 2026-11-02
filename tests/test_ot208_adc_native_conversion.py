"""Hypothetical ADC review codes run through unchanged native conversion leaves.

These isolated ordinary-memory fixtures load defaults from the external ROM.
They neither enable an ADC output policy nor stand in for a physical sample.
"""
import hashlib
import os
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
import unicorn.arm_const as arm

from ot208.variant import load_unlocked


@pytest.fixture
def native_conversion():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0x08000000, image)
    # Explicit fixture addresses are confirmed native pointer/default locations.
    for destination, source, size, digest in (
        (0xEB70, 0x082317C4, 0xE0, 'e435e10375c78e7199bdcf7a0903bb6d4ce830dcd26507b8df2d850f1fd0fc03'),
        (0x4A24, 0x08272C54, 0x28, '63b735844498048d39227888be397f592deb8749d9b08f50539b3c084a3fee49'),
        (0xD9B0, 0x0827BBE0, 0x14, 'bf6fa5982cf489b6fb890d209ea4c87367cbd3ae1617a34849992807efdeadc4'),
    ):
        data = image[source - 0x08000000:source - 0x08000000 + size]
        assert hashlib.sha256(data).hexdigest() == digest
        cpu.mem_write(destination, data)
    cpu.mem_write(0x105F0, struct.pack('<I', 0xEB70))
    cpu.mem_write(0x4868, struct.pack('<II', 0x4A24, 0x4A38))
    registers = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)]
    registers += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    writes = []
    def ordinary(address, size):
        assert any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000)))
    def read(cpu, access, address, size, value, user):
        ordinary(address, size)  # No fake device, busy/ready or sample response.
    def written(cpu, access, address, size, value, user):
        ordinary(address, size)
        writes.append((address, size, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    def call(pc, args, *, thumb=True, stop=0x40009000):
        for reg in registers:
            cpu.reg_write(reg, 0)
        for index, value in enumerate(args):
            cpu.reg_write(registers[index], value)
        cpu.reg_write(arm.UC_ARM_REG_SP, 0x40008000)
        cpu.reg_write(arm.UC_ARM_REG_LR, stop | 1)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x33 if thumb else 0x13)
        writes.clear()
        cpu.emu_start(pc | int(thumb), stop, count=10000)
        assert cpu.reg_read(arm.UC_ARM_REG_PC) == stop
        return cpu.reg_read(registers[0]), cpu.reg_read(registers[1]), list(writes)
    return cpu, call


@pytest.mark.parametrize('channel,raw,affine,quotient,remainder,factor,scaled', [
    (6, 684, 3801702, 38017, 2, 100, 3801700),
    (0, 294, 1647342, 16473, 42, 50, 823650),
])
def test_hypothetical_review_codes_follow_real_affine_and_integer_conversion(
        native_conversion, channel, raw, affine, quotient, remainder, factor, scaled):
    cpu, call = native_conversion
    low, high = struct.unpack('<II', struct.pack('<d', float(raw)))
    actual, _, writes = call(0x081089F0, [channel, low, high])
    assert actual == affine
    assert all(0x40000000 <= address < 0x4000A000 for address, size, value in writes)
    actual, rem, _ = call(0x080C7730, [100, actual], thumb=False)
    assert actual == quotient and rem == remainder and actual * factor == scaled
    assert struct.unpack('<H', cpu.mem_read(0xEB70 + 0xC8 + 2 * channel, 2))[0] == factor


def test_hypothetical_voltage_enters_native_middle_bracket_without_calling_radio(native_conversion):
    cpu, call = native_conversion
    _, _, writes = call(0x081992BC, [3801700], stop=0x081992DC)
    assert writes[-1] == (0x45A35, 1, 1)
    assert cpu.mem_read(0x45A35, 1) == b'\1'
    # Stop immediately after the ordinary byte store, before downstream code.


def test_hypothetical_temperature_conversion_uses_the_external_native_default_table(native_conversion):
    _, call = native_conversion
    temperature, _, writes = call(0x0822C888, [823650])
    assert temperature == 25025  # Family volt2temp interface: milli-degrees C.
    assert all(0x40000000 <= address < 0x4000A000 for address, size, value in writes)
