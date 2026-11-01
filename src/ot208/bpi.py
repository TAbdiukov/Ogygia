"""MCU-authored digital BPI configuration, not an RF response engine.

MT6223 Rev2.10 section4.2 defines PETEV banking, 42 ten-bit slots and a
separate immediate output register. Buffer reset values and write-only PINM
readback are unspecified. No TDMA event/validation pulse is generated here.
"""
from collections import deque

from phoneemu.errors import Trap


BASE = 0x80230000
SLOT_COUNT = 42
DATA_MASK = 0x03FF


class BPIRegisters:
    def __init__(self, *, base=BASE):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0xAC:
            raise ValueError('BPI base must be word aligned within the address space')
        self.base = base
        self.petev = 0
        self.pin_drive = 0
        self.control_writes = 0
        self.data_writes = 0
        self.write_slots = {}
        self.active_slots = {}
        self.output = None
        self.recent_writes = deque(maxlen=64)

    @staticmethod
    def _reject(address, width, operation, value=None, reason='unsupported register'):
        raise Trap(f'Unsupported OT208 BPI {operation}: address={address!r}, width={width!r}, '
                   f'value={value!r}; {reason}')

    def _decode(self, address, width, operation, value=None):
        if type(width) is not int or width != 2:
            self._reject(address, width, operation, value, 'exact halfword access required')
        if type(address) is not int:
            self._reject(address, width, operation, value)
        offset = address - self.base
        if offset == 0:
            return 'control', None
        if 4 <= offset <= 0xA8 and not offset & 3:
            return 'slot', offset // 4 - 1
        if offset == 0xAC:
            return 'immediate', None
        self._reject(address, width, operation, value)

    def read(self, address, width):
        kind, index = self._decode(address, width, 'read')
        if kind == 'control':
            self._reject(address, width, 'read', reason='PINM bits are write-only; full CON readback UNKNOWN')
        if kind == 'immediate':
            if self.output is None:
                self._reject(address, width, 'read', reason='unprogrammed immediate output reset UNKNOWN')
            return self.output
        slots = self.active_slots if self.petev else self.write_slots
        if index not in slots:
            self._reject(address, width, 'read', reason='unprogrammed selected buffer reset UNKNOWN')
        return slots[index]

    def write(self, address, width, value):
        kind, index = self._decode(address, width, 'write', value)
        if type(value) is not int or not 0 <= value <= (0xF if kind == 'control' else DATA_MASK):
            self._reject(address, width, 'write', value, 'reserved or invalid field bits')
        if kind == 'control':
            self.petev = value & 1
            self.pin_drive = value >> 1
            self.control_writes += 1
        elif kind == 'immediate':
            self.output = value  # Only the actual MCU write defines these output bits.
            self.data_writes += 1
        else:
            slots = self.active_slots if self.petev else self.write_slots
            slots[index] = value
            self.data_writes += 1
        self.recent_writes.append(dict(address=address, width=width, value=value))

    def snapshot(self):
        return dict(policy='documented MCU-authored digital BPI configuration/output only',
                    petev=self.petev, pin_drive_configuration=self.pin_drive,
                    configured_pin_drive_milliamps=[8 if self.pin_drive & (1 << pin) else 2
                                                  for pin in range(3)],
                    write_slots=dict(self.write_slots), active_slots=dict(self.active_slots),
                    immediate_output=self.output, control_writes=self.control_writes,
                    data_writes=self.data_writes, recent_writes=list(self.recent_writes),
                    unprogrammed_buffers='UNKNOWN; no default data returned',
                    control_readback='unsupported; write-only PINM bits',
                    event_enables='unowned; reset-table/prose contradictions unresolved',
                    tdma_events_and_validation='unsupported; no automatic buffer transfers',
                    rf_inputs_and_results='UNKNOWN; no replies or measurements generated')
