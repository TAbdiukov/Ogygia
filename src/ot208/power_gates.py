"""Canonical documented power-down fields and their W1S/W1C aliases.

MT6223 Rev2.10 section8.1, visually checked tables on pages273..276,
defines these masks and reset fields. No peripheral timing, readiness or DSP
acknowledgment is supplied. Reserved-field writes remain diagnostic.
"""
from phoneemu.errors import Trap


BASE = 0x80000300
FIELD_MASKS = (0xB84D, 0x4DFF, 0xFFFF, 0x0001)
RESET_VALUES = (0xB04D, 0x4DF7, 0xFFFF, 0x0001)


class PowerGates:
    def __init__(self, backing_dict=None, *, base=BASE):
        if backing_dict is not None and not isinstance(backing_dict, dict):
            raise ValueError('Power gates require a shared backing dictionary')
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x2C:
            raise ValueError('Power-gate base must be word aligned within the 32-bit address space')
        self.base = base
        self.backing = backing_dict if backing_dict is not None else {}
        for bank, reset in enumerate(RESET_VALUES):
            address = base + 4 * bank
            self._validate_value(bank, self.backing.get(address, reset))
        for bank, reset in enumerate(RESET_VALUES):
            self.backing.setdefault(base + 4 * bank, reset)

    def _decode(self, address, width):
        if type(address) is not int:
            return None
        offset = address - self.base
        if offset < 0 or offset > 0x2C or offset & 3:
            return None
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported OT208 power-gate access width: {address:#010x}, width={width!r}')
        return (offset & 0xC) // 4, offset // 0x10

    @staticmethod
    def _validate_value(bank, value):
        if type(value) is not int or value < 0 or value > 0xFFFF or value & ~FIELD_MASKS[bank]:
            raise Trap(f'Unsupported OT208 power-gate fields: bank={bank}, value={value!r}')

    def read_override(self, address, width):
        decoded = self._decode(address, width)
        if decoded is None:
            return None
        bank, alias = decoded
        if alias:
            raise Trap('OT208 power-gate SET/CLEAR aliases have no modeled read value')
        value = self.backing[self.base + 4 * bank]
        self._validate_value(bank, value)
        return value

    def write_override(self, address, width, value):
        decoded = self._decode(address, width)
        if decoded is None:
            return False
        bank, alias = decoded
        self._validate_value(bank, value)
        canonical = self.base + 4 * bank
        previous = self.backing[canonical]
        self._validate_value(bank, previous)
        if alias == 0:
            following = value
        elif alias == 1:
            following = previous | value
        else:
            following = previous & ~value
        self.backing[canonical] = following
        return True

    def snapshot(self):
        return dict(canonical_registers={self.base + 4 * bank: self.backing[self.base + 4 * bank]
                                        for bank in range(4)},
                    field_masks=list(FIELD_MASKS), reset_values=list(RESET_VALUES),
                    policy='documented power-down configuration fields; reserved bits read as zero',
                    aliases='halfword W1S/W1C; no modeled alias read value',
                    peripheral_timing_and_ready='unsupported')
