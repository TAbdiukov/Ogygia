"""Passive BSI boot data and the native inactive-slot initialization path.

Native L1 reads D0_DAT as retained boot context, optionally D1_DAT when its
marker matches. Their physical reset contents are UNKNOWN. Configured initial
values are not RF responses. Immediate transfers and active slots remain strict.
"""
from phoneemu.errors import Trap


BASE = 0x80220000
DATA_OFFSETS = frozenset((0x08, 0x10))
CONTROL_OFFSETS = frozenset(4 + 8 * index for index in range(40)) | frozenset(
    0x144 + 0x10 * index for index in range(4))
PASSIVE_CONTROL_MASK = 0x1F7  # R/W fields; IMOD bit3 remains unsupported.


class BSIRegisters:
    def __init__(self, boot_data=0, boot_aux=0, *, base=BASE):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x1A4:
            raise ValueError('BSI base must be word aligned within the 32-bit address space')
        for name, value in (('boot_data', boot_data), ('boot_aux', boot_aux)):
            if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                raise ValueError(f'{name} must be an unsigned word')
        self.base = base
        self.boot_data, self.boot_aux = boot_data, boot_aux
        self.registers = {0x08: boot_data, 0x10: boot_aux}
        self.control = 0  # Documented BSI_CON R/W-field reset.
        self.write_controls, self.active_controls = {}, {}
        self.pair_count = None

    def _access(self, address, width, direction):
        if (type(address) is not int or address - self.base not in
                (DATA_OFFSETS | CONTROL_OFFSETS | {0, 0x1A4})):
            raise Trap(f'Unknown essential BSI {direction}: address={address!r}, width={width!r}')
        expected = 4 if address - self.base in DATA_OFFSETS else 2
        if type(width) is not int or width != expected:
            raise Trap(f'Unsupported BSI data access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def _control_bank(self):
        return self.active_controls if self.control & 0x100 else self.write_controls

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset == 0:
            return self.control
        if offset in CONTROL_OFFSETS:
            if offset not in self._control_bank():
                raise Trap('BSI slot control has no prior native programmed value')
            return self._control_bank()[offset]
        if offset == 0x1A4:
            if self.pair_count is None:
                raise Trap('BSI pair count has no prior native programmed value')
            return self.pair_count
        if self.control & 0x100:
            raise Trap('Unsupported BSI active-buffer data read')
        return self.registers[offset]

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if offset == 0:
            if type(value) is not int or value < 0 or value & ~PASSIVE_CONTROL_MASK:
                raise Trap('Unsupported BSI control: immediate transfer or reserved fields')
            self.control = value
            return
        if offset in CONTROL_OFFSETS:
            if type(value) is not int or value != 20:
                raise Trap('Unsupported BSI slot: only native inactive event20 is modeled')
            self._control_bank()[offset] = value
            return
        if offset == 0x1A4:
            if type(value) is not int or value != 44:
                raise Trap('Unsupported BSI pair count: only native44-slot configuration is modeled')
            self.pair_count = value
            return
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise Trap(f'Unsupported BSI data word: address={address:#010x}, value={value!r}')
        if self.control & 0x100:
            raise Trap('Unsupported BSI active-buffer data write')
        self.registers[offset] = value

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: retained BSI data with configured virtual cold-boot inputs',
                    configured_boot_data=self.boot_data, configured_boot_aux=self.boot_aux,
                    data_registers={self.base + offset: value for offset, value in self.registers.items()},
                    control=self.control, pair_count=self.pair_count,
                    inactive_write_controls={self.base + offset: value
                                             for offset, value in self.write_controls.items()},
                    inactive_active_controls={self.base + offset: value
                                              for offset, value in self.active_controls.items()},
                    physical_reset_contents='UNKNOWN', rf_responses='unsupported',
                    controls_and_transfers='passive configuration only; active transfers unsupported')
