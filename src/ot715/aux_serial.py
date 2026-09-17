"""C300 serial-port configuration without invented FIFO/status responses.

Native halfword accesses establish four retained controls and distinct byte
transmit/receive and status ports. UART versus SIM identity remains unknown.
Only the selected offline profile supplies tentative zero cold configuration;
after guest configuration it exposes an empty event latch. It supplies no
received bytes, FIFO readiness bits, completion or interrupts.
"""
from phoneemu.errors import Trap


class AuxSerialPort:
    BASE = 0x0600C300
    CONTROL = BASE
    TX_DATA = BASE + 0x08
    CONFIG = BASE + 0x0C
    FORMAT = BASE + 0x10
    INTERRUPT_STATE = BASE + 0x14
    RX_DATA = BASE + 0x18
    EVENT_CONTROL = BASE + 0x1C
    STATUS = BASE + 0x20
    CONFIGURATION = (CONTROL, CONFIG, FORMAT, EVENT_CONTROL)
    REGISTERS = (CONTROL, TX_DATA, CONFIG, FORMAT, INTERRUPT_STATE,
                 RX_DATA, EVENT_CONTROL, STATUS)
    MMIO_RANGES = tuple((address, address + 2) for address in REGISTERS)

    def __init__(self, trace=None, context=None, *, offline=False):
        if type(offline) is not bool:
            raise ValueError('OT715 auxiliary serial offline selection must be boolean')
        self.offline = offline
        self.trace, self.context = trace, context
        self.values = {address: 0 for address in self.CONFIGURATION} if offline else {}
        self.written = set()
        self.reads = self.writes = self.blocked_accesses = 0
        self.event_reads = 0
        self.pending_events = 0

    @classmethod
    def contains(cls, address):
        return any(start <= address < end for start, end in cls.MMIO_RANGES)

    handles = contains

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('aux_serial', event, **(context | fields))

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 2:
            raise Trap(f'OT715 auxiliary serial unsupported register/width {address:#010x}/{width}')

    def _unmodeled(self, address, width, operation, value=None):
        self.blocked_accesses += 1
        self._event('unsupported_transaction', address=address, width=width,
                    operation=operation, value=value)
        raise Trap(f'OT715 auxiliary serial {operation} at {address:#010x} has no '
                   'established FIFO/status behavior; no readiness or completion value is supplied')

    def read(self, address, width):
        self._check(address, width)
        if (address == self.INTERRUPT_STATE and self.offline
                and all(register in self.written for register in self.CONFIGURATION)):
            # 03C22CB2 discards this read immediately after the complete native
            # configuration and callback setup. No TX/RX transaction is modeled
            # or accepted, so the offline endpoint has generated no events.
            # Nonempty bits and read-to-clear/ack semantics are still unknown.
            if self.pending_events:
                self._unmodeled(address, width, 'nonempty event read')
            self.event_reads += 1
            self._event('empty_events', address=address, width=width, value=self.pending_events,
                        confidence='TENTATIVE configured offline endpoint has no serial events')
            return self.pending_events
        if address not in self.CONFIGURATION:
            self._unmodeled(address, width, 'read')
        if address not in self.values:
            raise Trap(f'OT715 auxiliary serial unknown initial configuration {address:#010x}; '
                       'inspect preceding writes or select the offline profile')
        value = self.values[address]
        self.reads += 1
        self._event('configuration_read', address=address, width=width, value=value,
                    initial=address not in self.written,
                    confidence='TENTATIVE zero cold config; retained writes STRONG INFERENCE')
        return value

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 auxiliary serial write must fit a halfword')
        if address not in self.CONFIGURATION:
            self._unmodeled(address, width, 'write', value)
        previous = self.values.get(address)
        self.values[address] = value
        self.written.add(address)
        self.writes += 1
        self._event('configuration_write', address=address, width=width,
                    value=value, previous=previous,
                    confidence='CONFIRMED native store; physical config effects UNKNOWN')

    def snapshot(self):
        return dict(offline=self.offline, reads=self.reads, writes=self.writes,
                    event_reads=self.event_reads, pending_events=self.pending_events,
                    blocked_accesses=self.blocked_accesses,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    written=[f'0x{address:08x}' for address in sorted(self.written)],
                    limitation='configuration and empty offline event latch only; '
                               'UART/SIM identity, FIFO status, data and nonempty IRQ behavior unknown')
