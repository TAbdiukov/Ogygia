"""Original tag17 boolean consumers choose their bounded native zero paths."""
import struct

import pytest
from unicorn import UC_HOOK_MEM_WRITE

from ot715.factory_resources import BOARD_INIT_PC, BOARD_OPTION_FIELDS
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion

from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def board(abi):
    handle = open_tag(abi, 0x17)
    assert handle == 0
    # Original wrapper21880 loads bootstrap's tag17 handle at03084656.
    assert abi.read(0x03084656, 2) == bytes(2)
    abi.memory.map(MemoryRegion(0x06008000, 0x1000, 'fixture passive port storage', 'rw', 0))
    writes = []

    def observe_write(uc, access, address, size, value, data):
        writes.append((address, size, value))

    hook = abi.uc.hook_add(UC_HOOK_MEM_WRITE, observe_write,
                           begin=0x06008000, end=0x06008FFF)
    abi.board_writes = writes
    try:
        yield abi
    finally:
        abi.uc.hook_del(hook)


def assert_nor_unchanged(machine):
    assert_virtual_nor_views(machine)


@pytest.mark.parametrize('index', BOARD_OPTION_FIELDS)
def test_external_board_option_native_getter_and_length_are_one_byte(board, index):
    identifier = 0x1700 + index
    assert board.call(0x03C215BC, 0, identifier, 0x00100084) == 0
    pointer = board.u32(0x00100084)
    assert board.call(0x03C21620, 0, identifier, 0x00100088) == 0
    assert board.u32(0x00100088) == 1
    assert board.read(pointer, 1) == b'\0'
    assert board.call(0x03C21880, identifier) == pointer
    assert_nor_unchanged(board)


def test_external_170d_original_zero_branch_writes_alternative_control(board):
    # Execute the original initializer slice through its real getter and
    # conditional. Stop before the next unrelated device-gating call; no
    # firmware function or MMIO completion is stubbed for this slice.
    def reached_boundary(uc, address, size, data):
        board.pending = ('stop', 'first_option_complete')
        uc.emu_stop()

    hook = board._code_hook(reached_boundary, 0x03C02864)
    try:
        board.cpu.set_reg(13, 0x00100FD8)
        board.cpu.set_reg(4, 0)
        board.cpu.set_reg(5, 0x8003)
        board.cpu.branch(0x03C02839)
        assert board.run(1, quantum=10000) == 'first_option_complete'
    finally:
        board.uc.hook_del(hook)
    assert board.board_writes == [(0x06008034, 2, 3)]
    assert board.factory_fallback.read_ids['0x170d'] == 1
    assert_nor_unchanged(board)


def test_external_170e_original_zero_branch_retains_optional_bit_and_finishes(board):
    # Reconstruct only this initializer's saved-register frame and known
    # locals, then execute its second getter through the original POP return.
    # 06000004 is intentionally unmapped: taking the nonzero OR0100 path
    # would fail rather than receive an invented control register value.
    board.cpu.set_reg(13, 0x00100FD8)
    board.write(0x00100FD8, struct.pack('<6I', 0, 0, 0, 0, 0, 0x00100001))
    for register, value in ((4, 0), (5, 0x8003), (6, 0x06008020), (7, 3)):
        board.cpu.set_reg(register, value)
    board.write(0x0307EB80, b'\xff\xff')
    board.cpu.branch(0x03C0286D)
    assert board.run(1, quantum=10000) == 'returned'
    assert board.cpu.reg(13) == 0x00100FF0
    assert board.board_writes == [(0x060080AC, 2, 0x8003), (0x06008028, 2, 3)]
    assert board.read(0x0307EB80, 2) == bytes(2)
    assert board.factory_fallback.read_ids['0x170e'] == 1
    assert_nor_unchanged(board)


@pytest.mark.parametrize('mutation', ['payload', 'indices', 'native-code', 'literal'])
@pytest.mark.parametrize('entry', [0x03C215BC, 0x03C21620])
def test_external_board_option_guards_reject_changed_record_or_consumers(board, mutation, entry):
    assert board.call(0x03C215BC, 0, 0x170D, 0x00100084) == 0
    record = next(record for record in board.factory_fallback.records if record['tag'] == 0x17)
    address = {'payload': board.u32(0x00100084), 'indices': record['index_table'] + 0x1A,
               'native-code': BOARD_INIT_PC, 'literal': 0x03C02B4C}[mutation]
    board.write(address, bytes((board.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='synthetic board option'):
        board.call(entry, 0, 0x170D, 0x00100088)


def test_external_unprovided_tag17_fields_still_trap(board):
    with pytest.raises(Trap, match='no typed value for resource 0x170b'):
        board.call(0x03C215BC, 0, 0x170B, 0x00100084)
