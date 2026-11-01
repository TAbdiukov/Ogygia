"""Two passive BSI data latches, with explicit virtual cold-boot inputs.

Native L1 reads D0_DAT as retained boot context, optionally D1_DAT when its
marker matches. Their physical reset contents are UNKNOWN. Configured initial
values are not RF responses; controls and immediate transfers remain strict.
"""
from phoneemu.errors import Trap


BASE = 0x80220000
DATA_OFFSETS = frozenset((0x08, 0x10))


class BSIRegisters:
    def __init__(self, boot_data=0, boot_aux=0, *, base=BASE):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x10:
            raise ValueError('BSI base must be word aligned within the 32-bit address space')
        for name, value in (('boot_data', boot_data), ('boot_aux', boot_aux)):
            if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                raise ValueError(f'{name} must be an unsigned word')
        self.base = base
        self.boot_data, self.boot_aux = boot_data, boot_aux
        self.registers = {0x08: boot_data, 0x10: boot_aux}

    def _access(self, address, width, direction):
        if type(address) is not int or address - self.base not in DATA_OFFSETS:
            raise Trap(f'Unknown essential BSI {direction}: address={address!r}, width={width!r}')
        if type(width) is not int or width != 4:
            raise Trap(f'Unsupported BSI data access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def read(self, address, width):
        return self.registers[self._access(address, width, 'read')]

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise Trap(f'Unsupported BSI data word: address={address:#010x}, value={value!r}')
        self.registers[offset] = value

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: retained BSI data with configured virtual cold-boot inputs',
                    configured_boot_data=self.boot_data, configured_boot_aux=self.boot_aux,
                    data_registers={self.base + offset: value for offset, value in self.registers.items()},
                    physical_reset_contents='UNKNOWN', rf_responses='unsupported',
                    controls_and_transfers='unsupported')
