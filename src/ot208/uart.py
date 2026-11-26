"""Observed OT-208 halfword UART transport and explicit host byte queues.

CONFIRMED: ROM 0x082307A8 contains bases 0x80130000/0x80180000;
native 0x081AC928/0x081AD654/0x08102D00 program these registers with
halfword accesses. LCR 0xBF selects the EFR/XON/XOFF register bank and
LCR bit 7 selects the divisor latches. 0x081029E4 polls LSR bit 0x20
before writing a byte to the transmitter.

EMULATOR POLICY: configured transmitters drain immediately into an ordered
host capture, reset configuration is zero, and absent modem inputs are zero.
Explicit host input can attach a virtual wire to a natively configured UART.
Its short-buffer timeout and immediate TX drain are virtual timing policies.
"""
from collections import deque

from phoneemu.errors import Trap


UART_BASES = (0x80130000, 0x80180000)
ISR_DESCRIPTORS = (
    dict(base=UART_BASES[0], logical_source=7, read_pc=0x08101F5A, code_start=0x08101F54, code_size=0x12,
         path=(0x08101F5C, 0x08101F5E, 0x08101F60, 0x08101F62, 0x08101F64)),
    dict(base=UART_BASES[1], logical_source=9, read_pc=0x08101FCA, code_start=0x08101FC4, code_size=0x74,
         path=(0x08101FCC, 0x08101FCE, 0x08101FD0, 0x08101FD2, 0x08101FD4,
               0x08101FD6, 0x08101FD8, 0x08101FDA)),
)
RX_THRESHOLD = 6  # Native FCR trigger selection 1 in the MT6223C manual.
WIRE_RX_CAPACITY = 16
RX_IDLE_TICKS = 12_000  # Virtual gap of about four 115200 baud 8N1 characters.


class UARTChannel:
    # Native baud configuration at 0x08102D00 and setup at 0x081AC928.
    CONFIG_OFFSETS = frozenset((0x20, 0x24, 0x28, 0x2C, 0x34, 0x38,
                                0x40, 0x44, 0x48))
    ENHANCED_OFFSETS = frozenset((8, 0x10, 0x14, 0x18, 0x1C))

    def __init__(self, base, *, tx_ready=True, modem_status=0):
        if (type(base) is not int or base & 0xFFF or
                not 0 <= base <= 0xFFFFF000):
            raise ValueError('UART base must be a page-aligned 32-bit address')
        if type(tx_ready) is not bool:
            raise ValueError('tx_ready must be boolean')
        if type(modem_status) is not int or not 0 <= modem_status <= 0xFFFF:
            raise ValueError('modem_status must be a halfword')
        self.base = base
        self.tx_ready = tx_ready
        self.modem_status = modem_status
        self.lcr = 0
        self.ier = 0
        self.mcr = 0
        self.fcr = 0
        self.divisor_low = 0
        self.divisor_high = 0
        self.enhanced = dict.fromkeys(self.ENHANCED_OFFSETS, 0)
        self.config = dict.fromkeys(self.CONFIG_OFFSETS, 0)
        self.rx = deque()
        self.tx = bytearray()
        self.wire = None

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 UART {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}, lcr={self.lcr:#x}')

    def _access(self, address, width, operation, value=None):
        if (type(address) is not int or type(width) is not int or width != 2 or
                address & 1 or not self.base <= address < self.base + 0x1000):
            self._reject(address, width, operation, value)
        if operation == 'write' and (type(value) is not int or not 0 <= value <= 0xFFFF):
            self._reject(address, width, operation, value)
        return address - self.base

    @property
    def tx_bytes(self):
        return bytes(self.tx)

    @property
    def line_status(self):
        return (0x60 if self.tx_ready else 0) | bool(self.rx)

    @property
    def interrupt_pending(self):
        # These conditions identify an essential unimplemented IRQ boundary;
        # they do not fabricate an interrupt controller event or cause code.
        return bool((self.rx and self.ier & 1) or (self.tx_ready and self.ier & 2))

    def feed_rx(self, data):
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise ValueError('UART receive input must be an explicit byte buffer')
        self.rx.extend(bytes(data))

    @property
    def native_wire_configured(self):
        return self.lcr == 3 and self.fcr & 0xC1 == 0x41 and self.modem_status == 0

    @property
    def wire_tx_enabled(self):
        # UART1's native TX interrupt starts a separate, unsupported DMA path.
        return self.base == UART_BASES[0] and self.tx_ready and bool(self.ier & 2)

    def accept_wire(self, data, *, line, tick):
        count = min(len(data), max(0, WIRE_RX_CAPACITY - len(self.rx)))
        if not count:
            return 0
        if self.wire is None:
            self.wire = dict(line=line, rx_deadline=None, tx_empty=self.wire_tx_enabled)
        self.feed_rx(data[:count])
        self.wire['rx_deadline'] = tick + RX_IDLE_TICKS
        return count

    def wire_deadline(self, tick):
        if self.native_wire_configured and self.ier & 1 and 0 < len(self.rx) < RX_THRESHOLD:
            deadline = self.wire['rx_deadline']
            if deadline is not None and deadline > tick:
                return deadline
        return None

    def wire_cause(self, tick):
        if not self.native_wire_configured:
            return None
        if self.rx and self.ier & 1:
            if len(self.rx) >= RX_THRESHOLD:
                return 4
            if self.wire['rx_deadline'] is not None and tick >= self.wire['rx_deadline']:
                return 12
        if self.wire['tx_empty'] and self.wire_tx_enabled:
            return 2
        return None

    def read_wire_iir(self, address, width, tick):
        if self._access(address, width, 'read') != 8:
            self._reject(address, width, 'wire IIR read')
        cause = self.wire_cause(tick)
        if cause == 2:
            self.wire['tx_empty'] = False
        return 1 if cause is None else cause

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset == 0x0C:
            return self.lcr
        if offset in self.CONFIG_OFFSETS:
            return self.config[offset]
        if self.lcr == 0xBF:
            if offset in self.ENHANCED_OFFSETS:
                return self.enhanced[offset]
            self._reject(address, width, 'unestablished enhanced-bank read')
        if self.lcr & 0x80 and offset in (0, 4):
            return self.divisor_low if offset == 0 else self.divisor_high
        if offset == 0:
            if not self.rx:
                raise Trap(f'OT208 UART receive read with no explicit input: base={self.base:#x}')
            value = self.rx.popleft()
            if self.wire is not None and not self.rx:
                self.wire['rx_deadline'] = None
            return value
        if offset == 4:
            return self.ier
        if offset == 8:
            if self.interrupt_pending:
                raise Trap(f'OT208 UART interrupt cause is unimplemented: base={self.base:#x}, '
                           f'ier={self.ier:#x}, queued_rx={len(self.rx)}')
            return 1  # Explicit idle/no pending UART interrupt policy.
        if offset == 0x10:
            return self.mcr
        if offset == 0x14:
            return self.line_status
        if offset == 0x18:
            return self.modem_status
        self._reject(address, width, 'read')

    def write(self, address, width, value):
        offset = self._access(address, width, 'write', value)
        if offset == 0x0C:
            if value > 0xFF:
                self._reject(address, width, 'unestablished line-control value', value)
            self.lcr = value
            return
        if offset in self.CONFIG_OFFSETS:
            self.config[offset] = value
            return
        if self.lcr == 0xBF:
            if offset in self.ENHANCED_OFFSETS:
                self.enhanced[offset] = value
                return
            self._reject(address, width, 'unestablished enhanced-bank write', value)
        if self.lcr & 0x80 and offset in (0, 4):
            if value > 0xFF:
                self._reject(address, width, 'unestablished divisor value', value)
            if offset == 0:
                self.divisor_low = value
            else:
                self.divisor_high = value
            return
        if offset == 0:
            if value > 0xFF or not self.tx_ready:
                self._reject(address, width, 'unavailable byte transmitter', value)
            self.tx.append(value)
            if self.wire is not None and self.wire_tx_enabled:
                self.wire['tx_empty'] = True
            return
        if offset == 4:
            self.ier = value
            if self.wire is not None:
                self.wire['tx_empty'] = self.wire_tx_enabled
            return
        if offset == 8:
            if value & 2 and self.rx:
                raise Trap(f'OT208 UART receive FIFO reset with queued input is unimplemented: base={self.base:#x}')
            self.fcr = value
            return
        if offset == 0x10:
            self.mcr = value
            return
        self._reject(address, width, 'write', value)

    def snapshot(self):
        state = dict(base=self.base, lcr=self.lcr, ier=self.ier, mcr=self.mcr,
                    fcr=self.fcr, divisor_low=self.divisor_low,
                    divisor_high=self.divisor_high, enhanced=dict(self.enhanced),
                    config=dict(self.config), queued_rx=list(self.rx), tx=list(self.tx),
                    tx_ready=self.tx_ready, modem_status=self.modem_status,
                    interrupt_pending=self.interrupt_pending,
                    policy='zero-config-reset; immediate-ordered-TX; explicit-RX-only',
                    physical_rate_and_interrupt_delivery='UNKNOWN')
        if self.wire is not None:
            state['virtual_wire'] = dict(self.wire)
        return state


class UARTController:
    """Route the two ROM-selected channels without claiming intervening MMIO."""

    def __init__(self, *, tx_ready=True, modem_status=0):
        self.channels = tuple(UARTChannel(base, tx_ready=tx_ready, modem_status=modem_status)
                              for base in UART_BASES)

    def _channel_for(self, address):
        if type(address) is int:
            for channel in self.channels:
                if channel.base <= address < channel.base + 0x1000:
                    return channel
        raise Trap(f'Unsupported OT208 UART address: {address!r}')

    def read(self, address, width):
        return self._channel_for(address).read(address, width)

    def write(self, address, width, value):
        self._channel_for(address).write(address, width, value)

    def feed_rx(self, channel, data):
        if type(channel) is not int or not 0 <= channel < len(self.channels):
            raise ValueError('UART channel must be 0 or 1')
        self.channels[channel].feed_rx(data)

    def snapshot(self):
        return dict(channels=[channel.snapshot() for channel in self.channels])
