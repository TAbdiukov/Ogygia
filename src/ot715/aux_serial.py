"""OT-715 C300 controls and optional local SIM serial endpoint.

The optional card supplies bytes, never firmware messages or readiness RAM.
FIFO timing and reset/IRQ acknowledgement are provisional hardware boundaries
derived from the original CF091C/CF0B8C/C22D48 driver. Without a card backend,
the previous configuration-only diagnostics remain in effect.
"""
from collections import deque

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

    def __init__(self, trace=None, context=None, *, offline=False, card=None, irq=None,
                 byte_ticks=1):
        if type(offline) is not bool:
            raise ValueError('OT715 auxiliary serial offline selection must be boolean')
        if type(byte_ticks) is not int or byte_ticks < 1:
            raise ValueError('OT715 SIM byte ticks must be a positive integer')
        self.offline = offline
        self.card, self.irq = card, irq
        self.byte_ticks = byte_ticks
        self.trace, self.context = trace, context
        self.values = {address: 0 for address in self.CONFIGURATION} if offline else {}
        self.written = set()
        self.reads = self.writes = self.blocked_accesses = 0
        self.event_reads = 0
        self.pending_events = 0
        self.ticks = 0
        self.rx = deque()
        self.tx = bytearray()
        self.tx_due = self.rx_due = None
        self.reset_armed = self.reset_released = False
        self.irq_asserted = False
        self.rx_bytes = self.tx_bytes = self.reset_count = 0

    def _configured(self):
        return all(register in self.written for register in self.CONFIGURATION)

    def _sync_irq(self):
        asserted = bool(self.card is not None and self.pending_events &
                        self.values.get(self.EVENT_CONTROL, 0) & 3)
        if asserted != self.irq_asserted:
            self.irq_asserted = asserted
            if self.irq:
                self.irq(asserted)
            self._event('sim_irq', asserted=asserted, pending=self.pending_events,
                        confidence='STRONG INFERENCE native source8/event0 RX/event1 TX')

    def _cancel_transfer(self):
        self.rx.clear()
        self.tx.clear()
        self.tx_due = self.rx_due = None
        self.pending_events = 0
        self._sync_irq()

    def set_inserted(self, inserted):
        if type(inserted) is not bool:
            raise ValueError('OT715 SIM insertion selection must be boolean')
        if self.card is None:
            raise Trap('OT715 SIM insertion requires a local card backend')
        self.card.set_inserted(inserted)
        self._cancel_transfer()
        # Physical card-detect wiring is not recovered. Insertion arms no
        # transaction by itself: the machine must perform a real native reset.
        self.reset_armed = self.reset_released = False
        self._event('sim_presence', inserted=inserted, requires_native_reset=True)

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 SIM ticks must be a nonnegative integer')
        self.ticks += ticks
        if self.card is None or not self.reset_released:
            return
        if self.tx_due is not None and self.ticks >= self.tx_due:
            data = bytes(self.tx)
            self.tx.clear()
            self.tx_due = None
            for value in data:
                self.card.transmit(value)
            self.tx_bytes += len(data)
            self.pending_events |= 2
            self._event('sim_tx_complete', data=data.hex(), bytes=len(data))
            if self.card.rx and self.rx_due is None:
                self.rx_due = self.ticks + self.byte_ticks
        # Deliver one byte per device advance, with no unbounded catch-up.
        # TX completion must be consumed before its response can arrive.
        if (self.rx_due is not None and self.ticks >= self.rx_due
                and not self.pending_events & 2 and not self.rx):
            if self.card.rx:
                value = self.card.rx.popleft()
                self.rx.append(value)
                self.rx_bytes += 1
                self.pending_events |= 1
                self._event('sim_rx_ready', value=value)
            self.rx_due = self.ticks + self.byte_ticks if self.card.rx else None
        self._sync_irq()

    def _card_read(self, address):
        if address == self.INTERRUPT_STATE:
            self.event_reads += 1
            # Original IRQ dispatch returns after one cause. Preserve any
            # other cause, rather than clearing an unrelated completion.
            value = 2 if self.pending_events & 2 else self.pending_events & 1
            if value == 2:
                self.pending_events &= ~2
            self._sync_irq()
            self._event('sim_events', value=value)
            return value
        if address == self.STATUS:
            # CF0BC0 adds bits11:8 and bit1 to obtain its RX count. At most
            # one byte is exposed by this paced endpoint; all error bits clear.
            return len(self.rx) << 8
        if address == self.RX_DATA:
            if not self.rx:
                raise Trap('OT715 SIM receive data read with no completed byte')
            value = self.rx.popleft()
            if not self.rx:
                self.pending_events &= ~1
            self._sync_irq()
            self._event('sim_rx_read', value=value)
            return value
        self._unmodeled(address, 2, 'read')

    def _card_control(self, previous, value):
        if value & 3 == 0:
            if self.reset_released:
                self._cancel_transfer()
            self.reset_armed = True
            self.reset_released = False
        elif (value & 3 == 3 and self.reset_armed and self._configured()):
            self._cancel_transfer()
            self.card.reset()
            self.reset_armed = False
            self.reset_released = True
            self.reset_count += 1
            if self.card.rx:
                self.rx_due = self.ticks + self.byte_ticks
            self._event('sim_reset_release', inserted=self.card.inserted,
                        confidence='TENTATIVE CONTROL bits1:0 sequence from CF091C')
        # CF0B8C fills TX_DATA, then writes CONTROL bit8 and bit10. Only
        # the latter starts the queued bytes, after the complete guest store.
        if (self.tx and value & 0x400 and not (previous or 0) & 0x400
                and self.tx_due is None):
            if not self.reset_released:
                raise Trap('OT715 SIM transmit before native reset release')
            self.tx_due = self.ticks + self.byte_ticks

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
        if (self.card is not None and self._configured()
                and address not in self.CONFIGURATION):
            return self._card_read(address)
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
        if address == self.TX_DATA and self.card is not None and self._configured():
            if (not self.reset_released or self.tx_due is not None
                    or self.pending_events & 2 or len(self.tx) >= 16):
                raise Trap('OT715 SIM TX outside an idle configured 16-byte FIFO')
            if value > 0xFF:
                raise Trap('OT715 SIM TX data must fit a byte')
            self.tx.append(value)
            self._event('sim_tx_queued', value=value, count=len(self.tx))
            return
        if address not in self.CONFIGURATION:
            self._unmodeled(address, width, 'write', value)
        previous = self.values.get(address)
        self.values[address] = value
        self.written.add(address)
        self.writes += 1
        if self.card is not None:
            if address == self.CONTROL:
                self._card_control(previous, value)
            self._sync_irq()
        self._event('configuration_write', address=address, width=width,
                    value=value, previous=previous,
                    confidence='CONFIRMED native store; physical config effects UNKNOWN')

    def snapshot(self):
        return dict(offline=self.offline, reads=self.reads, writes=self.writes,
                    event_reads=self.event_reads, pending_events=self.pending_events,
                    blocked_accesses=self.blocked_accesses,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    written=[f'0x{address:08x}' for address in sorted(self.written)],
                    card=None if self.card is None else self.card.snapshot(),
                    serial_ticks=self.ticks, rx=list(self.rx), tx=self.tx.hex(),
                    rx_due=self.rx_due, tx_due=self.tx_due, reset_released=self.reset_released,
                    reset_count=self.reset_count, irq_asserted=self.irq_asserted,
                    rx_bytes=self.rx_bytes, tx_bytes=self.tx_bytes,
                    limitation=('configuration and empty offline event latch only' if self.card is None
                                else 'local SIM only; provisional reset/IRQ timing; '
                                     'physical card detect and radio/network unimplemented'))
