"""Passive documented BFE/MIXED configuration; no samples or calibration.

Native unlocked 080EC17C uses halfword RMW operations. MT6223 Rev2.10
sections5.2.7/5.3.6/9.2 identify the fields and reset values below. Read-only
CALRCOUT has no documented reset: generic full80500404 reads stay diagnostic.
An explicit exact-function policy supplies a nonessential opaque representative
only for a proved ignored RO writeback. FIR RAM retains coefficient fields only;
MIXED ID80500004 and every RF/sample/result path remain unowned.
"""
import hashlib

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256, UNLOCKED_VARIANT


CALIBRATION = 0x80500400
CALRCOUT = 0x80500404
COMMON_CONTROL = 0x80410000
OPAQUE_READ_PC = 0x080EC25A
OPAQUE_FUNCTION = 0x080EC17C
OPAQUE_FUNCTION_SIZE = 0x22E
OPAQUE_FUNCTION_SHA256 = 'b8b84b78837ad5ed7c1dcab82763ddcb5a59b1882dda0d2fd7adda9fc88bccd7'
COEFFICIENTS = frozenset(range(0x80410020, 0x80410060, 4)) | frozenset(
    range(0x80410070, 0x804100B0, 4))
COEFFICIENT_MASK = 0x03FF  # Visual tables9:0; native012A contradicts prose9-bit range.
FIELD_MASKS = {
    COMMON_CONTROL: 0x0001,
    0x80410010: 0x03F7,  # RX_CFG
    0x80410014: 0x0FFF,  # RX_CON
    0x80410018: 0xFFFF,  # RX_PM_CON
    0x8041001C: 0xF0FF,  # RX_FIR_CSID_CON
    0x80410060: 0x00F1,  # TX_CFG
    0x80410064: 0x0701,  # TX_CON
    0x80410068: 0xBF3F,  # TX_OFF
    0x80500300: 0x1F7F,  # BBRX_AC_CON; named RSV bit7 remains zero.
    CALIBRATION: 0x3FFF,  # Passive fields only; STARTCALRC14 is unsupported.
    CALRCOUT: 0x1FFF,     # Writable fields only; read-only output15:13 UNKNOWN.
    0x80500408: 0x1FEF,   # BBTX_AC_CON2
    **{address: COEFFICIENT_MASK for address in COEFFICIENTS},
}
RESET_VALUES = {address: 0 for address in FIELD_MASKS}
RESET_VALUES[0x80410018] = 0x8D0B
RESET_VALUES[0x8041001C] = 0x0023


class BFEConfiguration:
    def __init__(self, backing_dict, *, machine=None, opaque_calrcout=False):
        if not isinstance(backing_dict, dict):
            raise ValueError('BFE configuration requires a shared backing dictionary')
        if type(opaque_calrcout) is not bool:
            raise ValueError('opaque_calrcout must be a boolean explicit policy')
        if opaque_calrcout and (machine is None or machine.profile.variant != UNLOCKED_VARIANT
                or machine.profile.mode != 'ui-first' or machine.profile.image_base != 0x08000000
                or hashlib.sha256(machine.firmware.data).hexdigest() != UNLOCKED_IMAGE_SHA256):
            raise ValueError('Opaque CALRCOUT requires the exact unlocked ui-first image')
        self.machine = machine
        self.opaque_calrcout = opaque_calrcout
        self.backing = backing_dict
        for address, reset in RESET_VALUES.items():
            value = self.backing.get(address, reset)
            if self._validate(address, value) != value:
                raise Trap('Retained BFE state cannot contain read-only output bits')
        for address, reset in RESET_VALUES.items():
            self.backing.setdefault(address, reset)
        self.reads = 0
        self.writes = 0
        self.readonly_write_echoes_discarded = 0
        self.opaque_reads = 0
        self.coefficient_writes = 0
        self.coefficient_bus_writes = {}

    @staticmethod
    def _width(address, width):
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported OT208 BFE configuration width: {address:#010x}, width={width!r}')

    @staticmethod
    def _validate(address, value):
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap(f'Invalid OT208 BFE configuration value: {address:#010x}, value={value!r}')
        if address in COEFFICIENTS:
            # Native STRH carries either the field bits or a sign-extended
            # ten-bit value. Retain the exact bus payload separately below.
            if value > COEFFICIENT_MASK and value < 0xFE00:
                raise Trap(f'Unsupported OT208 BFE coefficient encoding: {address:#010x}, value={value:#x}')
            return value & COEFFICIENT_MASK
        elif address == CALIBRATION:
            if value & 0x4000:
                raise Trap('OT208 BBTX STARTCALRC calibration is unsupported')
            value &= ~0x8000  # CALRCDONE is read-only and never supplied by writes.
        elif address == CALRCOUT:
            value &= 0x1FFF  # CALRCOUT bits are read-only, not latched responses.
        if value & ~FIELD_MASKS[address]:
            raise Trap(f'Unsupported reserved OT208 BFE configuration fields: {address:#010x}, value={value:#x}')
        if address == COMMON_CONTROL and value:
            raise Trap('OT208 BFE cipher enable is unsupported')
        return value

    def read_override(self, address, width):
        if type(address) is not int or address not in FIELD_MASKS:
            return None
        self._width(address, width)
        value = self._validate(address, self.backing[address])
        if value != self.backing[address]:
            raise Trap('Retained BFE state cannot contain read-only output bits')
        if address == CALRCOUT:
            self._guard_opaque_read()
            self.opaque_reads += 1
        self.reads += 1
        return value

    def calrcout_control_value(self):
        """Known writable low13 metadata, never a physical CALRCOUT read.

        Bounded opaque consumers can combine these MCU-retained controls with
        an explicitly guarded unknown high-three-bit lane. Ordinary full reads
        must still pass read_override() and its existing diagnostic policy.
        """
        value = self.backing[CALRCOUT]
        if self._validate(CALRCOUT, value) != value:
            raise Trap('Retained BFE state cannot contain read-only output bits')
        return value

    def _guard_opaque_read(self):
        if (not self.opaque_calrcout or self.machine.cpu.reg(15) != OPAQUE_READ_PC):
            raise Trap('OT208 BBTX CALRCOUT is UNKNOWN outside its guarded nonessential RO writeback')
        offset = OPAQUE_FUNCTION - self.machine.profile.image_base
        immutable = self.machine.firmware.data[offset:offset + OPAQUE_FUNCTION_SIZE]
        if hashlib.sha256(immutable).hexdigest() != OPAQUE_FUNCTION_SHA256:
            raise Trap('OT208 opaque CALRCOUT immutable native-function fingerprint mismatch')
        if not any('r' in region.permissions and region.base <= OPAQUE_FUNCTION
                   and OPAQUE_FUNCTION + OPAQUE_FUNCTION_SIZE <= region.base + region.size
                   for region in self.machine.memory.descriptors):
            raise Trap('OT208 opaque CALRCOUT native function is outside ordinary memory')
        live = self.machine.read(OPAQUE_FUNCTION, OPAQUE_FUNCTION_SIZE)
        if hashlib.sha256(live).hexdigest() != OPAQUE_FUNCTION_SHA256:
            raise Trap('OT208 opaque CALRCOUT live native-function fingerprint mismatch')

    def write_override(self, address, width, value):
        if type(address) is not int or address not in FIELD_MASKS:
            return False
        self._width(address, width)
        retained = self._validate(address, value)
        if ((address == CALRCOUT and value & 0xE000)
                or (address == CALIBRATION and value & 0x8000)):
            self.readonly_write_echoes_discarded += 1
        self.backing[address] = retained
        self.writes += 1
        if address in COEFFICIENTS:
            self.coefficient_writes += 1
            self.coefficient_bus_writes[address] = value
        return True

    def snapshot(self):
        return dict(policy='documented passive BFE/MIXED halfword configuration only',
                    registers={f'{address:08x}': self.backing[address] for address in FIELD_MASKS},
                    writable_field_resets={f'{address:08x}': value for address, value in RESET_VALUES.items()},
                    reads=self.reads, writes=self.writes,
                    readonly_write_echoes_discarded=self.readonly_write_echoes_discarded,
                    calrcout='physical value UNKNOWN; generic full register read unsupported',
                    calrcout_writable_value=self.calrcout_control_value(),
                    calrcout_writable_mask=0x1FFF, calrcout_unknown_mask=0xE000,
                    opaque_calrcout_policy=(
                        'EMULATOR POLICY: nonessential RO representative0 only at guarded native writeback'
                        if self.opaque_calrcout else 'disabled; strict unknown output'),
                    opaque_calrcout_reads=self.opaque_reads,
                    calrccnt_reset_policy='diagram reset0; prose default22 conflicts; calibration unsupported',
                    mixed_hardware_version='UNKNOWN; unowned',
                    fir_coefficients='passive retained fields; no filtering or sample output',
                    coefficient_field_mask=COEFFICIENT_MASK,
                    coefficient_writes=self.coefficient_writes,
                    coefficient_bus_writes={f'{address:08x}': value
                                            for address, value in self.coefficient_bus_writes.items()},
                    coefficient_mask_confidence='STRONG INFERENCE: diagram9:0 and native literals; prose range contradicts',
                    calibration_samples_and_rf_operation='unsupported; no generated results')
