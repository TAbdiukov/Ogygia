"""Interactive timer clock conversion is independent of CPU speed and sleeping."""
import pytest
from w5200.timing import HostTickClock


class Clock:
    def __init__(self, ns=0):
        self.ns = ns
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.ns


def test_clock_anchors_only_when_firmware_timer_ready():
    host = Clock(700_000_000_000)
    timer = HostTickClock(100, clock_ns=host)
    assert not timer.armed
    assert timer.advance() == 0
    host.ns += 30_000_000_000
    assert timer.advance(False) == 0
    assert host.calls == 0
    assert timer.snapshot()["elapsed_ns"] == 0
    assert timer.advance(True) == 0
    assert timer.armed
    host.ns += 10_000_000
    assert timer.advance(True) == 1
    assert timer.snapshot()["emitted_ticks"] == 1


def test_fractional_ticks_survive_frequent_polls_without_drift():
    # Large absolute epochs must not lose tiny intervals through float rounding.
    host = Clock(10**20 + 123)
    timer = HostTickClock(100, clock_ns=host)
    assert timer.advance(True) == 0
    deltas = []
    for _ in range(1000):
        host.ns += 7_000_000
        deltas.append(timer.advance(True))
    assert sum(deltas) == 700
    assert set(deltas) == {0, 1}
    assert timer.snapshot()["fractional_tick_numerator"] == 0
    assert timer.snapshot()["elapsed_ns"] == 7_000_000_000


def test_tick_boundary_is_exact_to_nanosecond():
    host = Clock()
    timer = HostTickClock(100, clock_ns=host)
    timer.advance(True)
    host.ns = 9_999_999
    assert timer.advance(True) == 0
    assert timer.snapshot()["fractional_tick_numerator"] == 999_999_900
    host.ns += 1
    assert timer.advance(True) == 1
    assert timer.advance(True) == 0
    host.ns = 20_000_000
    assert timer.advance(True) == 1


@pytest.mark.parametrize("hz", [1, 59, 60, 100, 1000])
def test_irregular_polls_match_total_elapsed_time(hz):
    host = Clock()
    timer = HostTickClock(hz, clock_ns=host)
    timer.advance(True)
    emitted = 0
    for elapsed in [1, 333_333_333, 900_000_000, 1_000_000_000, 3_120_567_891]:
        host.ns = elapsed
        emitted += timer.advance(True)
        assert emitted == elapsed * hz // 1_000_000_000
    assert timer.snapshot()["pending_ticks"] == 0


def test_slow_host_poll_catches_up_elapsed_ticks_together():
    host = Clock()
    timer = HostTickClock(100, clock_ns=host)
    timer.advance(True)
    host.ns = 7_123_000_000
    assert timer.advance(True) == 712
    assert timer.snapshot()["fractional_tick_numerator"] == 300_000_000
    host.ns = 7_130_000_000
    assert timer.advance(True) == 1


def test_u32_delta_cap_preserves_full_backlog_without_overflow():
    host = Clock()
    timer = HostTickClock(100, clock_ns=host)
    timer.advance(True)
    total = timer.MAX_DELTA * 2 + 7
    host.ns = total * 10_000_000 + 5_000_000
    assert timer.advance(True) == timer.MAX_DELTA
    assert timer.snapshot()["pending_ticks"] == timer.MAX_DELTA + 7
    assert timer.advance(True) == timer.MAX_DELTA
    assert timer.advance(True) == 7
    assert timer.advance(True) == 0
    state = timer.snapshot()
    assert state["emitted_ticks"] == total
    assert state["fractional_tick_numerator"] == 500_000_000


def test_backward_clock_never_reverses_or_duplicates_ticks():
    host = Clock(1_000_000_000)
    timer = HostTickClock(100, clock_ns=host)
    timer.advance(True)
    host.ns += 200_000_000
    assert timer.advance(True) == 20
    host.ns -= 300_000_000
    assert timer.advance(True) == 0
    assert timer.snapshot()["elapsed_ns"] == 200_000_000
    host.ns += 350_000_000
    assert timer.advance(True) == 5
    assert timer.snapshot()["clock_anomalies"] == 1


def test_temporarily_unready_delivery_keeps_initialized_clock_elapsed_time():
    host = Clock()
    timer = HostTickClock(100, clock_ns=host)
    timer.advance(True)
    host.ns = 1_000_000_000
    assert timer.advance(False) == 0
    assert host.calls == 1
    host.ns += 250_000_000
    assert timer.advance(True) == 125


def test_snapshot_is_passive_and_names_time_policy():
    host = Clock()
    timer = HostTickClock(100, clock_ns=host)
    first = timer.snapshot()
    assert first["armed"] is False
    assert first["pending_ticks"] == 0
    assert "monotonic" in first["policy"]
    assert host.calls == 0
    timer.advance(True)
    host.ns = 1_000_000_000
    assert timer.snapshot()["due_ticks"] == 0
    assert host.calls == 1


@pytest.mark.parametrize("hz", [0, -1, 0.1, True, "100"])
def test_invalid_tick_rate_is_rejected(hz):
    with pytest.raises(ValueError, match="positive integer"):
        HostTickClock(hz)


def test_clock_interface_must_supply_integer_nanoseconds():
    with pytest.raises(ValueError, match="callable"):
        HostTickClock(100, clock_ns=42)
    timer = HostTickClock(100, clock_ns=lambda: 1.25)
    with pytest.raises(ValueError, match="integer nanoseconds"):
        timer.advance(True)
    assert not timer.armed
