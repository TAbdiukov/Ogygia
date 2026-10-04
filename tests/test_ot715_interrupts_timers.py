"""Narrow OT-715 register contracts; no firmware image is embedded."""
import os
from pathlib import Path

import pytest

from ot715.interrupts import InterruptController
from ot715.timers import Timers
from phoneemu.errors import Trap


IRQ = InterruptController.BASE
TB = Timers.TIMEBASE


def test_pending_survives_mask_and_pending_read_never_acknowledges():
    irq = InterruptController()
    irq.raise_irq(2)
    irq.raise_irq(23)
    assert not irq.irq_asserted
    assert irq.read(IRQ + 0xA8, 2) == irq.read(IRQ + 0xAC, 2) == 0
    irq.write(IRQ + 0x90, 2, 4)
    assert irq.irq_asserted and irq.read(IRQ + 0xA8, 2) == 4
    assert irq.read(IRQ + 0xA8, 2) == 4
    irq.write(IRQ + 0x94, 2, 1 << (23 - 16))
    assert irq.read(IRQ + 0xAC, 2) == 0x80
    irq.write(IRQ + 0x98, 2, 4)
    irq.write(IRQ + 0x9C, 2, 0x80)
    assert not irq.irq_asserted
    assert irq.pending == (1 << 23) | 4
    irq.clear_irq(2)
    irq.write(IRQ + 0x90, 2, 4)
    assert not irq.irq_asserted


def test_nested_priority_masks_preserve_other_source_and_high_half_bounds():
    irq = InterruptController()
    irq.write(IRQ + 0x94, 2, 0xFFFF)
    irq.raise_irq(21)
    irq.raise_irq(23)
    irq.write(IRQ + 0x9C, 2, 1 << (21 - 16))
    assert irq.irq_pending == 1 << 23
    irq.write(IRQ + 0x9C, 2, 0xFFFF)
    assert irq.mask == irq.SOURCE_MASK
    with pytest.raises(ValueError):
        irq.raise_irq(28)


def test_source_configuration_keeps_fiq_out_of_original_irq_dispatcher():
    irq = InterruptController()
    irq.write(IRQ + 4 * 22, 2, 0x20)
    irq.write(IRQ + 0x94, 2, 1 << 6)
    irq.raise_irq(22)
    assert irq.fiq_asserted and not irq.irq_asserted
    assert irq.read(IRQ + 0xAC, 2) == 0
    irq.write(IRQ + 4 * 22, 2, 0x01)
    assert irq.irq_asserted and not irq.fiq_asserted


def test_quiet_pending_lines_skip_routing_but_observe_live_changes(monkeypatch):
    irq = InterruptController()
    routing_reads = []
    original = InterruptController.fiq_routes.fget

    def routes(controller):
        routing_reads.append(tuple(controller.config))
        return original(controller)

    monkeypatch.setattr(InterruptController, 'fiq_routes', property(routes))
    assert irq.irq_pending == irq.fiq_pending == 0
    irq.raise_irq(22)
    irq.config[22] = 0x20
    assert irq.irq_pending == irq.fiq_pending == 0  # Mask retains the cause.
    assert routing_reads == []
    assert irq.pending == 1 << 22

    irq.write(IRQ + 0x94, 2, 1 << 6)
    assert irq.irq_pending == 0 and irq.fiq_pending == 1 << 22
    assert len(routing_reads) == 2
    # Direct mutation and normal register writes both remain live; no derived
    # routing cache can survive a source's transition between IRQ and FIQ.
    irq.config[22] = 0
    assert irq.irq_pending == 1 << 22 and irq.fiq_pending == 0
    irq.write(IRQ + 4 * 22, 2, 0x20)
    assert irq.irq_pending == 0 and irq.fiq_pending == 1 << 22
    assert len(routing_reads) == 6

    irq.write(IRQ + 0x9C, 2, 1 << 6)
    assert irq.irq_pending == irq.fiq_pending == 0
    irq.clear_irq(22)
    irq.write(IRQ + 0x94, 2, 1 << 6)
    assert irq.irq_pending == irq.fiq_pending == 0
    assert len(routing_reads) == 6


def test_counted_critical_section_gate_returns_remaining_depth_and_keeps_pending():
    irq = InterruptController()
    irq.write(IRQ + 0x90, 2, 4)
    irq.raise_irq(2)
    assert irq.read(IRQ + 0xC4, 2) == 0
    assert irq.read(IRQ + 0xC8, 2) == 1
    assert irq.read(IRQ + 0xC8, 2) == 2
    assert irq.read(IRQ + 0xC4, 2) == 2
    assert not irq.irq_asserted
    assert irq.read(IRQ + 0xA8, 2) == 4
    assert irq.read(IRQ + 0xC0, 2) == 1
    assert not irq.irq_asserted
    assert irq.read(IRQ + 0xC0, 2) == 0
    assert irq.irq_asserted
    assert irq.read(IRQ + 0xC0, 2) == 0


def test_unknown_controller_read_traps_until_that_register_is_written():
    irq = InterruptController()
    with pytest.raises(Trap, match="unknown read"):
        irq.read(IRQ + 0xE0, 2)
    irq.write(IRQ + 0xE0, 2, 0x1234)
    irq.write(IRQ + 0xE1, 1, 0xAB)
    assert irq.read(IRQ + 0xE0, 2) == 0xAB34
    assert irq.read(IRQ + 0xE1, 1) == 0xAB
    # No assumed pending acknowledgement for an unknown control register.
    irq.raise_irq(2)
    irq.write(IRQ + 0xA8, 2, 4)
    assert irq.pending == 4


def test_counter_double_reads_are_stable_and_carry_across_halves():
    timers = Timers()
    timers.advance(0xFFFF)
    assert timers.read(TB, 2) == timers.read(TB, 2) == 0xFFFF
    timers.advance(1)
    assert [timers.read(TB + offset, 2) for offset in (0, 4, 8)] == [0, 1, 0]
    timers.advance((1 << 32) - (1 << 16))
    assert [timers.read(TB + offset, 2) for offset in (0, 4, 8)] == [0, 0, 1]
    with pytest.raises(ValueError):
        timers.advance(-1)
    with pytest.raises(Trap, match="read-only"):
        timers.write(TB, 2, 0)


@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("compare,enable,status", [(0, 0x0800, 2), (1, 0x4000, 4)])
def test_compare_event_uses_elapsed_time_and_firmware_disable_acknowledges(index, compare, enable, status):
    irq = InterruptController()
    timers = Timers(irq)
    source = 21 + index
    base = Timers.BASES[index]
    irq.write(IRQ + 0x94, 2, 1 << (source - 16))
    timers.write(base + 0x10 + 4 * compare, 2, 0xFFFD)
    timers.write(base, 2, 0x83 | enable)
    timers.advance(2)
    assert timers.read(base + 0xC, 2) == 0xFFFE
    assert not irq.irq_asserted
    timers.advance(1)
    assert timers.read(base + 4, 2) == status
    assert irq.irq_pending == 1 << source
    # Merely reading status does not discard another device's interrupt.
    irq.raise_irq(2)
    timers.write(base, 2, 0x83)
    assert timers.read(base + 4, 2) == 0
    assert irq.pending == 4


def test_rearming_one_comparator_preserves_other_latched_compare():
    irq = InterruptController()
    timers = Timers(irq)
    base = Timers.BASES[0]
    timers.write(base + 0x10, 2, 0xFFFE)
    timers.write(base + 0x14, 2, 0xFFFE)
    timers.write(base, 2, 0x4883)
    timers.advance(2)
    assert timers.read(base + 4, 2) == 6
    timers.write(base + 0x10, 2, 0xFFFC)
    assert timers.read(base + 4, 2) == 4
    timers.write(base, 2, 0x0883)
    assert timers.read(base + 4, 2) == 0
    timers.advance(2)
    assert timers.read(base + 4, 2) == 2


def test_disabled_timers_do_not_manufacture_interrupts_and_unknown_writes_trap():
    irq = InterruptController()
    timers = Timers(irq)
    timers.advance(1 << 20)
    assert irq.pending == 0
    assert all(channel.counter == 0 for channel in timers.channels)
    with pytest.raises(Trap, match="not established"):
        timers.write(Timers.BASES[0] + 4, 2, 0xFFFF)
    with pytest.raises(Trap, match="unknown read"):
        timers.read(TB + 0x20, 2)


def _firmware():
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("OT715_FIRMWARE is not set")
    return Path(path).read_bytes()


def _firmware_core(canonical_page, data):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    core = CoreMachine(CPUModel(), reset_state=ResetState(cpsr=0xD3), native_hooks="python")
    runtime_page = canonical_page + 0xA00000
    core.memory.map(MemoryRegion(runtime_page, 0x1000, "external firmware code", "rx"))
    offset = canonical_page - 0x3000000
    core.write(runtime_page, data[offset:offset + 0x1000])
    core.memory.map(MemoryRegion(0x00100000, 0x1000, "test return sentinel", "rx"))
    # ARMv4T Thumb POP {pc} retains Thumb state. Stop before the sentinel
    # executes, so both MOV pc,lr and POP {pc} returns are observed unchanged.
    def returned(uc, address, size, _):
        core.pending = ("stop", "returned")
        uc.emu_stop()
    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    core.memory.map(MemoryRegion(0x00041000, 0x1000, "test stack/state", "rwx", fill=0))
    core.cpu.set_reg(13, 0x00041800)
    core.cpu.set_reg(14, 0x00100000)
    return core


@pytest.mark.parametrize("initial", [0, 0xFFFC])
def test_external_original_delay_leaves_stable_read_loop_and_wrap_path(initial):
    core = _firmware_core(0x03237000, _firmware())
    timers = Timers()
    timers.advance(initial)
    core.map_device(TB, 0x1000, timers, "OT715 free running counter")
    core.cpu.set_reg(0, 5)
    core.cpu.branch(0x03C37A5B)
    for _ in range(32):
        core.run(1, quantum=32)
        if core.cpu.reg(15) == 0x00100000:
            break
        timers.advance(1)
    assert core.cpu.reg(15) == 0x00100000
    assert core.cpu.reg(0) == 0
    assert 5 <= timers.counter - initial <= 16


def test_external_original_mask_helpers_change_controller_and_software_shadow():
    core = _firmware_core(0x032EF000, _firmware())
    irq = InterruptController()
    core.map_device(IRQ & ~0xFFF, 0x1000, irq, "OT715 interrupt controller")
    source = (1 << 21) | 4
    irq.write(IRQ + 0x90, 2, 0xFFFF)
    irq.write(IRQ + 0x94, 2, 0xFFFF)
    core.cpu.set_reg(0, source)
    core.cpu.branch(0x03CEFD57)
    core.run(1, quantum=32)
    assert core.cpu.reg(15) == 0x00100000
    assert core.u32(0x41924) == source and irq.mask == source
    core.cpu.set_reg(14, 0x00100000)
    core.cpu.set_reg(0, source)
    core.cpu.branch(0x03CEFD35)
    core.run(1, quantum=32)
    assert core.cpu.reg(15) == 0x00100000
    assert core.u32(0x41924) == 0 and irq.mask == 0


def test_external_low_kernel_gate_initialization_drains_old_depth_then_nests():
    from phoneemu.memory import MemoryRegion
    data = _firmware()
    core = _firmware_core(0x03200000, data)
    core.memory.map(MemoryRegion(0, 0x1000, "external low kernel code", "rx"))
    core.write(0, data[0x200000:0x201000])
    core.memory.map(MemoryRegion(0x2000, 0x1000, "test kernel globals", "rw", fill=0))
    # Keep the test focused on critical section helpers, outside scheduling.
    core.w32(0x25D8, 1)
    irq = InterruptController()
    core.map_device(IRQ & ~0xFFF, 0x1000, irq, "OT715 interrupt controller")
    for _ in range(3):
        irq.read(IRQ + 0xC8, 2)
    for entry, depth in [(0x2FC, 1), (0x344, 2), (0x360, 1), (0x360, 0)]:
        core.cpu.set_reg(14, 0x00100000)
        core.cpu.branch(entry)
        assert core.run(1, quantum=128) == "returned"
        assert irq.gate_depth == depth
        assert core.read(0x25DA, 1) == bytes([depth])
