"""Bounded DP_AUDIO_PAR OR3 echo with persistent unknown SHERIF bits."""
import hashlib
import struct

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .dsp_bridge import (SOURCE as BRIDGE_SOURCE, DESTINATION as BRIDGE_DESTINATION,
                         WORD_COUNT, RAM_COPIES, RAM_WORD_COUNT, NESTED_HELPER,
                         NESTED_RETURN, SAVED_RETURN)


ADDRESS, READ_PC, STORE_PC = 0x5800021E, 0x08185520, 0x08185526
AFE_ADDRESS = 0x80400018
FOLLOWING_PCS = (0x08185522, 0x08185524, STORE_PC, 0x08185528,
                 0x0818552A, 0x0818552C, 0x0818552E)
KNOWN_MASK, UNKNOWN_MASK = 3, 0xFFFC


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque DSP audio control: ' + detail)


class OpaqueDSPAudioControl:
    def __init__(self, firmware_data, *, memory_read, sherif_snapshot, audio_snapshot,
                 bridge_snapshot, record_partial, word_known_mask, known_afe_value, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque audio-control enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque audio control requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque audio-control unlocked image identity mismatch')
        callbacks = (memory_read, sherif_snapshot, audio_snapshot, bridge_snapshot,
                     record_partial, word_known_mask, known_afe_value)
        if any(not callable(callback) for callback in callbacks):
            raise ValueError('Opaque audio control requires memory, state, partial-word and known-AFE callbacks')
        self.enabled, self._read = enabled, memory_read
        self._state_callbacks = sherif_snapshot, audio_snapshot, bridge_snapshot
        self._record_partial, self._known_mask, self._known_afe = record_partial, word_known_mask, known_afe_value
        offset = BRIDGE_SOURCE - 0x08000000
        self._bridge_hash = hashlib.sha256(self._image[offset:offset + 2 * WORD_COUNT]).hexdigest()
        self._audio_hash = hashlib.sha256(struct.pack('<H', 2) + self._image[0x2370D4:0x2370F6]).hexdigest()
        self._issued = False
        self._next_step = None
        self._frame_sp = self._last_pc = self._expected_afe = None
        self._board_store_seen = self._store_observed = False

    @property
    def sequence_pending(self):
        return self._next_step is not None

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is not bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native FIR helper, caller or code changed')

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
            captured_sha256_le16=self._bridge_hash, ram_copies_complete=True, total_writes=121)),
               'completed native 31+45+45 bridge captures are required')
        copies = bridge.get('ram_copies')
        _guard(isinstance(copies, list) and len(copies) == 2, 'native FIR copy metadata is incomplete')
        for state, (name, source, destination, _) in zip(copies, RAM_COPIES):
            expected = dict(name=name, source=source, destination=destination, writes=45, expected_writes=45,
                            complete=True, captured_sha256_le16=hashlib.sha256(
                                self._ordinary(source, 2 * RAM_WORD_COUNT)).hexdigest())
            _guard(self._matches(state, expected), 'native FIR capture/source provenance changed')

    def _afe_value(self):
        value = self._known_afe()
        _guard(type(value) is int and 0 <= value <= 0xFFFF, 'AFE clobber source has no known retained halfword')
        return value

    def read_override(self, address, width, *, pc, sp, r2):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        mask = self._known_mask(ADDRESS)
        if type(mask) is int and mask == 0xFFFF:
            return None
        _guard(type(mask) is int and mask == 0, 'audio word is already partially initialized')
        _guard(type(width) is int and width == 2 and pc == READ_PC and type(r2) is int and r2 == ADDRESS,
               'only the exact initial native audio halfword echo is nonessential')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 40 <= 0x4000A000,
               'nested native FIR frame is outside bounded SRAM')
        self._ready()
        self._unchanged(*NESTED_HELPER)
        self._unchanged(0x08185150, 0x12)
        _guard(int.from_bytes(self._ordinary(sp + 12, 4), 'little') == NESTED_RETURN
               and int.from_bytes(self._ordinary(sp + 36, 4), 'little') == SAVED_RETURN,
               'FIR RMW belongs to an unsupported native caller')
        _guard(self._ordinary(0x45BA8, 1) == b'\x01' and self._ordinary(0x45C00, 1) == b'\x00',
               'native FIR admission flags changed')
        self._expected_afe = self._afe_value()
        self._frame_sp = sp
        self._issued, self._next_step = True, 0
        return 0  # Opaque representative; the native echo establishes only bits0/1.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._next_step] and sp == self._frame_sp,
               'native audio RMW diverged before opaque register/flags were discarded')
        if pc == 0x08185528:
            _guard(self._board_store_seen and self._store_observed,
                   'audio echo lacks both Board validation and global write observation')
        self._unchanged(pc, 2)
        self._last_pc = pc
        if pc in (0x0818552A, 0x0818552E):
            _guard(self._afe_value() == self._expected_afe, 'known AFE clobber source changed')
        if pc == 0x0818552E:
            _guard(type(r0) is int and r0 == self._expected_afe and type(r1) is int and r1 == 8
                   and type(r2) is int and r2 == AFE_ADDRESS and type(cpsr) is int
                   and cpsr & 0xF0000000 == 0x20000000,
                   'known AFE load and flag clobber did not discard the opaque input')
            self._next_step = None
        else:
            self._next_step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        if address != ADDRESS or not self.sequence_pending:
            return False
        _guard(self._last_pc == STORE_PC and not self._board_store_seen and pc == STORE_PC
               and sp == self._frame_sp and type(width) is int and width == 2
               and type(value) is int and value == 3,
               'Board store is not the single expected opaque audio echo')
        self._board_store_seen = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        _guard(self._last_pc == STORE_PC and not self._store_observed and pc == STORE_PC
               and address == ADDRESS and type(size) is int and size == 2 and type(value) is int and value == 3,
               'unexpected write before opaque audio-control bits were discarded')
        self._record_partial(value=3, pc=STORE_PC)
        self._store_observed = True

    def snapshot(self):
        mask = self._known_mask(ADDRESS) if self._issued else None
        return dict(policy='EMULATOR POLICY: bounded nonessential DP_AUDIO_PAR opaque echo',
                    enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_and_flags_verified=self._issued and not self.sequence_pending,
                    board_store_validated=self._board_store_seen, global_store_observed=self._store_observed,
                    known_mask=mask, unknown_mask=None if mask is None else (~mask & 0xFFFF),
                    initial_echo_known_mask=KNOWN_MASK, known_afe_clobber=self._expected_afe,
                    physical_initial_word='UNKNOWN', reset_values_and_dsp_outputs='not supplied',
                    representative=0 if self._issued else None)
