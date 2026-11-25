"""Replay held End from native TEST SIM standby through durable power-off."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.persistence import OT208PersistentStorage
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state


def test_test_sim_standby_shuts_down_and_reopens_persisted_storage(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    state = os.environ.get('OT208_SIM_SHUTDOWN_STANDBY_STATE')
    if not firmware or not state:
        pytest.skip('external firmware and the native TEST SIM standby save state are required')
    state = Path(state)
    assert sha256(state.read_bytes()).hexdigest() == 'c96ac22745da5959352610cadcd537688a3c7aff03ed7c327c6903bb0bdf155e'
    profile = OT208Profile(**json.loads(state.with_name('diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), state)
    assert machine.virtual_sim_card.snapshot()['powered']
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 139
    row = machine.audio_runtime_epochs.active
    assert len(machine.audio_runtime_epochs.epochs) == 1
    assert row.stop._pre is None and row.tone._request is None
    machine.profile = replace(profile, audio_cycle_policy='virtual-request-cycles',
        shutdown_policy='virtual-commanded-off', shutdown_audio_start_policy='virtual-feeling-off-start',
        shutdown_wt_stop_policy='virtual-feeling-off-stop', shutdown_final_policy='virtual-resource99-final-off')
    machine.audio_runtime_epochs.enabled = row.stop.enabled = row.tone.enabled = True
    machine.install_commanded_shutdown_policy()

    end_contact = 6
    machine.set_contact(end_contact, True)
    for _ in range(8000):
        result = machine.run(1, quantum=8192)
        if end_contact in machine.keypad.pressed and machine.diagnostic_memory_read(0x96A3D, 1) == b'\1':
            machine.set_contact(end_contact, False)
        if result == 'POWER_OFF':
            break
    assert result == 'POWER_OFF' and machine.powered_off, (
        f'{result} at PC {machine.cpu.reg(15):08x}, device tick {machine.device_clock()}'
    )
    assert not machine.keypad.pressed
    stop = machine.virtual_shutdown_wt_stop.snapshot()
    assert stop['resource_id'] == 0x99 and stop['cycle_serial'] == 5
    assert stop['request']['address'] == 0x127D9
    assert stop['am_cursor_before'] == 9 and stop['native_shutdown_dequeue']['cursor'] == 10
    assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
    assert stop['native_state2_observed']
    sim = machine.virtual_sim_card.snapshot()
    assert not sim['powered'] and not sim['irq_asserted'] and sim['pending_kind'] is None
    assert sim['t0_commands'] == 139 and sim['deactivations'] == 2
    request = sim['phone_shutdown']
    assert (request['address'], request['width'], request['value'], request['pc']) == (0x80140000, 2, 0, 0x080F6A4A)
    assert request['device_tick'] <= request['flush_tick'] < request['deadline'] <= request['published_tick']
    assert any(access['address'] == 0x80140014 and access['value'] == 0x40 and access['operation'] == 'read'
               for access in sim['recent'])
    lifecycle = machine.native_shutdown_lifecycle.snapshot()
    assert len(lifecycle['calls']) == 7
    commands = lifecycle['accepted_rtc_commands']
    assert len(commands) == 2
    assert (commands[-1]['address'], commands[-1]['width'], commands[-1]['value']) == (0x80210000, 2, 0x4308)

    archive = tmp_path / 'off.ppst'
    save_state(machine, archive)
    restored = load_state(OT208Machine(firmware, machine.profile), archive)
    clocks = restored.instruction_clock(), restored.device_clock()
    assert restored.run(2, quantum=1000) == 'POWER_OFF'
    assert (restored.instruction_clock(), restored.device_clock()) == clocks
    assert restored.native_shutdown_lifecycle.snapshot() == lifecycle
    assert restored.virtual_sim_card.snapshot() == sim

    storage = tmp_path / 'persistent.json'
    sink = OT208PersistentStorage(machine.firmware.data, storage, protected_inputs=(state,), firmware_root=firmware)
    assert sink.flush(machine)
    assert not sink.last_flush_deferred and not sink.flush(machine)
    cold = OT208Machine(firmware, machine.profile)
    source = OT208PersistentStorage(cold.firmware.data, storage, firmware_root=firmware)
    assert source.restore(cold)
    assert not cold.powered_off and cold.instruction_clock() == 0
    assert cold.flash_bus.baseline == machine.flash_bus.baseline
    assert cold.security.nvram_codec._registry == machine.security.nvram_codec._registry
