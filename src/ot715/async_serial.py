"""Observed A800 byte-port initialization, with provisional offline cold pins.

Raw offsets/bit tests strongly match a PL010-style UART. This is not a complete
UART: data transfers, receive errors, interrupt state and special modes trap.
Retaining interrupt-enable configuration does not claim to generate its IRQs.
"""
from phoneemu.errors import Trap


class AsyncSerialPort:
    BASE = 0x0600A800
    DATA = BASE
    RECEIVE_STATUS = BASE + 4
    LINE_CONTROL = BASE + 8
    DIVISOR_HIGH = BASE + 0x0C
    DIVISOR_LOW = BASE + 0x10
    CONTROL = BASE + 0x14
    FLAGS = BASE + 0x18
    INTERRUPT_STATE = BASE + 0x1C
    CONFIGURATION = (LINE_CONTROL, DIVISOR_HIGH, DIVISOR_LOW, CONTROL)
    REGISTERS = (DATA, RECEIVE_STATUS) + CONFIGURATION + (FLAGS, INTERRUPT_STATE)
    MMIO_RANGES = tuple((address, address + 1) for address in REGISTERS)
    TX_EMPTY, RX_EMPTY = 0x80, 0x10

    def __init__(self, trace=None, context=None, *, offline=False):
        if type(offline) is not bool:
            raise ValueError('OT715 asynchronous serial offline selection must be boolean')
        self.trace, self.context, self.offline = trace, context, offline
        # Only the control reset is needed before original configuration writes.
        self.values = {self.CONTROL: 0} if offline else {}
        self.written = set()
        self.reads = self.writes = self.flag_reads = self.blocked_accesses = 0

    @classmethod
    def contains(cls, address):
        return address in cls.REGISTERS

    handles = contains

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('async_serial', event, **(context | fields))

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 1:
            raise Trap(f'OT715 asynchronous serial unsupported register/width {address:#010x}/{width}')

    def _unsupported(self, address, operation, value=None):
        self.blocked_accesses += 1
        self._event('unsupported_transaction', address=address, operation=operation, value=value)
        raise Trap(f'OT715 asynchronous serial {operation} at {address:#010x} is unmodeled; '
                   'only offline idle flags and retained configuration are supported')

    def read(self, address, width):
        self._check(address, width)
        if address == self.FLAGS:
            if not self.offline:
                self._unsupported(address, 'unknown cold flags read')
            # No data transaction is accepted, so both buffers remain empty.
            # Absent external modem input signals are provisional offline policy.
            value = self.TX_EMPTY | self.RX_EMPTY
            self.flag_reads += 1
            self._event('offline_idle_flags', address=address, value=value,
                        confidence='STRONG INFERENCE empty buffer bits; PROVISIONAL absent modem pins')
            return value
        if address not in self.CONFIGURATION:
            self._unsupported(address, 'read')
        if address not in self.values:
            raise Trap(f'OT715 asynchronous serial unknown initial configuration {address:#010x}')
        self.reads += 1
        value = self.values[address]
        self._event('configuration_read', address=address, value=value,
                    initial=address not in self.written)
        return value

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFF:
            raise Trap('OT715 asynchronous serial write must fit a byte')
        if address not in self.CONFIGURATION:
            self._unsupported(address, 'write', value)
        if ((address == self.CONTROL and value & 0x86)
                or (address == self.LINE_CONTROL and value & 0x81)):
            self._unsupported(address, 'special-mode write', value)
        previous = self.values.get(address)
        self.values[address] = value
        self.written.add(address)
        self.writes += 1
        self._event('configuration_write', address=address, value=value, previous=previous,
                    confidence='CONFIRMED native byte store; IRQ generation unsupported')

    def snapshot(self):
        return dict(offline=self.offline, reads=self.reads, writes=self.writes,
                    flag_reads=self.flag_reads, blocked_accesses=self.blocked_accesses,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    written=[f'0x{address:08x}' for address in sorted(self.written)],
                    interrupt_enables=(self.values.get(self.CONTROL, 0) >> 3) & 15,
                    limitation='A800 idle/configuration only; TX/RX, errors, IRQ generation/status, '
                               'IrDA, loopback and break unsupported; modem pins provisionally absent')
