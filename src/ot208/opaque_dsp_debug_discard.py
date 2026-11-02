"""One store-free native debug read whose scalar and flags are discarded.

This representative is not DSP data. The exact disabled-trace path must finish
before any other guest instruction or write is admitted.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, CLOBBER_PC = 0x58000172, 0x080ED5C8, 0x080ED5E6
HELPER, HELPER_SIZE = 0x080ED304, 0x364
CALLER, CALLER_SOURCE, CALLER_SIZE = 0x400017F0, 0x0827DD80, 0x40
VENEER, VENEER_SOURCE, VENEER_SIZE = 0x40004864, 0x08280DF4, 12
FOLLOWING_PCS = (0x080ED5CA, 0x080ED5CC, 0x080ED5CE, 0x080ED5D0,
                 0x080ED5D2, 0x080ED5D4, 0x080ED5E4, CLOBBER_PC)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque DSP debug discard: ' + detail)


class OpaqueDSPDebugDiscard:
    def __init__(self, firmware_data, *, memory_read, registers, word_known_mask,
                 sherif_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque DSP debug-discard enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque DSP debug discard requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque DSP debug-discard unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, word_known_mask, sherif_snapshot)):
            raise ValueError('Opaque DSP debug discard requires ordinary memory, registers and SHERIF metadata')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._known_mask, self._sherif = word_known_mask, sherif_snapshot
        self._issued = self._discarded = False
        self._repeated_reads_enabled = False
        self._admitted_reads = self._completed_discards = 0
        self._next_step = self._sp = self._entry = None

    @property
    def sequence_pending(self):
        return self._next_step is not None

    def configure_repeated_reads(self, *, enabled=False):
        """Opt into a fresh complete nonessential-read proof on each invocation.

        This does not reset prior evidence or admit a read while a scalar is
        still live. It supplies no additional knowledge about the DSP word.
        """
        if type(enabled) is not bool:
            raise ValueError('Repeated DSP debug-discard enable must be boolean')
        _guard(not self.sequence_pending,
               'repeat configuration cannot change during a pending scalar discard')
        self._repeated_reads_enabled = enabled

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native debug sampler or required literal changed')

    def _copied(self, address, source, size):
        self._unchanged(source, size)
        offset = source - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'copied native caller or veneer changed')

    def _metadata(self):
        state = self._sherif()
        expected = dict(enabled=True, active=True, firmware_sha256=UNLOCKED_SHA256)
        _guard(isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                             for k, v in expected.items()),
               'active authoritative known-MCU SHERIF is required')
        mask = self._known_mask(ADDRESS)
        _guard(type(mask) is int and mask == 0, 'partial or unclassified DSP word is unsupported')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        mask = self._known_mask(ADDRESS)
        if type(mask) is int and mask == 0xFFFF:
            return None  # Normal authoritative known data belongs to SHERIF.
        _guard(type(address) is int and type(pc) is int and type(width) is int and width == 2
               and not self.sequence_pending and (not self._issued or (
                   self._repeated_reads_enabled and self._discarded)),
               'only the first exact native halfword debug read or an explicitly enabled completed repeat is supported')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x38 <= 0x4000A000,
               'native debug frame is outside bounded SRAM')
        entry = tuple(self._regs(n) for n in range(15))
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and entry[0] == 0x58000160 and entry[4] == 0x5FAA and entry[5] == 0xBB544
               and entry[6] == 0xB9F68 and entry[12] == 0x080ED305
               and entry[13] == sp and entry[14] == 0x4000182B,
               'native debug sampler source/context registers changed')
        self._metadata()
        self._unchanged(HELPER, HELPER_SIZE)
        self._copied(CALLER, CALLER_SOURCE, CALLER_SIZE)
        self._copied(VENEER, VENEER_SOURCE, VENEER_SIZE)
        _guard(int.from_bytes(self._ordinary(sp + 0x1C, 4), 'little') == 0x4000182B
               and int.from_bytes(self._ordinary(sp + 0x34, 4), 'little') == 0x0819A267,
               'debug read belongs to an unsupported native caller/frame')
        _guard(self._ordinary(0x5FA0, 1) == b'\0' and self._ordinary(0xB9F7D, 1) == b'\0',
               'disabled native trace and empty diagnostic queue are required')
        self._entry, self._sp, self._next_step, self._issued = entry, sp, 0, True
        self._discarded = False
        self._admitted_reads += 1
        return 0  # Only a bounded representative; physical word and producer remain UNKNOWN.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == FOLLOWING_PCS[self._next_step] and sp == self._sp,
               'native store-free disabled-trace tail diverged before scalar/flags discard')
        self._unchanged(pc, 2)
        _guard(type(cpsr) is int and type(r0) is int and type(r1) is int and type(r2) is int,
               'native scalar/flags/context registers are unavailable')
        for index in (2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14):
            current = self._regs(index)
            _guard(type(current) is int and current == self._entry[index],
                   'native debug sampler context registers changed')
        _guard(r2 == self._entry[2], 'native R2 context changed')
        _guard(type(self._regs(6)) is int and self._regs(6) == (
                   self._entry[6] if pc == FOLLOWING_PCS[0] else 0x5FA0),
               'native trace-base clobber was not observed')
        _guard(r0 == (0x80240000 if pc == CLOBBER_PC else 0),
               'representative scalar or its final known clobber changed')
        if pc >= 0x080ED5D0:
            _guard(r1 == 0, 'native disabled-trace byte was not loaded')
        else:
            _guard(r1 == self._entry[1], 'native R1 changed before its known trace-byte clobber')
        if pc >= 0x080ED5D4:
            _guard(cpsr & 0xF0000000 == 0x80000000,
                   'known trace-byte comparison did not discard opaque flags')
        if pc == CLOBBER_PC:
            self._metadata()
            _guard(self._ordinary(0x5FA0, 1) == b'\0' and self._ordinary(0xB9F7D, 1) == b'\0',
                   'nonessential native trace/queue guards changed')
            self._next_step, self._discarded = None, True
            self._completed_discards += 1
        else:
            self._next_step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free discard tail')
        return False

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free discard tail')

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: bounded nonessential native DSP debug scalar discard',
                    enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    discarded_register_and_flags_verified=self._discarded, address=ADDRESS, read_pc=READ_PC,
                    repeated_reads_enabled=self._repeated_reads_enabled,
                    admitted_reads=self._admitted_reads, completed_discards=self._completed_discards,
                    representative=0 if self._issued else None, physical_word_and_dsp_producer='UNKNOWN',
                    native_instructions_to_clobber=len(FOLLOWING_PCS), persistent_unknown_ram='none; no stores',
                    dsp_results_and_generic_unknown_reads='unsupported')
