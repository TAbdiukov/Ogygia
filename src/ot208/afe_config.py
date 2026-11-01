"""Exact passive AFE/MIXED startup configuration, never an audio engine.

Native unlocked D8D1A..D8D9A corroborates these halfword accesses. MT6223
Rev2.10 sections6.2 and9.2.6–7 document configuration/enable distinctions.
Operation, interface, analog-power and AGC starts remain diagnostic. EQ taps
are write-only. The analog revision register80500004 is deliberately unowned.
"""
from phoneemu.errors import Trap


COEFFICIENTS = frozenset(range(0x80400040, 0x804000F4, 4))
WRITES = {
    0x80400000: (0,),                 # Voice operation/8kHz IRQs disabled.
    0x8040000C: (0x80, 0x81),         # Native redundant-digit/dither setup.
    0x80400014: (0,),                 # DAI/PCM/EDI interfaces disabled.
    0x80400018: (0,),                 # Native read/clear loopback modes.
    0x80400020: (0,),                 # Audio operation/IRQs disabled.
    0x80400024: (0, 0x100),           # Passive audio path configuration.
    0x80500100: (0x777,),             # Analog voice gains.
    0x80500104: (0x40, 0x4F),         # Native revision-dependent bias branch.
    0x80500108: (0x84,),              # Voice analog configuration.
    0x8050010C: (0,),                 # Analog voice power-up disabled.
    0x80500110: (0,),                 # AGC operation disabled.
    0x80500200: (0x77,),              # Analog audio gains.
    0x80500204: (0x1120,),            # Analog audio buffer configuration.
    0x80500208: (0,),                 # Analog audio power-up disabled.
    **{address: (0x7FFF,) if address == 0x80400040 else (0,) for address in COEFFICIENTS},
}
# MIXED+108 has a documented nonzero VIBOOT reset bit, whose precise reset
# halfword is not inferred here. Its native write84 precedes this model's reads.
ZERO_RESETS = frozenset(WRITES) - COEFFICIENTS - {0x80500108}


class AFEConfiguration:
    def __init__(self, backing_dict):
        if not isinstance(backing_dict, dict):
            raise ValueError('AFE configuration requires a shared backing dictionary')
        self.backing = backing_dict
        for address in ZERO_RESETS:
            self.backing.setdefault(address, 0)

    @staticmethod
    def _known(address):
        return type(address) is int and address in WRITES

    @staticmethod
    def _width(address, width):
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported OT208 AFE configuration width: {address:#010x}, width={width!r}')

    def read_override(self, address, width):
        if not self._known(address):
            return None
        self._width(address, width)
        if address in COEFFICIENTS:
            raise Trap(f'OT208 AFE coefficient is write-only: {address:#010x}')
        if address not in self.backing:
            raise Trap(f'OT208 AFE configuration has no established reset/native value: {address:#010x}')
        value = self.backing[address]
        allowed = WRITES[address] + ((0,) if address in ZERO_RESETS else ())
        if type(value) is not int or value not in allowed:
            raise Trap(f'Unsupported retained OT208 AFE configuration: {address:#010x}, value={value!r}')
        return value

    def write_override(self, address, width, value):
        if not self._known(address):
            return False
        self._width(address, width)
        if type(value) is not int or value not in WRITES[address]:
            raise Trap(f'Unsupported OT208 AFE operation/configuration: {address:#010x}, value={value!r}')
        self.backing[address] = value
        return True

    def snapshot(self):
        return dict(policy='passive exact halfword startup configuration; active AFE operations unsupported',
                    registers={f'{address:08x}': self.backing[address]
                               for address in sorted(WRITES) if address in self.backing},
                    coefficient_registers=45, coefficient_readback='write-only; diagnostic',
                    analog_revision='UNKNOWN; 80500004 unowned',
                    audio_output_and_interrupt_generation='unsupported')
