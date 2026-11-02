"""Strict halfword RTC fields established by original OT-208 instructions.

Native 0x081A71A8 writes six raw calendar fields and checks their readback;
0x081A7174 reads seven fields. Cold initialization at 0x080DC52C writes
weekday/control fields, and 0x081A7394 writes signatures 0xA357/0x67D2.
The emulator does not install those values or the firmware's default date.

EMULATOR POLICY: modeled fields reset to zero, writes are immediately visible,
the unused read/ack at +4 returns idle zero, and the calendar stays frozen.
Physical year base, oscillator rate, protection/commit protocols and RTC IRQ
timing remain UNKNOWN. No busy bit or interrupt is fabricated.
"""
from phoneemu.errors import Trap


RTC_BASE = 0x80210000


class RTCRegisters:
    LATCH_OFFSETS = frozenset((0, 8, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24,
                               0x28, 0x2C, 0x30, 0x34, 0x38, 0x3C, 0x40,
                               0x44, 0x48, 0x4C, 0x50, 0x54, 0x58, 0x5C))
    READ_ACK_OFFSET = 4

    def __init__(self, *, base=RTC_BASE, reset_values=None):
        if (type(base) is not int or base & 0xFFF or
                not 0 <= base <= 0xFFFFF000):
            raise ValueError('RTC base must be a page-aligned 32-bit address')
        self.base = base
        self.registers = dict.fromkeys((base + offset for offset in self.LATCH_OFFSETS), 0)
        # RTC_CII_EN: ten documented R/W event enables. The existing frozen
        # calendar policy never generates their counter-update events.
        self.counter_increment_enable = 0
        # Overrides use absolute addresses, matching the MMIO read/write API.
        if reset_values is not None:
            if not isinstance(reset_values, dict):
                raise ValueError('RTC reset_values must map absolute modeled register addresses to halfwords')
            for address, value in reset_values.items():
                if (type(address) is not int or address not in self.registers or
                        type(value) is not int or not 0 <= value <= 0xFFFF):
                    raise ValueError('RTC reset_values contains an unknown, read-only or invalid field')
            self.registers.update(reset_values)

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 RTC {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}')

    def _access(self, address, width, operation, value=None):
        if (type(address) is not int or type(width) is not int or width != 2 or
                address & 1 or not self.base <= address < self.base + 0x1000):
            self._reject(address, width, operation, value)
        if operation == 'write' and (type(value) is not int or not 0 <= value <= 0xFFFF):
            self._reject(address, width, operation, value)

    def read(self, address, width):
        self._access(address, width, 'read')
        if address == self.base + self.READ_ACK_OFFSET:
            return 0
        if address == self.base + 0x0C:
            return self.counter_increment_enable
        if address in self.registers:
            return self.registers[address]
        self._reject(address, width, 'read')

    def write(self, address, width, value):
        self._access(address, width, 'write', value)
        if address == self.base + 0x0C:
            if value & ~0x3FF:
                self._reject(address, width, 'write', value)
            self.counter_increment_enable = value
            return
        if address not in self.registers:
            self._reject(address, width, 'write', value)
        self.registers[address] = value

    def snapshot(self):
        return dict(base=self.base, registers=dict(self.registers),
                    counter_increment_irq_enable=self.counter_increment_enable,
                    counter_increment_events='not generated; calendar remains frozen',
                    read_ack_idle=0, calendar_progression='frozen',
                    policy='zero-reset; immediate-native-write-readback; firmware-owned-calendar-and-signatures',
                    physical_year_base_rate_and_commit_protocol='UNKNOWN')
