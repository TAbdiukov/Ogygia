"""Board integration preserves configuration widths and unsupported operations."""
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Board
from ot208.profile import OT208Profile
from ot208.startup_config import DMA_LIMITERS
from ot208.tdma_clock import TDMAClock
from phoneemu.errors import Trap


def board_fixture():
    now = [0]
    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                   downloads=False),
                              cpu=SimpleNamespace(reg=lambda n: 0),
                              trace=lambda *args, **kwargs: None,
                              tdma_clock=TDMAClock(lambda: now[0]))
    return OT208Board(machine), now


def test_native_halfword_then_word_acif_rmw_uses_one_retained_value():
    board, _ = board_fixture()
    with pytest.raises(Trap, match='no prior native value'):
        board.read(0x80000700, 4)
    board.write(0x80000700, 2, 1)
    assert board.read(0x80000700, 4) == 1
    board.write(0x80000700, 4, 0xABCDFFFF)
    board.write(0x80000700, 2, 1)
    assert board.read(0x80000700, 4) == 0xABCD0001
    board.write(0x80000700, 4, board.read(0x80000700, 4) & 0xFFFFFE01)
    assert board.read(0x80000700, 4) == 0xABCD0001


def test_documented_limiters_do_not_enable_transfer_or_status_fallbacks():
    board, _ = board_fixture()
    for address in DMA_LIMITERS:
        assert board.read(address, 4) == 0
        board.write(address, 4, 255)
        assert board.read(address, 4) == 255
        for width in (1, 2):
            with pytest.raises(Trap):
                board.write(address, width, 0)
        with pytest.raises(Trap):
            board.write(address, 4, 256)
    with pytest.raises(Trap):
        board.write(0x80030118, 4, 1)
    with pytest.raises(Trap):
        board.read(0x8003011C, 4)


def test_native_irq_sleep_clear_is_retained_but_sleep_requests_remain_diagnostic():
    board, _ = board_fixture()
    assert board.read(0x80000114, 2) == 0
    board.write(0x80000114, 2, 0)
    for value in (1, 3):
        with pytest.raises(Trap):
            board.write(0x80000114, 2, value)
    with pytest.raises(Trap):
        board.read(0x80000114, 4)
    assert board.config[0x80000114] == 0


def test_irq_profile_timer_reads_advance_without_read_side_effects():
    board, now = board_fixture()
    assert board.read(0x80200000, 2) == 0
    now[0] = 64
    assert board.read(0x80200000, 2) == 2
    assert board.read(0x80200000, 2) == 2
    with pytest.raises(Trap):
        board.read(0x80200000, 4)


def test_documented_dsp_clock_selectors_retain_native_or77_without_timing_claims():
    board, _ = board_fixture()
    assert board.read(0x8000011C, 2) == 0x33
    board.write(0x8000011C, 2, board.read(0x8000011C, 2) | 0x77)
    assert board.read(0x8000011C, 2) == 0x77
    for width in (1, 4):
        with pytest.raises(Trap):
            board.write(0x8000011C, width, 0x77)
    with pytest.raises(Trap):
        board.write(0x8000011C, 2, 0x88)
