"""Installed native13 confinement from a genuine pre-read full archive."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_voice_analog_nonzero_read import PATH
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def completed(tmp_path_factory):
    fw, run = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_VOICE_ANALOG_NONZERO_RUN')
    if not fw or not run:
        pytest.skip('external firmware and genuine native13 pre-read archive required')
    run = Path(run)
    seed = run/'pre-voice-analog-read.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '24ceef296295fac16e1a7a6ff221d0950fb453ac30dff606cf6149556a1a1d65'
    profile = OT208Profile(**json.loads((run/'pre-voice-analog-read-diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(fw, profile), seed)
    source = deepcopy(machine.voice_analog_nonzero_source_snapshot())
    memory = machine.diagnostic_memory_read(0, 0x100000) + machine.diagnostic_memory_read(0x40000000, 0xA000)
    irq = deepcopy(machine.interrupts.snapshot())
    contacts = deepcopy(machine.keypad.snapshot())
    clocks = machine.instruction_clock(), machine.device_clock()

    def boundary(uc, pc, width, user):
        if machine.pending is None and machine.opaque_voice_analog_nonzero_read._completed:
            machine.pending = ('stop', 'native13_confinement_gate')
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=PATH[-1], end=PATH[-1])
    try:
        assert machine.run(1, quantum=32) == 'native13_confinement_gate'
    finally:
        machine.uc.hook_del(hook)
    owner = machine.opaque_voice_analog_nonzero_read
    assert owner._issued and owner._completed and not owner.sequence_pending
    assert machine.cpu.reg(15) == PATH[-1] and machine.cpu.reg(1) == 2
    assert machine.cpu.cpsr == 0x20000033
    # The final conditional branch is at the observed gate, before it executes.
    assert (machine.instruction_clock(), machine.device_clock()) == (clocks[0]+8, clocks[1]+8)
    assert memory == machine.diagnostic_memory_read(0, 0x100000) + machine.diagnostic_memory_read(0x40000000, 0xA000)
    assert machine.voice_analog_nonzero_source_snapshot() == source
    assert machine.interrupts.snapshot() == irq and machine.keypad.snapshot() == contacts
    path = tmp_path_factory.mktemp('native13')/'closed.ppst'
    save_state(machine, path)
    return machine, path, fw, profile


def test_actual_installed_nine_instructions_then_normal_full_graph_restore(completed):
    machine, path, firmware, profile = completed
    clone = load_state(OT208Machine(firmware, profile), path)
    assert compare(machine, clone)['equal']
    owner = clone.opaque_voice_analog_nonzero_read
    owner.validate_state()
    assert owner.snapshot()['known_mask'] == 0x1F
    assert owner.snapshot()['unknown_mask'] == 0xFFE0
    assert owner._receipt['cycle_serial'] == 13
    assert clone.analog_audio_power_request.backing[0x80500208] == 0x13
    row12 = next(row for row in clone.audio_runtime_epochs.epochs if row.serial == 12)
    assert row12.shutdown._low2_done is False


def test_unrelated_known_config_read_does_not_dispatch_native13_owner(completed):
    machine, _, _, _ = completed
    owner = machine.opaque_voice_analog_nonzero_read
    old = owner.read_override
    try:
        owner.read_override = lambda *a, **k: pytest.fail('unrelated port dispatched native13 proof')
        assert machine.board.read_value(0x80400024, 2) == 0x93C
    finally:
        del owner.read_override
    assert owner.read_override == old


@pytest.mark.parametrize('kind', ['source', 'gate', 'receipt'])
def test_creator_rejects_dropped_closed_native_proof(completed, tmp_path, kind):
    machine, _, _, _ = completed
    owner = machine.opaque_voice_analog_nonzero_read
    old = owner._receipt, owner._last_pc, owner._completed
    try:
        if kind == 'source':
            owner._receipt = dict(owner._receipt, stop_request_sha256='0'*64)
        elif kind == 'gate':
            owner._last_pc -= 2
        else:
            owner._completed = False
        with pytest.raises(ValueError):
            save_state(machine, tmp_path/(kind+'.ppst'))
    finally:
        owner._receipt, owner._last_pc, owner._completed = old
    owner.validate_state()
