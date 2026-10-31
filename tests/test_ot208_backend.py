"""Synthetic capability gate for OT-208's configurable ARMv5 backend.

These checks establish execution-adapter behavior, not the handset's exact
silicon revision. Instructions and addresses below are independent test code.
"""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from phoneemu.cpu import CPUModel, UnicornCPU
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


ROM, RAM, IO = 0x00100000, 0x00200000, 0x00300000


def words(*values):
    return b''.join(value.to_bytes(4, 'little') for value in values)


@pytest.mark.parametrize('hooks', ['python', 'auto'])
def test_armv5_blx_immediate_enters_thumb_and_bx_lr_returns_to_arm(hooks):
    cpu = UnicornCPU(CPUModel('ARM926'), native_hooks=hooks)
    cpu.uc.mem_map(ROM, 0x1000)
    # BLX ROM+0x100; MOV r1,#7. Target: MOVS r0,#42; BX lr.
    cpu.uc.mem_write(ROM, words(0xFA00003E, 0xE3A01007))
    cpu.uc.mem_write(ROM + 0x100, b'\x2a\x20\x70\x47')
    cpu.branch(ROM)
    cpu.run(1)
    assert cpu.reg(15) == ROM + 0x100 and cpu.cpsr & 0x20
    assert cpu.reg(14) == ROM + 4
    cpu.run(2)
    assert cpu.reg(0) == 42
    assert cpu.reg(15) == ROM + 4 and not cpu.cpsr & 0x20
    cpu.run(1)
    assert cpu.reg(1) == 7


def test_full_context_restores_all_privileged_banks_and_fiq_registers():
    cpu = UnicornCPU(CPUModel('ARM926'), native_hooks='python')
    modes = (0x13, 0x12, 0x11, 0x17, 0x1B)
    for mode in modes:
        cpu.uc.reg_write(UC_ARM_REG_CPSR, mode | 0xC0)
        cpu.set_reg(13, 0x100000 + mode * 0x100)
        cpu.set_reg(14, 0x200000 + mode * 0x100)
        cpu.uc.reg_write(UC_ARM_REG_SPSR, 0xA000001F | mode << 8)
        if mode == 0x11:
            for register in range(8, 13):
                cpu.set_reg(register, 0xF100 + register)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000013)
    for register in range(8, 13):
        cpu.set_reg(register, 0x5100 + register)
    saved = cpu.save()
    for mode in modes:
        cpu.uc.reg_write(UC_ARM_REG_CPSR, mode)
        cpu.set_reg(13, 0)
        cpu.set_reg(14, 0)
        cpu.uc.reg_write(UC_ARM_REG_SPSR, 0)
        for register in range(8, 13):
            cpu.set_reg(register, 0)
    cpu.restore(saved)
    assert cpu.cpsr == 0xA0000013
    for mode in modes:
        cpu.uc.reg_write(UC_ARM_REG_CPSR, mode | 0xC0)
        assert cpu.reg(13) == 0x100000 + mode * 0x100
        assert cpu.reg(14) == 0x200000 + mode * 0x100
        assert cpu.uc.reg_read(UC_ARM_REG_SPSR) == 0xA000001F | mode << 8
        for register in range(8, 13):
            assert cpu.reg(register) == (0xF100 if mode == 0x11 else 0x5100) + register


def test_guest_copy_to_poisoned_executable_ram_runs_deterministically():
    def execute():
        machine = CoreMachine(CPUModel('ARM926'), native_hooks='python')
        machine.memory.map(MemoryRegion(ROM, 0x1000, 'synthetic ROM', 'rx'))
        machine.memory.map(MemoryRegion(RAM, 0x1000, 'executable RAM', 'rwx', fill=0xA5))
        # LDR r2,[r0],#4; STR r2,[r1],#4; SUBS r3,#1; BNE loop; BX r4.
        boot = words(0xE4902004, 0xE4812004, 0xE2533001, 0x1AFFFFFB, 0xE12FFF14)
        copied = words(0xE3A0702A, 0xEAFFFFFE)  # MOV r7,#42; loop.
        machine.write(ROM, boot + copied)
        assert machine.read(RAM, len(copied)) == b'\xA5' * len(copied)
        for register, value in ((0, ROM + len(boot)), (1, RAM), (3, 2), (4, RAM)):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(ROM)
        assert machine.run(1, quantum=10) == 'budget_exhausted'
        assert machine.read(RAM, len(copied)) == copied
        assert machine.cpu.reg(7) == 42
        assert machine.cpu.reg(15) == RAM + 4
        return machine.cpu.snapshot(), list(machine.recent_blocks)

    assert execute() == execute()


@pytest.mark.parametrize('hooks', ['python', 'auto'])
def test_mmio_preserves_guest_byte_halfword_word_widths_and_values(hooks):
    class Device:
        def __init__(self):
            self.events = []
            self.values = {}

        def write(self, address, width, value):
            self.events.append(('write', address, width, value))
            self.values[address, width] = value

        def read(self, address, width):
            self.events.append(('read', address, width))
            return self.values[address, width]

    machine = CoreMachine(CPUModel('ARM926'), native_hooks=hooks)
    machine.memory.map(MemoryRegion(ROM, 0x1000, 'synthetic code', 'rx'))
    # STRB/STRH/STR r1 at offsets0/2/4, then corresponding loads r2/r3/r4.
    machine.write(ROM, words(0xE5C01000, 0xE1C010B2, 0xE5801004,
                             0xE5D02000, 0xE1D030B2, 0xE5904004))
    device = Device()
    machine.map_device(IO, 0x1000, device)
    machine.cpu.set_reg(0, IO)
    machine.cpu.set_reg(1, 0x12345678)
    machine.cpu.branch(ROM)
    machine.run(1, quantum=6)
    assert device.events == [
        ('write', IO, 1, 0x78), ('write', IO + 2, 2, 0x5678),
        ('write', IO + 4, 4, 0x12345678),
        ('read', IO, 1), ('read', IO + 2, 2), ('read', IO + 4, 4),
    ]
    assert [machine.cpu.reg(number) for number in (2, 3, 4)] == [0x78, 0x5678, 0x12345678]
    assert machine.device_transaction is None
