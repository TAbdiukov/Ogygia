"""Five stored halfword PWM fields with an explicit virtual zero reset.

Native software owns comparisons, masks and clock requests. This endpoint
retains complete uint16 words and produces no waveform, timing, IRQ, physical
frequency or rendered brightness. Historical code-site tables are evidence
and fixture inputs, not access permissions.
"""
from phoneemu.errors import Trap

POLICY = 'ot756-stored-pwm-config-uint16-v3'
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
REGISTERS = frozenset((BASE, BASE+4, BASE+8, BASE+12, SIGNAL))


class PwmConfig:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Legacy host-only cache field; never serialized.
        self.registers = {address: 0 for address in REGISTERS}
        self.read_count = self.write_count = 0

    @staticmethod
    def handles(address):
        return type(address) is int and address in REGISTERS

    def _fail(self, reason):
        raise Trap(f'OT756 PWM configuration: {reason}; {self.machine.context()}')

    def _guard(self, address, width, *, write=False):
        from .board import Board
        from .rom_library import RomLibrary
        m=self.machine;b=getattr(m,'board',None);lib=getattr(m,'rom_library',None)
        if (type(b) is not Board or b.machine is not m or b.pwm is not self
                or type(lib) is not RomLibrary or lib.machine is not m
                or type(address) is not int or address not in REGISTERS
                or type(width) is not int or width!=2
                or getattr(m,'pending',None) is not None):
            self._fail('owned stored halfword register required without an unfinished assist')
        lease=m.device_transaction
        if lease is not None and not (write and type(lease) is tuple and len(lease)==3
                and lease[0] is b and type(lease[1]) is int and lease[1]==address
                and type(lease[2]) is int and lease[2]==address+2):
            self._fail('foreign or fragmented bus transaction')
        try:self.validate_state()
        except ValueError as error:self._fail(str(error))
        # Image identity belongs to this model. Access is independent of the
        # caller's instructions, CPU mode, stack and requested PWM clock.
        lib._image()

    def read(self, address, width):
        self._guard(address,width)
        self.read_count += 1
        return self.registers[address]

    def write(self, address, width, value):
        self._guard(address,width,write=True)
        if type(value) is not int or not 0<=value<=0xFFFF:
            self._fail(f'stored value must be uint16: {value!r}')
        self.registers[address] = value
        self.write_count += 1

    def validate_state(self):
        if (type(self.registers) is not dict or set(self.registers)!=REGISTERS
                or any(type(address) is not int for address in self.registers)
                or any(type(value) is not int or not 0<=value<=0xFFFF
                       for value in self.registers.values())
                or type(self.read_count) is not int or self.read_count<0
                or type(self.write_count) is not int or self.write_count<0):
            raise ValueError('Invalid OT756 saved PWM configuration')

    def summary(self):
        return dict(policy=POLICY,
                    registers={f'{address:#010x}':value for address,value in self.registers.items()},
                    read_count=self.read_count,write_count=self.write_count,
                    coverage='stored uint16 configuration only; no physical waveform, frequency or brightness output')
