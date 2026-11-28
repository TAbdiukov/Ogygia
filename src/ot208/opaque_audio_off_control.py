"""One native DP_AUDIO_CTRL2 clear with persistent unknown upper14 bits.

The opaque representative is confined to the exact same-word RMW. Native code
then overwrites its register and flags before any branch or caller can use it.
No DSP result, reset data, engine state or acknowledgement is supplied.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, STORE_PC = 0x5800037E, 0x080D9856, 0x080D985C
AM_BASE, FLAG_ADDRESS, OFF_FLAG_ADDRESS = 0x45BAC, 0x45B77, 0x45B78
KNOWN_MASK, UNKNOWN_MASK = 3, 0xFFFC
PATH = (0x080D9858, 0x080D985A, STORE_PC, 0x080D985E, 0x080D977E,
        0x080D9784, 0x080D9786, 0x080D9788, 0x080D978A)
WINDOWS = ((0x080D97F4, 0x84), (0x080D9650, 0x148), (0x081844F4, 0x0C),
           (0x080D9048, 0x0C))
COPIES = ((0x40003200, 0x0827F790, 0xE4), (0x40004A2C, 0x08280FBC, 0x0C))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque audio-off control: ' + detail)


class OpaqueDSPAudioOffControl:
    def __init__(self, firmware_data, *, memory_read, registers, sherif_snapshot,
                 record_partial, word_known_mask, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque audio-off enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque audio-off requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque audio-off unlocked image identity mismatch')
        if any(not callable(callback) for callback in
               (memory_read, registers, sherif_snapshot, record_partial, word_known_mask)):
            raise ValueError('Opaque audio-off requires ordinary-memory and authoritative-word callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._sherif, self._record, self._mask = sherif_snapshot, record_partial, word_known_mask
        self._issued = self._completed = False
        self._step = self._last_pc = self._sp = self._entry = self._frame = self._known_hash = None
        self._board_store = self._global_store = False

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof source is not bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory proof is incomplete')
        return bytes(data)

    def _word(self, address, width=4):
        return int.from_bytes(self._ordinary(address, width), 'little')

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native callback, dispatcher or clobber code changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native audio-frame caller or thunk changed')

    def _context(self):
        _guard(self._word(AM_BASE, 2) == 0 and self._word(AM_BASE + 4, 2) == 0
               and self._word(AM_BASE + 8) == self._word(AM_BASE + 12) == 2
               and self._word(AM_BASE + 24) == 0x080D97F5
               and self._word(AM_BASE + 28) == 0 and self._word(FLAG_ADDRESS, 1) == 1
               and self._word(OFF_FLAG_ADDRESS, 1) == 1,
               'the first native audio-off callback/state/consumed queue changed')

    def _metadata(self, expected_mask):
        state = self._sherif()
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('active') is True
               and state.get('firmware_sha256') == UNLOCKED_SHA256,
               'the active authoritative MCU SHERIF handoff is required')
        mask = self._mask(ADDRESS)
        _guard(type(mask) is int and mask == expected_mask,
               'the source word has unexpected known bits or a stale partial clear')
        digest = state.get('full_known_words_sha256')
        _guard(isinstance(digest, str) and len(digest) == 64,
               'fully known word provenance is unavailable')
        if self._known_hash is not None:
            _guard(digest == self._known_hash, 'unrelated fully known SHERIF words changed')
        if expected_mask:
            _guard(state.get('partial_words', {}).get(ADDRESS) ==
                   dict(representative=0, known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK),
                   'the same-word clear must retain all fourteen unknown bits')
        return digest

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        _guard(all(type(value) is int for value in (address, width, pc, sp))
               and width == 2 and pc == READ_PC,
               'only the first exact native halfword clear is nonessential')
        _guard(not sp & 3 and 0x400054B0 <= sp < sp + 40 <= 0x40005CB0,
               'native audio-off frame is outside its bounded SRAM stack')
        entry = tuple(self._regs(n) for n in range(15))
        _guard(all(type(value) is int for value in entry) and self._regs(15) == READ_PC
               and entry[0] == ADDRESS and entry[1] == 0x45B74 and entry[2] == 0x80320000
               and entry[4] == AM_BASE and entry[5] == 1 and entry[13] == sp
               and entry[14] == 0x080D9853
               and (r2 is None or type(r2) is int and r2 == entry[2]),
               'native audio-off caller or register context changed')
        _guard(self._word(sp) == AM_BASE and self._word(sp + 4) == 0x080D977F
               and self._word(sp + 36) == 0x40003255,
               'the callback/dispatcher/copied audio-frame return chain changed')
        self._code()
        self._context()
        digest = self._metadata(0)
        self._entry, self._sp, self._frame = entry, sp, self._ordinary(sp, 40)
        self._known_hash, self._issued, self._step = digest, True, 0
        return 0  # Opaque representative only; no initial bit becomes known.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step = self._step
        expected = list(self._entry)
        expected[1] = 0
        expected[13] = self._sp if step < 4 else self._sp + 8
        expected[0] = 1 if step >= 7 else ADDRESS
        flags = (0x20000033 if step == 0 else 0x00000033 if step == 7
                 else 0x60000033 if step == 8 else 0x40000033)
        _guard(all(type(value) is int for value in (pc, r0, r1, r2, cpsr, sp))
               and pc == PATH[step] and self._regs(15) == pc
               and tuple(self._regs(n) for n in range(15)) == tuple(expected)
               and (r0, r1, r2, sp) == (expected[0], 0, expected[2], expected[13])
               and cpsr == flags,
               'opaque register/flags escaped the exact native clobber sequence')
        self._code()
        self._context()
        _guard(self._ordinary(self._sp, 40) == self._frame,
               'native callback or caller frame changed during the opaque sequence')
        if step >= 3:
            _guard(self._board_store and self._global_store,
                   'same-word clear lacks both Board and global store observations')
        self._metadata(KNOWN_MASK if self._global_store else 0)
        self._last_pc = pc
        if step == len(PATH) - 1:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def _observe_retained_tone(self, pc, *, r0, r1, r2, cpsr, sp):
        step = self._step
        expected = list(self._entry)
        expected[1] = 2 if step >= 6 else 0
        expected[13] = self._sp if step < 4 else self._sp + 8
        expected[0] = 1 if step >= 7 else ADDRESS
        flags = 0x20000033 if step in (0, 8) else 0x00000033 if step == 7 else 0x40000033
        _guard(all(type(value) is int for value in (pc, r0, r1, r2, cpsr, sp))
               and pc == PATH[step] and self._regs(15) == pc
               and tuple(self._regs(n) for n in range(15)) == tuple(expected)
               and (r0, r1, r2, sp) == (expected[0], expected[1], expected[2], expected[13])
               and cpsr == flags,
               'opaque register/flags escaped the native remaining-tone clobber sequence')
        self._code()
        self._context()
        _guard(self._ordinary(self._sp, 40) == self._frame, 'native remaining-tone callback frame changed')
        if step >= 3:
            _guard(self._board_store and self._global_store, 'same-word clear lacks both actual store observations')
        self._metadata(KNOWN_MASK)
        self._last_pc = pc
        if step == len(PATH) - 1:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def _store(self, address, width, value, pc, sp):
        _guard(self.sequence_pending and self._last_pc == STORE_PC
               and all(type(item) is int for item in (address, width, value, pc, sp))
               and (address, width, value, pc, sp) == (ADDRESS, 2, 0, STORE_PC, self._sp),
               'only the exact same-word native masked clear is supported')

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        self._store(address, width, value, pc, sp)
        _guard(not self._board_store, 'duplicate Board store observation')
        self._board_store = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc, self._regs(13))
        _guard(not self._global_store, 'duplicate global store observation')
        self._record(value=0, pc=STORE_PC)
        self._global_store = True
        self._metadata(KNOWN_MASK)

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: exact native audio-off clear with persistent unknown upper14',
            address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=PATH[-1],
            issued=self._issued, sequence_pending=self.sequence_pending, completed=self._completed,
            board_store_validated=self._board_store, global_store_observed=self._global_store,
            known_mask=KNOWN_MASK if self._global_store else 0,
            unknown_mask=UNKNOWN_MASK if self._global_store else 0xFFFF,
            representative=0 if self._issued else None, physical_initial_word='UNKNOWN',
            effects='same-word masked echo only; no DSP response, completion, AFE-off result or ordinary RAM taint')
