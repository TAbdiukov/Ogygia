"""Machine routing retains native off-chip timing parameters, without enables."""
from dataclasses import replace
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.tdma_clock import BASE, OFFCHIP_POSITION_OFFSETS
from phoneemu.errors import Trap


@pytest.fixture
def machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    profile = load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')
    profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    return OT208Machine(path, profile)


def test_all_new_position_ports_route_exact_native_halfwords_and_preserve_unknown_reads(machine):
    before = machine.tdma_clock.snapshot()
    machine.board.write(BASE + 0x174, 2, 256)
    for offset in OFFCHIP_POSITION_OFFSETS:
        machine.board.write(BASE + offset, 2, 0xFF1E)
        row = machine.tdma_clock.snapshot()['offchip_event_programming'][BASE + offset]
        assert row == dict(raw_halfword=0xFF1E, register_bias=256, programmed_position=30)
        with pytest.raises(Trap):
            machine.board.read(BASE + offset, 2)
    after = machine.tdma_clock.snapshot()
    assert after['counter'] == before['counter']
    assert machine.instruction_clock() == machine.device_clock() == 0
    assert machine.interrupts.asserted == 0


@pytest.mark.parametrize('width', [1, 4])
def test_wrong_width_cannot_reach_position_capture(machine, width):
    with pytest.raises(Trap):
        machine.board.write(BASE + 0xB0, width, 0)
    assert machine.tdma_clock.snapshot()['offchip_event_programming'] == {}


@pytest.mark.parametrize('offset', [0x158, 0x15C, 0x160, 0x164, 0x168])
def test_new_parameter_ports_do_not_relax_offchip_activation(machine, offset):
    with pytest.raises(Trap, match='event enable is unsupported'):
        machine.board.write(BASE + offset, 2, 1)
    assert machine.instruction_clock() == 0
