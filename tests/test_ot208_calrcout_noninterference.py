"""Optional raw-code proof that this RMW ignores the unknown CALRCOUT lane.

This executes externally supplied native instructions unchanged. It establishes
noninterference for one finite function, not a physical calibration value.
"""
import hashlib
import os
import random

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_CPSR,
)

from ot208.variant import load_unlocked


FUNCTION_START, FUNCTION_END = 0x080EC17C, 0x080EC3AA
FUNCTION_SHA256 = 'b8b84b78837ad5ed7c1dcab82763ddcb5a59b1882dda0d2fd7adda9fc88bccd7'
CALIBRATION = 0x80500404
READ_ONLY_MASK, WRITABLE_MASK = 0xE000, 0x1FFF
REGISTERS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_CPSR,
)


@pytest.fixture(scope='module')
def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    image, _ = load_unlocked(path)
    raw = image.data[FUNCTION_START - 0x08000000:FUNCTION_END - 0x08000000]
    assert hashlib.sha256(raw).hexdigest() == FUNCTION_SHA256
    return image.data


def execute(image, register_values, mmio_values, read_only_lane):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x80410000, 0x1000), (0x80500000, 0x1000), (0x07000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, bytes(image))
    for register, value in zip(REGISTERS[:13], register_values):
        cpu.reg_write(register, value)
    cpu.reg_write(UC_ARM_REG_SP, 0x40006000)
    cpu.reg_write(UC_ARM_REG_LR, 0x07000001)
    for address, value in mmio_values.items():
        if address == CALIBRATION:
            value |= read_only_lane << 13
        cpu.mem_write(address, value.to_bytes(2, 'little'))
    instructions, writes, calibration_reads = [], [], []

    def instruction(cpu, address, size, unused):
        if address == 0x07000000:
            cpu.emu_stop()
        else:
            instructions.append(address)

    def write(cpu, access, address, size, value, unused):
        if address >= 0x80000000:
            writes.append((instructions[-1], address, size, value))

    def read(cpu, access, address, size, value, unused):
        if address == CALIBRATION:
            calibration_reads.append((instructions[-1], size))

    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(FUNCTION_START | 1, 0x07000000, count=2000)
    assert instructions[-1] == 0x080EC3A8
    assert calibration_reads == [(0x080EC25A, 2)]
    calibration_writes = [(pc, width, value) for pc, address, width, value in writes if address == CALIBRATION]
    assert len(calibration_writes) == 1 and calibration_writes[0][:2] == (0x080EC380, 2)
    assert calibration_writes[0][2] & READ_ONLY_MASK == read_only_lane << 13
    writable_outputs = tuple((pc, address, width, value & WRITABLE_MASK if address == CALIBRATION else value)
                             for pc, address, width, value in writes)
    ram = bytearray(cpu.mem_read(0x40000000, 0xA000))
    # The unknown lane remains only in the function's freed stack local SP+8.
    local_offset = 0x6000 - 40 + 8
    lane = int.from_bytes(ram[local_offset:local_offset + 2], 'little')
    assert lane & READ_ONLY_MASK == read_only_lane << 13
    ram[local_offset:local_offset + 2] = (lane & WRITABLE_MASK).to_bytes(2, 'little')
    return (tuple(instructions), writable_outputs,
            tuple(cpu.reg_read(register) for register in REGISTERS), bytes(ram))


@pytest.mark.parametrize('seed', range(30))
def test_native_rmw_does_not_use_any_of_eight_unknown_calrcout_values(external_image, seed):
    randomizer = random.Random(seed)
    register_values = [randomizer.getrandbits(32) for _ in range(13)]
    # Arbitrary retained bits exercise dataflow; they do not assert silicon
    # reset values or reserved-bit behavior for any of these registers.
    addresses = (0x80410010, 0x80410014, 0x80410018, 0x8041001C,
                 0x80410060, 0x80410064, 0x80410068, 0x80500300,
                 0x80500400, CALIBRATION, 0x80500408, 0x80500500)
    mmio_values = {address: randomizer.getrandbits(16) for address in addresses}
    mmio_values[CALIBRATION] &= WRITABLE_MASK
    mmio_values[0x80500004] = (0, 0x8C01, 0x8D00)[seed % 3]
    baseline = execute(external_image, register_values, mmio_values, 0)
    for read_only_lane in range(1, 8):
        assert execute(external_image, register_values, mmio_values, read_only_lane) == baseline
