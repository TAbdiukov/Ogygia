"""Isolated opt-in wiring; no active-profile selection or phone activation.

Native request routing uses the supplied image plus independent ordinary RAM.
Clock tests use an explicitly labelled epoch stub, real controller and ARM CPU.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import os

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.virtual_sim_no_atr import VirtualSIMNoATR, BASE, READ_PC, POST_PC
from phoneemu.errors import Trap
from test_ot208_virtual_sim_no_atr import build_context, SP
from test_ot208_sim_initial_interrupt_mask import configured
from test_ot208_deadline_reschedule import machine_fixture, CIRQ, ENTRY
from test_ot208_sleep_device_clock import Sleeping


@pytest.fixture
def native_machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    def create(*, selected=False, seed=False):
        events = []
        active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
        profile = load_profile(active, overrides=['sim_retry_policy=strict', 'sim_shutdown_policy=strict',
            'sim_policy=virtual-no-atr' if selected else 'sim_policy=strict'])
        profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        if seed:
            # Isolate the already-completed startup prefix. It is not a phone
            # reset-to-runtime run, a live read override or a seeded IRQ event.
            context = build_context(machine.firmware.data)
            machine.memory.unmap(0)
            machine.map_region(0, 0x100000, 'independent native SIM frame')
            if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
                machine.map_region(0x40000000, 0xA000, 'independent native SIM SRAM')
            machine.write(0, bytes(context['low']))
            machine.write(0x40000000, bytes(context['sram']))
            owner, _ = configured()
            owner.write_override(BASE + 0x10, 2, 0x122, pc=0x0817EE4A)
            owner.record_status_read_strobe(pc=0x0817EE4C)
            machine.board.sim_startup = owner
            # Earlier discard controls have their own real-code tests; this
            # fixture begins after their completed startup phase.
            machine.opaque_sim_status = machine.opaque_sim_status_second = machine.opaque_sim_control = None
            if selected:
                machine.virtual_sim_no_atr = VirtualSIMNoATR(machine.firmware.data,
                    memory_read=machine.read, registers=machine.cpu.reg,
                    sim_snapshot=owner.snapshot, second_status_snapshot=lambda: context['second'],
                    clock=machine.device_clock, on_irq=machine.sim_irq_changed,
                    on_activation=owner.record_external_control_write, enabled=True,
                    instructions_per_qbit=profile.tdma_divisor)
            for n, value in enumerate(context['regs']): machine.cpu.set_reg(n, value)
            machine.uc.reg_write(UC_ARM_REG_CPSR, 0x80000033)
        return machine, events
    return create


@pytest.mark.parametrize('selected', [False, True])
def test_constructor_requires_explicit_selection_and_starts_no_input_epoch(native_machine, selected):
    machine, events = native_machine(selected=selected)
    assert (machine.virtual_sim_no_atr is not None) is selected
    if selected:
        state = machine.virtual_sim_no_atr.snapshot()
        assert state['enabled'] and not state['native_control_read_issued']
        assert not state['activation_epoch_started'] and state['virtual_events'] == 0
        assert machine.virtual_sim_no_atr.next_deadline() is None
    else:
        assert machine.diagnostic('review')['virtual_sim_no_atr'] is None
    assert not any(event == 'virtual_sim_irq_level' for category, event, fields in events)


def test_actual_native_read_or_store_uses_board_gate_owner_invalidation_and_reschedule(native_machine):
    machine, events = native_machine(selected=True, seed=True)
    stops = []
    def stop(uc, pc, width, user):
        stops.append(machine.virtual_sim_no_atr.snapshot())
        machine.pending = ('stop', 'isolated_virtual_sim_request')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=POST_PC, end=POST_PC)
    machine.cpu.branch(READ_PC | 1)
    try:
        assert machine.run(1, quantum=20) == 'isolated_virtual_sim_request'
    finally:
        machine.uc.hook_del(hook)
    model = machine.virtual_sim_no_atr
    assert stops[-1]['activation_epoch_started']
    assert model.snapshot()['board_store_validated'] and model.snapshot()['global_store_observed']
    assert not model.sequence_pending and machine._active_opaque_control is None
    assert machine._opaque_debug_write_hook is None and machine.device_transaction is None
    assert machine.board.sim_startup.snapshot()['control_knowledge']['accepted_writes'] == 1
    assert machine.board.sim_startup.snapshot()['status_eligibility']['known_mask'] == 0
    writes = [fields for category, event, fields in events if category == 'mmio'
              and event == 'access' and fields['direction'] == 'write']
    assert [(row['address'], row['width'], row['value'], row['pc']) for row in writes] == [
        (BASE, 2, 1, 0x0817EE66)]
    assert any(event == 'virtual_sim_activation_request' for category, event, fields in events)
    assert not any(event == 'nonessential_opaque_dsp_control' for category, event, fields in events)
    assert model.next_deadline() - machine.device_clock() == model.snapshot()['delay_ticks']
    assert machine.cpu.reg(0) == 1 and machine.cpu.reg(15) == POST_PC
    assert machine.firmware.data == machine.read(0x08000000, 0x400000)


def test_default_strict_native_read_never_supplies_the_new_control_input(native_machine):
    machine, _ = native_machine(seed=True)
    machine.cpu.branch(READ_PC | 1)
    with pytest.raises(Trap, match='SIM register'):
        machine.run(1, quantum=4)
    assert machine.virtual_sim_no_atr is None
    assert machine.board.sim_startup.snapshot()['control_knowledge']['accepted_writes'] == 0


@pytest.mark.parametrize('address,width', [(BASE, 1), (BASE, 4), (BASE + 0x30, 2)])
def test_wrong_width_and_card_data_stay_strict_before_any_epoch(native_machine, address, width):
    machine, _ = native_machine(selected=True, seed=True)
    with pytest.raises(Trap): machine.board.read(address, width)
    assert not machine.virtual_sim_no_atr.snapshot()['native_control_read_issued']


def test_pending_candidate_preflights_before_another_owner_can_accept_a_write(native_machine):
    machine, _ = native_machine(selected=True, seed=True)
    assert machine.board.read(BASE, 2) == 0
    calls = []
    machine.board.slow_clock = SimpleNamespace(write_override=lambda *args, **kwargs: calls.append(args) or True)
    with pytest.raises(Trap): machine.board.write(0x80200220, 2, 0)
    assert calls == []
    assert not machine.virtual_sim_no_atr.snapshot()['activation_epoch_started']


class Epoch:
    """Explicit stub for the device-clock adapter, not a simulated SIM reply."""
    def __init__(self, machine, deadline):
        self.machine, self.deadline, self.fired = machine, deadline, False

    def advance(self):
        if not self.fired and self.machine.device_clock() >= self.deadline:
            self.fired = True
            self.machine.sim_irq_changed(True)

    def next_deadline(self):
        return None if self.fired else self.deadline

    def snapshot(self):
        return dict(fixture='isolated deadline epoch stub; no phone status input', fired=self.fired)


def timed_fixture(tmp_path, monkeypatch, *, sleeping=False, unmask=True, irq_enabled=True):
    program = ([0xE3A00013, 0xE121F000, 0xE2877001, 0xEAFFFFFD] if sleeping
               else [0xE2877001, 0xEAFFFFFD])
    machine, _, entries = machine_fixture(tmp_path, monkeypatch, program, irq_enabled=irq_enabled)
    machine.profile = replace(machine.profile, timers=False)
    # Deliberately different from native SIM hardware3: mapping must be used.
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: 12 if logical == 4 else 9)
    machine.interrupts.write(CIRQ + 0x30, 4, 1 << 12)
    if unmask: machine.interrupts.write(CIRQ + 0x20, 4, 1 << 12)
    machine.virtual_sim_no_atr = Epoch(machine, 17 if sleeping else 12)
    if sleeping: machine.idle_sleep = Sleeping(machine)
    return machine, entries


def test_absolute_sim_deadline_bounds_real_cpu_budget_and_next_boundary_enters_irq(tmp_path, monkeypatch):
    machine, entries = timed_fixture(tmp_path, monkeypatch)
    machine._sleep_elapsed_ticks = 5
    assert machine.timed_device_deadlines() == [7]  # Absolute12 - current device5.
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.instruction_clock() == 7 and machine.device_clock() == 12
    assert machine.virtual_sim_no_atr.fired and machine.interrupts.asserted & (1 << 12)
    assert entries == []
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert len(entries) == 1 and entries[0][0] == 7
    assert machine.cpu.cpsr & 0x1F == 0x12 and machine.cpu.reg(15) == 0x18


def test_sim_deadline_wakes_sleep_with_zero_cpu_steps_then_native_unmask_enters_irq(tmp_path, monkeypatch):
    machine, entries = timed_fixture(tmp_path, monkeypatch, sleeping=True, irq_enabled=False)
    machine.advance_timed_devices()
    assert machine.instruction_clock() == 0 and machine.device_clock() == 17
    assert machine._sleep_elapsed_ticks == 17 and not machine.idle_sleep.sleeping
    assert machine.idle_sleep.wakes[0]['interrupts']['can_deliver'] and entries == []
    assert machine.cpu.cpsr & 0x80 and machine.cpu.reg(7) == 0
    assert machine.run(1, quantum=3) == 'budget_exhausted'
    assert len(entries) == 1 and entries[0][0] == 2
    assert machine.instruction_clock() == 3 and machine.device_clock() == 20
    assert machine.cpu.reg(7) == 0 and machine.cpu.cpsr & 0x1F == 0x12


def test_masked_sim_level_cannot_wake_sleep_or_invent_a_further_deadline(tmp_path, monkeypatch):
    machine, entries = timed_fixture(tmp_path, monkeypatch, sleeping=True, unmask=False, irq_enabled=False)
    with pytest.raises(Trap, match='no modeled peripheral wake deadline'):
        machine.advance_timed_devices()
    assert machine.instruction_clock() == 0 and machine.device_clock() == 17
    assert machine.idle_sleep.sleeping and not machine.idle_sleep.wakes and entries == []


def test_sim_irq_callback_rejects_unknown_native_mapping_and_withdraws_actual_level(tmp_path, monkeypatch):
    machine, _ = timed_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: None)
    with pytest.raises(Trap, match='inverse map'): machine.sim_irq_changed(True)
    assert machine.interrupts.asserted == 0
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: 12)
    machine.sim_irq_changed(True)
    assert machine.interrupts.asserted == 1 << 12
    machine.sim_irq_changed(False)
    assert machine.interrupts.asserted == 0


@pytest.mark.parametrize('deadline', [True, 1.5, -1])
def test_invalid_sim_deadline_cannot_spend_cpu_budget(tmp_path, monkeypatch, deadline):
    machine, _ = timed_fixture(tmp_path, monkeypatch)
    machine.virtual_sim_no_atr = SimpleNamespace(advance=lambda: None, next_deadline=lambda: deadline)
    with pytest.raises(Trap, match='deadline'): machine.run(1, quantum=10)
    assert machine.instruction_clock() == 0
