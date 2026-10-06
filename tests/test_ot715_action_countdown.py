"""Independent action/countdown causes, bounded widths and causal time."""
import pytest

from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap


def enabled():
    irq = InterruptController()
    timer = FrameTimer(irq, offline=True)
    timer.write(timer.FRAME_CONFIG, 2, 0x60)
    timer.write(timer.CONTROL, 2, 1)
    return timer, irq


def arm(timer, value):
    timer.write(timer.ACTION_COUNT_LOW, 2, value & 0xFFFF)
    timer.write(timer.ACTION_COUNT_HIGH, 2, value >> 16)


def test_action_countdown_expires_after_original_frame_plus_three_request():
    timer, irq = enabled()
    arm(timer, 2)
    timer.advance(16)
    assert timer.read(timer.ACTION_COUNT_LOW, 2) == 0
    assert timer.read(timer.ACTION_COUNT_HIGH, 2) == 0
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    before = timer.snapshot()
    for _ in range(20):
        assert timer.read(timer.ACTION_COUNT_LOW, 2) == 0
    assert timer.snapshot() == before  # Polling cannot manufacture elapsed time.
    timer.advance(8)
    assert irq.pending == 3 and timer.action_expirations == 1
    assert timer.read(timer.FRAME_STATUS, 2) == 1
    assert irq.pending == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 4
    assert irq.pending == 0
    timer.advance(800)
    assert timer.action_expirations == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000


def test_action_is_eighteen_bits_committed_by_high_write():
    timer, _ = enabled()
    timer.write(timer.ACTION_COUNT_LOW, 2, 0xFFFF)
    timer.advance(24)
    assert timer.action_arms == timer.action_expirations == 0
    timer.write(timer.ACTION_COUNT_HIGH, 2, 3)
    assert timer.action_remaining == 0x3FFFF
    timer.advance(8)
    assert timer.read(timer.ACTION_COUNT_HIGH, 2) == 3
    assert timer.read(timer.ACTION_COUNT_LOW, 2) == 0xFFFE


def test_rearm_replaces_unread_expiry_and_preserves_new_countdown():
    timer, irq = enabled()
    arm(timer, 0)
    timer.advance(8)
    arm(timer, 100)
    assert not timer.action_pending and timer.action_remaining == 100
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert timer.action_remaining == 100 and timer.action_expirations == 1
    timer.advance(100 * timer.frame_ticks)
    assert not timer.action_pending and timer.action_remaining == 0
    timer.advance(timer.frame_ticks)
    assert timer.action_pending and timer.action_expirations == 2
    assert timer.read(timer.TIMER_STATUS, 2) == 4


def test_rearm_commits_on_high_and_preserves_independent_masked_causes():
    timer, irq = enabled()
    arm(timer, 0)
    timer.write(timer.COUNT_LOW, 2, 0)
    timer.write(timer.COUNT_HIGH, 2, 0)
    timer.write(timer.CONTROL, 2, 0)
    timer.advance(timer.frame_ticks)
    timer.raise_response()
    assert timer.read(timer.FRAME_STATUS, 2) == 1
    assert irq.pending == 1 and irq.mask == irq.SOURCE_MASK
    timer.write(timer.ACTION_COUNT_LOW, 2, 2)
    assert timer.action_pending and timer.read(timer.ACTION_COUNT_LOW, 2) == 0
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0)
    assert not timer.action_pending and irq.pending == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 11
    assert irq.pending == 0 and irq.mask == irq.SOURCE_MASK
    timer.write(timer.CONTROL, 2, 1)  # Original empty-command acknowledgement.
    timer.advance(2 * timer.frame_ticks)
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    timer.advance(timer.frame_ticks)
    assert timer.read(timer.TIMER_STATUS, 2) == 4


def test_rearm_cannot_retract_an_action_status_already_delivered():
    timer, irq = enabled()
    arm(timer, 0)
    timer.advance(timer.frame_ticks)
    delivered = timer.read(timer.TIMER_STATUS, 2)
    arm(timer, 2)
    assert delivered == 4 and timer.action_expirations == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert irq.pending == 2


@pytest.mark.parametrize('width,value', [(4, 0), (2, 4), (2, 0xFFFF)])
def test_invalid_rearm_cannot_clear_the_old_expiry(width, value):
    timer, irq = enabled()
    arm(timer, 0)
    timer.advance(timer.frame_ticks)
    timer.write(timer.ACTION_COUNT_LOW, 2, 2)
    with pytest.raises(Trap):
        timer.write(timer.ACTION_COUNT_HIGH, width, value)
    assert timer.action_pending and timer.action_low_latch == 2
    assert irq.pending == 3 and timer.action_arms == 1


def test_empty_action_disable_cancels_only_its_unread_service_cause():
    timer, irq = enabled()
    arm(timer, 0)
    timer.write(timer.COUNT_LOW, 2, 0)
    timer.write(timer.COUNT_HIGH, 2, 0)
    timer.write(timer.CONTROL, 2, 0)
    timer.advance(8)
    timer.raise_response()
    assert timer.action_pending and timer.timer_pending
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0x8000)
    assert timer.action_remaining is None
    assert not timer.action_pending and timer.timer_pending
    assert timer.read(timer.FRAME_STATUS, 2) == 1
    assert irq.pending == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 11  # Command, response, software timer remain.
    assert not timer.action_pending and not timer.timer_pending
    assert irq.pending == 0
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000


def test_frame_first_disable_cancels_stale_action_irq_only_on_high_commit():
    timer, irq = enabled()
    arm(timer, 0)
    timer.advance(timer.frame_ticks)
    assert irq.pending == 3 and timer.action_expirations == 1
    assert timer.read(timer.FRAME_STATUS, 2) == 1
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    assert timer.action_pending and irq.pending == 1
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0x8000)
    assert not timer.action_pending and irq.pending == 0
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    timer.advance(100 * timer.frame_ticks)
    assert timer.action_expirations == 1 and irq.pending == 2


def test_disable_cannot_retract_an_action_status_already_delivered():
    timer, irq = enabled()
    arm(timer, 0)
    timer.advance(timer.frame_ticks)
    delivered = timer.read(timer.TIMER_STATUS, 2)
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    timer.write(timer.ACTION_COUNT_HIGH, 2, 0x8000)
    assert delivered == 4 and timer.action_expirations == 1
    assert timer.read(timer.TIMER_STATUS, 2) == 0x8000
    assert irq.pending == 2  # Independent frame was not consumed.


@pytest.mark.parametrize('invalid', ['nonzero-low', 'high-bits', 'width'])
def test_invalid_disable_preserves_unread_action_cause(invalid):
    timer, irq = enabled()
    arm(timer, 0)
    timer.advance(timer.frame_ticks)
    timer.write(timer.ACTION_COUNT_LOW, 2, int(invalid == 'nonzero-low'))
    with pytest.raises(Trap):
        timer.write(timer.ACTION_COUNT_HIGH, 4 if invalid == 'width' else 2,
                    0x8001 if invalid == 'high-bits' else 0x8000)
    assert timer.action_pending and irq.pending == 3
    assert timer.read(timer.TIMER_STATUS, 2) == 4


def test_counters_advance_independently_and_bulk_matches_split():
    bulk, _ = enabled()
    split, _ = enabled()
    for timer in (bulk, split):
        arm(timer, 2)
        timer.write(timer.COUNT_LOW, 2, 9)
        timer.write(timer.COUNT_HIGH, 2, 0)
    bulk.advance(35)
    for _ in range(35):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.action_expirations == 1 and bulk.expirations == 0
    assert bulk.remaining == 5 and bulk.read(bulk.TIMER_STATUS, 2) == 4


@pytest.mark.parametrize('offline', [False, True])
def test_action_requires_offline_policy_and_initialized_clock(offline):
    timer = FrameTimer(offline=offline)
    if not offline:
        with pytest.raises(Trap, match='offline profile'):
            arm(timer, 0)
        with pytest.raises(Trap, match='offline profile'):
            timer.read(timer.ACTION_COUNT_HIGH, 2)
    else:
        arm(timer, 0)
    timer.advance(800)
    assert not timer.action_pending and timer.action_expirations == 0


@pytest.mark.parametrize('high', [4, 0x100, 0x8001, 0xFFFF])
def test_unsupported_action_high_bits_trap(high):
    timer, _ = enabled()
    timer.write(timer.ACTION_COUNT_LOW, 2, 0)
    with pytest.raises(Trap, match='action timer'):
        timer.write(timer.ACTION_COUNT_HIGH, 2, high)
    assert timer.action_arms == 0


def test_unpaired_high_nonzero_disable_and_wrong_width_trap():
    timer, _ = enabled()
    with pytest.raises(Trap, match='preceding low'):
        timer.write(timer.ACTION_COUNT_HIGH, 2, 0)
    timer.write(timer.ACTION_COUNT_LOW, 2, 1)
    with pytest.raises(Trap, match='disabled countdown'):
        timer.write(timer.ACTION_COUNT_HIGH, 2, 0x8000)
    with pytest.raises(Trap, match='register/width'):
        timer.write(timer.ACTION_COUNT_LOW, 4, 0)
    with pytest.raises(Trap, match='register/width'):
        timer.read(timer.ACTION_COUNT_LOW + 1, 1)
