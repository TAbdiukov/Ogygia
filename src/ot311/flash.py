"""OT-311 descriptor-window NOR command device.

Native program code at the relocated copy of 0x03C2890C writes AMD-style
halfword cycles: reset 0xF0, unlock 0xAA/0x55 at +0xAAA/+0x554, program 0xA0,
block unlock 0x60/0xD0, and erase setup 0x80 followed by 0x30. Unlock cycles
for the second 64 KiB region are issued at the first region base, so the
window shares one command state. The poll waits until the target halfword
equals the programmed value, or until DQ5 is set. Chip identity remains
UNKNOWN. Program and erase complete before the next guest read; that timing
is a labelled virtual choice.
"""
from phoneemu.errors import Trap


UNLOCK_AA = 0xAAA
UNLOCK_55 = 0x554
REGION_SIZE = 0x10000


class DescriptorNor:
    def __init__(self, machine, base, size, *, region_size=REGION_SIZE):
        if size % region_size or region_size < 0x1000:
            raise ValueError('OT311 NOR window must contain whole regions')
        self.machine = machine
        self.base = base
        self.size = size
        self.region_size = region_size
        self.data = bytearray(b'\xff' * size)
        self.state = 'ARRAY'
        self.programs = 0
        self.erases = 0
        self.last_change = None
        self.trace_enabled = False

    def _region(self, address):
        if not self.base <= address < self.base + self.size:
            raise Trap(f'OT311 NOR access outside window {address:#010x}')
        return (address - self.base) // self.region_size

    def _unlock_aa(self, address):
        return (address - self.base) % self.region_size == UNLOCK_AA

    def _unlock_55(self, address):
        return (address - self.base) % self.region_size == UNLOCK_55

    def read(self, address, size):
        if size not in (1, 2, 4) or address % size:
            raise Trap(f'Unsupported OT311 NOR read width {address:#010x}/{size}')
        if address + size > self.base + self.size:
            raise Trap(f'OT311 NOR read crosses window {address:#010x}/{size}')
        offset = address - self.base
        value = int.from_bytes(self.data[offset:offset + size], 'little')
        if self.trace_enabled:
            self.machine.trace('nor', 'read', address=address, width=size, value=value,
                               state=self.state, confidence='STRONG INFERENCE')
        return value

    def write(self, address, size, value):
        if size != 2 or address % 2:
            raise Trap(f'OT311 NOR command store must be an aligned halfword: '
                       f'{address:#010x}/{size}')
        self._region(address)
        command = value & 0xFFFF
        self.last_change = None
        if self.trace_enabled:
            self.machine.trace('nor', 'write', address=address, value=command,
                               state=self.state, confidence='STRONG INFERENCE')
        if self.state == 'PROGRAM':
            self._program(address, command)
            self.state = 'ARRAY'
            return
        if command in (0xF0, 0xFF):
            self.state = 'ARRAY'
            return
        if self.state == 'ARRAY' and command == 0xAA and self._unlock_aa(address):
            self.state = 'UNLOCK1'
            return
        if self.state == 'UNLOCK1' and command == 0x55 and self._unlock_55(address):
            self.state = 'UNLOCK2'
            return
        if self.state == 'UNLOCK2' and self._unlock_aa(address):
            if command == 0xA0:
                self.state = 'PROGRAM'
                return
            if command == 0x80:
                self.state = 'ERASE_UNLOCK1'
                return
            if command == 0x60:
                self.state = 'BLOCK'
                return
            raise Trap(f'OT311 NOR unknown command {command:#06x} at {address:#010x}')
        if self.state == 'BLOCK' and command == 0xD0:
            # Native probe issues 0x60 then 0xD0. No lock set is established
            # for this window, so the pair returns to array mode unchanged.
            self.state = 'ARRAY'
            if self.trace_enabled:
                self.machine.trace('nor', 'block_unlock', address=address,
                                   confidence='TENTATIVE',
                                   policy='empty virtual lock set')
            return
        if self.state == 'ERASE_UNLOCK1' and command == 0xAA and self._unlock_aa(address):
            self.state = 'ERASE_UNLOCK2'
            return
        if self.state == 'ERASE_UNLOCK2' and command == 0x55 and self._unlock_55(address):
            self.state = 'ERASE_CONFIRM'
            return
        if self.state == 'ERASE_CONFIRM' and command == 0x30:
            self._erase_region(address)
            self.state = 'ARRAY'
            return
        raise Trap(f'OT311 NOR unexpected store {command:#06x} at {address:#010x} '
                   f'in state {self.state}')

    def _program(self, address, value):
        offset = address - self.base
        current = int.from_bytes(self.data[offset:offset + 2], 'little')
        programmed = current & value
        if programmed != value:
            raise Trap(f'OT311 NOR program attempted 0-to-1 at {address:#010x}: '
                       f'{current:#06x} -> {value:#06x}')
        self.data[offset:offset + 2] = programmed.to_bytes(2, 'little')
        self.programs += 1
        self.last_change = (address, 2)
        if self.trace_enabled:
            self.machine.trace('nor', 'program', address=address, value=programmed,
                               confidence='STRONG INFERENCE',
                               policy='complete before the following status read')

    def _erase_region(self, address):
        # Native erase confirm writes 0x30 at the region base. The descriptor
        # stride is 0x10000, and the first confirm cleared only that extent
        # before the following trailer programs. Smaller sectors remain UNKNOWN.
        index = self._region(address)
        start = index * self.region_size
        self.data[start:start + self.region_size] = b'\xff' * self.region_size
        self.erases += 1
        self.last_change = (self.base + start, self.region_size)
        if self.trace_enabled:
            self.machine.trace('nor', 'erase', region=index,
                               base=self.base + start, confidence='TENTATIVE',
                               policy='erase confirm clears the selected 64 KiB region')

    def snapshot(self):
        return dict(base=self.base, size=self.size, programs=self.programs,
                    erases=self.erases, state=self.state,
                    trailer0=bytes(self.data[0xFFF8:0x10000]).hex(),
                    trailer1=bytes(self.data[0x1FFF8:0x20000]).hex())
