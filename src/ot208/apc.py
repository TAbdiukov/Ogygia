"""APC mode selection used by native L1 startup, without RF/DAC synthesis."""
from phoneemu.errors import Trap


BASE = 0x80250000
CONTROL_OFFSET = 0xE0


class APCRegisters:
    def __init__(self, *, base=BASE):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - CONTROL_OFFSET:
            raise ValueError('APC base must be word aligned within the 32-bit address space')
        self.base = base
        self.control = 2  # APC_CON: GSM=1, FPU=0, documented hardware reset.

    def _access(self, address, width, direction):
        if type(address) is not int or address != self.base + CONTROL_OFFSET:
            raise Trap(f'Unknown essential APC {direction}: address={address!r}, width={width!r}')
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported APC control access width: address={address:#010x}, width={width!r}')

    def read(self, address, width):
        self._access(address, width, 'read')
        return self.control

    def write(self, address, width, value):
        self._access(address, width, 'write')
        if type(value) is not int or value not in (0, 2):
            raise Trap('Unsupported APC control: force DAC power-up or reserved fields')
        self.control = value

    def snapshot(self):
        return {
            'base': self.base,
            'control': self.control,
            'mode': 'GSM' if self.control & 2 else 'GPRS',
            'scope': 'passive control only; APC ramping, RF and DAC outputs unsupported',
        }
