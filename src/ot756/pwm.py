"""Original halfword PWM configuration, without synthesized signal output.

Zero reset fields are virtual policy. Native software retains its own duty /
period comparisons and requested clock decisions; there is no ready status,
waveform, physical frequency or rendered brightness implementation here.
"""
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-stored-pwm-config-virtual-reset-v2'
BASE = 0x06008800
SIGNAL = 0x0600D800
READ_SITES = {
    SIGNAL: frozenset((0x03B706A2, 0x03B706A6, 0x03B706BE, 0x03B706F8,
                       0x03B4B8DA, 0x03B4B8E8, 0x03B3BE04)),
    BASE: frozenset((0x03B7071A, 0x03B70794)),
    BASE+4: frozenset((0x03B7071E,)),
    BASE+8: frozenset((0x03B7073A, 0x03B70786, 0x03B3BD34)),
    BASE+12: frozenset((0x03B7073C, 0x03B4B890, 0x03B4B89E)),
}
WRITE_SITES = {
    SIGNAL: frozenset((0x03B706C8, 0x03B70702, 0x03B4B8E6, 0x03B4B8F2, 0x03B3BE16)),
    BASE: frozenset((0x03B7079A,)),
    BASE+8: frozenset((0x03B7078C, 0x03B3BD3E)),
    BASE+12: frozenset((0x03B4B89C, 0x03B4B8A8)),
}
CODE_GUARDS = (
    (0x03B7069C, 0x03B706E4, ((0x03B7069C, 0x50),)),
    (0x03B706EC, 0x03B7070A, ((0x03B706EC, 0x28),)),
    (0x03B3BDB0, 0x03B3BE1A, ((0x03B3BDB0, 0x6A), (0x03B3BF3C, 0x14))),
    (0x03B70714, 0x03B70762, ((0x03B70714, 0x58),)),
    (0x03B7076C, 0x03B7079E, ((0x03B7076C, 0x38),)),
    (0x03B4B854, 0x03B4B910, ((0x03B4B854, 0xBC), (0x03B4BAA0, 0x14))),
    (0x03B3BCD6, 0x03B3BD42, ((0x03B3BCD6, 0x6C), (0x03B3BF3C, 0x14))),
)


class PwmConfig:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Host-only immutable image cache, rebuilt on load.
        self.registers = {address: 0 for address in READ_SITES}
        self.read_count = self.write_count = 0

    @staticmethod
    def handles(address):
        return address in READ_SITES

    def _fail(self, reason):
        raise Trap(f'OT756 PWM configuration: {reason}; {self.machine.context()}')

    def _guard(self, address, width, sites):
        context = self.machine.context()
        pc = context['pc']
        if (width != 2 or pc not in sites.get(address, ())
                or context['state'] != 'Thumb' or context['mode'] != 0x13
                or not self.machine.board.requested_clock_mask & (0x800 if address == SIGNAL else 0x40)):
            self._fail(f'unsupported original context {address:#010x} width={width}')
        firmware = getattr(self.machine, 'firmware', None)
        if self.firmware is None:
            if firmware is None or firmware.sha256 != IMAGE_SHA256:
                self._fail('unsupported image identity')
            self.firmware = firmware
        if (firmware is not self.firmware
                or not (type(firmware) is FirmwareImage and type(firmware.data) is bytes
                        and type(firmware.file_data) is bytes) and firmware.sha256 != IMAGE_SHA256):
            self._fail('image object/identity changed')
        spans = next(spans for start, end, spans in CODE_GUARDS if start <= pc < end)
        for start, size in spans:
            offset = start-0x03000000
            if self.machine.read(start, size) != firmware.data[offset:offset+size]:
                self._fail(f'original configuration code/literal identity at {start:#x}')

    def read(self, address, width):
        self._guard(address, width, READ_SITES)
        self.read_count += 1
        return self.registers[address]

    def write(self, address, width, value):
        self._guard(address, width, WRITE_SITES)
        if (type(value) is not int or not 0 <= value <= 0xFFFF
                or address in (BASE, BASE+8) and value & 0xFC00
                or address == BASE+12 and value & 0x0C00):
            self._fail(f'unsupported original stored fields {address:#010x} value={value!r}')
        # D800 enable and compared fields are written by native software. In
        # particular, over-period duty may leave bit15 set before native clock
        # disable; this endpoint must retain that value without normalizing it.
        self.registers[address] = value
        self.write_count += 1

    def validate_state(self):
        if (type(self.registers) is not dict or set(self.registers) != set(READ_SITES)
                or any(type(value) is not int or not 0 <= value <= 0xFFFF
                       or address in (BASE, BASE+8) and value & 0xFC00
                       or address == BASE+4 and value != 0
                       or address == BASE+12 and value & 0x0C00
                       for address, value in self.registers.items())
                or type(self.read_count) is not int or self.read_count < 0
                or type(self.write_count) is not int or self.write_count < 0):
            raise ValueError('Invalid OT756 saved PWM configuration')

    def summary(self):
        return dict(policy=POLICY,
                    registers={f'{address:#010x}': value for address, value in self.registers.items()},
                    read_count=self.read_count, write_count=self.write_count,
                    coverage='stored native configuration only; no physical waveform, frequency or brightness output')
