"""Cross-domain checks for the explicit nominal GPT/TDMA timing experiment.

These exercise the existing models with overrides; they do not change their
defaults or establish CPU frequency, native scheduling or handset calibration.
"""
from fractions import Fraction
from math import ceil

import pytest

from ot208.tdma_clock import BASE as TDMA_BASE, TDMAClock
from ot208.timers import BASE as GPT_BASE, GPTTimers


# Primary nominal clocks: GPT p4=1kHz; qbit=13MHz/12. With 32 admissions/qbit,
# the exact nominal GPT ratio is 34666 2/3. The external experiment rounds it.
NOMINAL_GPT_ADMISSIONS = 34667
TDMA_ADMISSIONS = 32
FRAME_QBITS = 5000
FRAME_ADMISSIONS = FRAME_QBITS * TDMA_ADMISSIONS


class Clock:
    def __init__(self, now=54321):
        self.now = now

    def __call__(self):
        return self.now


def domains(*, prescaler=4, period=9):
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=NOMINAL_GPT_ADMISSIONS)
    tdma = TDMAClock(clock, instructions_per_qbit=TDMA_ADMISSIONS)
    gpt.write(GPT_BASE + 0x14, 2, prescaler)
    gpt.write(GPT_BASE + 4, 2, period)
    gpt.write(GPT_BASE, 2, 0xC000)
    return clock, gpt, tdma


def test_native_period9_is_about1_95_tdma_frames_and_cannot_expire_in_first_frame():
    clock, gpt, tdma = domains()
    epoch = clock.now
    clock.now = epoch + FRAME_ADMISSIONS
    assert tdma.read(TDMA_BASE, 2) == 0
    assert gpt.read(GPT_BASE + 0x10, 2) == 0
    assert gpt.expirations == [0, 0]

    deadline = 312003
    assert Fraction(deadline, FRAME_ADMISSIONS) == pytest.approx(1.95, abs=0.00002)
    assert gpt.instructions_until_timeout() == deadline - FRAME_ADMISSIONS
    clock.now = epoch + deadline - 1
    assert gpt.read(GPT_BASE + 0x10, 2) == 0
    clock.now += 1
    assert gpt.read(GPT_BASE + 0x10, 2) == 1
    assert gpt.expirations == [1, 0]
    assert tdma.read(TDMA_BASE, 2) == 4750
    assert tdma.phase == 3


@pytest.mark.parametrize('prescaler', range(8))
def test_prescaler_deadline_is_the_ceiling_of_the_relative_nominal_period(prescaler):
    clock, gpt, tdma = domains(prescaler=prescaler)
    epoch = clock.now
    # Use the documented 2:1 relationship between adjacent prescalers, with
    # prescaler4 as the reference. Fractions below one admission must survive.
    ideal = Fraction(9 * NOMINAL_GPT_ADMISSIONS) * Fraction(2) ** (prescaler - 4)
    deadline = ceil(ideal)
    assert 0 <= Fraction(deadline) - ideal < 1
    assert gpt.instructions_until_timeout() == deadline

    clock.now = epoch + deadline - 1
    assert gpt.read(GPT_BASE + 0x10, 2) == 0
    assert gpt.instructions_until_timeout() == 1
    clock.now += 1
    assert gpt.read(GPT_BASE + 0x10, 2) == 1
    assert gpt.expirations == [1, 0]
    assert tdma.read(TDMA_BASE, 2) == (deadline // TDMA_ADMISSIONS) % FRAME_QBITS
    assert tdma.phase == deadline % TDMA_ADMISSIONS


@pytest.mark.parametrize('prescaler', [0, 3])
def test_repeated_fractional_deadlines_retain_phase_instead_of_rounding_each_period(prescaler):
    clock, gpt, tdma = domains(prescaler=prescaler)
    epoch = clock.now
    ideal_period = Fraction(9 * NOMINAL_GPT_ADMISSIONS) * Fraction(2) ** (prescaler - 4)
    for count in (1, 2, 17):
        deadline = ceil(count * ideal_period)
        clock.now = epoch + deadline - 1
        gpt.advance()
        assert gpt.expirations[0] == count - 1
        assert gpt.instructions_until_timeout() == 1
        clock.now += 1
        gpt.advance()
        assert gpt.expirations[0] == count
        assert gpt.instructions_until_timeout() == ceil((count + 1) * ideal_period) - deadline
        assert tdma.read(TDMA_BASE, 2) == (deadline // TDMA_ADMISSIONS) % FRAME_QBITS


def test_two_periodic_channels_and_free_counter_share_the_slow_domain():
    clock, gpt, tdma = domains()
    epoch = clock.now
    gpt.write(GPT_BASE + 0x18, 2, 5)
    gpt.write(GPT_BASE + 0x0C, 2, 9)
    gpt.write(GPT_BASE + 8, 2, 0xC000)
    gpt.write(GPT_BASE + 0x1C, 2, 1)

    clock.now = epoch + 312003
    assert gpt.read(GPT_BASE + 0x10, 2) == 1
    assert gpt.expirations == [1, 0]
    assert gpt.read(GPT_BASE + 0x20, 2) == 9
    assert gpt.instructions_until_timeout() == 312003
    clock.now = epoch + 624006
    assert gpt.read(GPT_BASE + 0x10, 2) == 3
    assert gpt.expirations == [2, 1]
    assert gpt.read(GPT_BASE + 0x20, 2) == 18
    assert tdma.read(TDMA_BASE, 2) == 4500
    assert tdma.phase == 6


def test_period_update_after_a_tdma_frame_waits_for_the_original_slow_deadline():
    clock, gpt, tdma = domains()
    epoch = clock.now
    clock.now = epoch + FRAME_ADMISSIONS
    gpt.write(GPT_BASE + 4, 2, 3)
    assert gpt.instructions_until_timeout() == 312003 - FRAME_ADMISSIONS
    assert tdma.read(TDMA_BASE, 2) == 0

    clock.now = epoch + 312003
    assert gpt.read(GPT_BASE + 0x10, 2) == 1
    assert gpt.instructions_until_timeout() == 104001
    clock.now += 104000
    assert gpt.read(GPT_BASE + 0x10, 2) == 0
    assert gpt.instructions_until_timeout() == 1
    clock.now += 1
    assert gpt.read(GPT_BASE + 0x10, 2) == 1
    assert gpt.expirations == [2, 0]
    assert tdma.read(TDMA_BASE, 2) == 3000
    assert tdma.phase == 4
