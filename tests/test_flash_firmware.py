"""Optional original-byte NOR routine regression; no firmware is embedded.

Set W5200_FIRMWARE to the user's runtime image. These are focused device
integration tests, not claims that the full firmware boot reached storage.
"""
import os
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_CPSR
from w5200.flash import NorFlash

pytestmark = pytest.mark.skipif(not os.environ.get('W5200_FIRMWARE'), reason='Pass runtime image through W5200_FIRMWARE')

class RoutineHarness:
    def __init__(self):
        image = Path(os.environ['W5200_FIRMWARE']).read_bytes()
        self.base = int.from_bytes(image[:4], 'little')
        self.nv = self.base + 0x700000
        self.flash = NorFlash(self.base, image, self.nv, 0x100000)
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        span = max(len(image), 0x800000)
        self.cpu.mem_map(self.base, (span + 4095) & ~4095)
        self.cpu.mem_write(self.base, image)
        self.cpu.mem_write(self.nv, bytes(self.flash.data))
        self.cpu.mem_map(0x08000000, 0x10000)
        self.cpu.mem_map(0x80000000, 0x1000)
        self.cpu.mem_map(0x09000000, 0x1000)
        self.restores = []
        self.visited = []
        self.cycles = []
        self.cpu.hook_add(UC_HOOK_CODE, self.code)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=self.base, end=self.base + span - 1)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.read, begin=self.base, end=self.base + span - 1)

    def code(self, cpu, pc, size, user):
        for address, value in self.restores:
            cpu.mem_write(address, value)
        self.restores.clear()
        self.visited.append(pc)

    def write(self, cpu, access, address, size, value, user):
        before = bytes(cpu.mem_read(address, size))
        self.cycles.append((address, size, value))
        self.flash.write(address, size, value)
        # Unicorn's write hook runs before its store. Restore command bus bytes
        # at the next instruction; device reads always come from NorFlash.
        self.restores.append((address, before))
        if self.flash.last_change:
            self.restores.append(self.flash.last_change)

    def read(self, cpu, access, address, size, value, user):
        cpu.mem_write(address, self.flash.read(address, size).to_bytes(size, 'little'))

    def run(self, routine, args):
        cpu = self.cpu
        cpu.reg_write(UC_ARM_REG_CPSR, 0xd3)  # isolated routine ABI, not bootstrap setup
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            cpu.reg_write(reg, value)
        cpu.reg_write(UC_ARM_REG_SP, 0x08008000)
        cpu.mem_write(0x08008000, (1).to_bytes(4, 'little'))
        cpu.reg_write(UC_ARM_REG_LR, 0x09000000)
        cpu.emu_start(self.base + routine, 0x09000000, count=20000)
        assert cpu.reg_read(UC_ARM_REG_R0) == 0
        from unicorn.arm_const import UC_ARM_REG_PC
        assert cpu.reg_read(UC_ARM_REG_PC) == 0x09000000, 'NOR firmware routine did not return'


def test_original_firmware_program_sequence_and_data():
    h = RoutineHarness()
    h.cpu.mem_write(0x08001000, b'\x34\x12\xf0\x80')
    h.run(0x1fef74, [h.nv + 16, 0, 0x08001000, 4])
    assert h.flash.data[16:20] == b'\x34\x12\xf0\x80'
    assert h.cycles[:4] == [(h.base + 0xaaa, 2, 0xaa), (h.base + 0x555, 2, 0x55),
                             (h.base + 0xaaa, 2, 0xa0), (h.nv + 16, 2, 0x1234)]
    assert h.base + 0x1ff07c in h.visited


def test_original_firmware_sector_erase_sequence():
    h = RoutineHarness()
    h.flash.data[:0x20000] = bytes(0x20000)
    h.run(0x1fee40, [h.nv + 0x10000])
    assert h.flash.data[:0x10000] == bytes(0x10000)
    assert h.flash.data[0x10000:0x20000] == b'\xff' * 0x10000
    assert h.cycles[:6] == [(h.base + 0xaaa, 2, 0xaa), (h.base + 0x555, 2, 0x55),
                             (h.base + 0xaaa, 2, 0x80), (h.base + 0xaaa, 2, 0xaa),
                             (h.base + 0x555, 2, 0x55), (h.nv + 0x10000, 2, 0x30)]
    assert h.base + 0x1fee80 in h.visited