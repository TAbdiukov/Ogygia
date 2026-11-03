"""Bounded nonessential boot read with a persistent unknown-data guard.

The representative is not a DSP result. It may reach only one discarded R0
and a guarded two-byte RAM slot; any later consumption remains diagnostic.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


SOURCE, READ_PC, STORE_PC = 0x60100000, 0x081976A6, 0x081976A8
UNKNOWN_START, UNKNOWN_END = 0x000BB428, 0x000BB42A
POST_TABLE_SHA256 = '7810c89d3ff5419ad8917112208d14886f4ad4298f0fedc5b8d3fe42ddbdde94'
FOLLOWING_PCS = (STORE_PC, 0x081976AA, 0x081976AC, 0x0819800E, 0x08198010, 0x08198012)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 bounded opaque DSP boot word: ' + detail)


class OpaqueDSPBootWord:
    def __init__(self, firmware_data, *, memory_read, peer_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque DSP word enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque DSP word requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque DSP word unlocked image identity mismatch')
        if not callable(memory_read) or not callable(peer_snapshot):
            raise ValueError('Opaque DSP word requires bounded diagnostic memory and peer-state callbacks')
        self.enabled = enabled
        self._read = memory_read
        self._peer_snapshot = peer_snapshot
        self._issued = False
        self._next_step = None
        self._last_pc = None
        self._stored = False
        self._unknown_mask = 0
        self.known_overwrite_bytes = 0

    @property
    def sequence_pending(self):
        return self._next_step is not None

    @property
    def unknown_range(self):
        """Stable half-open extent; the mask identifies currently unknown bytes."""
        return UNKNOWN_START, UNKNOWN_END

    @property
    def unknown_byte_mask(self):
        return self._unknown_mask

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0x08000000, 0x08400000), (0x40000000, 0x4000A000))), 'guard source is outside verified ROM/SRAM')
        result = self._read(address, size)
        _guard(isinstance(result, (bytes, bytearray, memoryview)) and len(result) == size,
               'guard memory capture is incomplete')
        return bytes(result)

    def _code(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size], 'native code or literal changed')

    def _completed_peer(self):
        state = self._peer_snapshot()
        _guard(isinstance(state, dict), 'missing completed boot-peer state')
        expected = dict(firmware_sha256=UNLOCKED_SHA256, phase='complete', completed_control_exchange=True,
                        consumed_patch_records=44, post_ready_table_records=129, post_ready_table_applied=129,
                        post_ready_table_complete=True, post_ready_table_sha256=POST_TABLE_SHA256)
        _guard(all(type(state.get(key)) is type(value) and state[key] == value for key, value in expected.items()),
               'validated peer and complete native post-ready table are required')

    def read_override(self, address, width, *, pc, sp, r4):
        if not self.enabled or address != SOURCE:
            return None
        _guard(not self._issued and type(width) is int and width == 2 and pc == READ_PC,
               'only the single current native boot halfword read is nonessential')
        _guard(type(r4) is int and r4 == UNKNOWN_START, 'native destination register changed')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x28 <= 0x4000A000,
               'native return frame is outside bounded SRAM')
        self._completed_peer()
        self._code(0x08197550, 0x19C)  # Native function plus both source/destination literal words.
        self._code(0x0819800A, 8)       # BL and both immediate register clobbers.
        _guard(int.from_bytes(self._ordinary(sp + 0x24, 4), 'little') == 0x0819800F,
               'read belongs to an unsupported caller')
        self._issued = True
        self._next_step = 0
        self._unknown_mask = 3
        return 0  # An opaque representative; the persistent guards prevent its consumption.

    def observe_instruction(self, pc, *, r0=None, r1=None):
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._next_step], 'native tail diverged before the opaque register was discarded')
        if self._next_step == 1:
            _guard(self._stored, 'native opaque RAM store was not observed')
        self._code(pc, 4 if pc == 0x08198012 else 2)
        self._last_pc = pc
        if pc == 0x08198012:
            _guard(type(r0) is int and type(r1) is int and r0 == r1 == 1,
                   'caller did not discard the opaque register')
            self._next_step = None
        else:
            self._next_step += 1

    @staticmethod
    def _extent(address, size):
        _guard(type(address) is int and type(size) is int and address >= 0 and size >= 0
               and address + size <= 0x100000000, 'invalid memory access extent')

    def _check_consumption(self, address, size, kind):
        if not self._unknown_mask:
            return  # Disabled/unissued guards do not change the memory API's own validation.
        self._extent(address, size)
        for index in range(2):
            _guard(not (self._unknown_mask & (1 << index)
                        and address <= UNKNOWN_START + index < address + size),
                   kind + ' would consume the unknown DSP word')

    def check_guest_read(self, address, size):
        self._check_consumption(address, size, 'guest RAM read')

    def check_code_fetch(self, address, size):
        self._check_consumption(address, size, 'instruction fetch')

    def check_functional_read(self, address, size):
        self._check_consumption(address, size, 'functional device/model read')

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending and not self._unknown_mask:
            return
        self._extent(address, size)
        if self.sequence_pending:
            _guard(self._last_pc == STORE_PC and not self._stored and pc == STORE_PC
                   and address == UNKNOWN_START and size == 2 and type(value) is int and value == 0,
                   'unexpected write before the opaque register was discarded')
            self._stored = True
            return  # The initial opaque store cannot turn its own bytes into known data.
        changed = 0
        for index in range(2):
            bit = 1 << index
            if self._unknown_mask & bit and address <= UNKNOWN_START + index < address + size:
                changed |= bit
        if changed:
            _guard(type(value) is int and value >= 0 and value.bit_length() <= 8 * size,
                   'invalid known overwrite value')
            self._unknown_mask &= ~changed
            self.known_overwrite_bytes += changed.bit_count()

    def readiness_snapshot(self):
        """Current discard proof and uncertainty; no successful proof is cached."""
        return dict(enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_verified=self._issued and not self.sequence_pending,
                    unknown_range=list(self.unknown_range), unknown_byte_mask=self.unknown_byte_mask)

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: bounded nonessential opaque DSP boot word', enabled=self.enabled,
                    issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_verified=self._issued and not self.sequence_pending,
                    unknown_range=list(self.unknown_range), unknown_byte_mask=self.unknown_byte_mask,
                    known_overwrite_bytes=self.known_overwrite_bytes,
                    physical_dsp_word='UNKNOWN', representative=0 if self._issued else None,
                    algorithm_outputs='unsupported', native_post_peer_arrival='requires separate runtime validation')
