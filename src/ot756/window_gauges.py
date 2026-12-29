"""Passive OT-756 UI and NOR fields, sampled by the host window."""
from struct import unpack

from unicorn import UcError

from .boot_progress import HOME_INITIALIZERS
from .machine import LOW_RAM_END, MAIN_RAM_END
from .nor_byte_tail import QUEUE_POINTER
from .text_targets import ACTIVE_COUNT, ACTIVE_IDS, ROOTS


RECLAIM_STATE = 0x031615B8
HOME_VIEWS = frozenset(HOME_INITIALIZERS.values())


def _active_view(read):
    # The working cursor can temporarily select a lower handler. Read the
    # active stack's top row for the foreground view.
    stack = read(ACTIVE_IDS, ACTIVE_COUNT - ACTIVE_IDS + 1)
    count = stack[-1]
    if not 1 <= count <= 12 or stack[count - 1] >= 12:
        return None
    row = ROOTS + 24 * stack[count - 1]
    state = int.from_bytes(read(row + 4, 4), 'little')
    if state % 4 or not 0x03000000 <= state <= MAIN_RAM_END - 2:
        return None
    return int.from_bytes(read(state, 2), 'little')


def _storage_queue(read):
    handle = int.from_bytes(read(QUEUE_POINTER, 4), 'little')
    # The native header can be allocated in either ordinary RAM bank.
    end = handle + 0x22
    if handle % 4 or not (0x1000 <= handle < end <= LOW_RAM_END
                          or 0x03000000 <= handle < end <= MAIN_RAM_END):
        return None
    count, signature, inverse = unpack('<HHH', read(handle + 0x1C, 6))
    if signature == handle & 0xFFFF and inverse == ~handle & 0xFFFF:
        return count
    return None


def _sample(reader, read):
    try:
        return reader(read)
    except UcError:
        return None


def gauge_line(machine, epoch):
    read = machine.read
    view = _sample(_active_view, read)
    queue = _sample(_storage_queue, read)
    reclaim = _sample(lambda ram: ram(RECLAIM_STATE, 1)[0], read)
    view_label = '—' if view is None else f'0x{view:04X}'
    if view in HOME_VIEWS:
        view_label = f'Home ({view_label})'
    return (f'epoch {epoch} | view {view_label} | '
            f'queue {queue if queue is not None else "—"} | '
            f'reclaim {reclaim if reclaim is not None else "—"}')
