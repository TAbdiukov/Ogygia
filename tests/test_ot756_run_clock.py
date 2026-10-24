"""Virtual run allowances; short native reset work is not a boot claim."""
from dataclasses import replace
import os
from pathlib import Path

import pytest

from ot756.firmware import load_ot756
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.state import dispose
from phoneemu.savestates import load_state, save_state


@pytest.fixture
def machine(tmp_path):
    filename = os.environ.get('OT756_FIRMWARE')
    if filename is None:
        pytest.skip('Set OT756_FIRMWARE to the supported external OT756 image')
    path = Path(filename)
    assert path.is_file(), 'OT756_FIRMWARE must name an existing image'
    load_ot756(path)
    owner = OT756Machine(path, replace(OT756Profile(), counter_ticks_per_opportunity=32),
                         output=tmp_path, fresh=True, read_only=True)
    try:
        yield owner
    finally:
        dispose(owner)


def clocks(machine):
    board = machine.board
    return (board.timers.elapsed_ticks, machine.flash.elapsed_ticks,
            board.serial.elapsed_ticks, board.power.elapsed_ticks,
            board.startup_sample.elapsed_ticks, board.uart.last_ticks,
            board.card_channel_transport.last_ticks)


@pytest.mark.parametrize('ticks', [1, 1024, 65535])
def test_native_work_advances_all_device_clocks_with_invocation_only_allowance(machine, ticks):
    profile = machine.profile
    assert machine.run(1, quantum=1, device_ticks=ticks) == 'budget_exhausted'
    assert clocks(machine) == (ticks,) * 7
    assert machine.board.timers.epochs == machine.quanta == 1
    assert machine.requested_instructions == machine.instruction_entries == 1
    assert machine.profile is profile
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert clocks(machine) == (ticks + 32,) * 7
    assert machine.board.timers.epochs == machine.quanta == 2
    assert not machine.flash.path.exists()


@pytest.mark.parametrize('ticks', [True, False, 0, -1, 65536, 1.0, '1024'])
def test_invalid_time_allowance_fails_before_cpu_or_devices_change(machine, ticks):
    cpu = machine.cpu.snapshot()
    before = (machine.quanta, machine.instruction_entries, machine.requested_instructions,
              clocks(machine), machine.board.timers.epochs)
    with pytest.raises(ValueError, match='device_ticks'):
        machine.run(1, quantum=1, device_ticks=ticks)
    assert machine.cpu.snapshot() == cpu
    assert (machine.quanta, machine.instruction_entries, machine.requested_instructions,
            clocks(machine), machine.board.timers.epochs) == before
    assert not machine.flash.path.exists()


def test_state_restores_actual_device_time_and_resumes_profile_default(machine, tmp_path):
    machine.run(1, quantum=1, device_ticks=1024)
    archive = tmp_path / 'accelerated.ppst'
    save_state(machine, archive)
    restored = load_state(machine, archive)
    try:
        assert restored.profile == machine.profile
        assert restored.cpu.snapshot() == machine.cpu.snapshot()
        assert clocks(restored) == clocks(machine) == (1024,) * 7
        assert restored.run(1, quantum=1) == 'budget_exhausted'
        assert clocks(restored) == (1056,) * 7
        assert restored.board.timers.epochs == 2
        assert clocks(machine) == (1024,) * 7
    finally:
        dispose(restored)
