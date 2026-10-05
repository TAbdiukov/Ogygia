"""OT byte-wide PL010-style UART and decoded infrared serial boundary.

Raw driver instructions establish the register map and SIREN/ILPR writes;
ARM DDI0139B supplies FIFO/IRQ semantics, not physical chip identity. Timing
uses the existing provisional19200-baud/divisor29 board policy independently
of ARM work. Host bytes are decoded; optical pulses/IrLAP/IrCOMM are not HLE.
"""
from collections import deque
from phoneemu.errors import Trap


class AsyncSerialPort:
    BASE = 0x0600A800
    DATA, RECEIVE_STATUS, LINE_CONTROL = BASE, BASE + 4, BASE + 8
    DIVISOR_HIGH, DIVISOR_LOW, CONTROL = BASE + 12, BASE + 16, BASE + 20
    FLAGS, INTERRUPT_STATE, LOW_POWER_DIVISOR = BASE + 24, BASE + 28, BASE + 32
    CONFIGURATION = (LINE_CONTROL, DIVISOR_HIGH, DIVISOR_LOW, CONTROL, LOW_POWER_DIVISOR)
    REGISTERS = (DATA, RECEIVE_STATUS) + CONFIGURATION + (FLAGS, INTERRUPT_STATE)
    MMIO_RANGES = tuple((address, address + 1) for address in REGISTERS)
    TX_EMPTY, RX_EMPTY, TX_FULL, RX_FULL, BUSY = 0x80, 0x10, 0x20, 0x40, 8
    MODEM_IRQ, RX_IRQ, TX_IRQ, TIMEOUT_IRQ = 1, 2, 4, 8
    WIRE_CAPACITY = 4096
    # Factory selector7 already supplies nominal19200 and original BAUDDIV29.
    # Explicit compatibility anchor; no independently measured UART frequency.
    UART_CLOCK_HZ = 19200 * 16 * (0x29 + 1)
    PHASE_DENOMINATOR = 3 * UART_CLOCK_HZ
    EMPTY_FLUSH_START, EMPTY_FLUSH_PC = 0x03C1F2F0, 0x03C1F304
    EMPTY_FLUSH_CODE = bytes.fromhex(
        '80b51849164a0c3141435058002801d1063880bd0378037edb06db0ffad0'
        '88181549401822f094f8002080bd')

    def __init__(self, trace=None, context=None, *, offline=False, base=BASE,
                 irq=None, irq_rx=None, irq_tx=None, code_reader=None):
        if type(offline) is not bool:
            raise ValueError('OT715 asynchronous serial offline selection must be boolean')
        if type(base) is not int or base not in (0x0600A000, 0x0600A800):
            raise ValueError('OT715 asynchronous serial base must be A000 or A800')
        self.BASE = base
        for name, offset in (('DATA', 0), ('RECEIVE_STATUS', 4), ('LINE_CONTROL', 8),
                             ('DIVISOR_HIGH', 12), ('DIVISOR_LOW', 16), ('CONTROL', 20),
                             ('FLAGS', 24), ('INTERRUPT_STATE', 28), ('LOW_POWER_DIVISOR', 32)):
            setattr(self, name, base + offset)
        self.CONFIGURATION = (self.LINE_CONTROL, self.DIVISOR_HIGH, self.DIVISOR_LOW,
                              self.CONTROL, self.LOW_POWER_DIVISOR)
        self.REGISTERS = (self.DATA, self.RECEIVE_STATUS) + self.CONFIGURATION + (
            self.FLAGS, self.INTERRUPT_STATE)
        self.MMIO_RANGES = tuple((address, address + 1) for address in self.REGISTERS)
        self.trace, self.context, self.offline = trace, context, offline
        self.irq, self.irq_rx, self.irq_tx = irq, irq_rx, irq_tx
        self.code_reader = code_reader
        self.values = {self.CONTROL: 0} if offline else {}
        self.written = set()
        self.reads = self.writes = self.flag_reads = self.blocked_accesses = 0
        self.ticks = 0
        self.tx, self.rx, self.rx_wire, self.tx_output = deque(), deque(), deque(), deque()
        self.tx_shift = None
        self.tx_phase = self.rx_phase = self.rx_timeout_phase = None
        self.active_divisor = self.active_line = None
        self.receive_errors = 0
        self.modem_pending = self.rx_timed_out = self.irq_asserted = False
        self.modem_inputs = self.modem_transitions = 0
        self.irq_rx_asserted = self.irq_tx_asserted = False
        self.tx_started = self.tx_completed = self.rx_received = self.rx_consumed = 0
        self.rx_overruns = self.tx_output_dropped = self.irq_assertions = 0
        self.rx_latch = 0 if offline else None
        self.empty_flush_reads = 0

    def contains(self, address):
        return address in self.REGISTERS

    handles = contains

    @property
    def enabled(self):
        return bool(self.values.get(self.CONTROL, 0) & 1)

    @property
    def infrared(self):
        return bool(self.values.get(self.CONTROL, 0) & 2)

    @property
    def capacity(self):
        return 16 if self.active_line is not None and self.active_line & 0x10 else 1

    @classmethod
    def _deadline(cls, phase):
        return None if phase is None else (phase + cls.PHASE_DENOMINATOR - 1) // cls.PHASE_DENOMINATOR

    @property
    def tx_due(self):
        return self._deadline(self.tx_phase)

    @property
    def rx_due(self):
        return self._deadline(self.rx_phase)

    @property
    def rx_timeout_due(self):
        return self._deadline(self.rx_timeout_phase)

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('async_serial', event, **(context | dict(base=self.BASE, ticks=self.ticks) | fields))

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 1:
            raise Trap(f'OT715 asynchronous serial unsupported register/width {address:#010x}/{width}')

    def _unsupported(self, address, operation, value=None):
        self.blocked_accesses += 1
        self._event('unsupported_transaction', address=address, operation=operation, value=value)
        raise Trap(f'OT715 asynchronous serial {operation} at {address:#010x} is unmodeled')

    def _bit_phase(self):
        if self.active_divisor is None or self.active_line is None:
            raise Trap('OT715 asynchronous serial transfer before complete divisor/line configuration')
        if self.active_divisor == 0:
            raise Trap('OT715 asynchronous serial zero baud divisor cannot transfer data')
        return 5200 * 16 * (self.active_divisor + 1)

    def _character_phase(self):
        bit = self._bit_phase()
        bits = 1 + 5 + ((self.active_line >> 5) & 3)
        bits += int(bool(self.active_line & 2)) + 1 + int(bool(self.active_line & 8))
        return bit * bits

    def _data_mask(self):
        return (1 << (5 + ((self.active_line >> 5) & 3))) - 1

    def _interrupt_state(self):
        control = self.values.get(self.CONTROL, 0)
        threshold = 8 if self.capacity == 16 else 1
        state = self.MODEM_IRQ if self.modem_pending and control & 8 else 0
        if len(self.rx) >= threshold and control & 0x10:
            state |= self.RX_IRQ
        # DDI0139B3.4.3: TX IRQ is deliberately independent of UARTEN.
        if len(self.tx) <= (8 if self.capacity == 16 else 0) and control & 0x20:
            state |= self.TX_IRQ
        if self.rx and self.rx_timed_out and control & 0x40:
            state |= self.TIMEOUT_IRQ
        return state

    def _update_irq(self):
        state = self._interrupt_state()
        combined = bool(state)
        for field, callback, asserted in (
                ('irq_rx_asserted', self.irq_rx, bool(state & 11)),
                ('irq_tx_asserted', self.irq_tx, bool(state & 4)),
                ('irq_asserted', self.irq, combined)):
            if asserted != getattr(self, field):
                setattr(self, field, asserted)
                if callback is not None:
                    callback(asserted)
                if field == 'irq_asserted':
                    self.irq_assertions += int(asserted)
                    self._event('irq_changed', asserted=asserted, sources=state)

    def rebind_irq(self, irq=None, *, irq_rx=None, irq_tx=None):
        """Reconnect constructor-owned delivery after saved-state validation."""
        self.irq, self.irq_rx, self.irq_tx = irq, irq_rx, irq_tx
        for callback, asserted in ((irq, self.irq_asserted), (irq_rx, self.irq_rx_asserted),
                                   (irq_tx, self.irq_tx_asserted)):
            if callback is not None:
                callback(asserted)

    def set_modem_inputs(self, mask):
        """Set explicit virtual CTS/DSR/DCD asserted levels, never host sockets.

        PL010 FR bits0..2 are the complements of active-low input pins. A
        changed input latches MSINTR independently of its control-register
        mask; UARTICR alone acknowledges it. SIR ignores modem transitions.
        """
        if type(mask) is not int or not 0 <= mask <= 7:
            raise ValueError('OT715 serial modem inputs must fit CTS/DSR/DCD bits0..2')
        previous = self.modem_inputs
        if mask == previous:
            return False
        self.modem_inputs = mask
        self.modem_transitions += 1
        if not self.infrared:
            self.modem_pending = True
        self._event('modem_inputs_changed', previous=previous, value=mask,
                    infrared=self.infrared, pending=self.modem_pending)
        self._update_irq()
        return True

    def _arm_tx(self, phase=None):
        if self.enabled and self.tx and self.tx_shift is None:
            duration = self._character_phase()
            self.tx_shift = self.tx.popleft()
            self.tx_phase = (self.ticks * self.PHASE_DENOMINATOR if phase is None else phase) + duration
            self.tx_started += 1
            self._event('tx_started', value=self.tx_shift, due=self.tx_due, infrared=self.infrared)

    def _arm_rx(self, phase=None):
        if self.enabled and self.rx_wire and self.rx_phase is None:
            self.rx_phase = (self.ticks * self.PHASE_DENOMINATOR if phase is None else phase) + self._character_phase()

    def read(self, address, width):
        self._check(address, width)
        if address == self.FLAGS:
            if not self.offline and self.CONTROL not in self.written:
                self._unsupported(address, 'unknown cold flags read')
            value = self.TX_EMPTY if not self.tx else 0
            value |= self.RX_EMPTY if not self.rx else 0
            value |= self.TX_FULL if len(self.tx) == self.capacity else 0
            value |= self.RX_FULL if len(self.rx) == self.capacity else 0
            value |= self.BUSY if self.tx or self.tx_shift is not None else 0
            value |= self.modem_inputs
            self.flag_reads += 1
            self._event('flags_read', address=address, value=value,
                        confidence='PL010 FIFO flags; explicit virtual modem inputs')
            return value
        self.reads += 1
        if address == self.DATA:
            if not self.rx:
                # C1F304's drain loop always reads DR before testing RXFE;
                # C1F306 immediately overwrites that byte with FR. PL010 empty
                # DR is undefined, not a received zero. Supply the retained
                # bus latch only to this verified native discard operation.
                context = dict(self.context()) if self.context else {}
                if (self.rx_latch is not None and self.code_reader is not None
                        and context.get('pc') == self.EMPTY_FLUSH_PC
                        and context.get('state') == 'Thumb'
                        and self.code_reader(self.EMPTY_FLUSH_START, len(self.EMPTY_FLUSH_CODE))
                            == self.EMPTY_FLUSH_CODE):
                    self.empty_flush_reads += 1
                    self._event('empty_rx_discard', value=self.rx_latch,
                                confidence='native discarded read; undefined bus latch compatibility')
                    return self.rx_latch
                self._unsupported(address, 'empty RX data read')
            value = self.rx.popleft()
            self.rx_latch = value
            self.rx_consumed += 1
            if not self.rx:
                self.rx_timed_out = False
                self.rx_timeout_phase = None
            self._event('rx_consumed', value=value, remaining=len(self.rx))
            self._update_irq()
            return value
        if address == self.RECEIVE_STATUS:
            return self.receive_errors
        if address == self.INTERRUPT_STATE:
            value = self._interrupt_state()
            self._event('interrupt_read', value=value)
            return value
        if address not in self.values:
            raise Trap(f'OT715 asynchronous serial unknown initial configuration {address:#010x}')
        value = self.values[address]
        self._event('configuration_read', address=address, value=value,
                    initial=address not in self.written)
        return value

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFF:
            raise Trap('OT715 asynchronous serial write must fit a byte')
        if address == self.FLAGS:
            self._unsupported(address, 'read-only flags write', value)
        if address == self.DATA:
            if len(self.tx) >= self.capacity:
                raise Trap('OT715 asynchronous serial TX FIFO full write')
            self._character_phase()
            self.tx.append(value & self._data_mask())
            self.writes += 1
            self._arm_tx()
            self._event('tx_enqueued', value=value, queued=len(self.tx))
            self._update_irq()
            return
        if address == self.RECEIVE_STATUS:
            self.receive_errors = 0
            self.writes += 1
            self._event('receive_error_clear')
            return
        if address == self.INTERRUPT_STATE:
            # UARTICR does not acknowledge FIFO or RX-timeout level sources.
            self.modem_pending = False
            self.writes += 1
            self._event('modem_interrupt_clear')
            self._update_irq()
            return
        if ((address == self.CONTROL and value & 0x84)
                or (address == self.LINE_CONTROL and value & 0x81)):
            self._unsupported(address, 'special-mode write', value)
        # The original131E setter stages divisor/LCR_H after CR79 is already
        # enabled. Honor its proved idle writes rather than importing the
        # manual's recommended software disable sequence as a hardware trap.
        if address == self.LINE_CONTROL:
            staged_divisor = (self.values[self.DIVISOR_HIGH] << 8 | self.values[self.DIVISOR_LOW]
                              if self.DIVISOR_HIGH in self.values and self.DIVISOR_LOW in self.values
                              else None)
            unchanged = value == self.active_line and staged_divisor == self.active_divisor
            # The wired opener and the later factory130B=7 setter both commit
            # LCR_H70/divisor29. Early host bytes may already be receiving at
            # that second strobe. Reapplying identical framing is a no-op;
            # retain FIFOs, latched deadlines and IRQs. Real mid-transfer
            # reconfiguration remains outside this bounded implementation.
            if (self.tx or self.rx or self.tx_shift is not None or self.rx_phase is not None) and not unchanged:
                raise Trap('OT715 asynchronous serial line configuration changed with buffered data')
        previous = self.values.get(address)
        self.values[address] = value
        self.written.add(address)
        self.writes += 1
        if address == self.LINE_CONTROL:
            # Divisor bytes stage until LCR_H write strobe (DDI0139B3.3.5).
            self.active_line = value
            if self.DIVISOR_HIGH in self.values and self.DIVISOR_LOW in self.values:
                self.active_divisor = self.values[self.DIVISOR_HIGH] << 8 | self.values[self.DIVISOR_LOW]
        if address == self.CONTROL:
            if not self.enabled:
                # An already-started TX finishes; queued RX awaits re-enable.
                self.rx_phase = None
            else:
                self._arm_tx()
                self._arm_rx()
        self._event('configuration_write', address=address, value=value, previous=previous,
                    confidence='native byte store; PL010 decoded-byte semantics')
        self._update_irq()

    def receive(self, data):
        """Queue decoded host bytes on the main thread, with bounded backpressure."""
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError('OT715 serial receive requires bytes')
        if not self.enabled or not data:
            return 0
        self._character_phase()
        count = min(len(data), self.WIRE_CAPACITY - len(self.rx_wire))
        self.rx_wire.extend(data[:count])
        self._arm_rx()
        self._event('host_rx_queued', accepted=count, waiting=len(self.rx_wire))
        return count

    def drain_tx(self, max_bytes=None):
        """Return completed wire bytes; host consumption changes no UART FIFO."""
        if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
            raise ValueError('OT715 serial TX drain limit must be nonnegative or None')
        count = len(self.tx_output) if max_bytes is None else min(len(self.tx_output), max_bytes)
        return bytes(self.tx_output.popleft() for _ in range(count))

    def advance(self, ticks=1):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 asynchronous serial ticks must be nonnegative')
        target = (self.ticks + ticks) * self.PHASE_DENOMINATOR
        while True:
            pending = [(phase, kind) for phase, kind in ((self.tx_phase, 'tx'),
                        (self.rx_phase, 'rx'), (self.rx_timeout_phase, 'timeout'))
                       if phase is not None and phase <= target]
            if not pending:
                break
            phase, kind = min(pending)
            self.ticks = self._deadline(phase)
            if kind == 'tx':
                value, self.tx_shift = self.tx_shift, None
                self.tx_phase = None
                if len(self.tx_output) == self.WIRE_CAPACITY:
                    self.tx_output.popleft()
                    self.tx_output_dropped += 1
                    self._event('undrained_host_tx_dropped', count=self.tx_output_dropped)
                self.tx_output.append(value)
                self.tx_completed += 1
                self._event('tx_completed', value=value)
                self._arm_tx(phase)
            elif kind == 'rx':
                value = self.rx_wire.popleft() & self._data_mask()
                self.rx_phase = None
                self.rx_received += 1
                if len(self.rx) == self.capacity:
                    self.receive_errors |= 8
                    self.rx_overruns += 1
                    self._event('rx_overrun', value=value, count=self.rx_overruns)
                else:
                    self.rx.append(value)
                    self._event('rx_completed', value=value, queued=len(self.rx))
                self.rx_timed_out = False
                self.rx_timeout_phase = phase + 32 * self._bit_phase()
                self._arm_rx(phase)
            else:
                self.rx_timeout_phase = None
                self.rx_timed_out = bool(self.rx)
                self._event('rx_timeout', queued=len(self.rx))
            self._update_irq()
        self.ticks = target // self.PHASE_DENOMINATOR

    def validate_state(self):
        """Reject malformed saved FIFOs/deadlines before reconnecting host IO."""
        if self.BASE not in (0x0600A000, 0x0600A800) or type(self.offline) is not bool:
            raise ValueError('Invalid saved OT715 serial base/offline selection')
        names = ('DATA', 'RECEIVE_STATUS', 'LINE_CONTROL', 'DIVISOR_HIGH',
                 'DIVISOR_LOW', 'CONTROL', 'FLAGS', 'INTERRUPT_STATE', 'LOW_POWER_DIVISOR')
        expected = tuple(self.BASE + 4 * index for index in range(len(names)))
        configuration = (expected[2], expected[3], expected[4], expected[5], expected[8])
        registers = (expected[0], expected[1]) + configuration + (expected[6], expected[7])
        if (tuple(getattr(self, name) for name in names) != expected
                or self.CONFIGURATION != configuration or self.REGISTERS != registers
                or self.MMIO_RANGES != tuple((address, address + 1) for address in registers)):
            raise ValueError('Invalid saved OT715 serial register mapping')
        if (type(self.ticks) is not int or self.ticks < 0 or
                not isinstance(self.values, dict) or not isinstance(self.written, set)
                or not self.written <= set(self.CONFIGURATION)
                or not self.written <= set(self.values)
                or not set(self.values) <= set(self.CONFIGURATION)
                or any(type(value) is not int or not 0 <= value <= 255 for value in self.values.values())):
            raise ValueError('Invalid saved OT715 serial configuration')
        if self.values.get(self.CONTROL, 0) & 0x84 or self.values.get(self.LINE_CONTROL, 0) & 0x81:
            raise ValueError('Unsupported saved OT715 serial mode')
        if ((self.active_divisor is not None and (type(self.active_divisor) is not int or
                not 0 <= self.active_divisor <= 65535)) or
                (self.active_line is not None and (type(self.active_line) is not int or
                 not 0 <= self.active_line <= 0x7E or self.active_line & 1))):
            raise ValueError('Invalid saved OT715 serial active divisor/line')
        for queue, maximum in ((self.tx, self.capacity), (self.rx, self.capacity),
                               (self.rx_wire, self.WIRE_CAPACITY), (self.tx_output, self.WIRE_CAPACITY)):
            if (not isinstance(queue, deque) or queue.maxlen is not None or len(queue) > maximum or
                    any(type(value) is not int or not 0 <= value <= 255 for value in queue)):
                raise ValueError('Invalid saved OT715 serial byte queue')
        if self.tx_shift is not None and (type(self.tx_shift) is not int or not 0 <= self.tx_shift <= 255):
            raise ValueError('Invalid saved OT715 serial shift byte')
        for phase in (self.tx_phase, self.rx_phase, self.rx_timeout_phase):
            if phase is not None and (type(phase) is not int
                    or phase <= self.ticks * self.PHASE_DENOMINATOR):
                raise ValueError('Invalid saved OT715 serial deadline')
        if ((self.tx_shift is None) != (self.tx_phase is None) or
                self.rx_phase is not None and (not self.rx_wire or not self.enabled) or
                self.rx_timeout_phase is not None and not self.rx):
            raise ValueError('Invalid saved OT715 serial in-flight transfer')
        if (self.tx or self.rx or self.rx_wire or self.tx_shift is not None) and (
                self.active_line is None or self.active_divisor is None or self.active_divisor == 0):
            raise ValueError('Invalid saved OT715 serial transfer configuration')
        if any(type(value) is not bool for value in (self.modem_pending, self.rx_timed_out,
                self.irq_asserted, self.irq_rx_asserted, self.irq_tx_asserted)):
            raise ValueError('Invalid saved OT715 serial interrupt flags')
        state = self._interrupt_state()
        if (type(self.receive_errors) is not int or not 0 <= self.receive_errors <= 15 or
                self.irq_asserted != bool(state) or self.irq_rx_asserted != bool(state & 11) or
                self.irq_tx_asserted != bool(state & 4)):
            raise ValueError('Invalid saved OT715 serial status/IRQ level')
        if self.rx_latch is not None and (type(self.rx_latch) is not int or not 0 <= self.rx_latch <= 255):
            raise ValueError('Invalid saved OT715 serial RX bus latch')
        if type(self.modem_inputs) is not int or not 0 <= self.modem_inputs <= 7:
            raise ValueError('Invalid saved OT715 serial modem inputs')
        counters = ('reads', 'writes', 'flag_reads', 'blocked_accesses', 'tx_started',
                    'tx_completed', 'rx_received', 'rx_consumed', 'rx_overruns',
                    'tx_output_dropped', 'irq_assertions', 'empty_flush_reads', 'modem_transitions')
        if any(type(getattr(self, field)) is not int or getattr(self, field) < 0 for field in counters):
            raise ValueError('Invalid saved OT715 serial counters')

    def snapshot(self):
        return dict(base=self.BASE, offline=self.offline, reads=self.reads, writes=self.writes,
                    flag_reads=self.flag_reads, blocked_accesses=self.blocked_accesses,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    written=[f'0x{address:08x}' for address in sorted(self.written)],
                    interrupt_enables=(self.values.get(self.CONTROL, 0) >> 3) & 15,
                    interrupt_state=self._interrupt_state(), irq_asserted=self.irq_asserted,
                    irq_rx_asserted=self.irq_rx_asserted, irq_tx_asserted=self.irq_tx_asserted,
                    modem_inputs=self.modem_inputs, modem_pending=self.modem_pending,
                    modem_transitions=self.modem_transitions,
                    ticks=self.ticks, enabled=self.enabled, infrared=self.infrared,
                    active_divisor=self.active_divisor, active_line=self.active_line,
                    fifo_capacity=self.capacity, tx=list(self.tx), rx=list(self.rx),
                    tx_shift=self.tx_shift, tx_due=self.tx_due, rx_due=self.rx_due,
                    rx_timeout_due=self.rx_timeout_due, wire_rx_waiting=len(self.rx_wire),
                    wire_tx_waiting=len(self.tx_output), receive_errors=self.receive_errors,
                    tx_started=self.tx_started, tx_completed=self.tx_completed,
                    rx_received=self.rx_received, rx_consumed=self.rx_consumed,
                    rx_overruns=self.rx_overruns, tx_output_dropped=self.tx_output_dropped,
                    rx_latch=self.rx_latch, empty_flush_reads=self.empty_flush_reads,
                    irq_assertions=self.irq_assertions,
                    timing_policy='provisional19200/divisor29; rational5200/3 board phases',
                    limitation='decoded UART/IrDA-mode bytes; no optical PHY, IrLAP/IrCOMM, '
                               'loopback, break, low-power pulses or physical line simulation')
