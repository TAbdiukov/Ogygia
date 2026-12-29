"""Read the OT-756 native storage queue and reclaim phase from ordinary RAM."""
from struct import unpack

from unicorn import UcError

from .machine import LOW_RAM_END, MAIN_RAM_END
from .nor_byte_tail import QUEUE_POINTER


RECLAIM_STATE = 0x031615B8
# Native reclaim enters states 1–4 before publishing idle (5).
RECLAIM_ACTIVE = frozenset((1, 2, 3, 4))


def _queue_length(read):
    handle = int.from_bytes(read(QUEUE_POINTER, 4), 'little')
    end = handle + 0x22
    if handle % 4 or not (0x1000 <= handle < end <= LOW_RAM_END
                          or 0x03000000 <= handle < end <= MAIN_RAM_END):
        return None
    count, signature, inverse = unpack('<HHH', read(handle + 0x1C, 6))
    if (signature, inverse) == (handle & 0xFFFF, ~handle & 0xFFFF):
        return count
    return None


def read_queue_length(read):
    try:
        return _queue_length(read)
    except UcError:
        return None


def read_storage_status(read):
    """Return optional queue length and reclaim phase without calling guest code."""
    queue = read_queue_length(read)
    try:
        reclaim = read(RECLAIM_STATE, 1)[0]
    except UcError:
        reclaim = None
    return queue, reclaim
