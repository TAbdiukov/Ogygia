"""Observed external pin configuration and explicit absent-connector levels."""
from phoneemu.errors import Trap


class ExternalInterrupts:
    def __init__(self, levels=0):
        if type(levels) is not int or not 0 <= levels <= 0xFFFF:
            raise ValueError('External pin levels must be an unsigned halfword')
        self.levels = levels
        self.mode = 0
        self.pending = 0
        self.last_mask_command = 0
        self.config = {0x80020120 + 0x10 * pin: 0 for pin in range(8)}

    def read(self, address, width):
        if width == 4:
            if address == 0x80020100:
                return self.levels
            if address == 0x80020104:
                return self.mode
        raise Trap(f'Unknown external IRQ read {address:#010x}, width={width}')

    def write(self, address, width, value):
        if width == 2 and address in self.config:
            self.config[address] = value
            return
        if width == 4:
            if address == 0x80020104:
                self.mode = value
                return
            if address == 0x8002010C:
                self.pending &= ~value
                return
            if address == 0x80020110:
                self.last_mask_command = value
                return
        raise Trap(f'Unknown external IRQ write {address:#010x}, width={width}, value={value:#x}')

    def snapshot(self):
        return dict(levels=self.levels, mode=self.mode, pending=self.pending,
                    last_mask_command=self.last_mask_command, config=dict(self.config),
                    policy='configured-cold-connector-levels; no external event pulses',
                    physical_connector_and_irq_pulse_semantics='UNKNOWN')
