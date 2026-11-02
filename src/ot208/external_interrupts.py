"""Passive EINT control and explicit configured connector-status input.

MT6223 section3.5 defines EINTn_CON and mask/acknowledge commands. This
component does not turn pin levels, debounce durations or masks into events.
"""
from phoneemu.errors import Trap


BASE = 0x80020100
CONFIG_ADDRESSES = frozenset(BASE + 0x20 + 0x10 * pin for pin in range(8))
CONFIG_MASK = 0x8FFF  # EN15, POL11 and CNT10:0; reserved14:12 stay diagnostic.
SOURCE_MASK = 0xFF


class ExternalInterrupts:
    def __init__(self, levels=0):
        if type(levels) is not int or not 0 <= levels <= 0xFFFF:
            raise ValueError('External pin levels must be an unsigned halfword')
        self.levels = levels
        # Keep the historical attribute name, but +104 is EINT_MASK, not mode.
        self.mode = SOURCE_MASK
        self.mask_known_mask = SOURCE_MASK
        self.pending = 0
        self.last_mask_command = 0
        self.config = {address: 0 for address in CONFIG_ADDRESSES}

    def initialize_documented_control(self):
        """Upgrade a held old object without replaying lost mask commands.

        The old model retained +104 but discarded +108/+10C semantics. Its
        complete mask history cannot be inferred from that latch. Native writes
        can establish bits; a fresh constructor has the documented resetFF.
        """
        if not hasattr(self, 'mask_known_mask'):
            self.mask_known_mask = 0

    @staticmethod
    def _reject(address, width, operation, value=None):
        raise Trap(f'Unsupported external IRQ {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}')

    def _validate(self, address, width, operation, value=None):
        if (type(address) is not int or type(width) is not int or
                width not in (2, 4) or address % width):
            self._reject(address, width, operation, value)
        if value is not None and (type(value) is not int or
                                  not 0 <= value < (1 << (width * 8))):
            self._reject(address, width, operation, value)
        self.initialize_documented_control()

    def read(self, address, width):
        self._validate(address, width, 'read')
        if width == 2 and address in self.config:
            # Reserved14:12 read zero by explicit policy, not physical evidence.
            return self.config[address] & CONFIG_MASK
        if width == 4:
            if address == BASE:
                # Preserve the existing explicit external_pin_levels policy.
                # This is not a new pin-to-pending/debounce/IRQ implementation.
                return self.levels
            if address == BASE + 4:
                if self.mask_known_mask != SOURCE_MASK:
                    raise Trap('External IRQ mask history UNKNOWN after held upgrade; '
                               'fresh boot or native writes must establish every mask bit')
                return self.mode
        self._reject(address, width, 'read')

    def write(self, address, width, value):
        self._validate(address, width, 'write', value)
        if type(value) is not int:
            self._reject(address, width, 'write', value)
        if width == 2 and address in self.config:
            if value & ~CONFIG_MASK:
                self._reject(address, width, 'reserved EINTn_CON bits', value)
            self.config[address] = value
            return
        if width == 4:
            if address in (BASE + 4, BASE + 8, BASE + 0x0C, BASE + 0x10):
                if value & ~SOURCE_MASK:
                    self._reject(address, width, 'reserved source bits', value)
            if address == BASE + 4:
                self.mode = value
                self.mask_known_mask = SOURCE_MASK
                return
            if address == BASE + 8:
                self.mode &= ~value
                self.mask_known_mask |= value
                return
            if address == BASE + 0x0C:
                self.mode |= value
                self.mask_known_mask |= value
                return
            if address == BASE + 0x10:
                # Historical name retained for snapshot/test compatibility.
                self.last_mask_command = value
                self.pending &= ~value
                return
        self._reject(address, width, 'write', value)

    def snapshot(self):
        self.initialize_documented_control()
        return dict(levels=self.levels, mode=self.mode, pending=self.pending,
                    mask=self.mode if self.mask_known_mask == SOURCE_MASK else None,
                    mask_known_mask=self.mask_known_mask,
                    last_ack_command=self.last_mask_command,
                    last_mask_command=self.last_mask_command, config=dict(self.config),
                    policy='configured-cold-connector-levels; passive-mask-and-debounce-controls; no external event pulses',
                    legacy_names='mode is EINT_MASK; last_mask_command is EINT_INTACK',
                    debounce='retained control only; no timed debounce or pin-to-pending transition',
                    reserved_config_read_bits='14:12 zero EMULATOR POLICY',
                    physical_connector_and_irq_pulse_semantics='UNKNOWN')
