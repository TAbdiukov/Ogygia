"""Bounded native request storage supplies no interrupt or sleep completion."""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.board import WRITE_ONLY_REQUEST_VALUES
from phoneemu.errors import Trap
from test_ot756_clock_control import clock_board  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401

ADDRESS = 0x060028DC
MODE_REQUEST = 0x06003000


def protected(board):
    return (deepcopy(board.interrupts.snapshot()), board.timers.elapsed_ticks,
            board.timers.epochs, board.requested_clock_mask,
            deepcopy(board.power.summary()), board.machine.context())


@pytest.mark.parametrize('address,value', ((ADDRESS, 0), (ADDRESS, 3),
                                         (MODE_REQUEST, 0), (MODE_REQUEST, 1)))
def test_request_is_idempotent_storage_with_a_pending_real_irq(clock_board, address, value):
    board = clock_board
    board.interrupts.register_source(2, 'controlled-keypad')
    board.interrupts.write(0x06002890, 2, 4)
    board.interrupts.set_source(2, True, owner='controlled-keypad')
    before = protected(board)
    assert board.interrupts.eligible_irq(0x13)
    assert address not in board.configuration
    for request in (*sorted(WRITE_ONLY_REQUEST_VALUES[address]), value, value):
        board.write(address, 2, request)
        assert board.configuration[address] == request
        assert protected(board) == before
        assert board.interrupts.eligible_irq(0x13)
    board.validate_state()


@pytest.mark.parametrize('address,width,value', (
    (ADDRESS, 1, 3), (ADDRESS, 4, 3), (ADDRESS, 2, True),
    (ADDRESS, 2, -1), (ADDRESS, 2, 0x10003),
    (ADDRESS, 2, 1), (ADDRESS, 2, 2), (ADDRESS, 2, 0xFFFF),
    (ADDRESS - 2, 2, 3), (ADDRESS + 2, 2, 3),
    (MODE_REQUEST, 2, 3), (MODE_REQUEST, 2, 2),
    (MODE_REQUEST, 1, 1), (MODE_REQUEST + 2, 2, 1)))
def test_unknown_width_value_or_neighbor_does_not_change_causal_state(
        clock_board, address, width, value):
    board = clock_board
    before = protected(board), deepcopy(board.configuration)
    with pytest.raises(Trap):
        board.write(address, width, value)
    assert (protected(board), board.configuration) == before


@pytest.mark.parametrize('address,value', ((ADDRESS, 0), (ADDRESS, 3),
                                         (MODE_REQUEST, 0), (MODE_REQUEST, 1)))
def test_request_has_no_invented_readback(clock_board, address, value):
    clock_board.write(address, 2, value)
    before = protected(clock_board), deepcopy(clock_board.configuration)
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        clock_board.read(address, 2)
    assert (protected(clock_board), clock_board.configuration) == before


@pytest.mark.parametrize('conflict', ('pending', 'foreign', 'fragmented', 'image'))
def test_request_retains_image_and_exact_architectural_lease_guards(clock_board, conflict):
    board = clock_board
    machine = board.machine
    if conflict == 'pending':
        machine.pending = ('controlled', 'pending')
    elif conflict == 'foreign':
        machine.device_transaction = (board.timers, ADDRESS, ADDRESS + 2)
    elif conflict == 'fragmented':
        machine.device_transaction = (board, ADDRESS, ADDRESS + 4)
    else:
        machine.firmware.sha256 = '0' * 64
    before = protected(board), deepcopy(board.configuration)
    with pytest.raises(Trap, match='configuration storage'):
        board.write(ADDRESS, 2, 3)
    assert (protected(board), board.configuration) == before


@pytest.mark.parametrize('value', (0, 3))
def test_exact_store_lease_and_direct_endpoint_leave_native_cpu_untouched(controlled_library, value):
    machine = controlled_library
    machine.device_transaction = (machine.board, ADDRESS, ADDRESS + 2)
    before = architectural_state(machine), protected(machine.board)
    machine.board.write(ADDRESS, 2, value)
    assert (architectural_state(machine), protected(machine.board)) == before
    assert machine.device_transaction == (machine.board, ADDRESS, ADDRESS + 2)
    assert machine.board.configuration[ADDRESS] == value


@pytest.mark.parametrize('start,end,count,value,registers', (
    (0x03B426D8, 0x03B426DE, 3, 3, {}),
    (0x03B426F8, 0x03B426FC, 2, 0, {5: 0x060028C0}),
    (0x03B427E0, 0x03B427E6, 3, 3, {4: 3}),
    (0x03B42418, 0x03B4241E, 3, 0, {}),
    (0x03B42742, 0x03B42748, 3, 1, {}),
    (0x03B42808, 0x03B4280C, 2, 1, {5: 1})))
def test_original_thumb_literals_and_stores_retire_without_charging_time(
        controlled_library, start, end, count, value, registers):
    """Controlled original fragments, not reset, task, or shutdown acceptance."""
    machine = controlled_library
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.cpu.set_reg(13, 0x2A34)
    for register, content in registers.items():
        machine.cpu.set_reg(register, content)
    machine.cpu.branch(start | 1)
    before = (deepcopy(machine.board.interrupts.snapshot()),
              machine.board.timers.elapsed_ticks, machine.board.timers.epochs,
              machine.board.power.summary(), machine.read(0x2A00, 0x80))
    machine.uc.emu_start(start | 1, end, count=count)
    assert machine.cpu.reg(15) == end
    address = MODE_REQUEST if start in (0x03B42418, 0x03B42742, 0x03B42808) else ADDRESS
    assert machine.board.configuration[address] == value
    assert (machine.board.interrupts.snapshot(), machine.board.timers.elapsed_ticks,
            machine.board.timers.epochs, machine.board.power.summary(),
            machine.read(0x2A00, 0x80)) == before
    assert WRITE_ONLY_REQUEST_VALUES == {ADDRESS: frozenset((0, 3)),
                                         MODE_REQUEST: frozenset((0, 1))}
