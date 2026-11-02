"""Bounded boot-frame debug-marker read; no DSP-produced result."""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, STORE_PC = 0x50000232, 0x40003292, 0x400032B0
CALLEE, CALLEE_SOURCE, CALLEE_SIZE = 0x400031F8, 0x0827F788, 0xF4
CALLER, CALLER_SOURCE, CALLER_SIZE = 0x400017A4, 0x0827DD34, 0xC4
FOLLOWING_PCS = (0x40003294, 0x40003296, 0x40003298, 0x400032AE,
                 STORE_PC, 0x400032B2, 0x400032B4, 0x400032B6)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque frame marker: ' + detail)


class OpaqueDSPFrameMarker:
    def __init__(self, firmware_data, *, memory_read, registers, word_known_mask,
                 sherif_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque frame-marker enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque frame marker requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque frame-marker unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, word_known_mask, sherif_snapshot)):
            raise ValueError('Opaque frame marker requires diagnostic memory, registers and authoritative SHERIF metadata')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._known_mask, self._sherif = word_known_mask, sherif_snapshot
        self._issued = False
        self._next_step = self._last_pc = self._sp = None
        self._board_store = self._global_store = False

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
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'copied native frame callee/caller changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        mask = self._known_mask(ADDRESS)
        if type(mask) is int and mask == 0xFFFF:
            return None  # Normal authoritative MCU-authored data needs no representative.
        _guard(type(mask) is int and mask == 0 and not self._issued,
               'partial, repeated or unclassified marker reads are unsupported')
        _guard(type(width) is int and width == 2, 'frame marker requires an exact native halfword read')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x30 <= 0x4000A000,
               'native frame is outside bounded SRAM')
        _guard(self._regs(4) == 0xBB468 and self._regs(5) == 0xBB4B8 and self._regs(6) == 0x50000220,
               'native frame control/source registers changed')
        state = self._sherif()
        expected = dict(enabled=True, active=True, firmware_sha256=UNLOCKED_SHA256)
        _guard(isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                             for k, v in expected.items()),
               'active authoritative known-MCU SHERIF is required')
        self._copied(CALLEE, CALLEE_SOURCE, CALLEE_SIZE)
        self._copied(CALLER, CALLER_SOURCE, CALLER_SIZE)
        _guard(int.from_bytes(self._ordinary(sp + 0x14, 4), 'little') == 0x400017FB
               and int.from_bytes(self._ordinary(sp + 0x2C, 4), 'little') == 0x0819A267,
               'marker read belongs to an unsupported frame/caller')
        _guard(self._ordinary(0x5FA0, 2) == b'\0\0' and self._ordinary(0xBB4C0, 1) == b'\1',
               'native debug/boot guards do not prove nonessential marker use')
        self._issued, self._sp, self._next_step = True, sp, 0
        return 0  # Nonmagic representative; physical marker and its producer remain UNKNOWN.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._next_step] and sp == self._sp,
               'native nonmagic tail diverged before marker registers/flags were discarded')
        self._copied(pc, CALLEE_SOURCE + pc - CALLEE, 2)
        self._last_pc = pc
        if pc == 0x400032B2:
            _guard(self._board_store and self._global_store,
                   'native full1 requires both Board validation and global write observation')
            mask = self._known_mask(ADDRESS)
            _guard(type(mask) is int and mask == 0xFFFF,
                   'authoritative SHERIF did not retain the actual native full overwrite')
        if pc == 0x400032B6:
            _guard(type(r0) is int and r0 == 1 and type(r1) is int and r1 == 1
                   and self._regs(4) == 0xBB468 and self._regs(5) == 0xBB4B8
                   and self._regs(6) == 0x50000220 and type(cpsr) is int
                   and cpsr & 0xF0000000 == 0x20000000,
                   'native known register/flags clobber was not observed')
            _guard(self._ordinary(0x5FA0, 2) == b'\0\0' and self._ordinary(0xBB4C0, 1) == b'\1',
                   'native nonessential debug guards changed')
            self._next_step = None
        else:
            self._next_step += 1

    def _store_matches(self, address, width, value, pc):
        return (self.sequence_pending and self._last_pc == STORE_PC and pc == STORE_PC
                and type(address) is int and address == ADDRESS and type(width) is int and width == 2
                and type(value) is int and value == 1)

    def write_override(self, address, width, value, *, pc, sp=None):
        if address == ADDRESS and self.sequence_pending:
            _guard(sp == self._sp and not self._board_store and self._store_matches(address, width, value, pc),
                   'Board write is not the exact native full1 overwrite')
            self._board_store = True
        return False  # The authoritative SHERIF owner must process the actual write.

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        _guard(not self._global_store and self._store_matches(address, size, value, pc),
               'unexpected write before the opaque marker was discarded')
        self._global_store = True

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: bounded nonessential native frame-debug marker',
                    enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_and_flags_verified=self._issued and not self.sequence_pending,
                    board_store_validated=self._board_store, global_store_observed=self._global_store,
                    physical_marker_and_dsp_producer='UNKNOWN', representative=0 if self._issued else None,
                    representative_path='nonmagic', native_nonmagic_instructions_to_clobber=8,
                    native_magic_instructions_to_clobber=12,
                    timing='magic branch would admit four additional instructions; timing equivalence is not claimed',
                    dsp_results_and_generic_unknown_reads='unsupported')
