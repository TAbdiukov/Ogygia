"""MCU-authored digital BPI configuration, not an RF response engine.

MT6223 Rev2.10 section4.2 defines PETEV banking, 42 ten-bit slots and a
separate immediate output register. Buffer reset values and write-only PINM
readback are unspecified. No TDMA event/validation pulse is generated here.
"""
from collections import deque
import hashlib

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256, UNLOCKED_VARIANT


BASE = 0x80230000
SLOT_COUNT = 42
DATA_MASK = 0x03FF
# Exact native store PC: live code window, immutable source, size, SHA-256.
# These guards capture an opaque reserved-bit write payload, never its effects.
ENABLE_ECHO_GUARDS = {
    0x080E5818: (0x080E57F8, 0xE57F8, 0x34,
                 'c113d3c30ea37f214689c647d163a4aea516dd73f8afd9048a38866c5ac10329'),
    0x40002A74: (0x40002A62, 0x27EFF2, 0x18,
                 '5bc9637f11b9894d34b63bf1a7e67100f80054d5fe26b3e96ac8df7bbd655377'),
    0x40003436: (0x40003424, 0x27F9B4, 0x18,
                 '10c2d4f5ea4e5ea940961d1e270e001b98e144b3521c3b83429b59c40410c497'),
}


class BPIRegisters:
    def __init__(self, *, base=BASE, enable_registers=False, machine=None):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0xBA:
            raise ValueError('BPI base must be word aligned within the address space')
        self.base = base
        if type(enable_registers) is not bool:
            raise ValueError('BPI enable-register capture must be an explicit boolean policy')
        self.enable_registers = enable_registers
        self.machine = machine
        self.petev = 0
        self.pin_drive = 0
        self.control_writes = 0
        self.data_writes = 0
        self.write_slots = {}
        self.active_slots = {}
        self.output = None
        self.recent_writes = deque(maxlen=64)
        self.event_enable_fields = [None, None, None]
        self.event_enable_bus_writes = {}
        self.opaque_enable_writes = 0
        self.event_enable_writes = 0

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
        if self.enable_registers and offset in (0xB0, 0xB4, 0xB8):
            return 'event_enable', (offset - 0xB0) // 4
        self._reject(address, width, operation, value)

    def read(self, address, width):
        kind, index = self._decode(address, width, 'read')
        if kind == 'control':
            self._reject(address, width, 'read', reason='PINM bits are write-only; full CON readback UNKNOWN')
        if kind == 'immediate':
            if self.output is None:
                self._reject(address, width, 'read', reason='unprogrammed immediate output reset UNKNOWN')
            return self.output
        if kind == 'event_enable':
            if index == 2:
                self._reject(address, width, 'read', reason='ENA2 reserved upper readback UNKNOWN')
            if self.event_enable_fields[index] is None:
                self._reject(address, width, 'read', reason='unprogrammed enable reset is not selected')
            return self.event_enable_fields[index]
        slots = self.active_slots if self.petev else self.write_slots
        if index not in slots:
            self._reject(address, width, 'read', reason='unprogrammed selected buffer reset UNKNOWN')
        return slots[index]

    def write(self, address, width, value):
        kind, index = self._decode(address, width, 'write', value)
        limit = 0xF if kind == 'control' else 0xFFFF if kind == 'event_enable' else DATA_MASK
        if type(value) is not int or not 0 <= value <= limit:
            self._reject(address, width, 'write', value, 'reserved or invalid field bits')
        if kind == 'control':
            self.petev = value & 1
            self.pin_drive = value >> 1
            self.control_writes += 1
        elif kind == 'immediate':
            self.output = value  # Only the actual MCU write defines these output bits.
            self.data_writes += 1
        elif kind == 'event_enable':
            if index == 2 and value & ~DATA_MASK:
                self._guard_enable_echo(address, width, value)
                self.opaque_enable_writes += 1
            self.event_enable_fields[index] = value & (DATA_MASK if index == 2 else 0xFFFF)
            self.event_enable_bus_writes[index] = value
            self.event_enable_writes += 1
        else:
            slots = self.active_slots if self.petev else self.write_slots
            slots[index] = value
            self.data_writes += 1
        self.recent_writes.append(dict(address=address, width=width, value=value))

    def _guard_enable_echo(self, address, width, value):
        machine = self.machine
        if (value != 0x3FFF or machine is None or self.base != BASE
                or machine.profile.variant != UNLOCKED_VARIANT
                or machine.profile.mode != 'ui-first' or machine.profile.image_base != 0x08000000
                or hashlib.sha256(machine.firmware.data).hexdigest() != UNLOCKED_IMAGE_SHA256):
            self._reject(address, width, 'write', value, 'unknown reserved enable bits outside exact native capture')
        pc = machine.cpu.reg(15)
        if pc not in ENABLE_ECHO_GUARDS:
            self._reject(address, width, 'write', value, 'unknown reserved enable bits at an unproved native PC')
        live, offset, size, digest = ENABLE_ECHO_GUARDS[pc]
        if hashlib.sha256(machine.firmware.data[offset:offset + size]).hexdigest() != digest:
            self._reject(address, width, 'write', value, 'immutable enable-store code fingerprint mismatch')
        if not any('r' in region.permissions and region.base <= live
                   and live + size <= region.base + region.size for region in machine.memory.descriptors):
            self._reject(address, width, 'write', value, 'enable-store code is outside ordinary memory')
        if hashlib.sha256(machine.read(live, size)).hexdigest() != digest:
            self._reject(address, width, 'write', value, 'live enable-store code fingerprint mismatch')

    def snapshot(self):
        return dict(policy='documented MCU-authored digital BPI configuration/output only',
                    petev=self.petev, pin_drive_configuration=self.pin_drive,
                    configured_pin_drive_milliamps=[8 if self.pin_drive & (1 << pin) else 2
                                                  for pin in range(3)],
                    write_slots=dict(self.write_slots), active_slots=dict(self.active_slots),
                    defined_slot_count=SLOT_COUNT,
                    immediate_output=self.output, control_writes=self.control_writes,
                    data_writes=self.data_writes, recent_writes=list(self.recent_writes),
                    unprogrammed_buffers='UNKNOWN; no default data returned',
                    control_readback='unsupported; write-only PINM bits',
                    event_enable_capture_enabled=self.enable_registers,
                    event_enable_fields=list(self.event_enable_fields),
                    event_enable_bus_writes=dict(self.event_enable_bus_writes),
                    opaque_enable_writes=self.opaque_enable_writes,
                    event_enable_writes=self.event_enable_writes,
                    event_enable_reset_policy='not selected; unprogrammed reads diagnostic',
                    ena2_upper_bits='UNKNOWN; exact native3FFF captured only; no extra slots/events inferred',
                    tdma_events_and_validation='unsupported; no automatic buffer transfers',
                    rf_inputs_and_results='UNKNOWN; no replies or measurements generated')
