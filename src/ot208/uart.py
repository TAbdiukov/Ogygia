"""Observed OT-208 halfword UART transport and explicit host byte queues.

CONFIRMED: ROM 0x082307A8 contains bases 0x80130000/0x80180000;
native 0x081AC928/0x081AD654/0x08102D00 program these registers with
halfword accesses. LCR 0xBF selects the EFR/XON/XOFF register bank and
LCR bit 7 selects the divisor latches. 0x081029E4 polls LSR bit 0x20
before writing a byte to the transmitter.

EMULATOR POLICY: configured transmitters drain immediately into an ordered
host capture, reset configuration is zero, and absent modem inputs are zero.
Receive data exists only after feed_rx(). Physical baud/timing and UART IRQ
delivery remain UNKNOWN; an enabled pending interrupt is diagnostic when
firmware asks for its cause. No AT commands or replies are synthesized.
"""
from collections import deque

from phoneemu.errors import Trap


UART_BASES = (0x80130000, 0x80180000)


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
            return self.rx.popleft()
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
            return
        if offset == 4:
            self.ier = value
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
        return dict(base=self.base, lcr=self.lcr, ier=self.ier, mcr=self.mcr,
                    fcr=self.fcr, divisor_low=self.divisor_low,
                    divisor_high=self.divisor_high, enhanced=dict(self.enhanced),
                    config=dict(self.config), queued_rx=list(self.rx), tx=list(self.tx),
                    tx_ready=self.tx_ready, modem_status=self.modem_status,
                    interrupt_pending=self.interrupt_pending,
                    policy='zero-config-reset; immediate-ordered-TX; explicit-RX-only',
                    physical_rate_and_interrupt_delivery='UNKNOWN')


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
