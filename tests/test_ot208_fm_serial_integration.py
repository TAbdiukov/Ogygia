"""FM input is explicitly selected and routed through native scalar guards."""
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.errors import Trap
from test_ot208_virtual_sim_integration import timed_fixture


@pytest.mark.parametrize('selected', [False, True])
def test_fm_input_constructor_requires_selection_and_starts_no_sample(selected):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
    profile = load_profile(active, overrides=['fm_serial_policy=' +
        ('virtual-no-ack' if selected else 'strict')])
    profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    events = []
    machine = OT208Machine(path, profile,
        trace=lambda category, event, **fields: events.append((category, event, fields)))
    model = machine.virtual_fm_no_ack
    assert (model is not None) is selected
    assert machine.diagnostic('isolated constructor')['virtual_fm_no_ack'] == (
        model.snapshot() if selected else None)
    if selected:
        state = model.snapshot()
        assert state['enabled'] and state['admitted_reads'] == state['completed_masks'] == 0
        assert not state['sequence_pending'] and state['records'] == []
        assert model.read_override(0x80120100, 2, pc=0, sp=0) is None
    with pytest.raises(Trap, match='Unknown GPIO read'):
        machine.gpio.read(0x80120120, 2)
    assert not any(event == 'virtual_fm_no_ack_sample' for _, event, _ in events)


def test_selected_fm_scalar_routes_before_generic_gpio_and_arms_its_guard(tmp_path, monkeypatch):
    machine, _ = timed_fixture(tmp_path, monkeypatch)
    model = SimpleNamespace(sequence_pending=True, read_override=lambda *a, **kw: 0x4000)
    machine.virtual_fm_no_ack = model
    arms = []
    monkeypatch.setattr(machine, 'arm_opaque_control_sequence', arms.append)
    assert machine.board.read_value(0x80120120, 2) == 0x4000
    assert arms == [model]
    machine._active_opaque_control = model
    assert machine.board.read_value(0x80120120, 2) == 0x4000
    assert arms == [model]


def test_pending_fm_mask_rejects_before_another_device_can_accept_a_write(tmp_path, monkeypatch):
    machine, _ = timed_fixture(tmp_path, monkeypatch)
    calls = []
    def reject(*args, **kwargs):
        raise Trap('isolated pending FM extraction')
    model = SimpleNamespace(sequence_pending=True, write_override=reject)
    machine.virtual_fm_no_ack = machine._active_opaque_control = model
    machine.board.slow_clock = SimpleNamespace(write_override=lambda *a, **kw: calls.append(a) or True)
    with pytest.raises(Trap, match='pending FM extraction'):
        machine.board.write(0x80200220, 2, 0)
    assert calls == []


def test_gpio_waveform_history_survives_unrelated_interrupt_bus_traffic(tmp_path, monkeypatch):
    machine, _ = timed_fixture(tmp_path, monkeypatch)
    prefix = []
    for value in range(33):
        prefix.append(machine.board.access(0x801200E4, 2, 'write', value))
    for value in range(100):
        machine.board.access(0x80020000, 4, 'read', value)
    assert not any(0x80120000 <= row['address'] < 0x80121000 for row in machine.board.accesses)
    assert list(machine.board.gpio_accesses) == prefix
    assert machine.board.gpio_accesses.maxlen == 128
