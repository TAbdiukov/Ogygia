"""One native A4 field replacement which preserves eleven unknown DSP bits.

The echoed representative is not a DSP result. Only the MCU-authored high field
becomes known; the command-buffer invalidator continues to reject other reads.
"""
import hashlib
from collections.abc import Mapping

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, STORE_PC, CLOBBER_PC = 0x500000A4, 0x40002D00, 0x40002D0E, 0x40002D18
KNOWN_ADDRESS = 0x58000042
KNOWN_MASK, UNKNOWN_MASK = 0xF800, 0x07FF
HELPER, HELPER_SOURCE, HELPER_SIZE = 0x40002C20, 0x0827F1B0, 0x124
CALLER, CALLER_SOURCE, CALLER_SIZE = 0x400031F8, 0x0827F788, 0xF4
OUTER_CALLER, OUTER_SOURCE, OUTER_SIZE = 0x400017A4, 0x0827DD34, 0xC4
FOLLOWING_PCS = tuple(range(READ_PC + 2, CLOBBER_PC + 2, 2))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque DSP masked echo: ' + detail)


class OpaqueDSPMaskedFieldEcho:
    def __init__(self, firmware_data, *, memory_read, registers, word_known_mask,
                 known_words, sherif_snapshot, calibration_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque DSP masked-echo enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque DSP masked echo requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque DSP masked-echo unlocked image identity mismatch')
        callbacks = (memory_read, registers, word_known_mask, known_words, sherif_snapshot, calibration_snapshot)
        if any(not callable(callback) for callback in callbacks):
            raise ValueError('Opaque DSP masked echo requires ordinary memory, registers and authoritative metadata')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._known_mask, self._known_words = word_known_mask, known_words
        self._sherif, self._calibration = sherif_snapshot, calibration_snapshot
        self._next_step = self._last_pc = self._sp = self._entry = None
        self._board_store = self._global_store = False
        self._admitted_reads = self._completed_discards = 0
        self._partial_mask = 0

    @property
    def sequence_pending(self):
        return self._next_step is not None

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _copied(self, address, source, size):
        offset = source - 0x08000000
        expected = self._image[offset:offset + size]
        _guard(self._ordinary(source, size) == expected and self._ordinary(address, size) == expected,
               'external native helper, literals or copied caller changed')

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, Mapping) and all(type(state.get(key)) is type(value) and state[key] == value
                                                  for key, value in expected.items())

    def _metadata(self):
        _guard(self._matches(self._sherif(), dict(enabled=True, active=True, firmware_sha256=UNLOCKED_SHA256)),
               'active authoritative known-MCU SHERIF is required')
        state = self._calibration()
        _guard(self._matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, requests=1,
                                         sequence_pending=False)),
               'captured native command7 and command-buffer invalidation are required')
        _guard(self._matches(state.get('request'), dict(command=7, address=0x5000008A, width=2,
            pc=0x080EBC20, state=0)) and state.get('invalidated_command_buffer_range') == [0x5000008A, 0x500000FE],
            'native request/invalidation provenance changed')
        mask, words = self._known_mask(KNOWN_ADDRESS), self._known_words()
        _guard(type(mask) is int and mask == 0xFFFF and isinstance(words, Mapping)
               and type(words.get(KNOWN_ADDRESS)) is int and words[KNOWN_ADDRESS] == 0,
               'the scalar clobber requires an actual fully known MCU slave word0')

    def _native_fields(self):
        _guard(self._ordinary(0xBB42A, 1) == b'\0' and self._ordinary(0xBB444, 1) == b'\0'
               and self._ordinary(0x459EC, 2) == b'\x0c\0',
               'native mode, authored high field or calibration state changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None  # Other accesses remain subject to the calibration invalidator.
        _guard(type(address) is int and type(pc) is int and type(width) is int and width == 2
               and not self.sequence_pending and self._admitted_reads == self._completed_discards,
               'only an exact native halfword echo after the prior clobber is supported')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x48 <= 0x4000A000,
               'native echo frame is outside bounded SRAM')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 0, 2: 0xBB428, 4: 0, 5: 0xFFFF, 6: 0x58000020,
                    7: 0x500000A0, 12: 0x08198A2D, 13: sp, 14: 0x4000323B}
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and all(entry[index] == value for index, value in expected.items()),
               'native masked-echo entry registers changed')
        self._metadata()
        self._native_fields()
        for region in ((HELPER, HELPER_SOURCE, HELPER_SIZE), (CALLER, CALLER_SOURCE, CALLER_SIZE),
                       (OUTER_CALLER, OUTER_SOURCE, OUTER_SIZE)):
            self._copied(*region)
        for offset, expected_return in ((0x14, 0x4000323B), (0x2C, 0x400017FB), (0x44, 0x0819A267)):
            _guard(int.from_bytes(self._ordinary(sp + offset, 4), 'little') == expected_return,
                   'native echo belongs to an unsupported caller/frame')
        self._entry, self._sp, self._next_step = entry, sp, 0
        self._last_pc = None
        self._board_store = self._global_store = False
        self._admitted_reads += 1
        return 0  # Low11 is opaque; native code writes only the known high5 field.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == FOLLOWING_PCS[self._next_step] and sp == self._sp,
               'native masked echo diverged before the scalar/flags clobber')
        self._copied(pc, HELPER_SOURCE + pc - HELPER, 2)
        _guard(all(type(value) is int for value in (r0, r1, r2, cpsr)) and r0 == 0,
               'opaque representative or native context registers changed')
        expected_r1 = self._entry[1] if pc == 0x40002D02 else (
            0x1F if pc == 0x40002D04 else 0xF800 if pc <= 0x40002D08 else 0)
        _guard(r1 == expected_r1 and r2 == (self._entry[2] if pc <= 0x40002D0A else 0),
               'native known-field mask/source clobbers were not observed')
        for index in (3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14):
            current = self._regs(index)
            _guard(type(current) is int and current == self._entry[index],
                   'native preserved context registers changed')
        _guard(type(self._regs(6)) is int and self._regs(6) == (
            0x58000020 if pc <= 0x40002D12 else 0x58000040),
            'known slave-source base clobber was not observed')
        if pc == 0x40002D10:
            _guard(self._board_store and self._global_store and self._partial_mask == KNOWN_MASK,
                   'masked echo lacks Board validation and global partial-word observation')
        self._last_pc = pc
        if pc == CLOBBER_PC:
            self._metadata()
            self._native_fields()
            _guard(cpsr & 0xF0000000 == 0x40000000,
                   'known slave load and shift did not discard the opaque flags')
            self._completed_discards += 1
            self._next_step = None
        else:
            self._next_step += 1

    def _store_matches(self, address, width, value, pc):
        return (self.sequence_pending and self._last_pc == STORE_PC and type(pc) is int and pc == STORE_PC
                and type(address) is int and address == ADDRESS and type(width) is int and width == 2
                and type(value) is int and value == 0)

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        _guard(not self._board_store and sp == self._sp and self._store_matches(address, width, value, pc),
               'Board write is not the single native masked same-word echo')
        self._board_store = True
        return True  # This reserved word cannot be learned as fully known SHERIF data.

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        _guard(not self._global_store and self._store_matches(address, size, value, pc),
               'unexpected write before the masked scalar was discarded')
        self._partial_mask = KNOWN_MASK
        self._global_store = True

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: bounded native masked same-word DSP echo', enabled=self.enabled,
            firmware_sha256=UNLOCKED_SHA256, address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC,
            issued=bool(self._admitted_reads), sequence_pending=self.sequence_pending,
            discarded_register_and_flags_verified=bool(self._admitted_reads) and not self.sequence_pending,
            admitted_reads=self._admitted_reads, completed_discards=self._completed_discards,
            board_store_validated=self._board_store, global_store_observed=self._global_store,
            representative=0 if self._admitted_reads else None, known_mask=self._partial_mask,
            unknown_mask=0xFFFF ^ self._partial_mask, known_high_field_value=0 if self._partial_mask else None,
            persistent_unknown_ram='none; unknown low11 is echoed only to the same reserved word',
            physical_initial_word_and_dsp_producer='UNKNOWN', native_instructions_to_clobber=12,
            generic_reads='remain calibration diagnostic; partial representative is never fully known data',
            acknowledgements_measurements_and_algorithm_outputs='not supplied')
