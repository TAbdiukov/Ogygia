"""Synthetic endpoint contracts and separately labelled native gate fixtures."""
import copy
import os
from pathlib import Path

import pytest

from ot756.interrupts import BASE, InterruptController, SOURCE_MASK
from phoneemu.errors import Trap


def test_nested_inhibit_has_one_outermost_release_boundary():
    controller = InterruptController()
    assert controller.read(BASE + 0xC8, 2) == 1
    controller.read(BASE + 0xC8, 2)
    assert controller.read(BASE + 0xC4, 2) == 2
    assert controller.read(BASE + 0xC4, 2) == 2
    assert controller.read(BASE + 0xC0, 2) == 1
    assert controller.read(BASE + 0xC0, 2) == 0
    before = controller.snapshot()
    with pytest.raises(Trap, match='without owned acquisition'):
        controller.read(BASE + 0xC0, 2)
    assert controller.snapshot() == before


def test_causes_survive_masks_status_reads_and_inhibit():
    controller = InterruptController()
    controller.register_source(21, 'timer0')
    controller.set_source(21, True, owner='timer0')
    assert controller.read(BASE + 0xAC, 2) == 0
    controller.write(BASE + 0x94, 2, 1 << (21 - 16))
    assert controller.read(BASE + 0xAC, 2) == 1 << (21 - 16)
    assert controller.read(BASE + 0xAC, 2) == 1 << (21 - 16)
    # An eligible IRQ remains eligible with CPSR.F set and CPSR.I clear.
    assert controller.eligible_irq(0x53)
    assert not controller.eligible_irq(0x93)
    controller.read(BASE + 0xC8, 2)
    assert not controller.eligible_irq(0x53)
    controller.read(BASE + 0xC0, 2)
    assert controller.eligible_irq(0x53)
    controller.write(BASE + 0x9C, 2, 1 << (21 - 16))
    assert not controller.eligible_irq(0x53)
    assert controller.causes == 1 << 21
    with pytest.raises(ValueError, match='registered owner'):
        controller.set_source(21, False, owner='unrelated')
    controller.set_source(21, False, owner='timer0')
    assert not controller.causes


def test_native_deferred_request_is_level_owned_and_does_not_ack_on_read():
    controller = InterruptController()
    controller.write(BASE + 0x94, 2, 1 << 3)
    controller.write(BASE + 0xB8, 2, 2)
    assert controller.read(BASE + 0xAC, 2) == 8
    assert controller.causes == 1 << 19
    controller.write(BASE + 0xB8, 2, 0)
    assert controller.read(BASE + 0xAC, 2) == 0
    with pytest.raises(Trap):
        controller.write(BASE + 0xB8, 2, 1)


@pytest.mark.parametrize('address,width', [(BASE + 0xC8, 4), (BASE + 0xC8, 1),
    (BASE + 0xC9, 2), (BASE + 2, 2), (BASE + 0x80, 2)])
def test_unknown_access_and_original_width_fail_without_mutation(address, width):
    controller = InterruptController()
    before = controller.snapshot()
    with pytest.raises(Trap):
        controller.read(address, width)
    assert controller.snapshot() == before


def test_unverified_fiq_routes_and_readiness_are_explicitly_unavailable():
    controller = InterruptController()
    controller.write(BASE + 0xA4, 2, 6)
    controller.write(BASE + 0xA4, 2, 0)
    with pytest.raises(Trap):
        controller.read(BASE + 0xA4, 2)
    controller.write(BASE + 0xCC, 2, 0)
    before = controller.snapshot()
    with pytest.raises(Trap, match='FIQ-source selection'):
        controller.write(BASE + 0xCC, 2, 1)
    assert controller.snapshot() == before
    assert controller.mask == SOURCE_MASK


def test_interrupt_snapshot_preserves_owners_and_rejects_before_mutation():
    original = InterruptController()
    original.register_source(2, 'keypad')
    original.set_source(2, True, owner='keypad')
    original.write(BASE + 0x90, 2, 4)
    original.read(BASE + 0xC8, 2)
    original.write(BASE + 4 * 2, 2, 13)
    restored = InterruptController()
    restored.restore(original.snapshot())
    assert restored.snapshot() == original.snapshot()
    before = restored.snapshot()
    bad = copy.deepcopy(before)
    bad['owners'].pop('2')
    with pytest.raises(ValueError, match='no owning peripheral'):
        restored.restore(bad)
    assert restored.snapshot() == before


@pytest.fixture
def original_gate_fixture():
    from ot756.firmware import load_ot756
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    filename = os.environ.get('OT756_FIRMWARE')
    if not filename:
        pytest.skip('Set OT756_FIRMWARE for the isolated original gate fixture')
    path = Path(filename)
    assert path.is_file(), 'OT756_FIRMWARE is configured but missing'
    image = load_ot756(path)
    controller = InterruptController()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks='python')
    machine.memory.map(MemoryRegion(0, 0x4000, 'controlled gate fixture RAM', 'rwx', 0))
    machine.write(0, image.data[0xC00000:0xC004F4])
    machine.map_device(0x06002000, 0x1000, controller)
    machine.cpu.set_reg(14, 0x1000)
    return machine, controller


@pytest.mark.parametrize('initial_depth', [0, 3])
def test_external_native_gate_initializer_drains_then_acquires_fixture(original_gate_fixture, initial_depth):
    """Actual original low ARM gate routine; controlled PC, explicitly not boot."""
    machine, controller = original_gate_fixture
    for _ in range(initial_depth):
        controller.read(BASE + 0xC8, 2)
    machine.cpu.branch(0x318)
    machine.uc.emu_start(0x318, 0x1000, count=100)
    assert machine.cpu.reg(15) == 0x1000
    assert controller.depth == 1
    assert machine.read(0x2D36, 1) == b'\x01'
    assert machine.cpu.cpsr & 0xFF == 0x13


@pytest.mark.parametrize('initial_depth', [1, 2])
def test_external_native_outer_release_with_fiq_masked_fixture(original_gate_fixture, initial_depth):
    """Original release instruction and native boundary; no exception delivery claim."""
    from unicorn.arm_const import UC_ARM_REG_CPSR
    machine, controller = original_gate_fixture
    controller.register_source(21, 'timer0-fixture')
    controller.set_source(21, True, owner='timer0-fixture')
    controller.write(BASE + 0x94, 2, 1 << 5)
    for _ in range(initial_depth):
        controller.read(BASE + 0xC8, 2)
    # An owned native work block prevents entering the separate scheduler path.
    machine.w32(0x2D34, 1 | (initial_depth << 16))
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x53)
    assert not controller.eligible_irq(machine.cpu.cpsr)
    machine.cpu.branch(0x360)
    machine.uc.emu_start(0x360, 0x1000, count=100)
    assert machine.cpu.reg(15) == 0x1000
    assert controller.depth == initial_depth - 1
    assert machine.read(0x2D36, 1) == bytes([initial_depth - 1])
    assert controller.eligible_irq(machine.cpu.cpsr) == (initial_depth == 1)
    assert machine.cpu.cpsr & 0xFF == 0x53
