"""Strict OT-311 MMIO bus. Unknown reads trap; writes retain exact bytes."""
from collections import deque

from phoneemu.errors import Trap

from .hardware import MMIO_BASE, MMIO_SIZE


RESET_CAUSE = 0x06000818
COLD_FLAGS = 0x0600080C
BOARD_STATUS = 0x060080D4


class Devices:
    def __init__(self, machine, *, reset_cause=1, cold_memory_flags=0, board_status=0,
                 trace_mmio=True):
        self.machine = machine
        self.reset_cause = reset_cause
        self.cold_memory_flags = cold_memory_flags
        self.board_status = board_status
        self.shadow = {}
        self.recent = deque(maxlen=64)
        self.reads = 0
        self.writes = 0
        self.trace_mmio = trace_mmio

    def _record(self, operation, address, size, value, known):
        pc, cpsr = self.machine.cpu.execution_position()
        row = dict(operation=operation, address=address, width=size, value=value,
                   known=known, pc=pc, state='Thumb' if cpsr & 32 else 'ARM')
        self.recent.append(row)
        if self.trace_mmio or not known:
            self.machine.trace('mmio', 'access', **row)

    def _shadow_read(self, address, size):
        value = 0
        for index in range(size):
            byte = self.shadow.get(address + index)
            if byte is None:
                return None
            value |= byte << (8 * index)
        return value

    def read(self, address, size):
        self.reads += 1
        if size not in (1, 2, 4) or address % size:
            self._record('read', address, size, None, False)
            raise Trap(f'Unsupported OT311 MMIO read width {address:#010x}/{size}')
        if RESET_CAUSE <= address < RESET_CAUSE + 2 and address + size <= RESET_CAUSE + 2:
            value = (self.reset_cause >> (8 * (address - RESET_CAUSE))) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            self.machine.trace('mmio', 'reset_cause', address=address, width=size, value=value,
                               confidence='TENTATIVE',
                               policy='cold reset; physical cause encoding UNKNOWN')
            return value
        if (COLD_FLAGS <= address < COLD_FLAGS + 2
                and address + size <= COLD_FLAGS + 2):
            value = (self.cold_memory_flags >> (8 * (address - COLD_FLAGS))) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            return value
        if (BOARD_STATUS <= address < BOARD_STATUS + 2
                and address + size <= BOARD_STATUS + 2):
            value = (self.board_status >> (8 * (address - BOARD_STATUS))) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            self.machine.trace('mmio', 'board_status', address=address, width=size, value=value,
                               confidence='TENTATIVE',
                               policy='cold boot sample; physical meaning UNKNOWN')
            return value
        value = self._shadow_read(address, size)
        if value is None:
            self._record('read', address, size, None, False)
            pc = self.machine.cpu.reg(15)
            raise Trap(f'Unknown OT311 MMIO read at PC={pc:#010x}, '
                       f'address={address:#010x}, width={size}; inspect preceding writes')
        self._record('read', address, size, value, False)
        return value

    def write(self, address, size, value):
        self.writes += 1
        if size not in (1, 2, 4) or address % size:
            self._record('write', address, size, value, False)
            raise Trap(f'Unsupported OT311 MMIO write width {address:#010x}/{size}')
        if not MMIO_BASE <= address or address + size > MMIO_BASE + MMIO_SIZE:
            self._record('write', address, size, value, False)
            raise Trap(f'OT311 MMIO write outside mapped window {address:#010x}/{size}')
        for index in range(size):
            self.shadow[address + index] = (value >> (8 * index)) & 255
        self._record('write', address, size, value, True)

    def snapshot(self):
        return dict(reads=self.reads, writes=self.writes, recent=list(self.recent),
                    reset_cause=self.reset_cause, cold_memory_flags=self.cold_memory_flags,
                    board_status=self.board_status)
