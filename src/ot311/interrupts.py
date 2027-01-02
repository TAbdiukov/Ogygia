"""OT-311 interrupt controller.

Native reset masks every source at 0x06002898/9C. The copied IRQ stub at
low 0x3C reads pending halves 0x060028A8/AC, selects a source, and calls
the handler table at 0x3FD0. Missing-window helpers 0x03DFC1F2/0x03DFC1D0
take the same source-bit masks. Pending reads return masked pending bits.
"""
from phoneemu.errors import Trap


class InterruptController:
    BASE = 0x06002800
    SOURCE_COUNT = 32
    SOURCE_MASK = (1 << SOURCE_COUNT) - 1
    MASK_CLEAR_LOW = BASE + 0x90
    MASK_CLEAR_HIGH = BASE + 0x94
    MASK_SET_LOW = BASE + 0x98
    MASK_SET_HIGH = BASE + 0x9C
    PENDING_LOW = BASE + 0xA8
    PENDING_HIGH = BASE + 0xAC
    SOFTWARE_TRIGGER = BASE + 0xB8
    SOFTWARE_SOURCE = 19
    REGISTERS = (
        MASK_CLEAR_LOW, MASK_CLEAR_HIGH, MASK_SET_LOW, MASK_SET_HIGH,
        PENDING_LOW, PENDING_HIGH, SOFTWARE_TRIGGER,
    )

    def __init__(self, trace=None):
        self.trace = trace
        self.pending = 0
        self.mask = self.SOURCE_MASK
        self.shadow = {}

    @classmethod
    def contains(cls, address):
        return address in cls.REGISTERS

    def _event(self, event, **fields):
        if self.trace:
            self.trace('irq', event, pending=self.pending, mask=self.mask, **fields)

    def set_line(self, source, asserted):
        if not 0 <= source < self.SOURCE_COUNT:
            raise ValueError(f'OT311 IRQ source must be 0..31, got {source}')
        bit = 1 << source
        if asserted:
            if not self.pending & bit:
                self.pending |= bit
                self._event('pending_set', source=source)
        elif self.pending & bit:
            self.pending &= ~bit
            self._event('pending_clear', source=source)

    def mask_set(self, bits):
        self.mask = (self.mask | (bits & self.SOURCE_MASK)) & self.SOURCE_MASK
        self._event('mask_set', bits=bits & self.SOURCE_MASK)

    def mask_clear(self, bits):
        self.mask = (self.mask & ~(bits & self.SOURCE_MASK)) & self.SOURCE_MASK
        self._event('mask_clear', bits=bits & self.SOURCE_MASK)

    @property
    def irq_pending(self):
        return self.pending & ~self.mask & self.SOURCE_MASK

    def irq_asserted(self, inhibit_depth):
        return bool(self.irq_pending) and inhibit_depth == 0

    def read(self, address, width):
        if width != 2 or address not in (self.PENDING_LOW, self.PENDING_HIGH):
            raise Trap(f'OT311 IRQ unsupported read {address:#010x}/{width}')
        value = (self.irq_pending >> (16 if address == self.PENDING_HIGH else 0)) & 0xFFFF
        return value

    def write(self, address, width, value):
        if width != 2 or address not in self.REGISTERS:
            raise Trap(f'OT311 IRQ unsupported write {address:#010x}/{width}')
        if address in (self.PENDING_LOW, self.PENDING_HIGH):
            raise Trap(f'OT311 IRQ pending write is not established: {address:#010x}')
        value &= 0xFFFF
        self.shadow[address] = value
        if address == self.MASK_CLEAR_LOW:
            self.mask_clear(value)
        elif address == self.MASK_CLEAR_HIGH:
            self.mask_clear(value << 16)
        elif address == self.MASK_SET_LOW:
            self.mask_set(value)
        elif address == self.MASK_SET_HIGH:
            self.mask_set(value << 16)
        elif address == self.SOFTWARE_TRIGGER:
            # Native queue helpers write 2; handler 0x03C15E2C writes 0.
            # Source 19 matches the 0x80000 enable mask used at boot.
            if value not in (0, 2):
                raise Trap(
                    f'OT311 software IRQ control unsupported store '
                    f'{address:#010x}={value:#x}; only native halfword 0/2 is established')
            self.set_line(self.SOFTWARE_SOURCE, bool(value & 2))
            self._event('software_trigger', value=value,
                        source=self.SOFTWARE_SOURCE, asserted=bool(value & 2),
                        confidence='STRONG INFERENCE from native queue/handler pairing')

    def snapshot(self):
        return dict(pending=self.pending, mask=self.mask,
                    irq_pending=self.irq_pending)
