"""GPT counter and native halfword configuration contracts, without real time."""
import pytest

from ot208.timers import BASE, GPTTimers
from phoneemu.errors import Trap


class Clock:
    def __init__(self, now=0):
        self.now = now

    def __call__(self):
        return self.now


def test_free_counter_advances_only_while_bit0_gate_is_enabled():
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=4)
    clock.now = 100
    assert gpt.read(BASE + 0x20, 2) == 0
    gpt.write(BASE + 0x1C, 2, gpt.read(BASE + 0x1C, 2) | 1)
    clock.now += 10
    assert gpt.read(BASE + 0x20, 2) == 2
    assert gpt.phase == 2
    # Native stop stores FFFE, so preserve high bits while testing bit0 only.
    gpt.write(BASE + 0x1C, 2, 0xFFFE)
    clock.now += 1000
    assert gpt.read(BASE + 0x20, 2) == 2
    assert gpt.read(BASE + 0x1C, 2) == 0xFFFE
    gpt.write(BASE + 0x1C, 2, gpt.read(BASE + 0x1C, 2) | 1)
    clock.now += 2
    assert gpt.read(BASE + 0x20, 2) == 3


def test_counter_wrap_is_unsigned16_and_advance_is_deterministic():
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=3)
    gpt.write(BASE + 0x1C, 2, 1)
    assert gpt.advance(3 * 0xFFFF) == 0xFFFF
    assert gpt.advance(3 * 0x10000) == 0
    assert gpt.advance(3 * 0x10001 + 2) == 1
    assert gpt.phase == 2
    assert gpt.advance(3 * 0x10001 + 2) == 1


def test_host_reset_discards_counter_fraction_and_configuration_at_current_clock():
    clock = Clock(20)
    gpt = GPTTimers(clock, instructions_per_tick=4)
    gpt.write(BASE + 0x24, 2, 4)
    gpt.write(BASE + 0x1C, 2, 1)
    clock.now = 27
    assert gpt.read(BASE + 0x20, 2) == 1
    gpt.reset()
    assert gpt.counter == gpt.phase == 0 and not gpt.enabled
    assert gpt.last_clock == 27
    assert all(value == 0 for value in gpt.registers.values())


def test_period_prescale_and_control_selection_latch_without_frequency_guesses():
    clock = Clock()
    gpt = GPTTimers(clock)
    for offset, value in ((4, 9), (0x0C, 100), (0x14, 4), (0x18, 7), (0x24, 4)):
        gpt.write(BASE + offset, 2, value)
        assert gpt.read(BASE + offset, 2) == value
    for offset in (0, 8):
        gpt.write(BASE + offset, 2, gpt.read(BASE + offset, 2) | 0x4000)
        assert gpt.read(BASE + offset, 2) == 0x4000
        gpt.write(BASE + offset, 2, gpt.read(BASE + offset, 2) & ~0x4000)
        assert gpt.read(BASE + offset, 2) == 0
    assert gpt.instructions_per_tick == 32


@pytest.mark.parametrize('offset', [0, 8])
def test_unmodeled_periodic_start_stops_before_silent_irq_omission(offset):
    gpt = GPTTimers(Clock())
    with pytest.raises(Trap, match='periodic GPT channel'):
        gpt.write(BASE + offset, 2, 0xC000)
    assert gpt.read(BASE + offset, 2) == 0


@pytest.mark.parametrize('offset,width', [(0x14, 1), (0x14, 4), (0x15, 2), (0x20, 4), (0x1C, True)])
def test_access_widths_and_alignment_are_exact(offset, width):
    gpt = GPTTimers(Clock())
    with pytest.raises(Trap):
        gpt.read(BASE + offset, width)
    with pytest.raises(Trap):
        gpt.write(BASE + offset, width, 0)


def test_counter_is_read_only_and_unknown_status_cannot_return_fabricated_zero():
    gpt = GPTTimers(Clock())
    with pytest.raises(Trap):
        gpt.write(BASE + 0x20, 2, 0)
    for offset in (0x10, 0x28, 0x2C):
        with pytest.raises(Trap):
            gpt.read(BASE + offset, 2)
        with pytest.raises(Trap):
            gpt.write(BASE + offset, 2, 0)


def test_backwards_clock_traps_without_rewinding_counter():
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=1)
    gpt.write(BASE + 0x1C, 2, 1)
    gpt.advance(10)
    with pytest.raises(Trap, match='backwards'):
        gpt.advance(9)
    assert gpt.counter == 10 and gpt.last_clock == 10


@pytest.mark.parametrize('options', [
    {'instructions_per_tick': 0}, {'instructions_per_tick': True},
    {'base': BASE + 1}, {'base': -1},
])
def test_invalid_virtual_timing_configuration_rejected(options):
    with pytest.raises(ValueError):
        GPTTimers(Clock(), **options)


def test_snapshot_labels_physical_timing_unknown_and_copies_registers():
    gpt = GPTTimers(Clock())
    snapshot = gpt.snapshot()
    assert snapshot['physical_frequency_and_periodic_irq'] == 'UNKNOWN'
    snapshot['registers'][4] = 42
    assert gpt.registers[4] == 0
