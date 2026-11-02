"""Default-off shutdown wiring; isolated fixtures never activate the phone.

Clock cases deliberately use labelled epoch stubs with a real controller and
ARM CPU. Native bus cases are supplied separately with independent RAM.
"""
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
from ot208.virtual_sim_deactivation import (VirtualSIMDeactivation, BASE, FIRST_READ,
    FIRST_POST, IRQ_STORE, SECOND_POST, STATUS, STATUS_PC)
from phoneemu.errors import Trap
from test_ot208_virtual_sim_integration import Epoch, timed_fixture
from test_ot208_virtual_sim_deactivation import build, SP
from test_ot208_virtual_sim_no_atr import failure_context


@pytest.mark.parametrize('selected', [False, True])
def test_shutdown_constructor_requires_explicit_selection_and_starts_no_epoch(selected):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
    profile = load_profile(active, overrides=['sim_retry_policy=strict', 'sim_policy=virtual-no-atr',
        'sim_shutdown_policy=' + ('virtual-completion' if selected else 'strict')])
    profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    events = []
    machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
        events.append((category, event, fields)))
    assert (machine.virtual_sim_deactivation is not None) is selected
    assert machine.virtual_sim_no_atr is not None
    if selected:
        model = machine.virtual_sim_deactivation
        state = model.snapshot()
        assert state['enabled'] and state['phase'] == 'initial'
        assert state['control_read_inputs'] == state['virtual_events'] == state['virtual_status_inputs'] == 0
        assert not state['sequence_pending'] and not state['irq_asserted']
        assert model.next_deadline() is None
        assert machine.diagnostic('isolated proposal')['virtual_sim_deactivation'] == state
    else:
        assert machine.diagnostic('strict default')['virtual_sim_deactivation'] is None
    assert not any(event == 'virtual_sim_irq_level' for _, event, _ in events)


def shutdown_timing_fixture(tmp_path, monkeypatch, **kwargs):
    machine, entries = timed_fixture(tmp_path, monkeypatch, **kwargs)
    machine.virtual_sim_deactivation = machine.virtual_sim_no_atr
    machine.virtual_sim_no_atr = None
    return machine, entries


def test_shutdown_absolute_deadline_bounds_awake_cpu_and_dispatches_actual_irq(tmp_path, monkeypatch):
    machine, entries = shutdown_timing_fixture(tmp_path, monkeypatch)
    machine._sleep_elapsed_ticks = 5
    assert machine.timed_device_deadlines() == [7]
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.instruction_clock() == 7 and machine.device_clock() == 12
    assert machine.virtual_sim_deactivation.fired and machine.interrupts.asserted == 1 << 12
    assert entries == []
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert len(entries) == 1 and entries[0][0] == 7
    assert machine.cpu.cpsr & 0x1F == 0x12 and machine.cpu.reg(15) == 0x18


def test_shutdown_wakes_sleep_without_cpu_steps_then_real_native_unmask_enters_irq(tmp_path, monkeypatch):
    machine, entries = shutdown_timing_fixture(tmp_path, monkeypatch, sleeping=True, irq_enabled=False)
    machine.advance_timed_devices()
    assert machine.instruction_clock() == 0 and machine.device_clock() == 17
    assert machine._sleep_elapsed_ticks == 17 and not machine.idle_sleep.sleeping
    assert len(machine.idle_sleep.wakes) == 1 and entries == []
    assert machine.cpu.cpsr & 0x80
    assert machine.run(1, quantum=3) == 'budget_exhausted'
    assert len(entries) == 1 and entries[0][0] == 2
    assert machine.instruction_clock() == 3 and machine.device_clock() == 20
    assert machine.cpu.cpsr & 0x1F == 0x12


def test_shutdown_masked_level_does_not_wake_or_supply_another_deadline(tmp_path, monkeypatch):
    machine, entries = shutdown_timing_fixture(tmp_path, monkeypatch,
        sleeping=True, irq_enabled=False, unmask=False)
    with pytest.raises(Trap, match='no modeled peripheral wake deadline'):
        machine.advance_timed_devices()
    assert machine.instruction_clock() == 0 and machine.device_clock() == 17
    assert machine.idle_sleep.sleeping and not machine.idle_sleep.wakes and entries == []


def test_both_sim_owners_advance_and_earliest_absolute_deadline_wins(tmp_path, monkeypatch):
    machine, _ = shutdown_timing_fixture(tmp_path, monkeypatch)
    machine.virtual_sim_no_atr = Epoch(machine, 9)
    machine._sleep_elapsed_ticks = 5
    assert machine.timed_device_deadlines() == [4, 7]
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.instruction_clock() == 4 and machine.device_clock() == 9
    assert machine.virtual_sim_no_atr.fired and not machine.virtual_sim_deactivation.fired
    # A retired cold owner has no further deadline. Its real implementation's
    # metadata-only retirement is covered by the component tests.
    assert machine.timed_device_deadlines() == [3]


@pytest.mark.parametrize('deadline', [True, 1.5, -1])
def test_shutdown_invalid_deadline_cannot_spend_cpu_budget(tmp_path, monkeypatch, deadline):
    machine, _ = shutdown_timing_fixture(tmp_path, monkeypatch)
    machine.virtual_sim_deactivation = SimpleNamespace(advance=lambda: None, next_deadline=lambda: deadline)
    with pytest.raises(Trap, match='deadline'):
        machine.run(1, quantum=10)
    assert machine.instruction_clock() == 0


@pytest.fixture
def native_shutdown_machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    def create(*, selected=True):
        profile = load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml',
            overrides=['sim_retry_policy=strict', 'sim_policy=virtual-no-atr',
                'sim_shutdown_policy=' + ('virtual-completion' if selected else 'strict')])
        profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
        events = []
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
            events.append((category, event, fields)))
        context = build(machine.firmware.data)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent native SIM shutdown frame')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'independent native SIM shutdown SRAM')
        machine.write(0, bytes(context['low']))
        machine.write(0x40000000, bytes(context['sram']))
        # This isolated fixture begins after the completed earlier native phases;
        # their proof records and unchanged ordinary frames are fixture input.
        # The cold owner and passive write observer remain real components.
        context['regread'][0] = machine.cpu.reg
        machine._sleep_elapsed_ticks = context['ticks'][0]
        context['cold']._read, context['cold']._clock = machine.read, machine.device_clock
        machine.virtual_sim_no_atr = context['cold']
        machine.board.sim_startup = context['owner']
        # The genuine earlier controls are not replayed by this fixture. Their
        # already-completed proof is explicit input to the new owner below.
        machine.opaque_sim_status = machine.opaque_sim_status_second = machine.opaque_sim_control = None
        if selected:
            args = dict(context['proposal_args'], memory_read=machine.read,
                clock=machine.device_clock, on_irq=machine.sim_irq_changed)
            machine.virtual_sim_deactivation = VirtualSIMDeactivation(machine.firmware.data,
                enabled=True, **args)
        for n, value in enumerate(context['regs']):
            machine.cpu.set_reg(n, value)
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x80000033)
        return machine, context, events
    return create


def run_to_gate(machine, start, gate, *, quantum=30):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'isolated_shutdown_gate')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=gate, end=gate)
    machine.cpu.branch(start | 1)
    try:
        assert machine.run(1, quantum=quantum) == 'isolated_shutdown_gate'
    finally:
        machine.uc.hook_del(hook)


def first_native(machine):
    run_to_gate(machine, FIRST_READ, FIRST_POST)


def off_native(machine):
    # This is explicit independent kernel state, not a captured phone boot.
    # Native code clears the bit through its actual ROM and scatter-copied
    # RTOS functions; no return instruction, register or LR is substituted.
    machine.write(0x67D18, struct.pack('<I', 0x1FD00))
    machine.write(0x1FD00 + 0x0C, struct.pack('<I', 0x45564E54))
    machine.write(0x1FD00 + 0x18, struct.pack('<I', 1))
    run_to_gate(machine, FIRST_POST, SECOND_POST, quantum=1000)


def test_actual_native_two_rmw_windows_retire_old_owner_capture_real_stores_and_start_fresh_deadline(native_shutdown_machine):
    machine, context, events = native_shutdown_machine()
    first_native(machine)
    cold, model = machine.virtual_sim_no_atr, machine.virtual_sim_deactivation
    assert cold.snapshot()['retired_for_deactivation']
    assert model.snapshot()['phase'] == 'clock-on-store-verified'
    assert model.next_deadline() is None and not model.irq_asserted
    assert machine.board.sim_startup.snapshot()['control_knowledge']['accepted_writes'] == 2
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    machine.advance_timed_devices_once()  # Old owner must not re-enforce its stale proof.
    off_native(machine)
    from ot208.virtual_sim_deactivation import EVENT_CLEAR_IP, EVENT_CLEAR_RETURN
    assert machine.cpu.reg(14) == EVENT_CLEAR_RETURN
    assert machine.cpu.reg(12) == EVENT_CLEAR_IP and machine.cpu.reg(3) == 0xFFFFFFF8
    assert machine.read(0x1FD00 + 0x18, 4) == bytes(4)
    state = model.snapshot()
    assert state['phase'] == 'waiting' and state['control_read_inputs'] == 2
    assert state['first_board_store_validated'] and state['first_global_store_observed']
    assert state['off_board_store_validated'] and state['off_global_store_observed']
    assert state['irq_mask_writes'] == 1 and state['retained_irq_mask'] == 0x40
    assert state['deadline'] == state['start_tick'] + 8000
    assert machine.board.sim_startup.snapshot()['control_knowledge']['accepted_writes'] == 3
    assert machine.board.sim_startup.snapshot()['irq_enable'] == 0x40
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    writes = [row for category, event, row in events if category == 'mmio'
        and event == 'access' and row['direction'] == 'write']
    assert [(row['address'], row['width'], row['value'], row['pc']) for row in writes] == [
        (BASE, 2, 1, 0x0817EE98), (BASE + 0x10, 2, 0x40, IRQ_STORE),
        (BASE, 2, 0, 0x0817EEBA)]
    assert sum(event == 'virtual_sim_deactivation_request' for _, event, _ in events) == 2
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data


def test_shutdown_default_strict_does_not_admit_full_control_rmw(native_shutdown_machine):
    machine, _, _ = native_shutdown_machine(selected=False)
    machine.cpu.branch(FIRST_READ | 1)
    with pytest.raises(Trap):
        machine.run(1, quantum=4)
    assert not machine.virtual_sim_no_atr.snapshot()['retired_for_deactivation']
    assert machine.board.sim_startup.snapshot()['control_knowledge']['accepted_writes'] == 1


@pytest.mark.parametrize('address,width', [(BASE, 1), (BASE, 4), (BASE + 0x30, 2), (STATUS, 2)])
def test_shutdown_other_width_or_input_does_not_get_a_prepared_value(native_shutdown_machine, address, width):
    machine, _, _ = native_shutdown_machine()
    with pytest.raises(Trap):
        machine.board.read(address, width)
    assert machine.virtual_sim_deactivation.snapshot()['control_read_inputs'] == 0


def test_shutdown_pending_rmw_preflight_rejects_before_another_owner_mutates(native_shutdown_machine):
    machine, _, _ = native_shutdown_machine()
    assert machine.board.read(BASE, 2) == 1
    called = []
    machine.board.slow_clock = SimpleNamespace(write_override=lambda *a, **k: called.append(a) or True)
    with pytest.raises(Trap):
        machine.board.write(0x80200220, 2, 0)
    assert called == []
    assert not machine.virtual_sim_no_atr.snapshot()['retired_for_deactivation']
    assert machine.board.sim_startup.snapshot()['control_knowledge']['accepted_writes'] == 1


def test_shutdown_deadline_routes_one_simoff_word_to_actual_hisr_native_event_call(native_shutdown_machine):
    machine, context, events = native_shutdown_machine()
    first_native(machine)
    off_native(machine)
    model = machine.virtual_sim_deactivation
    # Build an independently declared completed-boot map from this external
    # image, rather than hardcode a controller line or run a phone reset.
    inverse = bytearray(32)
    for line, logical in enumerate(machine.firmware.data[0x22DA74:0x22DA94]):
        inverse[logical] = line
    machine.write(0xE5D8, inverse)
    machine.milestones['native_scatterload_complete'] = True
    machine._sleep_elapsed_ticks = model.next_deadline() - machine.instruction_clock()
    machine.advance_timed_devices_once()
    assert model.irq_asserted and machine.interrupts.asserted == 1 << inverse[4]
    # The event handler is executed unchanged to its real RTOS event call. This
    # isolated fragment does not replace or claim execution of that RTOS call.
    failure_context(context)
    machine.write(0, bytes(context['low']))
    machine.write(0x40000000, bytes(context['sram']))
    machine.write(0xE5D8, inverse)
    machine.write(0x67D18, struct.pack('<I', 0x1FD00))
    for n, value in {0: 0, 4: 25, 5: 0xF4F4, 6: 0xF41C, 7: 0xC8,
                     13: 0x40006980, 14: 0x080D740B}.items():
        machine.cpu.set_reg(n, value)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    run_to_gate(machine, 0x0822B8E0, 0x0822B96E, quantum=100)
    assert machine.read(0x67D24, 4) == struct.pack('<I', 0x40)
    assert machine.read(0x67CC8, 1) == b'\x03'
    assert tuple(machine.cpu.reg(n) for n in (0, 1, 2)) == (0x1FD00, 1, 0)
    assert model.snapshot()['virtual_status_inputs'] == model.snapshot()['virtual_events'] == 1
    assert not model.irq_asserted and machine.interrupts.asserted == 0
    status_reads = [row for category, event, row in events if category == 'mmio'
        and event == 'access' and row['direction'] == 'read' and row['address'] == STATUS]
    assert [(row['width'], row['pc']) for row in status_reads] == [(2, STATUS_PC)]
    with pytest.raises(Trap):
        machine.board.read(STATUS, 2)
    assert model.snapshot()['virtual_status_inputs'] == 1
