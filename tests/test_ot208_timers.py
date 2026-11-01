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
    assert gpt.registers[4] == gpt.registers[0x0C] == 0xFFFF
    assert all(gpt.registers[offset] == 4 for offset in gpt.PRESCALERS)
    assert gpt.status == 0 and gpt.running == [False, False]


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


@pytest.mark.parametrize('offset,bit', [(0, 1), (8, 2)])
def test_one_shot_deadline_status_read_clear_and_explicit_restart(offset, bit):
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=4)
    gpt.write(BASE + offset + 4, 2, 3)
    gpt.write(BASE + offset, 2, 0x8000)
    clock.now = 11
    gpt.advance()
    assert not gpt.irq_asserted
    clock.now = 12
    gpt.advance()
    assert gpt.irq_asserted and gpt.status == bit
    assert gpt.read(BASE + 0x10, 2) == bit
    assert not gpt.irq_asserted and gpt.read(BASE + 0x10, 2) == 0
    clock.now = 100
    gpt.advance()
    assert gpt.expirations[offset // 8] == 1
    gpt.write(BASE + offset, 2, 0)
    gpt.write(BASE + offset, 2, 0x8000)
    clock.now = 112
    assert gpt.read(BASE + 0x10, 2) == bit


def test_repeat_uses_new_period_only_after_old_deadline_and_coalesces_status():
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=1)
    gpt.write(BASE + 4, 2, 10)
    gpt.write(BASE, 2, 0xC000)
    clock.now = 3
    gpt.write(BASE + 4, 2, 4)
    clock.now = 9
    assert gpt.read(BASE + 0x10, 2) == 0
    clock.now = 22
    gpt.advance()
    assert gpt.expirations == [4, 0] and gpt.remaining[0] == 4
    assert gpt.read(BASE + 0x10, 2) == 1
    clock.now = 25
    assert gpt.read(BASE + 0x10, 2) == 0
    clock.now = 26
    assert gpt.read(BASE + 0x10, 2) == 1


def test_channels_share_clock_but_use_independent_prescalers_and_status_bits():
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=32)
    for control, prescale in ((0, 4), (8, 5)):
        gpt.write(BASE + control + 4, 2, 2)
        gpt.write(BASE + (0x14 if control == 0 else 0x18), 2, prescale)
        gpt.write(BASE + control, 2, 0xC000)
    clock.now = 64
    assert gpt.read(BASE + 0x10, 2) == 1
    clock.now = 128
    assert gpt.read(BASE + 0x10, 2) == 3
    assert gpt.expirations == [2, 1]


@pytest.mark.parametrize('prescale', range(8))
def test_free_counter_prescaler_matches_shared_source(prescale):
    clock = Clock()
    gpt = GPTTimers(clock)
    gpt.write(BASE + 0x24, 2, prescale)
    gpt.write(BASE + 0x1C, 2, 1)
    clock.now = 256
    assert gpt.read(BASE + 0x20, 2) == 128 >> prescale


def test_zero_period_and_reserved_prescaler_remain_diagnostic():
    gpt = GPTTimers(Clock())
    for offset in (4, 0x0C):
        with pytest.raises(Trap, match='zero period'):
            gpt.write(BASE + offset, 2, 0)
        assert gpt.read(BASE + offset, 2) == 0xFFFF
    with pytest.raises(Trap, match='reserved prescaler'):
        gpt.write(BASE + 0x14, 2, 8)


def test_next_deadline_tracks_partial_tick_deferred_period_and_stopped_channel():
    clock = Clock()
    gpt = GPTTimers(clock, instructions_per_tick=4)
    assert gpt.instructions_until_timeout() is None
    gpt.write(BASE + 4, 2, 3)
    gpt.write(BASE, 2, 0xC000)
    assert gpt.instructions_until_timeout() == 12
    clock.now = 5
    gpt.write(BASE + 4, 2, 10)
    assert gpt.instructions_until_timeout() == 7
    clock.now = 12
    assert gpt.instructions_until_timeout() == 40
    assert gpt.status == 1
    gpt.write(BASE, 2, 0)
    assert gpt.instructions_until_timeout() is None


@pytest.mark.parametrize('offset,width', [(0x14, 1), (0x14, 4), (0x15, 2), (0x20, 4), (0x1C, True)])
def test_access_widths_and_alignment_are_exact(offset, width):
    gpt = GPTTimers(Clock())
    with pytest.raises(Trap):
        gpt.read(BASE + offset, width)
    with pytest.raises(Trap):
        gpt.write(BASE + offset, width, 0)


def test_counter_and_status_are_read_only_unknown_registers_remain_diagnostic():
    gpt = GPTTimers(Clock())
    with pytest.raises(Trap):
        gpt.write(BASE + 0x20, 2, 0)
    with pytest.raises(Trap):
        gpt.write(BASE + 0x10, 2, 0)
    for offset in (0x28, 0x2C):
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
    assert 'physical frequency UNKNOWN' in snapshot['physical_frequency_and_periodic_irq']
    snapshot['registers'][4] = 42
    assert gpt.registers[4] == 0xFFFF
