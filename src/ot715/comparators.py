"""Bounded disabled E2 comparator bank; active matching remains unsupported.

Eight split-u32 slots and paired packed controls are confirmed by native
03CEF4B8/4DA. A debug/address-comparator role is a strong inference. Empty
status is exposed only after the original all-zero initialization and while
both controls remain disabled; this does not assume clear-on-read semantics.
"""
from phoneemu.errors import Trap


class ComparatorBank:
    STATUS = 0x0600E210
    SLOTS = tuple(range(0x0600E258, 0x0600E298, 4))
    CONTROLS = (0x0600E298, 0x0600E29C)
    CONFIGURATION = SLOTS + CONTROLS
    REGISTERS = (STATUS,) + CONFIGURATION
    MMIO_RANGES = tuple((address, address + 2) for address in REGISTERS)

    def __init__(self, trace=None, context=None):
        self.trace, self.context = trace, context
        self.values = {}
        self.initialized = False
        self.writes = self.status_reads = 0

    @classmethod
    def contains(cls, address):
        return any(start <= address < end for start, end in cls.MMIO_RANGES)

    handles = contains

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 2:
            raise Trap(f'OT715 comparator unsupported register/width {address:#010x}/{width}')

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('comparator', event, **(context | fields))

    def read(self, address, width):
        self._check(address, width)
        if address == self.STATUS:
            if not self.initialized or any(self.values.get(control) != 0 for control in self.CONTROLS):
                raise Trap('OT715 comparator status is unknown before complete disabled initialization')
            self.status_reads += 1
            self._event('disabled_status', address=address, value=0,
                        confidence='STRONG INFERENCE no events while both comparator controls are disabled')
            return 0
        if address not in self.values:
            raise Trap(f'OT715 comparator unknown initial configuration {address:#010x}')
        return self.values[address]

    def write(self, address, width, value):
        self._check(address, width)
        if address == self.STATUS:
            raise Trap('OT715 comparator status write/acknowledgement semantics are unknown')
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 comparator configuration must fit a halfword')
        if address in self.CONTROLS and value:
            self._event('unsupported_control', address=address, value=value)
            raise Trap(f'OT715 comparator active control unsupported at {address:#010x}: {value:#06x}; '
                       'matching conditions and IRQ acknowledgement require evidence')
        self.values[address] = value
        self.writes += 1
        self._event('configuration_write', address=address, value=value)
        if not self.initialized and all(self.values.get(register) == 0 for register in self.CONFIGURATION):
            self.initialized = True
            self._event('disabled_initialized', configuration_halfwords=len(self.CONFIGURATION))

    def snapshot(self):
        return dict(initialized=self.initialized, writes=self.writes, status_reads=self.status_reads,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    limitation='disabled configuration only; active matching, IRQ and clear-on-read unknown')
