"""Native TDMA halfword sampling advances with instructions, never reads."""
import pytest

from ot208.tdma_clock import BASE, DEFAULT_WRAP, TDMAClock
from phoneemu.errors import Trap


class Clock:
    def __init__(self, now=0):
        self.now = now

    def __call__(self):
        return self.now


def test_counter_uses_zero_phase_at_construction_and_preserves_fractional_instructions():
    clock = Clock(123)
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    assert tdma.read(BASE, 2) == 0
    clock.now = 126
    assert tdma.read(BASE, 2) == 0 and tdma.phase == 3
    clock.now = 127
    assert tdma.read(BASE, 2) == 1 and tdma.phase == 0
    clock.now = 133
    assert tdma.read(BASE, 2) == 2 and tdma.phase == 2
    assert tdma.epoch_instruction == 123


def test_wrap_includes4999_and_large_instruction_jumps_preserve_modulo():
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = DEFAULT_WRAP * 32
    assert tdma.read(BASE, 2) == 4999
    clock.now += 32
    assert tdma.read(BASE, 2) == 0
    clock.now += 32 * (5000 * 3 + 17) + 7
    assert tdma.read(BASE, 2) == 17 and tdma.phase == 7


def test_same_instruction_read_and_snapshot_never_advance_time():
    clock = Clock(90)
    tdma = TDMAClock(clock)
    clock.now += 63
    for _ in range(20):
        assert tdma.read(BASE, 2) == 1
        assert tdma.snapshot()['counter'] == 1
    assert tdma.phase == 31
    clock.now += 1
    assert tdma.read(BASE, 2) == 2 and tdma.phase == 0


@pytest.mark.parametrize('offset', [4, 8])
def test_reassert_existing_wrap_is_a_configuration_noop_not_phase_reset(offset):
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=4)
    clock.now = 10
    assert tdma.read(BASE + offset, 2) == 4999
    assert tdma.counter == 2 and tdma.phase == 2
    tdma.write(BASE + offset, 2, 4999)
    assert tdma.counter == 2 and tdma.phase == 2
    clock.now += 2
    assert tdma.read(BASE, 2) == 3


def test_native_critical_section_samples_both_before_and_after_a_counter_wrap():
    clock = Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=2)
    clock.now = 4998 * 2
    saved_counter = tdma.read(BASE, 2)
    clock.now += 8
    current_counter = tdma.read(BASE, 2)
    assert (saved_counter, current_counter) == (4998, 2)
    assert tdma.read(BASE + 4, 2) == 4999
    assert (current_counter - saved_counter) % (tdma.wrap + 1) == 4


@pytest.mark.parametrize('offset', [0, 4, 8])
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_known_register_preserves_halfword_access_width(offset, width):
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='width'):
        tdma.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        tdma.write(BASE + offset, width, 4999)


@pytest.mark.parametrize('value', [0, 4998, 5000, 0xFFFF, -1, True, None])
@pytest.mark.parametrize('offset', [4, 8])
def test_changed_wrap_or_invalid_values_remain_diagnostic(offset, value):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = 32
    tdma.read(BASE, 2)
    before = tdma.counter, tdma.phase, tdma.wrap, tdma.last_instruction
    with pytest.raises(Trap, match='wrap change'):
        tdma.write(BASE + offset, 2, value)
    assert (tdma.counter, tdma.phase, tdma.wrap, tdma.last_instruction) == before


def test_counter_is_read_only_and_events_pause_and_rtccount_are_unowned():
    tdma = TDMAClock(Clock())
    with pytest.raises(Trap, match='read-only'):
        tdma.write(BASE, 2, 0)
    for offset in (2, 0xC, 0x14, 0x150, 0x218, 0x230):
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.read(BASE + offset, 2)
        with pytest.raises(Trap, match='Unknown essential'):
            tdma.write(BASE + offset, 2, 0)


@pytest.mark.parametrize('now', [-1, 1.5, True, None])
def test_invalid_instruction_clock_values_are_diagnostic(now):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = now
    with pytest.raises(Trap, match='nonnegative integer'):
        tdma.read(BASE, 2)


def test_instruction_clock_cannot_move_backwards_and_rejection_keeps_state():
    clock = Clock(100)
    tdma = TDMAClock(clock)
    clock.now = 164
    assert tdma.read(BASE, 2) == 2
    clock.now = 163
    with pytest.raises(Trap, match='backwards'):
        tdma.read(BASE, 2)
    assert tdma.counter == 2 and tdma.phase == 0 and tdma.last_instruction == 164


@pytest.mark.parametrize('divisor', [0, -1, True, 1.5])
def test_instruction_ratio_must_be_an_explicit_positive_integer(divisor):
    with pytest.raises(ValueError, match='positive integer'):
        TDMAClock(Clock(), instructions_per_qbit=divisor)


def test_snapshot_labels_virtual_timing_and_separate_rtc_domain():
    snapshot = TDMAClock(Clock()).snapshot()
    assert snapshot['instructions_per_qbit'] == 32
    assert snapshot['counter'] == 0 and snapshot['wrap'] == snapshot['wrap_immediate'] == 4999
    assert 'EMULATOR POLICY' in snapshot['policy']
    assert snapshot['physical_clock_calibration'] == 'UNKNOWN'
    assert 'separate' in snapshot['rtccount_relationship']
    assert snapshot['events_and_interrupts'] == 'unsupported'
