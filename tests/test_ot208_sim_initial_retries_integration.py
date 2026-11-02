"""Explicit bounded retry selection and shared machine routing.

Clock fixtures are labelled epoch stubs, not phone response evidence.
The external-image constructor starts no activation or interrupt.
"""
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.errors import Trap
from test_ot208_virtual_sim_integration import timed_fixture, Epoch


@pytest.mark.parametrize('selected', [False, True])
def test_retry_constructor_requires_selection_and_has_no_request_or_irq(selected):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
    profile = load_profile(active, overrides=['sim_retry_policy=' +
        ('virtual-no-response' if selected else 'strict')])
    profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    events = []
    machine = OT208Machine(path, profile,
        trace=lambda category, event, **fields: events.append((category, event, fields)))
    model = machine.virtual_sim_initial_retries
    assert (model is not None) is selected
    assert machine.diagnostic('isolated constructor')['virtual_sim_initial_retries'] == (
        model.snapshot() if selected else None)
    if selected:
        state = model.snapshot()
        assert state['enabled'] and state['phase'] == 'await-request'
        assert state['epoch_id'] == 0 and state['completed_epochs'] == []
        assert not state['sequence_pending'] and not state['irq_asserted']
        assert model.next_deadline() is None
        # Reset installation must delegate the first request to its existing
        # owner rather than mistake it for a new retry epoch.
        assert model.read_override(0x80140000, 2, pc=0x0817EE62, sp=0x246D4) is None
        assert model.snapshot() == state
    assert not any(event == 'virtual_sim_irq_level' for _, event, _ in events)


def retry_clock_fixture(tmp_path, monkeypatch, **kwargs):
    machine, entries = timed_fixture(tmp_path, monkeypatch, **kwargs)
    machine.virtual_sim_initial_retries = machine.virtual_sim_no_atr
    machine.virtual_sim_no_atr = None
    return machine, entries


def test_retry_deadline_bounds_awake_cpu_and_uses_native_irq_mapping(tmp_path, monkeypatch):
    machine, entries = retry_clock_fixture(tmp_path, monkeypatch)
    machine._sleep_elapsed_ticks = 5
    assert machine.timed_device_deadlines() == [7]
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.instruction_clock() == 7 and machine.device_clock() == 12
    assert machine.virtual_sim_initial_retries.fired
    assert machine.interrupts.asserted == 1 << 12 and entries == []
    machine.run(1, quantum=1)
    assert len(entries) == 1 and entries[0][0] == 7


def test_retry_deadline_wakes_sleep_without_spending_cpu_steps(tmp_path, monkeypatch):
    machine, entries = retry_clock_fixture(tmp_path, monkeypatch, sleeping=True, irq_enabled=False)
    machine.advance_timed_devices()
    assert machine.instruction_clock() == 0 and machine.device_clock() == 17
    assert not machine.idle_sleep.sleeping and len(machine.idle_sleep.wakes) == 1
    assert entries == [] and machine.cpu.cpsr & 0x80
    machine.run(1, quantum=3)
    assert len(entries) == 1 and entries[0][0] == 2


@pytest.mark.parametrize('deadline', [True, 1.5, -1])
def test_retry_invalid_deadline_stops_before_cpu_budget(tmp_path, monkeypatch, deadline):
    machine, _ = retry_clock_fixture(tmp_path, monkeypatch)
    machine.virtual_sim_initial_retries = SimpleNamespace(advance=lambda: None, next_deadline=lambda: deadline)
    with pytest.raises(Trap, match='deadline'):
        machine.run(1, quantum=10)
    assert machine.instruction_clock() == 0


def test_all_three_sim_deadlines_preserve_earliest_owner(tmp_path, monkeypatch):
    machine, _ = retry_clock_fixture(tmp_path, monkeypatch)
    machine.virtual_sim_no_atr = Epoch(machine, 9)
    machine.virtual_sim_deactivation = Epoch(machine, 10)
    machine._sleep_elapsed_ticks = 5
    assert machine.timed_device_deadlines() == [4, 5, 7]
    machine.run(1, quantum=100)
    assert machine.device_clock() == 9
    assert machine.virtual_sim_no_atr.fired
    assert not machine.virtual_sim_deactivation.fired
    assert not machine.virtual_sim_initial_retries.fired


def test_parent_routes_before_shared_logger_and_arms_only_once(tmp_path, monkeypatch):
    machine, _ = retry_clock_fixture(tmp_path, monkeypatch)
    calls, arms = [], []
    model = SimpleNamespace(sequence_pending=True)
    model.read_override = lambda *a, **kw: calls.append(('retry', a)) or 0
    model.write_override = lambda *a, **kw: calls.append(('retry-write', a)) or True
    machine.virtual_sim_initial_retries = model
    machine.opaque_sim_diagnostics = SimpleNamespace(
        read_override=lambda *a, **kw: pytest.fail('shared logger stole retry-owned read'))
    monkeypatch.setattr(machine, 'arm_opaque_control_sequence', lambda owner: arms.append(owner))
    assert machine.board.read_value(0x80140000, 2) == 0
    assert arms == [model]
    machine._active_opaque_control = model
    assert machine.board.read_value(0x80140034, 2) == 0
    machine.board.write(0x80140000, 2, 1)
    assert arms == [model]
    assert len(calls) == 3


def test_pending_parent_rejects_before_other_device_can_mutate(tmp_path, monkeypatch):
    machine, _ = retry_clock_fixture(tmp_path, monkeypatch)
    calls = []
    def reject(*args, **kwargs):
        raise Trap('isolated pending retry rejection')
    model = SimpleNamespace(sequence_pending=True, write_override=reject)
    machine.virtual_sim_initial_retries = machine._active_opaque_control = model
    machine.board.slow_clock = SimpleNamespace(write_override=lambda *a, **kw: calls.append(a) or True)
    with pytest.raises(Trap, match='pending retry rejection'):
        machine.board.write(0x80200220, 2, 0)
    assert calls == []
