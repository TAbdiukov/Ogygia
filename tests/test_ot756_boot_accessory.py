"""Virtual boot-cable input contracts; no live guest RAM or driver injection."""
from copy import deepcopy
from dataclasses import replace

import pytest

from ot756.profile import OT756Profile, load_profile
from phoneemu.errors import Trap
from test_ot756_clock_control import clock_board  # noqa:F401


@pytest.mark.parametrize('value', ('diagnostic-uart0', 'diagnostic-uart1'))
def test_explicit_input_survives_profile_snapshot_and_load(value, tmp_path):
    import json
    profile = OT756Profile(virtual_boot_accessory=value)
    assert profile.snapshot()['virtual_boot_accessory'] == value
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps(profile.snapshot()), encoding='utf-8')
    assert load_profile(path) == profile
    assert 'virtual_boot_accessory' not in OT756Profile().snapshot()


@pytest.mark.parametrize('value', (False, True, 0, 1, [], {}, '', 'uart0', 'diagnostic-uart2'))
def test_unknown_or_mistyped_boot_cables_reject(value):
    with pytest.raises(ValueError, match='virtual_boot_accessory'):
        OT756Profile(virtual_boot_accessory=value)


@pytest.mark.parametrize('accessory,selector', (('diagnostic-uart0', 0x10), ('diagnostic-uart1', 0x18)))
@pytest.mark.parametrize('latch', (0, 8, 0x10))
def test_external_levels_do_not_create_driver_clock_irq_or_stored_state(clock_board, accessory, selector, latch):
    board = clock_board
    machine = board.machine
    machine.profile = OT756Profile(startup_latch=latch, virtual_boot_accessory=accessory)
    machine.read = lambda *_: pytest.fail('External input must not inspect guest memory')
    before = deepcopy(board.configuration), board.requested_clock_mask, board.interrupts.snapshot(), board.timers.elapsed_ticks
    uart_before = deepcopy(board.uart.ports)
    assert board.read(0x0600080C, 2) == latch | 0x1000
    assert board.read(0x0600080C, 4) == latch | 0x1000
    assert board.read(0x060080D4, 2) == selector
    assert board.read(0x060080B4, 2) == 0x8000
    assert (board.configuration, board.requested_clock_mask, board.interrupts.snapshot(), board.timers.elapsed_ticks) == before
    assert board.uart.ports == uart_before


def test_native_control_writes_remain_owned_separately_from_external_level(clock_board):
    board = clock_board
    board.machine.profile = OT756Profile(virtual_boot_accessory='diagnostic-uart0')
    for value in (0, 1, 2, 3, 0x1234):
        board.write(0x060080B4, 2, value)
        assert board.configuration[0x060080B4] == value
        assert board.read(0x060080B4, 2) == value | 0x8000
    with pytest.raises(Trap):
        board.write(0x060080D4, 2, 0x38)
    assert 0x060080D4 not in board.configuration
    board.machine.profile = replace(board.machine.profile, virtual_boot_accessory=None)
    assert board.read(0x060080B4, 2) == 0x1234
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        board.read(0x060080D4, 2)


@pytest.mark.parametrize('address', (0x060080D4, 0x060080B4))
@pytest.mark.parametrize('width', (1, 4))
def test_strap_inputs_require_native_halfword_access(clock_board, address, width):
    board = clock_board
    board.machine.profile = OT756Profile(virtual_boot_accessory='diagnostic-uart0')
    with pytest.raises(Trap, match='configuration storage'):
        board.read(address, width)


def test_default_profile_and_board_inputs_retain_previous_behavior(clock_board):
    board = clock_board
    board.machine.profile = OT756Profile(startup_latch=0x10)
    assert board.read(0x0600080C, 2) == 0x10
    assert board.read(0x060080B4, 2) == 0
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        board.read(0x060080D4, 2)
