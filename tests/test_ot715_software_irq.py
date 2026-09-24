"""Software source19 is raised/acknowledged by original guest instructions."""
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.interrupts import InterruptController
from ot715.machine import OT715Machine
from phoneemu.cpu import ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


IRQ, TRIGGER, SOURCE = 0x06002800, 0x060028B8, 19


def test_software_line_survives_mask_gate_and_clears_only_on_native_ack():
    irq = InterruptController()
    with pytest.raises(Trap, match='unknown read'):
        irq.read(TRIGGER, 2)
    irq.raise_irq(21)
    irq.write(TRIGGER, 2, 2)
    irq.write(TRIGGER, 2, 2)  # Coalesced line; queue counting is guest software.
    assert irq.pending == (1 << SOURCE) | (1 << 21) and not irq.irq_asserted
    assert irq.read(TRIGGER, 2) == 2
    irq.write(IRQ + 0x94, 2, 1 << (SOURCE - 16))
    assert irq.irq_asserted and irq.read(IRQ + 0xAC, 2) == 8
    assert irq.read(IRQ + 0xAC, 2) == 8 and irq.pending & (1 << SOURCE)
    irq.read(IRQ + 0xC8, 2)
    assert not irq.irq_asserted and irq.irq_pending == 1 << SOURCE
    irq.read(IRQ + 0xC0, 2)
    assert irq.irq_asserted
    irq.write(TRIGGER, 2, 0)
    assert irq.pending == 1 << 21 and not irq.irq_asserted
    assert irq.read(TRIGGER, 2) == 0
    irq.write(TRIGGER, 2, 2)
    assert irq.irq_asserted


@pytest.mark.parametrize('offset,width,value', [
    (0, 1, 2), (1, 1, 0), (2, 2, 0), (0, 4, 2),
    (0, 2, 1), (0, 2, 3), (0, 2, 0xFFFF),
])
def test_software_trigger_unknown_access_does_not_modify_line_or_shadow(offset, width, value):
    irq = InterruptController()
    irq.write(TRIGGER, 2, 2)
    before = irq.snapshot(), dict(irq.shadow)
    with pytest.raises(Trap, match='software IRQ control unsupported'):
        irq.write(TRIGGER + offset, width, value)
    assert (irq.snapshot(), irq.shadow) == before


@pytest.mark.parametrize('thumb', [False, True], ids=['ARM', 'Thumb'])
def test_external_original_software_request_dispatch_callback_ack_and_return(firmware, thumb):
    raw = firmware.read_bytes()
    core = CoreMachine(reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.memory.map(MemoryRegion(0, 0x60000, 'fixture low vectors and original copied routines', 'rwx', 0))
    core.write(0, raw[0x200000:0x201000])
    for start, end in ((0x6000, 0x7000), (0x2EC00, 0x2EF00)):
        core.write(start, raw[start + 0x507188:end + 0x507188])
    core.memory.map(MemoryRegion(0x03A00000, len(raw), 'external original firmware', 'rx'))
    core.write(0x03A00000, raw)
    core.memory.map(MemoryRegion(0x03080000, 0x2000, 'fixture deferred callback state', 'rw', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x3000, 'fixture callback/return boundaries', 'rwx', 0))
    irq = InterruptController()
    core.map_device(0x06002000, 0x1000, irq, 'original interrupt register accesses')
    state, callback, resume, result = 0x41920, 0x00101000, 0x00102000, 0x3000

    def stop(uc, address, size, data):
        core.pending = ('stop', 'observed')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, stop, begin=0x00100000, end=0x00100000)
    core.uc.hook_add(UC_HOOK_CODE, stop, begin=resume, end=resume)
    core.write(callback, struct.pack('<4I', 0xE59F1004, 0xE5810000, 0xE12FFF1E, result))
    core.w32(state, 0)  # No additional global inhibit mask.
    core.w32(state + 4, irq.SOURCE_MASK)  # Original helper's per-source mask.
    core.w32(0x25D8, 1)  # Isolated fixture excludes an unrelated scheduler call.
    core.w32(state + 0x84 + 4 * SOURCE, 1 << SOURCE)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xD2)
    core.cpu.set_reg(13, state)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)

    # Original initializer installs source19 handler64e9 and unmasks its bit.
    core.cpu.set_reg(13, 0x40000)
    core.cpu.set_reg(14, 0x00100001)
    core.cpu.branch(0x6671)
    assert core.run(1, quantum=1000) == 'observed'
    assert core.u32(state + 0x0C + 4 * SOURCE) == 0x64E9
    assert not irq.mask & (1 << SOURCE)
    # Original direct deferred-call request writes the callback/argument and B8=2.
    core.cpu.set_reg(0, callback)
    core.cpu.set_reg(1, 0x1234ABCD)
    core.cpu.set_reg(14, 0x00100001)
    core.cpu.branch(0x66ED)
    assert core.run(1, quantum=1000) == 'observed'
    assert irq.pending == 1 << SOURCE and core.u32(result) == 0
    cpsr = 0xA0000013 | (0x20 if thumb else 0)
    core.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    for register in range(13):
        core.cpu.set_reg(register, 0x22330000 + register)
    core.cpu.set_reg(13, 0x40000)
    core.cpu.set_reg(14, 0x102080)
    core.cpu.branch(resume | int(thumb))
    before = core.cpu.snapshot()
    assert core.cpu.take_exception('irq')
    assert core.run(1, quantum=2000) == 'observed'
    assert core.cpu.snapshot() == before
    assert core.u32(result) == 0x1234ABCD
    assert core.u32(0x0308146C) == 0  # Original handler consumed its callback.
    assert irq.pending == 0 and irq.read(TRIGGER, 2) == 0 and not irq.irq_asserted


def test_external_delayed_mailbox_timer_callback_resumes_native_wait(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    # The normal mailbox reply now cancels this startup timer. Delay actual
    # device completion so the original timeout callback, software IRQ and
    # waiting task execute; no callback result or firmware branch is replaced.
    machine.dsp_mailbox.reply_ticks = 200
    acknowledgements = []

    def acknowledged(uc, address, size, data):
        acknowledgements.append(machine.irq.pending)

    def callback_returned(uc, address, size, data):
        machine.pending = ('stop', 'native_timer_callback_wait_returned')
        uc.emu_stop()

    machine._code_hook(acknowledged, 0x64EE)
    machine._code_hook(callback_returned, 0x03C253B8)
    assert machine.run(6000, quantum=1000) == 'native_timer_callback_wait_returned'
    assert any(pending & (1 << SOURCE) for pending in acknowledgements)
    assert not machine.irq.pending & (1 << SOURCE)
    assert machine.context_switches > 85
    assert machine.u32(0x03084DEC) == 1  # The original timeout callback's store.
