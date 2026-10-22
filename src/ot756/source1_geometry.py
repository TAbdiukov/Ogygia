"""Scalar Source1 sibling geometry; native frame bounds belong to the clock.

Sibling journals can outlive the clock's retained service journal.  Their
existing SP plus a nested-only depth therefore retain geometry independently,
without reopening expired IRQ or task memory.  Depth-one shapes stay unchanged.
"""


def fields(owner):
    return ({'irq_depth': owner['irq_depth']} if type(owner) is dict
            and 'irq_depth' in owner else {})


def keys(base, record):
    return set(base) | ({'irq_depth'} if type(record) is dict and 'irq_depth' in record else set())


def frame_sp(clock, canonical, record=None):
    from .frame_clock import HANDLER_SP,Source1PeriodicClock
    if type(clock) is not Source1PeriodicClock:
        from phoneemu.errors import Trap
        raise Trap('OT756 Source1 sibling geometry has a foreign clock owner')
    if record is None:
        return clock._frame_sp(canonical)
    sp = record.get('sp') if type(record) is dict else None
    if type(sp) is not int:
        clock._fail('sibling frame lacks typed retained SP')
    owner = dict(sp=sp+HANDLER_SP-canonical, **fields(record))
    return clock._frame_sp(canonical, owner)


def same_owner(clock, canonical, record):
    return (frame_sp(clock, canonical, record) == frame_sp(clock, canonical)
            and fields(record) == fields(clock.handler))


def current_depth(clock, owner=None):
    owner=clock.handler if owner is None else owner
    return (clock._ram(0x2D35, 1)
            and clock.machine.read(0x2D35, 1) == bytes((owner.get('irq_depth', 1),)))
