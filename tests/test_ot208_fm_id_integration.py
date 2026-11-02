"""Selected final ID guard uses real Machine routing and native scalar gates.

The native fragment declares an earlier completed legacy epoch through an
explicit test double and independent ordinary RAM. It starts after the native
mutex acquisition and stops before release; no whole-phone arrival is claimed.
"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import os

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208 import virtual_fm_id_no_ack as control
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.virtual_fm_no_ack import VirtualFMNoAck
from phoneemu.errors import Trap
from test_ot208_virtual_fm_id_no_ack import context, SP


def create_machine(*, selected=True):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
    profile = load_profile(active, overrides=['fm_serial_policy=' +
        ('virtual-no-ack' if selected else 'strict')])
    profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    events = []
    machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
        events.append((category, event, fields)))
    return machine, events


@pytest.mark.parametrize('selected', [False, True])
def test_constructor_selects_both_fm_owners_and_binds_real_legacy_gpio_history(selected):
    machine, events = create_machine(selected=selected)
    model, legacy = machine.virtual_fm_id_no_ack, machine.virtual_fm_no_ack
    assert (model is not None) is (legacy is not None) is selected
    assert machine.diagnostic('isolated constructor')['virtual_fm_id_no_ack'] == (
        model.snapshot() if selected else None)
    if selected:
        assert model.enabled and not model.sequence_pending
        assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_masks'] == 0
        assert model._legacy == legacy.trace_snapshot
        assert model._legacy()['admitted_reads'] == 0
        assert model._gpio() == machine.gpio.snapshot()
        machine.board.access(0x801200E4, 2, 'write', 0x2000)
        assert model._history() == list(machine.board.gpio_accesses)
        assert any(event == 'virtual_fm_id_no_ack_policy' for _, event, _ in events)
    else:
        assert not any(event == 'virtual_fm_id_no_ack_policy' for _, event, _ in events)
    with pytest.raises(Trap, match='Unknown GPIO read'):
        machine.gpio.read(control.ADDRESS, 2)
    assert not any(event == 'virtual_fm_id_no_ack_sample' for _, event, _ in events)


def test_unproved_real_machine_frame_stops_before_any_virtual_input():
    machine, _ = create_machine()
    c = context(machine.firmware.data)
    for n, value in enumerate(c['regs']):
        machine.cpu.set_reg(n, value)
    machine.cpu.branch(control.READ_PC | 1)
    with pytest.raises(Trap, match='MMIO or unmapped memory|current native task is not MMI'):
        machine.board.read_value(control.ADDRESS, 2)
    assert machine.virtual_fm_id_no_ack.snapshot()['admitted_reads'] == 0
    assert machine._active_opaque_control is None


@pytest.fixture
def native_fragment(monkeypatch):
    def create(*, legacy_change=None, stop_pc=0x08190834):
        # Explicit test double for an earlier epoch. The constructor still
        # binds this particular legacy instance's compact snapshot method.
        legacy = dict(enabled=True, firmware_sha256=control.UNLOCKED_SHA256, sequence_pending=False,
            admitted_reads=2625, completed_masks=2625, fully_sampled_commands=375,
            native_command_limit=375, startup_rmw_probes_enabled=True,
            remaining_startup_probes_enabled=True, physical_known_mask=0)
        if legacy_change:
            legacy.update(legacy_change)
        monkeypatch.setattr(VirtualFMNoAck, 'trace_snapshot', lambda self: deepcopy(legacy))
        machine, events = create_machine()
        c = context(machine.firmware.data)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent native generic FM-ID frame')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'independent generic FM-ID SRAM')
        machine.write(0, bytes(c['low']))
        machine.write(0x40000000, bytes(c['sram']))
        # This initial output/direction/mux state is isolated prior MCU state;
        # every guarded address waveform below is produced by real CPU stores.
        machine.gpio.registers.update(c['gpio']['registers'])
        for n, value in {4: 0, 5: SP + 0x6C, 6: 0x20, 7: 0x21, 10: control.STACK,
                11: control.STACK + control.STACK_SIZE - 4,
                13: SP + 0x40, 14: 0x08122E1B}.items():
            machine.cpu.set_reg(n, value)
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
        machine.cpu.branch(0x081907FF)
        arms, paths = [], []
        arm = machine.arm_opaque_control_sequence
        def record_arm(owner):
            arms.append(owner)
            arm(owner)
        monkeypatch.setattr(machine, 'arm_opaque_control_sequence', record_arm)
        def stop(uc, pc, width, user):
            paths.append(pc)
            assert pc != 0x081AAA8C, 'address NACK must never receive a tuner byte'
            if pc == stop_pc:
                machine.pending = ('stop', 'isolated_generic_fm_id_fragment')
                uc.emu_stop()
        hook = machine.uc.hook_add(UC_HOOK_CODE, stop)
        return dict(machine=machine, events=events, legacy=legacy,
            arms=arms, paths=paths, hook=hook)
    return create


def run_fragment(c):
    try:
        return c['machine'].run(1, quantum=50000)
    finally:
        c['machine'].uc.hook_del(c['hook'])


def test_native_six_attempt_loop_uses_machine_history_gates_and_no_tuner_data(native_fragment):
    c = native_fragment()
    assert run_fragment(c) == 'isolated_generic_fm_id_fragment'
    machine, model = c['machine'], c['machine'].virtual_fm_id_no_ack
    state = model.snapshot()
    assert state['admitted_reads'] == state['completed_masks'] == 6
    assert c['arms'] == [model] * 6 and not model.sequence_pending
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert len(state['records']) == 6
    assert c['paths'].count(0x08190808) == c['paths'].count(0x08100D90) == 6
    assert machine.read(SP + 0x6C, 1) == b'\0'
    assert machine.gpio.inputs == {0x80120100: 0, 0x80120110: 0}
    assert model._legacy() == c['legacy']
    assert all(record['gpio_write_counter_origin'] == 'from-construction' for record in state['records'])
    epochs = [record['actual_gpio_write_epoch'] for record in state['records']]
    assert all(after >= before + len(control.ADDRESS_WRITE_TAIL) for before, after in zip(epochs, epochs[1:]))
    assert sum(event == 'virtual_fm_id_no_ack_sample' for _, event, _ in c['events']) == 6
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data
    with pytest.raises(Trap, match='Unknown GPIO read'):
        machine.gpio.read(control.ADDRESS, 2)


@pytest.mark.parametrize('legacy_change', [dict(completed_masks=2624),
    dict(fully_sampled_commands=374), dict(sequence_pending=True)])
def test_incomplete_legacy_epoch_stops_actual_native_probe_before_input(native_fragment, legacy_change):
    c = native_fragment(legacy_change=legacy_change)
    with pytest.raises(Trap, match='complete 375-command'):
        run_fragment(c)
    model = c['machine'].virtual_fm_id_no_ack
    assert model.snapshot()['admitted_reads'] == 0 and not model.sequence_pending
    assert c['arms'] == [] and c['machine'].read(SP + 0x6C, 1) == b'\0'


def test_pending_id_extraction_rejects_other_device_store_before_mutation(native_fragment):
    c = native_fragment(stop_pc=control.PATH[0])
    assert run_fragment(c) == 'isolated_generic_fm_id_fragment'
    machine, model = c['machine'], c['machine'].virtual_fm_id_no_ack
    assert model.sequence_pending and machine._active_opaque_control is model
    calls = []
    # Explicit accepting-device double verifies that the existing write
    # preflight rejects before any other owner can mutate its state.
    machine.board.slow_clock = SimpleNamespace(write_override=lambda *a, **k: calls.append(a) or True)
    with pytest.raises(Trap, match='no device write'):
        machine.board.write(0x80200220, 2, 0)
    assert calls == [] and model.snapshot()['completed_masks'] == 0
