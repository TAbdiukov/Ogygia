"""Guest-clock pacing for complete on-screen keypad clicks."""
from fractions import Fraction

import pytest

from phoneemu.keypad_clicks import KeypadClicks


class Clock:
    def __init__(self, now=0):
        self.now = now

    def __call__(self):
        return self.now


def click(key):
    return [(key, 1, 'Virtual:' + str(key)), (key, 0, 'Virtual:' + str(key))]


def test_complete_click_in_one_poll_has_guest_hold_and_release_gap():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, second = click('*'), click('#')
    assert queue.feed(first + second) == [first[0]]
    clock.now = 0.099
    assert queue.feed([]) == []
    clock.now = 0.1
    assert queue.feed([]) == [first[1]]
    clock.now = 0.199
    assert queue.feed([]) == []
    clock.now = 0.2
    assert queue.feed([]) == [second[0]]
    clock.now = 0.3
    assert queue.feed([]) == [second[1]]
    clock.now = 1
    assert queue.feed([]) == []


@pytest.mark.parametrize('keys', ['*#06#', '11111'])
def test_fast_dial_sequence_preserves_every_click_in_order(keys):
    clock = Clock()
    queue = KeypadClicks(clock)
    expected = [event for key in keys for event in click(key)]
    actual = queue.feed(expected)
    for step in range(1, len(expected)):
        clock.now = Fraction(step, 10)
        actual.extend(queue.feed([]))
    assert actual == expected
    clock.now += 1
    assert queue.feed([]) == []


def test_no_guest_progress_cannot_consume_a_short_click():
    clock = Clock(100)
    queue = KeypadClicks(clock)
    events = click(6)
    assert queue.feed(events) == [events[0]]
    for _ in range(100):
        assert queue.feed([]) == []
    clock.now = Fraction(1001, 10)
    assert queue.feed([]) == [events[1]]


def test_long_host_hold_waits_for_actual_release():
    clock = Clock()
    queue = KeypadClicks(clock)
    down, up = click('1')
    assert queue.feed([down]) == [down]
    clock.now = 0.5
    assert queue.feed([]) == []
    assert queue.feed([up]) == [up]


def test_keyboard_ownership_passes_through_while_virtual_click_waits():
    clock = Clock()
    queue = KeypadClicks(clock)
    keyboard = [(1, 1, 'Digit1'), (1, 0, 'Digit1')]
    down, up = click(1)
    assert queue.feed([down, keyboard[0], up, keyboard[1]]) == [down, *keyboard]
    clock.now = 0.1
    assert queue.feed([]) == [up]
    assert queue.cancel() == []


def test_delayed_poll_starts_each_interval_when_delivered():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, second = click(1), click(2)
    assert queue.feed(first + second) == [first[0]]
    clock.now = 10
    assert queue.feed([]) == [first[1]]
    assert queue.feed([]) == []
    clock.now = 10.1
    assert queue.feed([]) == [second[0]]
    assert queue.feed([]) == []
    clock.now = 10.2
    assert queue.feed([]) == [second[1]]


def test_overlapping_virtual_sources_serialize_without_losing_their_releases():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, second = click('up'), click('1')
    assert queue.feed([first[0], second[0], first[1], second[1]]) == [first[0]]
    clock.now = 0.1
    assert queue.feed([]) == [first[1]]
    clock.now = 0.2
    assert queue.feed([]) == [second[0]]
    clock.now = 0.3
    assert queue.feed([]) == [second[1]]


def test_duplicate_down_and_unmatched_up_do_not_add_clicks():
    clock = Clock()
    queue = KeypadClicks(clock)
    down, up = click('1')
    assert queue.feed([up, down, down, up, up]) == [down]
    clock.now = 0.1
    assert queue.feed([]) == [up]
    clock.now = 1
    assert queue.feed([]) == []


def test_cancel_releases_delivered_owner_and_discards_complete_queued_clicks():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, second = click('1'), click('2')
    assert queue.feed(first + second) == [first[0]]
    assert queue.cancel() == [first[1]]
    assert queue.cancel() == []
    clock.now = 10
    assert queue.feed([]) == []
    assert queue.feed(second) == [second[0]]
    assert queue.cancel() == [second[1]]


def test_cancel_during_release_gap_drops_undelivered_presses():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, second = click('1'), click('2')
    assert queue.feed(first + second) == [first[0]]
    clock.now = 0.1
    assert queue.feed([]) == [first[1]]
    assert queue.cancel() == []
    clock.now = 1
    assert queue.feed([]) == []


def test_selective_cancel_releases_active_direction_and_keeps_queued_digit():
    clock = Clock()
    queue = KeypadClicks(clock)
    direction, digit = click('up'), click('1')
    assert queue.feed(direction + digit) == [direction[0]]
    clock.now = 0.01
    assert queue.cancel(lambda code, owner: owner == 'Virtual:up') == [direction[1]]
    clock.now = 0.109
    assert queue.feed([]) == []
    clock.now = 0.11
    assert queue.feed([]) == [digit[0]]
    clock.now = 0.21
    assert queue.feed([]) == [digit[1]]


def test_selective_cancel_keeps_active_digit_hold_and_removes_later_directions():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, direction, second = click('1'), click('up'), click('2')
    assert queue.feed(first + direction + second) == [first[0]]
    clock.now = 0.01
    assert queue.cancel(lambda code, owner: owner == 'Virtual:up') == []
    clock.now = 0.099
    assert queue.feed([]) == []
    clock.now = 0.1
    assert queue.feed([]) == [first[1]]
    clock.now = 0.2
    assert queue.feed([]) == [second[0]]
    clock.now = 0.3
    assert queue.feed([]) == [second[1]]
    clock.now = 1
    assert queue.feed([]) == []


def test_selective_cancel_preserves_existing_gap_and_remaining_raw_hold():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, direction, second = click('1'), click('up'), click('2')
    assert queue.feed(first + [direction[0], second[0]]) == [first[0]]
    clock.now = 0.1
    assert queue.feed([]) == [first[1]]
    clock.now = 0.15
    assert queue.cancel(lambda code, owner: owner == 'Virtual:up') == []
    assert queue.feed([direction[1]]) == []
    clock.now = 0.2
    assert queue.feed([]) == [second[0]]
    clock.now = 0.4
    assert queue.feed([]) == []
    assert queue.feed([second[1]]) == [second[1]]


def test_selective_cancel_accepts_code_predicate_and_frees_removed_owner():
    clock = Clock()
    queue = KeypadClicks(clock)
    first, direction = click(1), click(12)
    assert queue.feed(first + [direction[0]]) == [first[0]]
    assert queue.cancel(lambda code, owner: code == 12) == []
    # A removed raw source must not suppress a subsequent fresh click.
    assert queue.feed(direction) == []
    clock.now = 0.1
    assert queue.feed([]) == [first[1]]
    clock.now = 0.2
    assert queue.feed([]) == [direction[0]]
    clock.now = 0.3
    assert queue.feed([]) == [direction[1]]


def test_clock_restart_requires_new_scheduler():
    clock = Clock(10)
    queue = KeypadClicks(clock)
    clock.now = 0
    with pytest.raises(ValueError, match='backwards'):
        queue.feed([])
    assert KeypadClicks(clock).feed(click('1')) == [click('1')[0]]


@pytest.mark.parametrize('value', [0, -1, float('inf'), float('nan'), True, '0.1'])
@pytest.mark.parametrize('field', ['hold_seconds', 'gap_seconds'])
def test_intervals_require_positive_finite_seconds(value, field):
    with pytest.raises(ValueError):
        KeypadClicks(Clock(), **{field: value})
