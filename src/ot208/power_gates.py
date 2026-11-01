"""Canonical documented power-down fields and their W1S/W1C aliases.

MT6223 Rev2.10 section8.1, visually checked tables on pages273..276,
defines these masks and reset fields. No peripheral timing, readiness or DSP
acknowledgment is supplied. Reserved-field writes remain diagnostic. One
bounded native CON2/CON4 write pair additionally retains its bus payload;
CON4 readback, fields, reset and physical timing remain UNKNOWN for MT6223.
"""
from phoneemu.errors import Trap


BASE = 0x80000300
FIELD_MASKS = (0xB84D, 0x4DFF, 0xFFFF, 0x0001)
RESET_VALUES = (0xB04D, 0x4DF7, 0xFFFF, 0x0001)
CON4_OFFSET = 0x30
NATIVE_CON2_WRITE_PC, NATIVE_CON4_WRITE_PC = 0x08192798, 0x0819279E


class PowerGates:
    def __init__(self, backing_dict=None, *, base=BASE):
        if backing_dict is not None and not isinstance(backing_dict, dict):
            raise ValueError('Power gates require a shared backing dictionary')
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - CON4_OFFSET:
            raise ValueError('Power-gate base must be word aligned within the 32-bit address space')
        self.base = base
        self.backing = backing_dict if backing_dict is not None else {}
        for bank, reset in enumerate(RESET_VALUES):
            address = base + 4 * bank
            self._validate_value(bank, self.backing.get(address, reset))
        for bank, reset in enumerate(RESET_VALUES):
            self.backing.setdefault(base + 4 * bank, reset)
        self.pending_con2_echo = None
        self.con4_last_bus_value = None
        self.con4_echo_writes = 0

    def _con4(self, address, width):
        if type(address) is not int or address != self.base + CON4_OFFSET:
            return False
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported OT208 power-gate access width: {address:#010x}, width={width!r}')
        return True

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
        if self._con4(address, width):
            raise Trap('OT208 PDN_CON4 read value is UNKNOWN; native write echo only')
        decoded = self._decode(address, width)
        if decoded is None:
            return None
        bank, alias = decoded
        if alias:
            raise Trap('OT208 power-gate SET/CLEAR aliases have no modeled read value')
        value = self.backing[self.base + 4 * bank]
        self._validate_value(bank, value)
        return value

    def write_override(self, address, width, value, *, pc=None):
        if self._con4(address, width):
            self._validate_value(2, value)
            canonical = self.backing[self.base + 8]
            self._validate_value(2, canonical)
            if (type(pc) is not int or pc != NATIVE_CON4_WRITE_PC
                    or self.pending_con2_echo is None
                    or value != self.pending_con2_echo or value != canonical):
                raise Trap('Unsupported OT208 PDN_CON4 write: expected the paired native CON2 echo')
            # Record the MCU-authored payload, without inventing CON4's field
            # layout, reset contents, readback, alignment or physical effects.
            self.con4_last_bus_value = value
            self.con4_echo_writes += 1
            self.pending_con2_echo = None
            return True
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
        self.pending_con2_echo = (value if bank == 2 and alias == 0
                                  and type(pc) is int and pc == NATIVE_CON2_WRITE_PC else None)
        return True

    def snapshot(self):
        return dict(canonical_registers={self.base + 4 * bank: self.backing[self.base + 4 * bank]
                                        for bank in range(4)},
                    field_masks=list(FIELD_MASKS), reset_values=list(RESET_VALUES),
                    policy='documented power-down configuration fields; reserved bits read as zero',
                    aliases='halfword W1S/W1C; no modeled alias read value',
                    con4_echo=dict(last_bus_value=self.con4_last_bus_value,
                                   accepted_writes=self.con4_echo_writes,
                                   pending_con2_value=self.pending_con2_echo,
                                   classification='STRONG INFERENCE: native paired power-control write',
                                   reset_readback_and_field_layout='UNKNOWN for MT6223',
                                   physical_alignment_and_side_effects='unsupported; payload retention only'),
                    peripheral_timing_and_ready='unsupported')
