"""OT-311 save states restore CPU, RAM, HLE tasks and continue native boot."""
from hashlib import sha256
import os
from pathlib import Path

import pytest

from ot311.machine import OT311Machine
from phoneemu.savestates import export_context, load_state, save_state


def _firmware():
    for variable in ('OT311_FIRMWARE', 'OT311_ARCHIVE'):
        value = os.environ.get(variable)
        if value:
            return Path(value)
    pytest.skip('Set OT311_FIRMWARE or OT311_ARCHIVE to the external OT-311 image')


def _guest(machine):
    return dict(
        cpu=export_context(machine.cpu.save(), machine.cpu),
        ram=sha256(machine.read(0x03000000, 0x100000)).hexdigest(),
        low=sha256(machine.read(0, 0x1000)).hexdigest(),
        quanta=machine.quanta,
        remaps=machine.remaps,
        warm_restarts=machine.warm_restarts,
        hle_calls=machine.hle.calls,
        tasks=len(machine.hle.tasks),
        current_task=machine.hle.current_task,
        blocked=dict(machine.hle.blocked),
        queues={ident: len(pending) for ident, pending in machine.hle.queues.items()},
        lcd_tx=machine.devices.lcd_tx,
        nor_programs=machine.nor.programs,
    )


def test_saved_bootstrap_resumes_the_same_native_progress(tmp_path):
    firmware = _firmware()
    machine = OT311Machine(firmware, trace=None)
    clone = None
    continued = None
    try:
        machine.run(80)
        assert machine.remaps == 1
        assert machine.hle.calls > 0
        before = _guest(machine)
        path = tmp_path / 'bootstrap.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        assert _guest(clone) == before
        machine.run(20)
        clone.run(20)
        assert _guest(clone) == _guest(machine)
        continued = OT311Machine(firmware, trace=None)
        save_state(clone, tmp_path / 'continued.ppst')
        resumed = load_state(continued, tmp_path / 'continued.ppst')
        try:
            assert _guest(resumed) == _guest(clone)
        finally:
            resumed.cpu.uc = None
    finally:
        machine.cpu.uc = None
        if clone is not None:
            clone.cpu.uc = None
        if continued is not None:
            continued.cpu.uc = None


def test_incompatible_profile_cannot_replace_a_running_phone(tmp_path):
    firmware = _firmware()
    machine = OT311Machine(firmware, trace=None)
    other = None
    try:
        machine.run(40)
        path = tmp_path / 'strict.ppst'
        save_state(machine, path)
        from ot311.profile import OT311Profile
        other = OT311Machine(firmware, trace=None, profile=OT311Profile(high_window_hle=False))
        before = _guest(other)
        with pytest.raises(ValueError, match='different device, firmware'):
            load_state(other, path)
        assert _guest(other) == before
    finally:
        machine.cpu.uc = None
        if other is not None:
            other.cpu.uc = None
