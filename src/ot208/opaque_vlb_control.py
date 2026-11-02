"""Exact VLB masked echo; the physical struck-out bit stays unknown."""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, STORE_PC = 0x80400018, 0x080D8D48, 0x080D8D4E
HELPER, CALLER = (0x080D8C9C, 0x184), (0x080E95F8, 0x0C)
SAVED_RETURN = 0x080E9601
FOLLOWING_PCS = (0x080D8D4A, 0x080D8D4C, STORE_PC, 0x080D8D50,
                 0x080D8D52, 0x080D8D54, 0x080D8D56)
KNOWN_MASK, UNKNOWN_MASK = 0xFFF7, 8


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 bounded opaque AFE VLB echo: ' + detail)


class OpaqueAFEVLBControl:
    def __init__(self, firmware_data, *, memory_read, afe_snapshot, coefficient_snapshot,
                 record_partial, word_known_mask, registers, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque AFE VLB enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque AFE VLB guard requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque AFE VLB unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, afe_snapshot, coefficient_snapshot,
                record_partial, word_known_mask, registers)):
            raise ValueError('Opaque AFE VLB guard requires ordinary memory, state and partial-word callbacks')
        self.enabled, self._read = enabled, memory_read
        self._afe_snapshot, self._coefficient_snapshot = afe_snapshot, coefficient_snapshot
        self._record_partial, self._known_mask, self._registers = record_partial, word_known_mask, registers
        self._issued = False
        self._next_step = self._frame_sp = self._last_pc = None
        self._board_store_seen = self._global_store_seen = False

    @property
    def sequence_pending(self):
        return self._next_step is not None

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                                               for key, value in expected.items())

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary ROM/SRAM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        _guard(self._ordinary(address, size) == self._image[address - 0x08000000:address - 0x08000000 + size],
               'native AFE helper, caller or echo/discard code changed')

    def _ready(self):
        state = self._afe_snapshot()
        registers = state.get('registers') if isinstance(state, dict) else None
        request = state.get('iir_request') if isinstance(state, dict) else None
        _guard(self._matches(request, dict(enabled=True, requests=1, native_zero_overwrites=0,
                                           known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK,
                                           current_bus_word=8, opaque_masked_clears=0)),
               'the one native request and its persistent unknown bit3 are required')
        _guard(isinstance(registers, dict) and all(type(registers.get(f'{address:08x}')) is int
               and registers[f'{address:08x}'] == 0 for address in (0x80400000, 0x80400020)),
               'known voice/audio operation controls must remain off')
        mask = self._known_mask(ADDRESS)
        _guard(type(mask) is int and mask == KNOWN_MASK,
               'VLB partial-known state changed')
        _guard(self._matches(self._coefficient_snapshot(), dict(enabled=True,
            firmware_sha256=UNLOCKED_SHA256, reads=45, discarded_reads=45, expected_reads=45,
            sequence_pending=False, discarded_register_and_flags_verified=True)),
               'all45 earlier native coefficient workaround reads must be safely discarded')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        mask = self._known_mask(ADDRESS)
        if type(mask) is int and mask == 0xFFFF:
            return None  # Earlier established passive reads remain AFE-owned.
        _guard(type(width) is int and width == 2 and pc == READ_PC
               and type(r2) is int and r2 == 0
               and self._registers(0) == 0x80400000 and self._registers(3) == ADDRESS,
               'only the exact native halfword VLB echo is nonessential')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 40 <= 0x4000A000,
               'native AFE frame is outside bounded SRAM')
        self._ready()
        self._unchanged(*HELPER)
        self._unchanged(*CALLER)
        _guard(int.from_bytes(self._ordinary(sp + 36, 4), 'little') == SAVED_RETURN,
               'native AFE initialization belongs to an unsupported caller')
        self._issued, self._next_step, self._frame_sp = True, 0, sp
        return 0  # Only a guarded opaque representative of unknown bit3.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._next_step] and sp == self._frame_sp,
               'native echo diverged before opaque R0 and NZCV were discarded')
        self._unchanged(pc, 2)
        if pc == 0x080D8D50:
            _guard(self._board_store_seen and self._global_store_seen,
                   'masked echo lacks Board mutation or independent global write observation')
            _guard(self._known_mask(ADDRESS) == KNOWN_MASK,
                   'masked echo incorrectly turned unknown bit3 into known data')
        self._last_pc = pc
        if pc == 0x080D8D56:
            _guard(type(r0) is int and r0 == 0x7FFF and type(r1) is int and r1 == 0x80400040
                   and type(r2) is int and r2 == 0 and type(cpsr) is int
                   and cpsr & 0xF0000000 == 0x80000000 and self._registers(3) == ADDRESS,
                   'known literal loads and address addition did not discard opaque value/flags')
            self._next_step = None
        else:
            self._next_step += 1

    def _store(self, address, width, value, pc):
        _guard(self._last_pc == STORE_PC and pc == STORE_PC and address == ADDRESS
               and type(width) is int and width == 2 and type(value) is int and value == 0,
               'write is not the single same-address native masked echo')

    def write_override(self, address, width, value, *, pc, sp=None):
        if address != ADDRESS or not self.sequence_pending:
            return False
        self._store(address, width, value, pc)
        _guard(not self._board_store_seen and sp == self._frame_sp,
               'duplicate Board store or changed native frame')
        # Board owns mutation. The global observer only corroborates the event,
        # so either Unicorn callback order produces exactly one update.
        self._record_partial(value=0, pc=STORE_PC)
        state = self._afe_snapshot()
        request = state.get('iir_request') if isinstance(state, dict) else None
        _guard(self._matches(request, dict(known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK,
                                          current_bus_word=0, opaque_masked_clears=1,
                                          native_zero_overwrites=0)),
               'AFE did not retain unknown bit3 after the single masked echo update')
        self._board_store_seen = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc)
        _guard(not self._global_store_seen, 'duplicate global write observation')
        self._global_store_seen = True

    def snapshot(self):
        mask = self._known_mask(ADDRESS) if self._issued else None
        return dict(policy='EMULATOR POLICY: bounded same-address opaque AFE VLB masked echo',
                    enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, issued=self._issued,
                    sequence_pending=self.sequence_pending,
                    discarded_register_and_flags_verified=self._issued and not self.sequence_pending,
                    board_store_mutated=self._board_store_seen, global_store_observed=self._global_store_seen,
                    known_mask=mask, unknown_mask=None if mask is None else 0xFFFF ^ mask,
                    representative=0 if self._issued else None,
                    physical_bit3_readback='UNKNOWN; generic reads remain diagnostic',
                    effects='no audio/filter execution, calibration, result, completion or IRQ')
