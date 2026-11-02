"""One native BFE backup preserves unknown CALRCOUT lanes in guarded RAM.

This supplies no calibration result. The writable low13 control bits are
known; the high3 lanes remain unknown after the MCU saves a representative.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC = 0x80500404, 0x080EB3C0
STORE_PC, MISC_STORE_PC = 0x080EB3C2, 0x080EB3C6
SHADOW, UNKNOWN_END = 0x00045A08, 0x00045A0A
CONTROL_MASK, UNKNOWN_MASK = 0x1FFF, 0xE000
FOLLOWING_PCS = (STORE_PC, 0x080EB3C4, MISC_STORE_PC, 0x080EB3C8, 0x080EB3CA, 0x080EB3CC)
HELPER, HELPER_SIZE = 0x080EB304, 0x788
CALLER, CALLER_SOURCE, CALLER_SIZE = 0x40001868, 0x0827DDF8, 0xB4
SAVED_RETURN, OUTER_RETURN = 0x400018D1, 0x400017B3
RESTORE_READ_PC, RESTORE_STORE_PC = 0x080EB4AE, 0x080EB4B0
RESTORE_FOLLOWING_PCS = (RESTORE_STORE_PC, 0x080EB4B2, 0x080EB4B4)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque BFE backup: ' + detail)


class OpaqueBFEBackup:
    def __init__(self, firmware_data, *, memory_read, registers, known_calrc_control,
                 known_misc_value, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque BFE backup enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque BFE backup requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque BFE backup unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, known_calrc_control, known_misc_value)):
            raise ValueError('Opaque BFE backup requires ordinary memory, register and known-configuration callbacks')
        self.enabled, self._read, self._registers = enabled, memory_read, registers
        self._control_value, self._misc_value = known_calrc_control, known_misc_value
        self._issued = False
        self._next_step = self._last_pc = self._frame_sp = None
        self._control = self._misc = self._adc = None
        self._unknown_bits = 0
        self._stores_seen = set()
        self.known_overwrite_bytes = 0
        self._restore_enabled = False
        self._failure_snapshot = None
        self._restore_issued = self._restore_discarded = False
        self._restore_next_step = self._restore_entry = self._restore_flags = None
        self._restore_board_seen = self._restore_global_seen = False

    @property
    def sequence_pending(self):
        return self._next_step is not None or self._restore_next_step is not None

    def configure_failure_restore(self, failure_snapshot=None, *, enabled=False):
        """Opt in to one native virtual-failure RO echo; default stays strict.

        This never supplies a measurement, changes saved RAM, or releases its
        unknown lanes. The caller must separately own/authorize virtual inputs.
        """
        if type(enabled) is not bool or failure_snapshot is not None and not callable(failure_snapshot):
            raise ValueError('Failure restore requires a boolean opt-in and callable fault metadata')
        if enabled and not callable(failure_snapshot):
            raise ValueError('Failure restore requires explicit virtual-fault provenance')
        _guard(not self.sequence_pending and not self._restore_issued,
               'failure restore cannot be configured during/after an admitted sequence')
        self._restore_enabled, self._failure_snapshot = enabled, failure_snapshot

    @property
    def unknown_range(self):
        return SHADOW, UNKNOWN_END

    @property
    def unknown_byte_mask(self):
        # Only the high byte has unknown lanes; low-byte reads are safe.
        return 2 if self._unknown_bits else 0

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary RAM/ROM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper or literal changed')

    @staticmethod
    def _known(value, mask, detail):
        _guard(type(value) is int and 0 <= value <= mask, detail)
        return value

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        _guard(not self._issued and type(width) is int and width == 2 and pc == READ_PC,
               'only the single exact initial native backup read is nonessential')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x70 <= 0x4000A000,
               'native callback frame is outside bounded SRAM')
        source, shadow = self._registers(0), self._registers(4)
        _guard(type(source) is int and source == 0x80500400
               and type(shadow) is int and shadow == 0x459EC,
               'native source or shadow-base register changed')
        self._unchanged(HELPER, HELPER_SIZE)
        offset = CALLER_SOURCE - 0x08000000
        _guard(self._ordinary(CALLER, CALLER_SIZE) == self._image[offset:offset + CALLER_SIZE],
               'copied native callback dispatcher changed')
        _guard(int.from_bytes(self._ordinary(sp + 0x44, 4), 'little') == SAVED_RETURN
               and int.from_bytes(self._ordinary(sp + 0x6C, 4), 'little') == OUTER_RETURN,
               'backup belongs to an unsupported callback/caller frame')
        _guard(self._ordinary(0x459EC, 2) == b'\0\0'
               and self._ordinary(0xE0000, 2) == b'\x9c\0',
               'initial native calibration-backup state changed')
        control = self._known(self._control_value(), CONTROL_MASK, 'CALRC writable low13 value is unknown/invalid')
        misc = self._known(self._misc_value(), 0xFFFF, 'known passive80500408 configuration is unavailable')
        self._adc = int.from_bytes(self._ordinary(0x45A00, 4), 'little')
        self._control, self._misc, self._frame_sp = control, misc, sp
        self._issued, self._next_step = True, 0
        self._unknown_bits = UNKNOWN_MASK
        return control  # High3 are opaque zero lanes, never a measured calibration value.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if self._restore_next_step is not None:
            self._observe_restore(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)
            return
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._next_step] and sp == self._frame_sp,
               'native backup diverged before opaque register/flags were discarded')
        self._unchanged(pc, 2)
        _guard(self._registers(4) == 0x459EC, 'native shadow base changed')
        if pc == 0x080EB3C4:
            _guard(STORE_PC in self._stores_seen, 'initial opaque RAM save was not observed')
        if pc == 0x080EB3C8:
            _guard(MISC_STORE_PC in self._stores_seen, 'known second RAM save was not observed')
        self._last_pc = pc
        if pc == 0x080EB3CC:
            high = self._adc >> 24
            expected_r1 = high | (0xFFFFFF00 if high & 0x80 else 0)
            flags = (0x80000000 if expected_r1 & 0x80000000 else 0)
            flags |= 0x40000000 if expected_r1 == 0 else 0
            flags |= 0x20000000 if self._adc & 0x800000 else 0
            _guard(type(r0) is int and r0 == self._adc and type(r1) is int and r1 == expected_r1
                   and type(cpsr) is int and cpsr & 0xF0000000 == flags,
                   'native ADC-word clobber did not discard opaque R1 and flags')
            control = self._known(self._control_value(), CONTROL_MASK, 'CALRC writable low13 value changed type/range')
            misc = self._known(self._misc_value(), 0xFFFF, 'known passive80500408 configuration changed type/range')
            _guard(self._ordinary(0x45A00, 4) == self._adc.to_bytes(4, 'little')
                   and control == self._control and misc == self._misc,
                   'known configuration changed during bounded backup')
            self._next_step = None
        else:
            self._next_step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._restore_next_step is not None:
            _guard(sp == self._frame_sp and not self._restore_board_seen
                   and self._restore_store(address, width, value, pc),
                   'Board write is not the exact pending native read-only restore echo')
            self._restore_board_seen = True
        # Both stores target ordinary RAM and must execute normally. The
        # initial global observer validates them. A restore preflights its
        # single MMIO store, then the BFE owner must discard read-only lanes.
        return False

    @staticmethod
    def _extent(address, size):
        _guard(type(address) is int and type(size) is int and address >= 0 and size >= 0
               and address + size <= 0x100000000, 'invalid memory access extent')

    def _check_consumption(self, address, size, kind):
        if not self._unknown_bits:
            return
        self._extent(address, size)
        _guard(not address <= SHADOW + 1 < address + size,
               kind + ' would consume unknown CALRCOUT lanes saved in RAM')

    def check_guest_read(self, address, size):
        if (self._unknown_bits and self._restore_enabled and address == SHADOW and size == 2
                and self._registers(15) == RESTORE_READ_PC):
            self._begin_restore(address, size)
            return
        self._check_consumption(address, size, 'guest RAM read')

    def check_functional_read(self, address, size):
        self._check_consumption(address, size, 'functional device/model read')

    def check_code_fetch(self, address, size):
        self._check_consumption(address, size, 'instruction fetch')

    def _initial_store(self, address, size, value, pc):
        expected = {STORE_PC: (SHADOW, self._control), MISC_STORE_PC: (SHADOW + 2, self._misc)}
        return (self.sequence_pending and pc in expected and self._last_pc == pc
                and type(address) is int and type(size) is int and size == 2
                and type(value) is int and (address, value) == expected[pc])

    def observe_guest_write(self, address, size, value, *, pc):
        if self._restore_next_step is not None:
            _guard(not self._restore_global_seen and self._restore_store(address, size, value, pc),
                   'unexpected write before native restore RO lanes were discarded')
            self._restore_global_seen = True
            return
        if not self.sequence_pending:
            return
        _guard(self._initial_store(address, size, value, pc),
               'unexpected write before opaque calibration lanes were discarded')
        self._stores_seen.add(pc)

    def observe_persistent_write(self, address, size, value, *, pc):
        if not self._unknown_bits:
            return
        self._extent(address, size)
        overlap = address <= SHADOW + 1 < address + size
        if not overlap:
            return
        if self.sequence_pending:
            _guard(self._initial_store(address, size, value, pc), 'unexpected write to pending unknown RAM lanes')
            return  # Either hook order is safe; the initial store never learns its own high3.
        _guard(type(value) is int and value >= 0 and value.bit_length() <= 8 * size,
               'invalid known overwrite value')
        self._unknown_bits = 0
        self.known_overwrite_bytes += 1

    def _failure_context(self):
        state = self._failure_snapshot()
        expected = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, issued_test_words=3,
                        frame_sp=self._frame_sp, sequence_pending=False)
        _guard(isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                             for k, v in expected.items()),
               'completed explicit virtual-failure input provenance is required')
        values = state.get('values')
        expected_values = ((0x500000B0, 0x080EB408, 0x7FFF),
                           (0x500000B6, 0x080EB410, 0), (0x500000B8, 0x080EB414, 0))
        _guard(isinstance(values, list) and len(values) == 3 and all(
            isinstance(row, dict) and all(type(row.get(k)) is int and row[k] == v
                for k, v in zip(('address', 'pc', 'value'), expected_row))
            for row, expected_row in zip(values, expected_values)),
            'failure inputs are not the scoped native out-of-range test words')

    def _begin_restore(self, address, size):
        _guard(self.enabled and self._issued and not self.sequence_pending and not self._restore_issued
               and self._unknown_bits == UNKNOWN_MASK and self.known_overwrite_bytes == 0
               and type(address) is int and type(size) is int and size == 2,
               'restore requires the completed initial backup with all saved uncertainty preserved')
        _guard(type(self._registers(15)) is int and self._registers(15) == RESTORE_READ_PC,
               'restore is not the exact native RAM-read instruction')
        entry = tuple(self._registers(n) for n in range(15))
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and entry[0] == 0x80500400 and entry[4] == 0x459EC and entry[5] == 0x080EB305
               and entry[6] == 0xE0000 and entry[13] == self._frame_sp and entry[14] == SAVED_RETURN,
               'native state1 restore registers/frame changed')
        self._failure_context()
        self._unchanged(HELPER, HELPER_SIZE)
        offset = CALLER_SOURCE - 0x08000000
        _guard(self._ordinary(CALLER, CALLER_SIZE) == self._image[offset:offset + CALLER_SIZE]
               and int.from_bytes(self._ordinary(self._frame_sp + 0x44, 4), 'little') == SAVED_RETURN
               and int.from_bytes(self._ordinary(self._frame_sp + 0x6C, 4), 'little') == OUTER_RETURN,
               'native restore code/callback/caller frame changed')
        _guard(self._ordinary(0x459EC, 2) == b'\1\0'
               and self._ordinary(0x459C8, 2) == b'\xFF\x7F'
               and self._ordinary(0x459B8, 2) == b'\0\0'
               and self._ordinary(0x459BE, 2) == b'\0\0',
               'native state1 out-of-range virtual-failure branch is not established')
        _guard(self._ordinary(SHADOW, 4) == self._control.to_bytes(2, 'little')
               + self._misc.to_bytes(2, 'little'),
               'saved known controls/misc or representative changed before restore')
        self._restore_entry, self._restore_next_step, self._restore_issued = entry, 0, True
        self._last_pc = self._restore_flags = None

    def _restore_store(self, address, size, value, pc):
        return (self._restore_next_step is not None and self._last_pc == RESTORE_STORE_PC
                and type(pc) is int and pc == RESTORE_STORE_PC
                and type(address) is int and address == ADDRESS and type(size) is int and size == 2
                and type(value) is int and value == self._control)

    def _observe_restore(self, pc, *, r0, r1, r2, cpsr, sp):
        _guard(type(pc) is int and pc == RESTORE_FOLLOWING_PCS[self._restore_next_step]
               and sp == self._frame_sp,
               'native read-only restore tail diverged before opaque R1 discard')
        self._unchanged(pc, 2)
        _guard(type(r0) is int and r0 == 0x80500400 and type(r1) is int
               and type(r2) is int and type(cpsr) is int,
               'native restore base/scalar/flags are unavailable or changed')
        for index in (0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14):
            value = self._registers(index)
            _guard(type(value) is int and value == self._restore_entry[index],
                   'native restore context registers changed')
        _guard(r2 == self._restore_entry[2], 'native restore R2 context changed')
        expected_r1 = self._misc if pc == RESTORE_FOLLOWING_PCS[-1] else self._control
        _guard(r1 == expected_r1, 'native restore scalar or known misc clobber changed')
        if self._restore_flags is None:
            self._restore_flags = cpsr & 0xF0000000  # LDRH did not modify the known incoming flags.
        _guard(cpsr & 0xF0000000 == self._restore_flags, 'read-only restore unexpectedly changed flags')
        self._last_pc = pc
        if pc != RESTORE_STORE_PC:
            _guard(self._restore_board_seen and self._restore_global_seen
                   and self._known(self._control_value(), CONTROL_MASK, 'restored control is invalid') == self._control,
                   'read-only echo needs both write callbacks and actual BFE writable-control retention')
        if pc == RESTORE_FOLLOWING_PCS[-1]:
            self._failure_context()
            _guard(self._unknown_bits == UNKNOWN_MASK and self.unknown_byte_mask == 2
                   and self._ordinary(SHADOW, 4) == self._control.to_bytes(2, 'little')
                   + self._misc.to_bytes(2, 'little'),
                   'restore changed or released persistent unknown RAM lanes')
            self._restore_next_step, self._restore_discarded = None, True
        else:
            self._restore_next_step += 1

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: initial BFE backup with persistent unknown CALRCOUT RAM lanes',
                    enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_and_flags_verified=self._issued and not self.sequence_pending,
                    initial_stores_observed=len(self._stores_seen), unknown_range=list(self.unknown_range),
                    unknown_byte_mask=self.unknown_byte_mask, unknown_bit_mask=self._unknown_bits,
                    known_overwrite_bytes=self.known_overwrite_bytes, calrc_writable_low13=self._control,
                    calrcout_physical_high3='UNKNOWN', representative_high3=0 if self._issued else None,
                    calibration_results='not supplied',
                    restore_and_rmw_exceptions=('one bounded virtual-failure RO echo only; all other restores/RMW unsupported'
                                                if self._restore_enabled else 'unsupported'),
                    failure_restore=dict(enabled=self._restore_enabled, issued=self._restore_issued,
                        sequence_pending=self._restore_next_step is not None,
                        discarded_register_verified=self._restore_discarded,
                        board_echo_validated=self._restore_board_seen, global_echo_observed=self._restore_global_seen,
                        persistent_unknown_lanes_preserved=bool(self._unknown_bits), read_pc=RESTORE_READ_PC))
