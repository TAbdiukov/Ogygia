"""Opt-in backing for the original Openwave allocator in an active WAP session."""

from dataclasses import replace
from struct import pack, unpack

from phoneemu.memory import MemoryRegion
from .firmware import IMAGE_SHA256


BASE, SIZE = 0x04000000, 0x100000
END = BASE + SIZE
REGION = MemoryRegion(BASE, SIZE, 'OT756 virtual Openwave arena', 'rw', 0)
HEAP = 0x03398628
FREE_LIST = HEAP + 0x10
WALK_HEAD = HEAP + 0x20
HANDLE_BYTES = 0x7800
BLOCK_HEADER = 12
END_TAG = 2


def owns_span(machine, start, size):
    return (BASE <= start < start + size <= END - 4
            and getattr(getattr(machine, 'profile', None), 'large_openwave_heap', False)
            and REGION in machine.memory.descriptors)


def stock_ranges(machine):
    main, main_size, auxiliary, auxiliary_size = unpack('<4I', machine.read(HEAP, 16))
    ranges = ((main + HANDLE_BYTES, main + main_size - 4), (auxiliary, auxiliary + auxiliary_size - 4))
    if (main_size != 614400 or auxiliary_size != 262144 or main < 0x03000000
            or any(start % 4 or not 0x03000000 <= start < end < 0x033CEBB8 for start, end in ranges)
            or not (ranges[0][1] < ranges[1][0] or ranges[1][1] < main)):
        raise ValueError('Openwave arena requires both original disjoint browser regions')
    return ranges


def _terminal(machine, ranges):
    first, second = ranges
    head = machine.u32(WALK_HEAD)
    if head == second[0]:
        first, second = second, first
    if head != first[0] or machine.u32(first[1]) != (second[0] | END_TAG):
        raise ValueError('Openwave browser region chain differs from the original two-region layout')
    return second[1]


def _free_tail(machine, ranges):
    prior, entry = FREE_LIST, machine.u32(FREE_LIST + 8)
    seen = set()
    while entry != FREE_LIST:
        if (entry in seen or entry % 4
                or not any(start <= entry <= end - BLOCK_HEADER for start, end in ranges)):
            raise ValueError('Invalid Openwave free-list block address')
        seen.add(entry)
        size, previous, following = unpack('<3I', machine.read(entry, BLOCK_HEADER))
        if (size % 4 or size < BLOCK_HEADER or previous != prior
                or not any(start <= entry < entry + size <= end for start, end in ranges)):
            raise ValueError('Invalid Openwave free-list block header')
        prior, entry = entry, following
    if machine.u32(FREE_LIST + 4) != prior:
        raise ValueError('Invalid Openwave free-list tail')
    return prior


def validate(machine):
    if not getattr(getattr(machine, 'profile', None), 'large_openwave_heap', False):
        return
    if machine.firmware.sha256 != IMAGE_SHA256 or not machine.remapped:
        raise ValueError('Saved Openwave arena requires the initialized TH42V-3EALRU1 firmware')
    ranges = stock_ranges(machine)
    if (REGION not in machine.memory.descriptors or machine.u32(_terminal(machine, ranges)) != (BASE | END_TAG)
            or machine.u32(END - 4) != END_TAG):
        raise ValueError('Saved Openwave arena is detached from the native allocator chain')
    _free_tail(machine, ranges + ((BASE, END - 4),))


def extend(machine):
    """Append a free extent at a stopped, idle browser boundary."""
    if machine.profile.large_openwave_heap:
        validate(machine)
        return
    if (machine.firmware.sha256 != IMAGE_SHA256 or not machine.remapped
            or machine.pending is not None or machine.device_transaction is not None
            or machine._frame_poll_run is not None or machine.halted is not None):
        raise ValueError('Openwave arena requires the stopped, original TH42V-3EALRU1 browser')
    ranges = stock_ranges(machine)
    terminal = _terminal(machine, ranges)
    if machine.u32(terminal) != END_TAG:
        raise ValueError('Openwave stock allocator chain has an unexpected continuation')
    tail = _free_tail(machine, ranges)
    profile = machine.profile
    machine.memory.map(REGION)
    try:
        machine.write(BASE, pack('<3I', SIZE - 4, tail, FREE_LIST))
        machine.w32(END - 4, END_TAG)
        machine.w32(terminal, BASE | END_TAG)
        machine.w32(tail + 8, BASE)
        machine.w32(FREE_LIST + 4, BASE)
        machine.profile = replace(profile, large_openwave_heap=True)
        validate(machine)
    except BaseException:
        machine.w32(FREE_LIST + 4, tail)
        machine.w32(tail + 8, FREE_LIST)
        machine.w32(terminal, END_TAG)
        machine.memory.unmap(BASE)
        machine.profile = profile
        raise
    machine.trace('host', 'openwave_arena_extended', base=BASE, bytes=SIZE)
