"""Bounded synchronous FIFO and optional transaction-driven board ADC.

The firmware's byte TX/RX protocol is preserved. Timing, FIFO capacity and empty
read data are provisional. ADC samples require an explicit synthetic profile;
unknown endpoint reads still stop instead of inventing external device values.
"""
from collections import deque
from collections.abc import Mapping

from phoneemu.errors import Trap


class BoardControlEndpoint:
    """HLE board-control endpoint with profile-configured deterministic ADC samples.

    Original 03c1aeea initializes these command bytes. 03c1af94/afc0 prove
    E0|reg and A0|reg are read commands. Only configured ADC and status0 responses
    are defined by this model; all other external responses remain unknown.
    Write samples are discarded by the original synchronous write routine.
    """

    WRITE_WIDTHS = {0xC0: 1, 0x82: 2, 0xC4: 1, 0xC6: 1,
                    0xCC: 1, 0xCE: 1, 0xDE: 1}

    def __init__(self, *, adc_samples=None, adc_conversion_ticks=2,
                 board_status0=None, trace=None, adc_irq=None):
        if adc_samples is not None and (
                not isinstance(adc_samples, Mapping) or
                any(type(channel) is not int or not 0 <= channel <= 15 or
                    type(value) is not int or not 0 <= value <= 1023
                    for channel, value in adc_samples.items())):
            raise ValueError('OT715 ADC samples require channel 0..15 and 10-bit integer values')
        if type(adc_conversion_ticks) is not int or adc_conversion_ticks <= 0:
            raise ValueError('OT715 ADC conversion ticks must be a positive integer')
        if board_status0 is not None and (type(board_status0) is not int or
                                         board_status0 < 0 or board_status0 & ~0xC0):
            raise ValueError('OT715 board status0 supports only explicit input bits 6 and 7')
        self.registers = {}
        self.transactions = deque(maxlen=32)
        self.adc_samples = None if adc_samples is None else dict(adc_samples)
        self.adc_conversion_ticks = adc_conversion_ticks
        self.trace = trace
        self.board_status0 = board_status0
        self.ticks = 0
        self.adc_channel = self.adc_sample = self.adc_due = None
        self.adc_ready = False
        self.adc_irq = adc_irq
        self.adc_interrupt_pending = self.adc_irq_asserted = False
        self.adc_started = self.adc_completed = 0

    def _event(self, event, **fields):
        if self.trace:
            self.trace(event, **fields)

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 endpoint ticks must be a nonnegative integer')
        self.ticks += ticks
        if self.adc_due is not None and self.ticks >= self.adc_due:
            completed_at = self.adc_due
            self.adc_due = None
            self.adc_ready = True
            self.adc_interrupt_pending = True
            self.adc_completed += 1
            self._event('adc_ready', channel=self.adc_channel, sample=self.adc_sample,
                        completed_at=completed_at,
                        confidence='HLE sample; TENTATIVE conversion latency')
            self._sync_adc_irq()

    def _sync_adc_irq(self):
        # Native boot uses CCFF while polling conversions, then C1FBF6/B57A
        # clears the selected CC bits before asynchronous requests. Bit0 is
        # the ADC cause in the original EA dispatcher. Mask polarity is a
        # strong inference; an unwritten mask does not authorize an event.
        mask = self.registers.get(0x0C)
        asserted = bool(self.adc_interrupt_pending and mask is not None and not mask[1] & 1)
        if asserted != self.adc_irq_asserted:
            self.adc_irq_asserted = asserted
            if self.adc_irq is not None:
                self.adc_irq(asserted)

    @staticmethod
    def _unknown(data):
        operation = 'read' if data and data[0] & 0xE0 in (0xA0, 0xE0) else 'transaction'
        raise Trap(f'OT715 serial unknown board-control {operation}: '
                   f'tx={data.hex(" ")}; external response is not established')

    def _adc_read(self, data):
        command = data[0]
        width = 1 if command == 0xEA else 2
        if len(data) != width + 1:
            self._unknown(data)
        if command == 0xEA:
            # Raw 03C1B70E/710 exits the polling loop when bit zero is one.
            # Other status bits are unknown and provisionally clear locally.
            value = int(self.adc_ready)
        else:
            if not self.adc_ready:
                raise Trap(f'OT715 ADC result before a completed conversion: tx={data.hex(" ")}')
            value = self.adc_sample
            # Original async worker reads the result and has no separate ADC
            # acknowledgement write. Clear only its event cause; readiness
            # remains readable until the next conversion starts.
            self.adc_interrupt_pending = False
            self._sync_adc_irq()
        self.transactions.append(dict(tx=data.hex(), register=command & 0x1F,
                                      width=width, value=value, operation='adc_read'))
        self._event('adc_status' if command == 0xEA else 'adc_result',
                    channel=self.adc_channel, value=value, ready=self.adc_ready)
        # The command-phase sample is discarded by native 03C1BB24. Reads do
        # not advance time or consume readiness; the next CE start clears it.
        return b'\0' + value.to_bytes(width, 'big')

    def exchange(self, data):
        if not data:
            self._unknown(data)
        command = data[0]
        if command == 0xE0 and self.board_status0 is not None:
            if len(data) != 2:
                self._unknown(data)
            # 03C1B2B2/03C1B1E6 consume bits7/6 as live inputs. Their physical
            # meaning and other bits remain unknown: this is explicit HLE
            # input state, not a shadow of the C0 control-register write.
            value = self.board_status0
            self.transactions.append(dict(tx=data.hex(), register=0, width=1,
                                          value=value, operation='board_status0'))
            self._event('board_status0', value=value,
                        confidence='HLE explicit input bits6/7; other bits TENTATIVE clear')
            return bytes((0, value))
        if self.adc_samples is not None and command in (0xEA, 0xA8):
            return self._adc_read(data)
        width = self.WRITE_WIDTHS.get(command)
        if width is None or len(data) != width + 1:
            self._unknown(data)
        value = int.from_bytes(data[1:], 'big')
        starts_adc = self.adc_samples is not None and command == 0xCE and value & 0x10
        if starts_adc:
            channel = value & 0x0F
            if channel not in self.adc_samples:
                raise Trap(f'OT715 ADC channel {channel} has no configured sample: tx={data.hex(" ")}')
            if self.adc_due is not None:
                raise Trap(f'OT715 ADC start while conversion is busy: tx={data.hex(" ")}')
        self.registers[command & 0x1F] = (width, value)
        self.transactions.append(dict(tx=data.hex(), register=command & 0x1F,
                                      width=width, value=value))
        if starts_adc:
            self.adc_channel = channel
            self.adc_sample = self.adc_samples[channel]
            self.adc_due = self.ticks + self.adc_conversion_ticks
            self.adc_ready = False
            self.adc_interrupt_pending = False
            self._sync_adc_irq()
            self.adc_started += 1
            self._event('adc_start', channel=channel, sample=self.adc_sample,
                        due=self.adc_due, control=value,
                        confidence='CONFIRMED command; HLE sample; TENTATIVE latency')
        if command == 0xCC:
            self._sync_adc_irq()
        # Provisional idle-line samples for write-only transfers. These are
        # deliberately unavailable for read commands, including written regs.
        return bytes(len(data))

    def snapshot(self):
        return dict(hle='known board-control writes' +
                    (' and explicit synthetic ADC samples' if self.adc_samples is not None else '') +
                    (' and explicit board status0' if self.board_status0 is not None else ''),
                    registers={f'{reg:02x}': dict(width=width, value=value)
                               for reg, (width, value) in self.registers.items()},
                    transactions=list(self.transactions),
                    board_status0=self.board_status0,
                    adc=dict(enabled=self.adc_samples is not None,
                             samples=None if self.adc_samples is None else dict(self.adc_samples),
                             conversion_ticks=self.adc_conversion_ticks,
                             channel=self.adc_channel, sample=self.adc_sample,
                             due=self.adc_due, ready=self.adc_ready,
                             interrupt_pending=self.adc_interrupt_pending,
                             irq_asserted=self.adc_irq_asserted,
                             started=self.adc_started, completed=self.adc_completed))


class SerialFIFO:
    BASE = 0x06009800
    # A count fits three bits. Four entries is provisional; observed boot
    # transactions use only two/three. Unsupported larger commands still stop.
    CAPACITY = 4
    TRANSFER_TICKS = 1

    def __init__(self, trace=None, context=None, *, adc_samples=None, adc_conversion_ticks=2,
                 board_status0=None, adc_irq=None):
        self.trace = trace
        self.context = context
        self.endpoint = BoardControlEndpoint(adc_samples=adc_samples,
                                             adc_conversion_ticks=adc_conversion_ticks,
                                             board_status0=board_status0,
                                             adc_irq=adc_irq,
                                             trace=self._event)
        self.control = 0x0200
        self.tx = deque()
        self.rx = deque()
        self.ticks = 0
        self.due = None
        self.in_flight = None
        self.start_context = {}
        self.completed = 0
        self.empty_reads = 0

    @classmethod
    def contains(cls, address):
        return cls.BASE <= address < cls.BASE + 0x18

    handles = contains

    def _event(self, event, **fields):
        if self.trace:
            self.trace('serial', event, ticks=self.ticks, **fields)

    def read(self, address, width):
        if address == self.BASE and width == 2:
            return self.control
        if address == self.BASE + 4 and width == 2:
            # Bit0800 is an exit condition but its cause is unknown. A normal
            # modeled transfer completes through its causal RX byte count.
            return len(self.rx) | (0x8000 if len(self.tx) == self.CAPACITY else 0)
        if address == self.BASE + 0x14 and width == 1:
            if self.rx:
                value = self.rx.popleft()
                self._event('rx_pop', value=value, remaining=len(self.rx))
                return value
            self.empty_reads += 1
            if self.empty_reads <= 3 or not self.empty_reads & (self.empty_reads - 1):
                self._event('empty_rx_discard', value=0, count=self.empty_reads,
                            confidence='TENTATIVE')
            # 03c1ba92 performs an unconditional discarded read before testing
            # RX count, even on cold boot. No pending response is created here.
            return 0
        raise Trap(f'OT715 serial unsupported read {address:#010x}/{width}')

    def write(self, address, width, value):
        if address == self.BASE + 8 and width == 2:
            if self.in_flight is not None or self.control != 0:
                raise Trap('OT715 serial TX enqueue outside the stopped staging state')
            if len(self.tx) == self.CAPACITY:
                raise Trap('OT715 serial TX FIFO overflow')
            if not 0 <= value <= 0xFF:
                raise Trap(f'OT715 serial non-byte TX value {value:#x}')
            self.tx.append(value)
            self._event('tx_enqueue', value=value, count=len(self.tx))
            return
        if address != self.BASE or width != 2:
            raise Trap(f'OT715 serial unsupported write {address:#010x}/{width}')
        if value not in (0, 1, 0x0200):
            raise Trap(f'OT715 serial unsupported control {value:#06x}')
        if self.in_flight is not None:
            raise Trap('OT715 serial control changed during an active transfer')
        if value == 1:
            if not self.tx:
                raise Trap('OT715 serial start without queued bytes')
            if self.rx:
                raise Trap('OT715 serial start with unread RX data')
            self.in_flight = bytes(self.tx)
            self.tx.clear()
            self.due = self.ticks + self.TRANSFER_TICKS
            self.start_context = dict(self.context()) if self.context else {}
            self._event('transaction_start', tx=self.in_flight.hex(), due=self.due,
                        **self.start_context)
        elif value == 0:
            # Firmware stops the controller before draining RX. Preserve RX;
            # clearing it here would conceal the original drain loop.
            self.tx.clear()
        elif self.tx:
            raise Trap('OT715 serial idle selected with unsent TX bytes')
        self.control = value
        self._event('control_write', value=value)

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 serial ticks must be a nonnegative integer')
        deadline = self.ticks + ticks
        if self.due is None or deadline < self.due:
            self.ticks = deadline
            self.endpoint.advance(ticks)
            return
        # Apply the serial command at its transfer deadline, then advance the
        # endpoint through remaining time. One large advance and split ticks
        # therefore give the ADC the same conversion start/completion times.
        elapsed = self.due - self.ticks
        self.ticks = self.due
        self.endpoint.advance(elapsed)
        try:
            response = self.endpoint.exchange(self.in_flight)
        except Trap as error:
            self._event('endpoint_blocker', tx=self.in_flight.hex(),
                        start_context=self.start_context)
            pc = self.start_context.get('pc')
            suffix = f'; start PC={pc:#010x}' if pc is not None else ''
            raise Trap(f'{error}{suffix}') from error
        if len(response) != len(self.in_flight) or len(response) > self.CAPACITY:
            raise Trap('OT715 serial endpoint returned an invalid response length')
        self.rx.extend(response)
        self.completed += 1
        self._event('transaction_complete', tx=self.in_flight.hex(), rx=response.hex(),
                    count=len(response))
        self.in_flight = None
        self.due = None
        elapsed = deadline - self.ticks
        self.ticks = deadline
        self.endpoint.advance(elapsed)

    def snapshot(self):
        return dict(control=self.control, ticks=self.ticks, tx=list(self.tx),
                    rx=list(self.rx), due=self.due,
                    in_flight=self.in_flight.hex() if self.in_flight else None,
                    completed=self.completed, empty_reads=self.empty_reads,
                    capacity=self.CAPACITY, transfer_ticks=self.TRANSFER_TICKS,
                    irq='not modeled: enable/acknowledgement unknown',
                    endpoint=self.endpoint.snapshot())
