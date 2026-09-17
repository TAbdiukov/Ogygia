"""Original low-vector IRQ dispatch and return with a controlled device harness.

The harness installs its tables and programs the timers with synthetic guest
instructions. Only the tiny test device handler is synthetic; the vectors,
interrupt entry, pending selection, nesting masks, and exception return execute
unaltered bytes from OT715_FIRMWARE. This is not a complete boot milestone.
"""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.interrupts import InterruptController
from ot715.timers import Timers
from phoneemu.cpu import ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


STATE = 0x00041920
SETUP = 0x00100000
HANDLER = 0x00101000
RESUME = 0x00102000
HANDLER_STATUS = 0x00003000
IRQ = InterruptController.BASE


class DeviceProbe:
    """Observe transactions without replacing any underlying device behavior."""
    def __init__(self, core, device, events):
        self.core, self.device, self.events = core, device, events

    def read(self, address, width):
        value = self.device.read(address, width)
        self.events.append(("read", address, width, value, self.core.cpu.reg(15)))
        return value

    def write(self, address, width, value):
        self.device.write(address, width, value)
        self.events.append(("write", address, width, value, self.core.cpu.reg(15)))


def _words(*values):
    return struct.pack("<" + "I" * len(values), *values)


def _guest_store(address, value, width=4):
    # LDR r0,=address; LDR r1,=value; STR[H] r1,[r0]; B past literals.
    store = 0xE1C010B0 if width == 2 else 0xE5801000
    return _words(0xE59F0008, 0xE59F1008, store, 0xEA000001, address, value)


@pytest.mark.parametrize("thumb", [False, True], ids=["ARM", "Thumb"])
def test_timer_irq_executes_original_vector_dispatch_and_exception_return(thumb):
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("OT715_FIRMWARE is not set")
    image = Path(path).read_bytes()
    core = CoreMachine(reset_state=ResetState(cpsr=0xD3), native_hooks="python")
    core.memory.map(MemoryRegion(0, 0x60000, "test low kernel RAM", "rwx", fill=0))
    core.write(0, image[0x200000:0x201000])
    core.memory.map(MemoryRegion(SETUP, 0x3000, "synthetic IRQ device harness", "rx"))
    events = []
    irq = InterruptController()
    timers = Timers(irq=irq)
    core.map_device(0x06002000, 0x1000, DeviceProbe(core, irq, events), "IRQ probe")
    core.map_device(0x06009000, 0x1000, DeviceProbe(core, timers, events), "timer probe")

    # Real IRQ code saves banked LR_irq/SPSR_irq at SP_irq+F4/F8, then reads
    # those locations through its literal STATE pointer after switching to SVC.
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xD2)
    core.cpu.set_reg(13, STATE)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    core.cpu.set_reg(13, 0x40000)

    timer0, _, timer2 = Timers.BASES
    masked = irq.SOURCE_MASK ^ (1 << 21)
    setup = b"".join(_guest_store(address, value, width) for address, value, width in [
        (STATE, masked, 4),              # Firmware software mask shadow.
        (STATE + 4, 0, 4),
        (STATE + 8, 0, 4),               # No outermost-entry callback.
        (STATE + 0x80, 0, 4),            # Current priority mask.
        (STATE + 0x84 + 4 * 21, 1 << 21, 4),
        (STATE + 0x0C + 4 * 21, HANDLER, 4),
        (0x25D8, 1, 4),                 # Explicit test scheduler guard.
        (IRQ + 4 * 21, 8, 2),
        (IRQ + 4 * 23, 10, 2),
        (IRQ + 0x98, 0xFFFF, 2),
        (IRQ + 0x9C, 0xFFFF, 2),
        (IRQ + 0x94, 1 << (21 - 16), 2),
        (timer0 + 0x10, 0xFFFC, 2),
        (timer0, 0x0883, 2),
        (timer2 + 0x10, 0xFFFF, 2),
        (timer2, 0x0883, 2),
    ])
    setup_end = SETUP + len(setup)
    core.write(SETUP, setup)
    # Synthetic device handler saves its scratch registers, records actual
    # timer status, and acknowledges by the same comparator-disable register
    # operation observed in the original timer handler. It returns with BX LR;
    # the original dispatcher performs the CPU exception return.
    core.write(HANDLER, _words(
        0xE92D4007,  # PUSH {r0,r1,r2,lr}
        0xE59F0018,  # LDR r0,=timer0
        0xE1D010B4,  # LDRH r1,[r0,#4]
        0xE59F2014,  # LDR r2,=HANDLER_STATUS
        0xE5821000,  # STR r1,[r2]
        0xE3A01083,  # MOV r1,#0x83
        0xE1C010B0,  # STRH r1,[r0]
        0xE8BD4007,  # POP {r0,r1,r2,lr}
        0xE12FFF1E,  # BX lr
        timer0, HANDLER_STATUS,
    ))

    def stop(uc, address, size, _):
        core.pending = ("stop", "observed")
        uc.emu_stop()

    setup_hook = core.uc.hook_add(UC_HOOK_CODE, stop, begin=setup_end, end=setup_end)
    core.cpu.branch(SETUP)
    assert core.run(1, quantum=1000) == "observed"
    core.uc.hook_del(setup_hook)
    assert irq.mask == masked and not irq.pending
    events.clear()

    # Both devices expire. Only timer0 is unmasked; timer2 must remain pending
    # through all reads and the original dispatch loop, without being chosen.
    timers.advance(4)
    assert irq.pending == (1 << 21) | (1 << 23)
    assert irq.irq_pending == 1 << 21 and irq.irq_asserted
    assert timers.read(timer2 + 4, 2) == 2
    original_cpsr = 0xA0000013 | (0x20 if thumb else 0)
    core.uc.reg_write(UC_ARM_REG_CPSR, original_cpsr)
    for register in range(13):
        core.cpu.set_reg(register, 0x10203000 + 0x101 * register)
    core.cpu.set_reg(13, 0x40000)
    core.cpu.set_reg(14, 0x102080)
    core.cpu.branch(RESUME | int(thumb))
    before = core.cpu.snapshot()
    observed = []

    def entry(uc, address, size, _):
        observed.append((address, core.cpu.cpsr, core.cpu.reg(0)))

    for address in (0x18, 0x40, HANDLER, 0x2B8):
        core.uc.hook_add(UC_HOOK_CODE, entry, begin=address, end=address)
    core.uc.hook_add(UC_HOOK_CODE, stop, begin=RESUME, end=RESUME)
    assert core.cpu.take_exception("irq")
    assert core.run(1, quantum=1000) == "observed"

    assert [address for address, _, _ in observed] == [0x18, 0x40, HANDLER, 0x2B8]
    assert observed[0][1] & 0x3F == 0x12  # IRQ begins in ARM state.
    assert observed[2][1] & 0xBF == 0x13  # SVC handler, IRQ nesting enabled.
    assert observed[2][2] == 21          # Original software selected the source.
    assert core.cpu.snapshot() == before
    assert core.u32(HANDLER_STATUS) == 2
    assert irq.pending == 1 << 23 and not irq.irq_asserted
    assert irq.mask == masked
    assert timers.read(timer0 + 4, 2) == 0
    assert timers.read(timer2 + 4, 2) == 2
    assert core.read(0x25D9, 1) == b"\0"  # Original nesting count restored.
    high_pending = [value for operation, address, width, value, _ in events
                    if operation == "read" and address == IRQ + 0xAC]
    assert high_pending == [0x20, 0]
    assert any(operation == "write" and address == timer0 and width == 2 and value == 0x83
               for operation, address, width, value, _ in events)
