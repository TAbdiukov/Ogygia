"""Passive OT-756 UI and NOR fields, sampled by the host window."""
from unicorn import UcError

from .machine import MAIN_RAM_END
from .storage_status import read_storage_status
from .text_targets import ACTIVE_COUNT, ACTIVE_IDS, ROOTS
from .view_names import format_view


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


def gauge_line(machine, epoch):
    read = machine.read
    try:
        view = _active_view(read)
    except UcError:
        view = None
    queue, reclaim = read_storage_status(read)
    return (f'queue {queue if queue is not None else "—"} | '
            f'reclaim {reclaim if reclaim is not None else "—"} | view {format_view(view)} | epoch {epoch}')
