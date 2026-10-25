"""Exact virtual frame grids; original counters and native timer units differ.

The corrected grid joins the firmware's 32768-count time unit to its 650/3
frame conversion. It establishes a relative compatibility rate, not CPU MHz
or a recovered oscillator. Legacy archives keep their original 1024-tick grid.
"""

LEGACY = 'legacy1024'
COUNTER = 'counter32768'
COUNTER_NUMERATOR, COUNTER_DENOMINATOR = 49152, 325


def corrected(profile):
    value = getattr(profile, 'virtual_frame_timebase', LEGACY)
    if type(value) is not str or value != LEGACY and value != COUNTER:
        raise ValueError('OT756 frame timebase requires legacy1024 or counter32768')
    return value == COUNTER


def frames_since(clock, ticks, origin):
    """Count completed frame boundaries using integer floor, without drift."""
    if type(ticks) is not int or type(origin) is not int:
        raise ValueError('OT756 frame clock ticks/origin require exact integers')
    delta = ticks-origin
    if corrected(getattr(clock.machine, 'profile', None)):
        return delta*COUNTER_DENOMINATOR//COUNTER_NUMERATOR
    return delta//1024


def ticks_for_frame(clock, frame, origin):
    """First counter tick at or beyond a frame boundary, using integer ceil."""
    if type(frame) is not int or type(origin) is not int:
        raise ValueError('OT756 frame clock frame/origin require exact integers')
    if corrected(getattr(clock.machine, 'profile', None)):
        return origin+(frame*COUNTER_NUMERATOR+COUNTER_DENOMINATOR-1)//COUNTER_DENOMINATOR
    return origin+frame*1024
