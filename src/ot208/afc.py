"""Native AFC startup configuration; no oscillator or analog event model."""
from phoneemu.errors import Trap


BASE = 0x80240000


class AFCRegisters:
    def __init__(self, *, base=BASE):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x14:
            raise ValueError('AFC base must be word aligned within the 32-bit address space')
        self.base = base
        self.control = 0
        self.power_up_period = 0xFF

    def _access(self, address, width, direction):
        if type(address) is not int or address - self.base not in (0, 0x14):
            raise Trap(f'Unknown essential AFC {direction}: address={address!r}, width={width!r}')
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported AFC access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        return self.control if offset == 0 else self.power_up_period

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if offset == 0:
            if type(value) is not int or value != 0:
                raise Trap('Unsupported AFC control: active, force, hold or reserved fields')
            self.control = value
        else:
            if type(value) is not int or not 0 <= value <= 0x1FFF:
                raise Trap('Unsupported AFC power-up period: expected a 13-bit configuration')
            self.power_up_period = value

    def snapshot(self):
        return {
            'base': self.base,
            'control': self.control,
            'power_up_period': self.power_up_period,
            'scope': 'passive startup configuration; AFC buffers, events and DAC output unsupported',
        }
