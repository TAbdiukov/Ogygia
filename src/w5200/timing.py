"""Host time policy for interactive delivery to the original firmware timer.

This helper measures time only. It neither executes guest callbacks nor sleeps;
callers retain ownership of timer readiness and callback scheduling.
"""
from time import monotonic_ns


class HostTickClock:
    """Convert elapsed monotonic nanoseconds into bounded integer tick deltas.

    The first ready call anchors the clock, excluding host work and firmware
    bootstrap before the original timer is initialized. Readiness subsequently
    gates delivery, not elapsed time: an already initialized hardware timer
    keeps advancing while its callback cannot be delivered. Absolute elapsed
    time preserves fractional ticks and avoids drift from frequent polling.
    """
    NANOSECONDS = 1_000_000_000
    MAX_DELTA = 0xFFFFFFFF

    def __init__(self, tick_hz, *, clock_ns=None):
        if type(tick_hz) is not int or tick_hz <= 0:
            raise ValueError("tick_hz must be a positive integer")
        self.tick_hz = tick_hz
        self.clock_ns = monotonic_ns if clock_ns is None else clock_ns
        if not callable(self.clock_ns):
            raise ValueError("clock_ns must be callable")
        self.anchor_ns = None
        self.high_water_ns = None
        self.emitted_ticks = 0
        self.clock_anomalies = 0

    @property
    def armed(self):
        return self.anchor_ns is not None

    @property
    def elapsed_ns(self):
        return 0 if not self.armed else self.high_water_ns - self.anchor_ns

    @property
    def due_ticks(self):
        return self.elapsed_ns * self.tick_hz // self.NANOSECONDS

    def advance(self, ready=False):
        """Return 0..u32 elapsed ticks, retaining any excess for later calls.

        A false readiness value does not read or anchor the host clock. Clock
        regressions cannot reverse guest time or count elapsed time twice.
        """
        if not ready:
            return 0
        now = self.clock_ns()
        if type(now) is not int:
            raise ValueError("clock_ns must return integer nanoseconds")
        if not self.armed:
            self.anchor_ns = self.high_water_ns = now
            return 0
        if now < self.high_water_ns:
            self.clock_anomalies += 1
        else:
            self.high_water_ns = now
        delta = min(self.MAX_DELTA, self.due_ticks - self.emitted_ticks)
        self.emitted_ticks += delta
        return delta

    def snapshot(self):
        """Report the last sampled clock state without advancing it."""
        elapsed = self.elapsed_ns
        return {
            "policy": "elapsed host monotonic time, anchored when firmware timer is ready",
            "tick_hz": self.tick_hz,
            "armed": self.armed,
            "elapsed_ns": elapsed,
            "emitted_ticks": self.emitted_ticks,
            "due_ticks": self.due_ticks,
            "pending_ticks": self.due_ticks - self.emitted_ticks,
            "fractional_tick_numerator": elapsed * self.tick_hz % self.NANOSECONDS,
            "fractional_tick_denominator": self.NANOSECONDS,
            "max_delta": self.MAX_DELTA,
            "clock_anomalies": self.clock_anomalies,
        }
