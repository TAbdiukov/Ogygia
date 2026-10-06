"""Experimental requested work and host batching are separate OT policies."""
import pytest

from ot715.clock import VirtualClock
from ot715.profile import OT715Profile
from phoneemu.savestates import StateGraph
from ot715 import state
from types import SimpleNamespace


@pytest.mark.parametrize('scale', ['1/4', '1/2', 1, 2, 4, 8, 16])
@pytest.mark.parametrize('divisor', [1, 2, 4, 8])
@pytest.mark.parametrize('selector,multiple', [(0, 1), (0x10, 6)])
def test_work_sweep_preserves_selector_ratio_and_integer_device_deadlines(scale, divisor, selector, multiple):
    from fractions import Fraction
    clock = VirtualClock(work_scale=scale, slice_divisor=divisor)
    budgets, phases = [], []
    for _ in range(divisor * 4):
        budgets.append(clock.next_budget(1000, selector))
        phases.append(clock.advance_slice(1))
    assert sum(budgets) == 4000 * multiple * Fraction(scale)
    assert sum(phases) == 4
    assert all(value in (0, 1) for value in phases)
    assert clock.phase_remainder == clock.work_remainder == 0


def test_fractional_work_carries_across_selector_transition_without_scaling_time():
    clock = VirtualClock(work_scale='1/3', slice_divisor=2)
    assert clock.next_budget(1000, 0) == 166
    assert clock.advance_slice(1) == 0
    assert clock.next_budget(1000, 0x10) == 1000
    assert clock.advance_slice(1) == 1
    assert clock.work_remainder == 4
    assert clock.next_budget(1000, 0) == 167
    assert clock.advance_slice(1) == 0


def test_device_wait_does_not_spend_cpu_calibration_phase_credit():
    clock = VirtualClock(slice_divisor=4)
    assert clock.advance_slice(1) == 0
    assert clock.advance_slice(1, waiting=True) == 0
    assert clock.phase_remainder == 1
    assert [clock.advance_slice(1) for _ in range(3)] == [0, 0, 1]


def test_serialized_fractional_accounting_resumes_instead_of_reanchoring():
    clock = VirtualClock(work_scale='1/3', slice_divisor=4)
    clock.next_budget(1000, 0)
    clock.advance_slice(1)
    # Registered device graph uses integers, never a nonserializable Fraction.
    graph = StateGraph(state.state_adapter())
    encoded = graph.encode(clock)
    assert encoded == {'ref': 0}
    attrs = graph.nodes[0]['attrs']
    restored = VirtualClock()
    restored.__dict__.update(attrs)
    assert [restored.next_budget(1000, 0) for _ in range(3)] == [83, 84, 83]
    assert [restored.advance_slice(1) for _ in range(3)] == [0, 0, 1]


@pytest.mark.parametrize('value', [0, -1, True, False, 1.5, '0', '1/0', 'bad', 65, None])
def test_work_scale_is_bounded_exact_and_never_a_mhz_float(value):
    with pytest.raises(ValueError, match='CPU work scale'):
        OT715Profile(cpu_work_scale=value)


@pytest.mark.parametrize('value', [0, -1, True, 1.5, '2', 65, None])
def test_slice_divisor_is_bounded_integer(value):
    with pytest.raises(ValueError, match='CPU slice divisor'):
        OT715Profile(cpu_slice_divisor=value)


def test_subinstruction_slices_are_rejected_without_losing_fractional_credit():
    clock = VirtualClock(work_scale='1/4', slice_divisor=64)
    with pytest.raises(ValueError, match='at least one instruction'):
        clock.next_budget(1, 0)
    assert clock.work_remainder == 0


def test_historical_requested_work_keeps_explicit_state_configuration_identity():
    def configuration(profile):
        return state.configuration(SimpleNamespace(profile=profile,
            elapsed_work_pacing=False, native_irq_gate=True,
            native_poll_cache_enabled=True))

    historical = configuration(OT715Profile(cpu_work_scale=1))
    assert 'cpu_work_scale' not in historical and 'cpu_slice_divisor' not in historical
    assert historical['native_irq_gate'] is True
    explicit = configuration(OT715Profile(cpu_work_scale='1/1'))
    assert explicit == historical
    default = configuration(OT715Profile())
    assert default['cpu_work_scale'] == '1/2' and default != historical
    experiment = configuration(OT715Profile(cpu_work_scale='3/2', cpu_slice_divisor=4))
    assert experiment['cpu_work_scale'] == '3/2' and experiment['cpu_slice_divisor'] == 4


def test_default_half_work_retains_sixfold_selector_and_independent_timer_time():
    from ot715.timers import Timers
    profile = OT715Profile()
    clock = VirtualClock(work_scale=profile.cpu_work_scale,
                         slice_divisor=profile.cpu_slice_divisor)
    timers = Timers()
    assert clock.next_budget(profile.quantum, 0) == 500
    assert clock.next_budget(profile.quantum, 0x10) == 3000
    before = timers.ticks
    # Reads must not consume either a CPU allowance or a peripheral tick.
    for _ in range(3):
        timers.read(Timers.TIMEBASE, 2)
    assert timers.ticks == before
    assert clock.advance_slice(profile.ticks_per_quantum) == 1
    timers.advance(1)
    assert timers.ticks == before + 1


def test_external_fresh_state_resumes_fractional_work_and_device_time(tmp_path):
    import os
    from ot715.machine import OT715Machine
    from phoneemu.savestates import export_context, load_state, save_state
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware:
        pytest.skip('OT715_FIRMWARE is not set')
    machine = OT715Machine(firmware, output_dir=tmp_path,
        profile=OT715Profile(cpu_work_scale='1/3', cpu_slice_divisor=4),
        audio_config=dict(playback=False, wav_dump=False))
    clone = None
    try:
        assert machine.run(7) == 'budget_exhausted'
        assert machine.virtual_clock.phase_remainder != 0
        before = machine.virtual_clock.snapshot()
        save_state(machine, tmp_path / 'fractional.ppst')
        clone = load_state(machine, tmp_path / 'fractional.ppst')
        assert clone.virtual_clock.snapshot() == before
        assert clone.time == machine.time and clone.quanta == machine.quanta
        assert clone.run(9) == machine.run(9) == 'budget_exhausted'
        assert clone.virtual_clock.snapshot() == machine.virtual_clock.snapshot()
        assert clone.time == machine.time and clone.timers.snapshot() == machine.timers.snapshot()
        assert export_context(clone.cpu.save(), clone.cpu) == export_context(machine.cpu.save(), machine.cpu)
        assert clone.read(0x03000000, 0x200000) == machine.read(0x03000000, 0x200000)
    finally:
        if clone is not None:
            state.dispose(clone)
        state.dispose(machine)


def test_external_default_does_not_retime_a_saved_legacy_work_policy(tmp_path):
    import os
    from ot715.machine import OT715Machine
    from phoneemu.savestates import load_state, save_state
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware:
        pytest.skip('OT715_FIRMWARE is not set')
    audio = dict(playback=False, wav_dump=False)
    legacy = OT715Machine(firmware, output_dir=tmp_path/'legacy',
                         profile=OT715Profile(cpu_work_scale=1), audio_config=audio)
    default = restored = None
    try:
        assert legacy.run(8) == 'budget_exhausted'
        path = tmp_path/'legacy.ppst'
        save_state(legacy, path)
        default = OT715Machine(firmware, output_dir=tmp_path/'default', audio_config=audio)
        with pytest.raises(ValueError, match='configuration'):
            load_state(default, path)
        assert default.time == default.quanta == default.cpu.reg(15) == 0
        restored = load_state(legacy, path)
        assert restored.virtual_clock.snapshot() == legacy.virtual_clock.snapshot()
        assert restored.time == legacy.time
        assert restored.run(8) == legacy.run(8) == 'budget_exhausted'
        assert restored.time == legacy.time
        assert restored.read(0x03000000, 0x200000) == legacy.read(0x03000000, 0x200000)
    finally:
        for machine in (restored, default, legacy):
            if machine is not None:
                state.dispose(machine)
