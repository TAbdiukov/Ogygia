"""Preserve host keypad taps until the guest has time to scan each contact.

The clock belongs to the running phone and returns elapsed guest seconds.
The minimum hold and release intervals define host input policy.
"""
from collections import deque
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite


def _seconds(value, name):
    if type(value) not in (int, float, Fraction):
        raise ValueError(f'{name} must be finite numeric seconds')
    if type(value) is float:
        if not isfinite(value):
            raise ValueError(f'{name} must be finite numeric seconds')
        # Decimal deadlines avoid 0.1 + 0.2 being later than clock value 0.3.
        return Fraction(str(value))
    return Fraction(value)


@dataclass
class _Click:
    code: object
    owner: str
    released: bool = False


class KeypadClicks:
    """Serialize keypad taps using actual guest progress, without sleeping.

    ``feed`` accepts the shared window's (code, pressed, owner) transitions.
    A down is delivered immediately when idle. Its up waits for the minimum
    hold and the real host release. The following paced down waits for the
    release gap. By default only on-screen taps are paced. With
    ``pace_keyboard``, keyboard taps share the same queue. Taps collected in
    one poll remain distinct even when they reuse the same key/owner.
    Deadlines start at delivery so a slow poll cannot collapse overdue transitions.

    Recreate the scheduler when replacing the guest clock after reset/load.
    ``cancel`` immediately releases its delivered contact and discards all
    queued input, independently of raw host latches.
    An optional ``predicate(code, owner)`` limits cancellation to selected
    keys, retaining other taps and their current hold/gap deadlines.
    """

    def __init__(self, clock, hold_seconds=0.10, gap_seconds=0.10, *, pace_keyboard=False):
        if not callable(clock):
            raise ValueError('Guest keypad clock must be callable')
        self.clock = clock
        self.pace_keyboard = pace_keyboard
        self.hold_seconds = _seconds(hold_seconds, 'Keypad hold')
        self.gap_seconds = _seconds(gap_seconds, 'Keypad release gap')
        if self.hold_seconds <= 0 or self.gap_seconds <= 0:
            raise ValueError('Keypad hold and release gap must be positive')
        self._last_time = _seconds(clock(), 'Guest keypad clock')
        self._queued = deque()
        self._sources = {}
        self._active = None
        self._release_at = None
        self._press_at = None

    def _advance(self, now):
        if self._active is not None:
            if not self._active.released or now < self._release_at:
                return []
            click, self._active = self._active, None
            self._release_at = None
            self._press_at = now + self.gap_seconds
            return [(click.code, 0, click.owner)]
        if self._queued and (self._press_at is None or now >= self._press_at):
            self._active = self._queued.popleft()
            self._release_at = now + self.hold_seconds
            self._press_at = None
            return [(self._active.code, 1, self._active.owner)]
        return []

    def _now(self):
        now = _seconds(self.clock(), 'Guest keypad clock')
        if now < self._last_time:
            raise ValueError('Guest keypad clock moved backwards; recreate after reset/load')
        self._last_time = now
        return now

    def paces(self, owner):
        return isinstance(owner, str) and (self.pace_keyboard or owner.startswith('Virtual:'))

    def feed(self, events):
        now = self._now()
        delivered = self._advance(now)
        for event in events:
            code, pressed, owner = event
            if not self.paces(owner):
                delivered.append(event)
                continue
            if pressed not in (0, 1):
                raise ValueError('Keypad action must be zero or one')
            if pressed:
                if owner not in self._sources:
                    click = _Click(code, owner)
                    self._sources[owner] = click
                    self._queued.append(click)
            else:
                click = self._sources.pop(owner, None)
                if click is not None:
                    click.released = True
            delivered.extend(self._advance(now))
        return delivered

    def cancel(self, predicate=None):
        if predicate is not None:
            if not callable(predicate):
                raise ValueError('Keypad cancellation predicate must be callable')
            matches = lambda click: predicate(click.code, click.owner)
            active = self._active if self._active is not None and matches(self._active) else None
            self._queued = deque(click for click in self._queued if not matches(click))
            self._sources = {owner: click for owner, click in self._sources.items() if not matches(click)}
            if active is None:
                return []
            now = self._now()
            self._active = self._release_at = None
            self._press_at = now + self.gap_seconds
            return [(active.code, 0, active.owner)]
        active, self._active = self._active, None
        self._queued.clear()
        self._sources.clear()
        self._release_at = self._press_at = None
        return [] if active is None else [(active.code, 0, active.owner)]
