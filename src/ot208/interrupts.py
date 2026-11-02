"""Bounded OT-208 interrupt-controller contract and explicit virtual pulses.

CONFIRMED instruction accesses: six 32-bit configuration words, full mask at
+0x1C, per-bit mask operations at +0x20/+0x24, bitmap EOI +0x2C, mode RMW at +0x30,
cause +0x40 (bit8 means no active line), and binary EOI command +0x44.
Mask direction is STRONG INFERENCE from native save/mask/unmask/restore paths.

Latched host pulses, claim-on-cause-read and tie-break order are EMULATOR
POLICY. IRQ_SENS bit1 selects a sustained active level (MT6223 section3.5).
Physical priority, latency and nested arbitration are UNKNOWN. Firmware installs and
uses its own logical-to-hardware mapping; this class never seeds that RAM.
"""
from collections import deque

from phoneemu.errors import Trap


MASK32 = 0xFFFFFFFF


class InterruptController:
    CONFIG_OFFSETS = (0, 4, 8, 0x0C, 0x10, 0x14)

    def __init__(self, *, base=0x80020000, reset_mask=MASK32, reset_mode=0,
                 priority_order=tuple(range(32)), history_limit=32):
        for name, value in (('base', base), ('reset_mask', reset_mask), ('reset_mode', reset_mode)):
            if type(value) is not int or not 0 <= value <= MASK32:
                raise ValueError(f'{name} must be an unsigned 32-bit integer')
        if base & 3 or base > MASK32 - 0x44:
            raise ValueError('base must be word aligned and contain the controller registers')
        priority_order = tuple(priority_order)
        if (len(priority_order) != 32 or any(type(line) is not int for line in priority_order)
                or set(priority_order) != set(range(32))):
            raise ValueError('priority_order must contain each hardware line 0..31 exactly once')
        if type(history_limit) is not int or history_limit <= 0:
            raise ValueError('history_limit must be a positive integer')
        self.base = base
        self.mask = reset_mask
        self.mode = reset_mode
        self.pending = 0
        self.asserted = 0
        self.active = None
        self.config = {}
        self.priority_order = priority_order
        self.recent = deque(maxlen=history_limit)

    @staticmethod
    def _line(line):
        if type(line) is not int or not 0 <= line < 32:
            raise ValueError('hardware interrupt line must be an integer in 0..31')
        return line

    def request(self, line):
        """Latch one virtual pulse, including a pulse while masked or active."""
        line = self._line(line)
        self.pending |= 1 << line
        self.recent.append(dict(operation='request', line=line))

    def set_level(self, line, asserted):
        """Set a device request; True represents its active-low input.

        Edge mode captures only a new assertion. A level remains eligible
        after EOI until withdrawn. Latched pulses are tracked separately.
        """
        line = self._line(line)
        if type(asserted) is not bool:
            raise ValueError('interrupt assertion must be boolean')
        bit = 1 << line
        previous = bool(self.asserted & bit)
        if asserted:
            self.asserted |= bit
            if not previous and not self.mode & bit:
                self.pending |= bit
        else:
            self.asserted &= ~bit & MASK32
        if previous != asserted:
            self.recent.append(dict(operation='level', line=line, asserted=asserted))

    @property
    def requests(self):
        return self.pending | (self.asserted & self.mode)

    @property
    def can_deliver(self):
        return self.active is None and bool(self.requests & ~self.mask & MASK32)

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 interrupt {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}, active={self.active!r}')

    def _access(self, address, width, operation, value=None):
        self.recent.append(dict(operation=operation, address=address, width=width, value=value))
        if (type(address) is not int or address & 3 or
                type(width) is not int or width != 4):
            self._reject(address, width, operation, value)
        if value is not None and (type(value) is not int or not 0 <= value <= MASK32):
            self._reject(address, width, operation, value)
        return address - self.base

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset in self.CONFIG_OFFSETS and offset in self.config:
            return self.config[offset]
        if offset == 0x1C:
            return self.mask
        if offset == 0x30:
            return self.mode
        if offset == 0x40:
            if self.active is None:
                eligible = self.requests & ~self.mask & MASK32
                self.active = next((line for line in self.priority_order if eligible & (1 << line)), None)
                if self.active is not None:
                    self.pending &= ~(1 << self.active)
            return 0x100 if self.active is None else self.active
        self._reject(address, width, 'read')

    def write(self, address, width, value):
        offset = self._access(address, width, 'write', value)
        if offset in self.CONFIG_OFFSETS:
            self.config[offset] = value
        elif offset == 0x1C:
            self.mask = value
        elif offset == 0x20:
            self.mask &= ~value & MASK32
        elif offset == 0x24:
            self.mask |= value
        elif offset == 0x2C:
            self.pending &= ~value & MASK32
            if self.active is not None and value & (1 << self.active):
                self.active = None
        elif offset == 0x30:
            self.mode = value
        elif offset == 0x44:
            if value > 31:
                self._reject(address, width, 'binary EOI code', value)
            # IRQ_EOI2 is the binary-coded form of bitmap IRQ_EOI, not an
            # assertion that the selected line must still be in service.
            # Native device handlers can issue bitmap EOI before the common
            # dispatcher repeats the command through this binary alias.
            self.pending &= ~(1 << value) & MASK32
            if self.active == value:
                self.active = None
        else:
            self._reject(address, width, 'write', value)

    def snapshot(self):
        return dict(mask=self.mask, mode=self.mode, pending=self.pending, active=self.active,
                    asserted=self.asserted, requests=self.requests,
                    config=dict(self.config), priority_order=list(self.priority_order),
                    can_deliver=self.can_deliver,
                    policy='virtual-pulses-and-device-levels-claim-on-cause-read',
                    physical_timing_and_priority='UNKNOWN',
                    recent=[dict(event) for event in self.recent])
