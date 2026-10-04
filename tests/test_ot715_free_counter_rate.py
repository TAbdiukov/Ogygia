from fractions import Fraction
import pytest
from ot715.timers import Timers
from ot715.profile import OT715Profile


def test_rational_counter_chunking_stability_and_compare_domain():
    slow = Timers(free_counter_ratio='6144/325')
    bulk = Timers(free_counter_ratio='6144/325')
    for timer in (slow, bulk):
        timer.write(timer.BASES[0], 2, 0x883)
        timer.write(timer.BASES[0]+0x10, 2, 0xFFFD)
    bulk.advance(325)
    for _ in range(325):
        slow.advance(1)
        assert slow.read(slow.TIMEBASE, 2) == slow.read(slow.TIMEBASE, 2)
    assert slow.counter == bulk.counter == 6144
    assert slow.free_counter_remainder == bulk.free_counter_remainder == 0
    assert slow.channels == bulk.channels
    assert slow.channels[0].counter == (0x10000-325)
    assert slow.channels[0].status == 2


def test_counter_rollover_keeps_fraction_and_compare_unchanged():
    timer = Timers(free_counter_ratio='6144/325')
    timer.counter = timer.COUNTER_MASK - 8
    timer.advance(1)
    assert timer.counter == 9
    assert timer.free_counter_remainder == 294
    timer.advance(0)
    assert timer.counter == 9 and timer.free_counter_remainder == 294
    assert timer.read(timer.TIMEBASE+4, 2) == 0


@pytest.mark.parametrize('ratio', [0, -1, '0', '1/0', 'bad', True, 1.5, '65537'])
def test_bad_rates_are_rejected_by_profile_and_device(ratio):
    with pytest.raises(ValueError):
        Timers(free_counter_ratio=ratio)
    with pytest.raises(ValueError):
        OT715Profile(free_counter_ratio=ratio)


def test_legacy_rate_is_explicit_and_profile_defaults_to_inferred_domain():
    legacy = Timers()
    legacy.advance(325)
    assert legacy.counter == 325
    assert Fraction(OT715Profile().free_counter_ratio) == Fraction(6144, 325)
