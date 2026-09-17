"""Bounded synchronous FIFO at 06009800 and its known board-control writes.

The firmware's byte TX/RX protocol is preserved. Timing, FIFO capacity and empty
read data are provisional. Unknown endpoint reads stop instead of inventing
power, ADC, chip-identification or calibration values.
"""
from collections import deque

from phoneemu.errors import Trap


class BoardControlEndpoint:
    """HLE write sink for the exact commands used by native board setup.

    Original 03c1aeea initializes these command bytes. 03c1af94/afc0 prove
    E0|reg and A0|reg are read commands; their external response is unknown.
    Write samples are discarded by the original synchronous write routine.
    """

    WRITE_WIDTHS = {0xC0: 1, 0x82: 2, 0xC4: 1, 0xC6: 1,
                    0xCC: 1, 0xCE: 1, 0xDE: 1}

    def __init__(self):
        self.registers = {}
        self.transactions = deque(maxlen=32)

    def exchange(self, data):
        command = data[0]
        width = self.WRITE_WIDTHS.get(command)
        if width is None or len(data) != width + 1:
            operation = 'read' if command & 0xE0 in (0xA0, 0xE0) else 'transaction'
            raise Trap(f'OT715 serial unknown board-control {operation}: '
                       f'tx={data.hex(" ")}; external response is not established')
        value = int.from_bytes(data[1:], 'big')
        self.registers[command & 0x1F] = (width, value)
        self.transactions.append(dict(tx=data.hex(), register=command & 0x1F,
                                      width=width, value=value))
        # Provisional idle-line samples for write-only transfers. These are
        # deliberately unavailable for read commands, including written regs.
        return bytes(len(data))

    def snapshot(self):
        return dict(hle='known board-control writes only',
                    registers={f'{reg:02x}': dict(width=width, value=value)
                               for reg, (width, value) in self.registers.items()},
                    transactions=list(self.transactions))


class SerialFIFO:
    BASE = 0x06009800
    # A count fits three bits. Four entries is provisional; observed boot
    # transactions use only two/three. Unsupported larger commands still stop.
    CAPACITY = 4
    TRANSFER_TICKS = 1

    def __init__(self, trace=None, context=None):
        self.trace = trace
        self.context = context
        self.endpoint = BoardControlEndpoint()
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
        self.ticks += ticks
        if self.due is None or self.ticks < self.due:
            return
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

    def snapshot(self):
        return dict(control=self.control, ticks=self.ticks, tx=list(self.tx),
                    rx=list(self.rx), due=self.due,
                    in_flight=self.in_flight.hex() if self.in_flight else None,
                    completed=self.completed, empty_reads=self.empty_reads,
                    capacity=self.CAPACITY, transfer_ticks=self.TRANSFER_TICKS,
                    irq='not modeled: enable/acknowledgement unknown',
                    endpoint=self.endpoint.snapshot())
