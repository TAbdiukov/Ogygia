"""Close an epoch at a proven fixed point of the original counter-delay loop.

Only whole native busy cycles are omitted. The counter advances through the
ordinary board epoch; registers, flags, code, return and timer state are untouched.
"""
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from .board import Board
from .machine import OT756Machine
from .rom_library import RomLibrary
from .timers import Timers

ENTRY, SIZE, LITERAL = 0x03B5E6A8, 0x40, 0x03B5E720
CODE_SHA256 = '8705f9852ae952d1bd089deb7ff1aca84ec056d59aa087bf0211ca8e76e97bf9'
NORMAL = tuple(range(0x03B5E6C2, 0x03B5E6D2, 2))
WRAP_LOW = tuple(range(0x03B5E6D4, 0x03B5E6E0, 2))
WRAP_HIGH = tuple(range(0x03B5E6D4, 0x03B5E6E4, 2))
SITES = frozenset(NORMAL + WRAP_HIGH)
_BOARD_READ, _TIMER_READ, _MACHINE_READ = Board.read, Timers.read, CoreMachine.read
_DEVICE_READ = OT756Machine.device_read


def _method(owner, name, expected):
    method = getattr(owner, name, None)
    return getattr(method, '__self__', None) is owner and getattr(method, '__func__', None) is expected


def _cmp(left, right):
    # Both operands are unsigned halfwords, so subtraction cannot overflow.
    return 0x60000000 if left == right else 0x20000000 if left > right else 0x80000000


def poll_yield_boundary(m, address, width):
    """Require a full retired cycle in this run and a whole-cycle remainder."""
    run = getattr(m, '_frame_poll_run', None)
    if (run is None or type(address) is not int or address not in SITES
            or type(width) is not int or width != 2
            or type(m) is not OT756Machine or m.profile.virtual_epoch_policy != 'instruction-budget'):
        return False
    if (type(run) is not tuple or len(run) != 2
            or any(type(value) is not int or value < 0 for value in run) or run[0] <= 0
            or type(m.instruction_entries) is not int
            or not run[1] <= m.instruction_entries <= run[1] + run[0]):
        raise Trap('OT756 counter-delay invalid run-local native budget witness')
    used = m.instruction_entries - run[1]
    cpu, board = m.cpu, m.board
    irq, timer = board.interrupts, board.timers
    if (m.pending is not None or m.device_transaction is not None or m.halted is not None
            or cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33
            or type(irq.depth) is not int or irq.depth != 0
            or type(irq.fiq_selection) is not int or irq.fiq_selection != 0
            or irq.pending_irq or irq.eligible_irq(cpu.cpsr)
            or type(board) is not Board or board.machine is not m
            or type(timer) is not Timers or timer._machine is not m
            or not _method(board, 'read', _BOARD_READ)
            or not _method(timer, 'read', _TIMER_READ)
            or not _method(m, 'read', _MACHINE_READ)
            or not _method(m, 'device_read', _DEVICE_READ)):
        return False
    if (type(timer.counter) is not int or type(timer.elapsed_ticks) is not int
            or timer.counter != timer.elapsed_ticks & timer.COUNTER_MASK):
        return False
    value, start, end = timer.counter & 0xFFFF, cpu.reg(2), cpu.reg(3)
    if (not 0 <= start <= 0xFFFF or not 0 <= end <= 0xFFFF
            or cpu.reg(0) != value or cpu.reg(1) != value or cpu.reg(4) != Timers.COUNTER_BASE):
        return False
    if start < end and start <= value <= end:
        cycle = NORMAL
        flags = (_cmp(value, start),) * 3 + (0x60000000,) * 2 + (_cmp(value, end),) * 2 + (_cmp(value, start),)
    elif start >= end and value <= end:
        cycle = WRAP_LOW
        flags = (_cmp(value, end),) * 3 + (0x60000000,) * 2 + (_cmp(value, end),)
    elif start >= end and value >= start:
        cycle = WRAP_HIGH
        flags = (_cmp(value, start),) * 3 + (0x60000000,) * 2 + (_cmp(value, end),) * 2 + (_cmp(value, start),)
    else:
        return False
    if address not in cycle:
        return False
    length, phase = len(cycle), cycle.index(address)
    remaining = run[0] - used
    if used < length or remaining < length or remaining % length or cpu.cpsr & 0xF0000000 != flags[phase]:
        return False
    retired = cycle[phase:] + cycle[:phase]
    if (m.last_instruction != (retired[-1], 2)
            or tuple(m.recent_instructions)[-length:] != tuple(
                dict(address=pc, width=2, state='Thumb') for pc in retired)):
        return False
    from .frame_clock import Source1PeriodicClock
    clock, lib = board.frame_clock, m.rom_library
    if (type(clock) is not Source1PeriodicClock or clock.machine is not m
            or not clock._poll_peers_quiescent()
            or type(lib) is not RomLibrary or lib.machine is not m):
        return False
    # Re-prove live code and its literal every time. The ROM owner's immutable
    # image proof avoids rehashing the complete external firmware on each poll.
    lib._image()
    if (sha256(lib._original(ENTRY, SIZE)).hexdigest() != CODE_SHA256
            or lib._original(LITERAL, 4) != Timers.COUNTER_BASE.to_bytes(4, 'little')
            or not any(region.base <= ENTRY and LITERAL + 4 <= region.base + region.size
                       and 'x' in region.permissions for region in m.memory.descriptors)):
        return False
    return True
