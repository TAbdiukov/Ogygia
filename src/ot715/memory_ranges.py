"""Observed four-range configuration bank; physical operation is unknown.

Original 03CEFADC writes split start/end addresses then sets one mask bit.
The optional zero mask reset is provisional cold-board policy. No completion,
data transfer, comparison outcome or interrupt is fabricated by these writes.
"""
from phoneemu.errors import Trap


class MemoryRangeControl:
    CONFIG = 0x06004800
    MASK = 0x06004844
    RANGE_WORDS = tuple(range(0x06004804, 0x06004844, 4))
    REGISTERS = (CONFIG,) + RANGE_WORDS + (MASK,)
    MMIO_RANGES = tuple((address, address + 2) for address in REGISTERS)

    def __init__(self, trace=None, context=None, *, mask_reset=None):
        if mask_reset is not None and (type(mask_reset) is not int or mask_reset != 0):
            raise ValueError('OT715 memory-range mask reset must be explicitly zero or unknown')
        self.trace, self.context = trace, context
        self.mask_reset = mask_reset
        self.values = {} if mask_reset is None else {self.MASK: mask_reset}
        self.written = set()
        self.writes = 0

    @classmethod
    def contains(cls, address):
        return any(start <= address < end for start, end in cls.MMIO_RANGES)

    handles = contains

    @staticmethod
    def range_registers(index):
        if type(index) is not int or not 0 <= index < 4:
            raise ValueError('OT715 memory-range index must be 0..3')
        # Four native pointer arrays: start-low/high, then end-low/high.
        return tuple(base + 4 * index for base in
                     (0x06004824, 0x06004834, 0x06004804, 0x06004814))

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('memory_range', event, **(context | fields))

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 2:
            raise Trap(f'OT715 memory-range unsupported register/width {address:#010x}/{width}')

    def read(self, address, width):
        self._check(address, width)
        if address not in self.values:
            raise Trap(f'OT715 memory-range unknown initial configuration {address:#010x}')
        if address == self.MASK and address not in self.written:
            self._event('provisional_mask_reset', value=self.values[address], confidence='TENTATIVE')
        return self.values[address]

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 memory-range configuration must fit a halfword')
        if address == self.CONFIG and value & ~0x7F:
            raise Trap('OT715 memory-range configuration bits outside native 007F are unknown')
        if address == self.MASK:
            if value & ~0xF:
                raise Trap('OT715 memory-range mask bits outside the four native ranges are unknown')
            for index in range(4):
                if value & (1 << index) and not all(
                        register in self.written for register in self.range_registers(index)):
                    raise Trap(f'OT715 memory-range {index} selected before all four address halves were written')
        self.values[address] = value
        self.written.add(address)
        self.writes += 1
        self._event('configuration_write', address=address, value=value,
                    operation='retained configuration; physical effect UNKNOWN')

    def snapshot(self):
        ranges = {}
        for index in range(4):
            registers = self.range_registers(index)
            if all(register in self.written for register in registers):
                low, high, end_low, end_high = (self.values[register] for register in registers)
                ranges[index] = dict(start=low | high << 16, end=end_low | end_high << 16)
        return dict(mask_reset=self.mask_reset, writes=self.writes, ranges=ranges,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    limitation='configuration only; physical accelerator, completion and IRQ behavior unknown')
