"""Original NOR loads commit unchanged before an independent board-wait boundary."""
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.flash import NorFlash
from ot715.flash_bus import FlashBus
from ot715.nor_wait import NorPollWait, SITES
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715 import state as state_adapter
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_flash import program, erase
from test_pending_code_hooks import pending_backend  # noqa: F401

BASE, TARGET = 0x03A00000, 0x03A101FE


def board(firmware, backend):
    machine = CoreMachine(native_hooks=backend)
    machine.load_image(firmware, format='raw', base=0x03000000)
    raw = machine.firmware.data
    machine.memory.map_shared(MemoryRegion(BASE, len(raw), 'external original NOR', 'rwx'))
    machine.memory.map_alias(MemoryRegion(0x03000000, len(raw), 'canonical NOR alias', 'rwx'), BASE)
    machine.memory.map(MemoryRegion(0x40000, 0x10000, 'copied original NOR helper', 'rwx', 0))
    machine.flash = NorFlash(BASE, len(raw), initial=raw, sector_size=0x10000,
        writable_ranges=((BASE, BASE + 0xf0000),), busy_reads=None)
    machine.flash_bus = FlashBus(machine, machine.flash,
        [(BASE, len(raw), BASE), (0x03000000, len(raw), BASE)])
    machine.write(0x41C02, raw[0x5FC1EA:0x5FC804])
    machine.nor_poll_wait = NorPollWait(machine)
    return machine


def prepare(machine, pc, *, cooperative=True, guest_target=TARGET):
    site = SITES[pc]
    _, _, _, destination, base, operation, r6 = site
    if operation == 'program':
        program(machine.flash, TARGET, 0xff7f)
    else:
        erase(machine.flash, TARGET)
    for n in range(15):
        machine.cpu.set_reg(n, 0x1000 + n)
    machine.cpu.set_reg(base, guest_target)
    if r6 is not None:
        machine.cpu.set_reg(6, r6)
    if site[2] == 0x5FC680:
        machine.cpu.set_reg(7, 0x40)
    machine.cpu.branch((pc - 2 if operation == 'program' else pc) | 1)
    machine.nor_poll_wait.begin_slice(cooperative=cooperative)
    return 2 if operation == 'program' else 1


def close(machine):
    machine.nor_poll_wait.close()
    machine.flash_bus.close()


@pytest.mark.parametrize('pc', tuple(SITES))
def test_every_original_poll_commits_identical_registers_flags_and_bus_value_before_yield(
        firmware, pending_backend, pc):
    candidate = board(firmware, pending_backend)
    reference = board(firmware, pending_backend)
    try:
        count = prepare(candidate, pc)
        prepare(reference, pc, cooperative=False)
        reference.cpu.run(count)
        reference.flash_bus.restore()
        candidate.cpu.run(100)
        candidate.flash_bus.restore()
        assert candidate.cpu.snapshot()['registers'] == reference.cpu.snapshot()['registers']
        assert candidate.cpu.cpsr == reference.cpu.cpsr
        assert candidate.cpu.reg(15) == pc + 2
        assert candidate.pending[0] == 'device_wait'
        assert candidate.pending[1] == dict(source='nor', pc=pc + 2, poll_pc=pc,
            due=2, remaining_ticks=2, operation=candidate.flash.pending.kind,
            address=candidate.flash.pending.address)
        assert candidate.nor_poll_wait.cooperative_yields == 1
        assert candidate.flash.time == reference.flash.time == 0
        assert candidate.flash.completed == reference.flash.completed == 0
        assert candidate.flash.pending.reads_remaining is None
        assert bytes(candidate.flash.data) == bytes(reference.flash.data)
        assert candidate.read(TARGET, 2) == candidate.firmware.data[0x101fe:0x10200]
        assert not candidate.flash_bus._pending
    finally:
        close(candidate)
        close(reference)


@pytest.mark.parametrize('pc', (0x00041E1A, 0x00041DBE, 0x00041F2A, 0x00041ECA, 0x00042098))
def test_original_poll_on_canonical_target_alias_uses_physical_pending_operation(
        firmware, pending_backend, pc):
    machine = board(firmware, pending_backend)
    try:
        prepare(machine, pc, guest_target=0x030101FE)
        machine.cpu.run(100)
        machine.flash_bus.restore()
        assert machine.pending[0] == 'device_wait'
        assert machine.cpu.reg(15) == pc + 2
        assert machine.flash.time == 0 and machine.flash.completed == 0
    finally:
        close(machine)


@pytest.mark.parametrize('condition', ('deterministic', 'disabled', 'wrong-mode', 'changed-code',
                                      'legacy-read-clock', 'wrong-operation'))
def test_unproved_or_disabled_consumers_retain_normal_original_polling(
        firmware, pending_backend, condition):
    machine = board(firmware, pending_backend)
    pc = 0x00041E1A
    try:
        count = prepare(machine, pc, cooperative=condition != 'deterministic')
        if condition == 'disabled':
            machine.nor_poll_wait.enabled = False
        elif condition == 'wrong-mode':
            machine.cpu.set_reg(6, 2)
        elif condition == 'changed-code':
            # An unexecuted prelude instruction still invalidates the full
            # original poll guard, without replacing either native load.
            machine.memory.write_code(0x41DFA, bytes.fromhex('c046'))
        elif condition == 'legacy-read-clock':
            machine.flash.busy_reads = 4
        elif condition == 'wrong-operation':
            machine.flash.pending.kind = 'erase'
        machine.cpu.run(count + 1)
        machine.flash_bus.restore()
        assert machine.nor_poll_wait.cooperative_yields == 0
        assert machine.pending is None
        assert machine.flash.time == 0 and machine.flash.completed == 0
    finally:
        close(machine)


@pytest.mark.parametrize('change', ('register', 'cpsr', 'code', 'time', 'operation', 'deadline'))
def test_load_successor_guard_rejects_changed_cpu_or_pending_device_proof(
        firmware, pending_backend, change):
    machine = board(firmware, pending_backend)
    pc = 0x00041E1A
    try:
        count = prepare(machine, pc)
        # Stop exactly after the real second status load, before its successor
        # callback. This also tests a load on the CPU instruction-budget edge.
        machine.cpu.run(count)
        assert machine.nor_poll_wait._waiting is not None
        assert machine.cpu.reg(15) == pc + 2 and machine.pending is None
        if change == 'register':
            machine.cpu.set_reg(7, machine.cpu.reg(7) + 1)
        elif change == 'cpsr':
            machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr ^ 0x40000000)
        elif change == 'code':
            machine.memory.write_code(0x41DFA, bytes.fromhex('c046'))
        elif change == 'time':
            machine.flash.advance(1)
        elif change == 'operation':
            machine.flash.pending = SimpleNamespace(**vars(machine.flash.pending))
        else:
            machine.flash.pending.ready_at += 1
        # Invoke the observer at the actual architectural successor without
        # allowing the following AND instruction to obscure the CPU proof.
        machine.nor_poll_wait._committed_wait(machine.uc, pc + 2, 2, None)
        assert machine.nor_poll_wait.cooperative_yields == 0 and machine.pending is None
        assert machine.nor_poll_wait._waiting is None
    finally:
        close(machine)


def test_cancelled_load_cannot_yield_or_manufacture_a_committed_result(firmware, pending_backend):
    machine = board(firmware, pending_backend)
    pc = 0x035FD070
    try:
        prepare(machine, pc)
        value = machine.flash.read(TARGET, 2)
        machine.nor_poll_wait.observe(TARGET, TARGET, 2, value)
        before = machine.cpu.snapshot()
        machine.nor_poll_wait._committed_wait(machine.uc, pc + 2, 2, None)
        assert machine.cpu.snapshot() == before
        assert machine.nor_poll_wait.cooperative_yields == 0 and machine.pending is None
        assert machine.flash.time == 0 and machine.flash.completed == 0
    finally:
        close(machine)


@pytest.mark.parametrize('condition', ('width', 'base', 'target', 'unknown-pc', 'arm-state',
                                      'dq6-already-stable'))
def test_unsupported_status_transaction_cannot_arm_wait(firmware, pending_backend, condition):
    machine = board(firmware, pending_backend)
    pc = 0x00041E1A
    try:
        prepare(machine, pc)
        # Establish the actual first DQ6 observation; only the second matching
        # original halfword transaction could authorize the known poll.
        first = machine.flash.read(TARGET, 2)
        machine.cpu.set_reg(1, first)
        machine.cpu.branch(pc | 1)
        value = machine.flash.read(TARGET, 2)
        guest_address, physical_address, width = TARGET, TARGET, 2
        if condition == 'width':
            width = 1
        elif condition == 'base':
            machine.cpu.set_reg(5, TARGET + 2)
        elif condition == 'target':
            physical_address += 2
        elif condition == 'unknown-pc':
            machine.cpu.branch((pc + 2) | 1)
        elif condition == 'arm-state':
            machine.cpu.branch(pc & ~3)
        else:
            value = first
        before = machine.cpu.snapshot()
        machine.nor_poll_wait.observe(guest_address, physical_address, width, value)
        assert machine.nor_poll_wait._waiting is None
        assert machine.nor_poll_wait.cooperative_yields == 0 and machine.pending is None
        assert machine.cpu.snapshot() == before
        assert machine.flash.time == 0 and machine.flash.completed == 0
    finally:
        close(machine)


@pytest.mark.parametrize('changed', ['mode', 'mask', 'branch', 'irq-literal',
                                    'timing-literal', 'saved-timing-literal', 'physical-original'])
def test_irq_pending_program_wait_requires_original_branch_literals_and_live_mode(
        firmware, pending_backend, changed):
    machine = board(firmware, pending_backend)
    try:
        prepare(machine, 0x42098)
        if changed == 'mode':
            machine.cpu.set_reg(6, 2)
        elif changed == 'mask':
            machine.cpu.set_reg(7, 0x80)
        else:
            address = {'branch': 0x41F7A, 'irq-literal': 0x41FFC,
                       'timing-literal': 0x421EC, 'saved-timing-literal': 0x421F8,
                       'physical-original': 0x03FFC560}[changed]
            original = machine.read(address, 1)[0]
            machine.memory.write_code(address, bytes((original ^ 1,)))
        machine.cpu.run(3)
        machine.flash_bus.restore()
        assert machine.nor_poll_wait.cooperative_yields == 0 and machine.pending is None
        assert machine.nor_poll_wait._waiting is None
        assert machine.flash.time == 0 and machine.flash.completed == 0
    finally:
        close(machine)


@pytest.mark.parametrize('backend', ['python', 'auto'])
def test_original_main_programmer_takes_normal_irq_pending_completion_and_returns(
        firmware, tmp_path, backend):
    machine = OT715Machine(firmware, native_hooks=backend, output_dir=tmp_path,
                          profile=OT715Profile(nor_deadline_clock=True))
    try:
        machine.write(0x41C02, machine.firmware.data[0x5FC1EA:0x5FC804])
        machine.write(0x03010100, b'\x7f\xff')
        machine.write(0x03000038, b'\0')
        machine.write(0x03000022, b'\0')
        machine.devices.write(0x06002018, 2, 0x108)
        machine.devices.write(0x0600201C, 2, 0x108)
        machine.frame_timer.write(machine.frame_timer.CONTROL, 2, 1)
        machine.frame_timer.write(machine.frame_timer.FRAME_CONFIG, 2, 0x60)
        machine.time = machine.flash.time = 15
        machine.frame_timer.advance(15)
        machine.irq.mask &= ~2
        machine.irq.gate_depth = 2
        assert machine.frame_timer.frame_pending and machine.irq.pending & 2
        assert not machine.irq.irq_asserted
        machine.cpu.set_reg(0, TARGET)
        machine.cpu.set_reg(1, TARGET)
        machine.cpu.set_reg(2, 0x03010100)
        machine.cpu.set_reg(3, 2)
        machine.cpu.set_reg(13, 0x45F00)
        machine.w32(0x45F00, 1)  # Fifth native argument: program mode1.
        machine.cpu.set_reg(14, 0x451F1)
        def returned(uc, pc, size, data):
            machine.pending = ('stop', 'original main NOR programmer returned')
            uc.emu_stop()
        machine._code_hook(returned, 0x451F0)
        machine.cpu.branch(0x41C03)
        machine.nor_poll_wait.begin_slice(cooperative=True)
        machine._run_cpu(1000)
        machine.flash_bus.restore()
        assert machine.pending[0] == 'device_wait', machine.pending
        assert machine.pending[1]['poll_pc'] == 0x41E1A
        assert machine.flash.pending.ready_at == 17 and machine.flash.time == 15
        assert machine.irq.gate_depth == 3 and machine.frame_timer.frame_pending
        machine._advance_devices(None)
        assert machine.flash.time == 16 and machine.flash.completed == 0
        machine.pending = None
        machine.nor_poll_wait.begin_slice(cooperative=True)
        machine._run_cpu(1000)
        machine.flash_bus.restore()
        assert machine.pending[1]['poll_pc'] == 0x42098
        assert machine.cpu.reg(15) == 0x4209A and machine.cpu.reg(6) == 1
        assert machine.cpu.reg(7) == 0x40 and machine.irq.gate_depth == 3
        assert machine.frame_timer.frame_pending and machine.flash.completed == 0
        machine._advance_devices(None)
        assert machine.flash.time == 17 and machine.flash.completed == 1
        assert machine.frame_timer.frame_pending and machine.irq.gate_depth == 3
        assert machine.run(5, quantum=1000) == 'original main NOR programmer returned'
        assert machine.cpu.reg(0) == 0 and machine.nor_poll_wait.cooperative_yields == 2
        assert machine.read(TARGET, 2) == b'\x7f\xff'
        assert machine.frame_timer.frame_pending and machine.irq.pending & 2
        assert machine.irq.gate_depth == 2 and not machine.irq.irq_asserted
    finally:
        state_adapter.dispose(machine)


@pytest.mark.parametrize('pc', [0x41E1A, 0x42098])
@pytest.mark.parametrize('backend', ['python', 'auto'])
def test_whole_state_after_committed_poll_retains_native_successor_and_inflight_operation(
        firmware, tmp_path, pc, backend):
    machine = OT715Machine(firmware, native_hooks=backend, output_dir=tmp_path / 'source',
                          profile=OT715Profile(nor_deadline_clock=True))
    raw = machine.firmware.data
    machine.write(0x41C02, raw[0x5FC1EA:0x5FC804])
    prepare(machine, pc)
    machine.cpu.run(100)
    machine.flash_bus.restore()
    assert machine.cpu.reg(15) == pc + 2 and machine.pending[0] == 'device_wait'
    assert machine.nor_poll_wait.cooperative_yields == 1
    registers, cpsr = machine.cpu.snapshot()['registers'], machine.cpu.cpsr
    pending_irqs = machine.irq.pending
    archive = tmp_path / 'committed-nor-poll.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        assert clone.cpu.snapshot()['registers'] == registers and clone.cpu.cpsr == cpsr
        assert clone.cpu.reg(15) == pc + 2
        assert clone.flash.pending.ready_at == 2 and clone.flash.time == 0
        assert clone.flash.pending.staged == b'\x7f\xff'
        assert clone.flash.pending.reads_remaining is None and not clone.flash.pending.finished
        assert clone.nor_poll_wait._waiting is None and not clone.nor_poll_wait._wait_gate.active
        assert clone.irq.pending == pending_irqs
        # Completion remains device-driven; the saved real load is neither
        # executed twice nor substituted by the reconstructed host observer.
        clone.flash.advance(2)
        assert clone.flash.pending is None and clone.flash.completed == 1
        assert clone.cpu.snapshot()['registers'] == registers and clone.cpu.cpsr == cpsr
        assert clone.read(TARGET, 2) == b'\x7f\xff'
        assert clone.irq.pending == pending_irqs
        assert machine.flash.pending is not None and machine.flash.completed == 0
        assert firmware.read_bytes() == raw
    finally:
        state_adapter.dispose(clone)
