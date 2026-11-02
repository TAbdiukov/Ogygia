"""A bounded opaque echo for DP_DEBUG_ASSERT_CTRL; no DSP reset value.

Only the MCU's OR4 result is partially known. Unknown bits remain guarded by
the authoritative SHERIF map; this component never marks them as observed.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .dsp_bridge import (HELPER, CALLER, SAVED_RETURN, SOURCE as BRIDGE_SOURCE,
                         DESTINATION as BRIDGE_DESTINATION, WORD_COUNT)


ADDRESS, READ_PC, STORE_PC = 0x580004F8, 0x08185148, 0x0818514E
FOLLOWING_PCS = (0x0818514A, 0x0818514C, STORE_PC, 0x08185150, 0x08185152, 0x08185154)
KNOWN_MASK, UNKNOWN_MASK = 0x0004, 0xFFFB


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque debug-assert control: ' + detail)


class OpaqueDSPDebugControl:
    def __init__(self, firmware_data, *, memory_read, sherif_snapshot, audio_snapshot,
                 bridge_snapshot, record_partial, word_known_mask, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque debug-control enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque debug control requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque debug-control unlocked image identity mismatch')
        callbacks = (memory_read, sherif_snapshot, audio_snapshot, bridge_snapshot, record_partial, word_known_mask)
        if any(not callable(callback) for callback in callbacks):
            raise ValueError('Opaque debug control requires memory, completed-state and partial-word callbacks')
        self.enabled, self._read = enabled, memory_read
        self._state_callbacks = sherif_snapshot, audio_snapshot, bridge_snapshot
        self._record_partial, self._known_mask = record_partial, word_known_mask
        self._bridge_hash = hashlib.sha256(self._image[BRIDGE_SOURCE - 0x08000000:
            BRIDGE_SOURCE - 0x08000000 + 2 * WORD_COUNT]).hexdigest()
        audio = struct.pack('<H', 2) + self._image[0x2370D4:0x2370F6]
        self._audio_hash = hashlib.sha256(audio).hexdigest()
        self._issued = False
        self._next_step = None
        self._frame_sp = self._last_pc = None
        self._board_store_seen = self._store_observed = False

    @property
    def sequence_pending(self):
        return self._next_step is not None

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0x08000000, 0x08400000), (0x40000000, 0x4000A000))), 'guard source is not bounded ROM/SRAM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native audio helper, caller or code changed')

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                                               for key, value in expected.items())

    def _ready(self):
        sherif, audio, bridge = (callback() for callback in self._state_callbacks)
        _guard(self._matches(sherif, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_SHA256)),
               'active guarded known-MCU SHERIF is required')
        _guard(self._matches(audio, dict(firmware_sha256=UNLOCKED_SHA256, writes=18, expected_writes=18,
            complete=True, native_index=0, parameter_sha256=self._audio_hash)),
               'completed external native audio request is required')
        _guard(self._matches(bridge, dict(firmware_sha256=UNLOCKED_SHA256, writes=31, expected_writes=31,
            complete=True, source=BRIDGE_SOURCE, destination=BRIDGE_DESTINATION,
            captured_sha256_le16=self._bridge_hash)),
               'completed external native bridge copy is required')

    def read_override(self, address, width, *, pc, sp, r2):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        mask = self._known_mask(ADDRESS)
        if type(mask) is int and mask == 0xFFFF:
            return None  # A later known MCU word needs no opaque representative.
        _guard(type(mask) is int and mask == 0, 'debug word is already partially initialized')
        _guard(type(width) is int and width == 2 and pc == READ_PC and type(r2) is int and r2 == ADDRESS,
               'only the exact initial native halfword echo is nonessential')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 24 <= 0x4000A000,
               'native audio frame is outside bounded SRAM')
        self._ready()
        self._unchanged(*HELPER)
        self._unchanged(*CALLER)
        _guard(int.from_bytes(self._ordinary(sp + 20, 4), 'little') == SAVED_RETURN,
               'debug-control RMW belongs to an unsupported caller')
        self._frame_sp = sp
        self._issued, self._next_step = True, 0
        return 0  # Opaque representative; only its OR4 echo may be recorded.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._next_step] and sp == self._frame_sp,
               'native RMW diverged before opaque register/flags were discarded')
        if pc == 0x08185150:
            _guard(self._board_store_seen and self._store_observed,
                   'initial echo lacks both Board validation and global write observation')
        self._unchanged(pc, 2)
        self._last_pc = pc
        if pc == 0x08185154:
            _guard(type(r0) is int and r0 == 0x45BA8 and type(r1) is int and r1 == 4
                   and type(r2) is int and r2 == ADDRESS and type(cpsr) is int
                   and cpsr & 0xF0000000 == 0x20000000,
                   'native clobber did not discard the opaque register and flags')
            self._next_step = None
        else:
            self._next_step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        if address != ADDRESS or not self.sequence_pending:
            return False
        _guard(self._last_pc == STORE_PC and not self._board_store_seen and pc == STORE_PC
               and sp == self._frame_sp and type(width) is int and width == 2
               and type(value) is int and value == 4,
               'Board store is not the single expected native opaque echo')
        self._board_store_seen = True
        return True  # The global observer alone records partial knowledge.

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        _guard(self._last_pc == STORE_PC and not self._store_observed and pc == STORE_PC
               and address == ADDRESS and type(size) is int and size == 2 and type(value) is int and value == 4,
               'unexpected write before opaque debug-control bits were discarded')
        self._record_partial(value=4, pc=STORE_PC)
        self._store_observed = True

    def snapshot(self):
        mask = self._known_mask(ADDRESS) if self._issued else None
        return dict(policy='EMULATOR POLICY: bounded nonessential DP_DEBUG_ASSERT_CTRL opaque echo',
                    enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_and_flags_verified=self._issued and not self.sequence_pending,
                    board_store_validated=self._board_store_seen, global_store_observed=self._store_observed,
                    known_mask=mask, unknown_mask=None if mask is None else (~mask & 0xFFFF),
                    initial_echo_known_mask=KNOWN_MASK, physical_initial_word='UNKNOWN',
                    reset_values_and_dsp_outputs='not supplied', representative=0 if self._issued else None)
