"""Real machine hooks keep disabled-logger SIM scalars unknown in RAM.

Independent ordinary RAM represents the completed earlier epoch. No phone
reset-to-runtime run or new SIM/card/status input is performed here.
"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208 import opaque_sim_diagnostics as diagnostic
from phoneemu.errors import Trap
from test_ot208_opaque_sim_diagnostics import context, SP


PROGRAM = 0x40009000


@pytest.fixture
def fragment(monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    def create(*, enabled=True, complete=True):
        events = []
        active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
        profile = load_profile(active, overrides=['sim_retry_policy=strict', 'sim_shutdown_policy=strict',
            'sim_policy=virtual-no-atr' if enabled else 'sim_policy=strict'])
        profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        c = context(machine.firmware.data)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent SIM diagnostic frame')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'independent diagnostic SRAM')
        machine.write(0, bytes(c['low']))
        machine.write(0x40000000, bytes(c['sram']))
        machine.board.sim_startup = c['owner']
        # This isolated fragment starts after these earlier guarded readers.
        machine.opaque_sim_status = machine.opaque_sim_status_second = machine.opaque_sim_control = None
        machine.virtual_sim_no_atr = SimpleNamespace(sequence_pending=False,
            snapshot=lambda: deepcopy(c['virtual']), advance=lambda: None, next_deadline=lambda: None,
            read_override=lambda *args, **kwargs: None, write_override=lambda *args, **kwargs: False)
        if enabled:
            machine.opaque_sim_diagnostics = diagnostic.OpaqueSIMDiagnostics(machine.firmware.data,
                memory_read=machine.read, registers=machine.cpu.reg,
                sim_snapshot=c['owner'].snapshot,
                virtual_sim_snapshot=machine.virtual_sim_no_atr.snapshot, enabled=True)
        else:
            assert machine.opaque_sim_diagnostics is None
        for n, value in enumerate(c['regs']): machine.cpu.set_reg(n, value)
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000033)
        paths, arms = [], []
        original = machine.arm_opaque_control_sequence
        def arm(control):
            arms.append(control)
            original(control)
        monkeypatch.setattr(machine, 'arm_opaque_control_sequence', arm)
        if complete:
            def trace(uc, pc, width, user):
                paths.append(pc)
                if pc == diagnostic.GATE_PC:
                    machine.pending = ('stop', 'native_sim_diagnostic_fragment')
                    uc.emu_stop()
            hook = machine.uc.hook_add(UC_HOOK_CODE, trace)
            machine.cpu.branch(diagnostic.CONT_PC | 1)
            try:
                assert machine.run(1, quantum=300) == 'native_sim_diagnostic_fragment'
            finally:
                machine.uc.hook_del(hook)
        return machine, events, paths, arms
    return create


def execute(machine, words, *, r0=0, r1=0, quantum=1):
    machine.write(PROGRAM, struct.pack('<' + 'I' * len(words), *words))
    machine.cpu.set_reg(0, r0)
    machine.cpu.set_reg(1, r1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    machine.cpu.branch(PROGRAM)
    return machine.run(1, quantum=quantum)


def test_all_94_following_native_pcs_keep_one_active_gate_across_three_device_reads(fragment):
    machine, events, paths, arms = fragment()
    model = machine.opaque_sim_diagnostics
    assert paths == [diagnostic.CONT_PC, *diagnostic.PATH]
    assert arms == [model]  # COUNT and known CONF do not attempt to arm again.
    assert model.snapshot()['completed'] and not model.sequence_pending
    assert model.snapshot()['stack_writes_observed'] == model.snapshot()['expected_stack_writes'] == 32
    assert len(model.snapshot()['unknown_bytes']) == 12
    accesses = [row for category, event, row in events if category == 'mmio' and event == 'access']
    assert [(row['pc'], row['address'], row['width'], row['value']) for row in accesses] == [
        (diagnostic.CONT_PC, diagnostic.BASE, 2, 0),
        (diagnostic.COUNT_PC, diagnostic.BASE + 0x34, 2, 0),
        (diagnostic.CONFIG_PC, diagnostic.BASE + 4, 2, 3)]
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert machine.diagnostic('checked')['opaque_sim_diagnostics']['unknown_bytes'] == model.snapshot()['unknown_bytes']
    assert bytes(machine.firmware.data) == machine.read(0x08000000, 0x400000)


def test_functional_reads_reject_each_unknown_low_half_but_diagnostics_inspect_without_learning(fragment):
    machine, _, _, _ = fragment()
    before = machine.opaque_sim_diagnostics.snapshot()
    for offset in diagnostic.UNKNOWN_OFFSETS:
        address = SP + offset
        assert machine.diagnostic_memory_read(address, 4) == bytes(4)
        with pytest.raises(Trap, match='functional read'): machine.read(address, 1)
        with pytest.raises(Trap, match='functional read'): machine.read(address - 1, 4)
        assert machine.read(address + 2, 2) == bytes(2)  # Genuine LDRH zero-extension high lanes.
    assert machine.opaque_sim_diagnostics.snapshot() == before


@pytest.mark.parametrize('offset', diagnostic.UNKNOWN_OFFSETS)
def test_actual_native_ram_load_of_unknown_saved_lane_stops_before_next_instruction(fragment, offset):
    machine, _, _, _ = fragment()
    machine.cpu.set_reg(7, 0)
    with pytest.raises(Trap, match='guest RAM read'):
        execute(machine, [0xE5901000, 0xE2877001], r0=SP + offset, quantum=2)
    assert machine.cpu.reg(7) == 0
    assert len(machine.opaque_sim_diagnostics.snapshot()['unknown_bytes']) == 12


def test_instruction_fetch_from_unknown_stack_low_half_is_diagnostic(fragment):
    machine, _, _, _ = fragment()
    machine.cpu.branch((SP + 0x10) | 1)
    with pytest.raises(Trap, match='instruction fetch'):
        machine.run(1, quantum=1)
    assert len(machine.opaque_sim_diagnostics.snapshot()['unknown_bytes']) == 12


def test_host_write_does_not_release_unknown_but_real_byte_stores_release_only_their_lanes(fragment):
    machine, _, _, _ = fragment()
    address = SP + 0x10
    machine.write(address, b'\0')  # Host capture/fixture operation is not a proven guest overwrite.
    with pytest.raises(Trap, match='functional read'): machine.read(address, 1)
    assert execute(machine, [0xE5C01000], r0=address + 2, r1=0x77) == 'budget_exhausted'
    assert len(machine.opaque_sim_diagnostics.snapshot()['unknown_bytes']) == 12
    assert execute(machine, [0xE5C01000], r0=address, r1=0x12) == 'budget_exhausted'
    assert machine.read(address, 1) == b'\x12'
    with pytest.raises(Trap): machine.read(address, 2)
    assert execute(machine, [0xE5C01000], r0=address + 1, r1=0x34) == 'budget_exhausted'
    assert machine.read(address, 4) == b'\x12\x34\x77\0'
    state = machine.opaque_sim_diagnostics.snapshot()
    assert len(state['unknown_bytes']) == 10 and state['known_overwrite_bytes'] == 2


def test_actual_full_guest_store_releases_only_the_overwritten_word(fragment):
    machine, _, _, _ = fragment()
    address = SP - 0x30
    assert execute(machine, [0xE5801000], r0=address, r1=0x12345678) == 'budget_exhausted'
    assert machine.read(address, 4) == b'\x78\x56\x34\x12'
    assert len(machine.opaque_sim_diagnostics.snapshot()['unknown_bytes']) == 10
    with pytest.raises(Trap): machine.read(SP - 0x2C, 1)


def test_strict_profile_does_not_create_or_supply_the_diagnostic_scalars(fragment):
    machine, _, _, _ = fragment(enabled=False, complete=False)
    machine.cpu.branch(diagnostic.CONT_PC | 1)
    with pytest.raises(Trap, match='SIM register'):
        machine.run(1, quantum=2)
    assert machine.opaque_sim_diagnostics is None


@pytest.mark.parametrize('width', [1, 4])
def test_unobserved_device_width_never_admits_or_taints_ram(fragment, width):
    machine, _, _, _ = fragment(complete=False)
    with pytest.raises(Trap): machine.board.read(diagnostic.BASE, width)
    assert not machine.opaque_sim_diagnostics.snapshot()['issued']
    assert machine.opaque_sim_diagnostics.snapshot()['unknown_bytes'] == []


def test_followup_unknown_control_count_and_status_reads_stay_strict(fragment):
    machine, _, _, _ = fragment()
    machine.cpu.set_reg(15, 0x0817F29C)
    for address in (diagnostic.BASE, diagnostic.BASE + 0x34, diagnostic.BASE + 0x14):
        with pytest.raises(Trap): machine.board.read(address, 2)
    assert machine.opaque_sim_diagnostics.snapshot()['admitted_opaque_reads'] == 2
