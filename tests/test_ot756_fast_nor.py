"""Fast NOR changes ready visibility at an actual copied FT17 status read."""

import pytest

from ot756.flash import BASE, ERASE_TICKS, PROGRAM_TICKS, NorFlash
from ot756.flash_execute import FAST_NOR_POLL
from ot756.nor_byte_tail import COPY_BASE
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_flash_execute import TARGET, enter
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_nor_poll_yield import busy
from test_ot756_rom_library import controlled_library  # noqa: F401


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('address', [BASE + 0x1000, TARGET], ids=['volume', 'protected'])
def test_idle_array_read_returns_in_one_native_instruction_without_nor_ticks(
        controlled_library, enabled, address):
    machine = controlled_library
    machine.set_fast_nor(enabled)
    before = machine.flash.snapshot()
    enter(machine, b'\x0A\x88', ((1, address),))
    machine.cpu.run(1)
    offset = address - BASE
    assert machine.cpu.reg(2) == int.from_bytes(machine.firmware.data[offset:offset + 2], 'little')
    assert machine.flash.snapshot() == before


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize(('mode', 'committed_value', 'stock_ticks'), [
    (1, 0x83D1, PROGRAM_TICKS),
    (0, 0xFFFF, ERASE_TICKS),
])
def test_copied_writer_reads_stock_or_fast_status_without_advancing_time(
        controlled_library, enabled, mode, committed_value, stock_ticks):
    machine = busy(controlled_library, mode=mode, factory=False)
    flash = machine.flash
    operation = dict(flash.pending)
    elapsed = flash.elapsed_ticks
    completed = flash.completed_operations
    machine.set_fast_nor(True)
    machine.set_fast_nor(enabled)
    assert flash.elapsed_ticks == elapsed and flash.pending == operation
    machine.cpu.branch(FAST_NOR_POLL | 1)
    machine.cpu.run(1)
    assert flash.elapsed_ticks == elapsed
    if enabled:
        assert flash.pending is None and machine.cpu.reg(0) == 0x80
        assert flash.completed_operations == completed + 1
        cold = NorFlash(machine.firmware.data, flash.path, read_only=True)
        assert cold.read(operation['address'], 2) == committed_value
    else:
        assert flash.pending == operation and machine.cpu.reg(0) == 0
        assert flash.completed_operations == completed
        assert operation['remaining'] == stock_ticks


def test_fast_nor_ignores_a_poll_from_a_changed_writer(controlled_library):
    machine = busy(controlled_library, factory=False)
    machine.set_fast_nor(True)
    original = dict(machine.flash.pending)
    machine.memory.write_code(COPY_BASE, b'\0\0')
    machine.cpu.branch(FAST_NOR_POLL | 1)
    machine.cpu.run(1)
    assert machine.flash.pending == original and machine.cpu.reg(0) == 0


def test_fast_nor_preserves_pending_request_after_durable_commit_failure(
        controlled_library, monkeypatch):
    machine = busy(controlled_library, factory=False)
    machine.set_fast_nor(True)
    before = machine.flash.snapshot()
    disk = machine.flash.path.read_bytes()

    def fail(*args):
        raise OSError('backing unavailable')

    monkeypatch.setattr('ot756.flash.replace_storage_file', fail)
    machine.cpu.branch(FAST_NOR_POLL | 1)
    with pytest.raises(Trap, match='durable commit failed'):
        machine.cpu.run(1)
    assert machine.flash.snapshot() == before and machine.flash.path.read_bytes() == disk


def test_fast_nor_state_restores_hook_and_keeps_stock_archive_identity(controlled_library, tmp_path):
    machine = busy(controlled_library, factory=False)
    assert 'fast_nor' not in machine.profile.snapshot()
    stock = tmp_path / 'stock.ppst'
    save_state(machine, stock)
    machine.set_fast_nor(True)
    fast = tmp_path / 'fast.ppst'
    save_state(machine, fast)
    with pytest.raises(ValueError, match='configuration'):
        load_state(machine, stock)
    restored = load_state(machine, fast)
    restored.cpu.branch(FAST_NOR_POLL | 1)
    restored.cpu.run(1)
    assert restored.profile.fast_nor and restored.cpu.reg(0) == 0x80
    machine.set_fast_nor(False)
    restored = load_state(machine, stock)
    assert not restored.profile.fast_nor and restored.flash.pending == machine.flash.pending
