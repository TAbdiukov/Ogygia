"""One native AAPDN same-word low2 clear, preserving opaque reserved bits.

Only documented R/W low5 controls are known. Native code tests known bits,
echoes unknown upper11 to the same port, then clobbers its register and flags.
No physical power result, full-word readback or queued-zero request is given.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ADDRESS, READ_PC, STORE_PC, FRAME_SP = 0x80500208, 0x081842AC, 0x081842BC, 0x40007964
KNOWN_MASK, UNKNOWN_MASK, REPRESENTATIVE, CLEAR_REPRESENTATIVE = 0x1F, 0xFFE0, 0x1F, 0x1C
PATH = (0x081842AE, 0x081842B0, 0x081842B2, 0x081842B4, 0x081842B6,
        0x081842B8, 0x081842BA, STORE_PC, 0x081842BE, 0x081842C0, 0x081842C2, 0x081842C4)
WINDOWS = ((0x0818427C, 0x12C), (0x08183E08, 0x38), (0x080E965E, 0x1C), (0x081AD6A4, 0x54))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque analog-audio low2 clear: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class OpaqueAnalogAudioPowerLow2Clear:
    def __init__(self, firmware_data, *, memory_read, registers, analog_power_snapshot,
                 authored_power_word, first_read_snapshot, afe_start_snapshot,
                 wt_stop_snapshot, record_partial_clear, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque analog low2-clear enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque analog low2 clear requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Opaque analog low2-clear unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, analog_power_snapshot,
                authored_power_word, first_read_snapshot, afe_start_snapshot, wt_stop_snapshot, record_partial_clear)):
            raise ValueError('Opaque analog low2 clear requires native and authoritative partial-word callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._analog, self._word, self._first = analog_power_snapshot, authored_power_word, first_read_snapshot
        self._afe, self._wt, self._record = afe_start_snapshot, wt_stop_snapshot, record_partial_clear
        self._issued = self._completed = self._board_store = self._global_store = False
        self._step = self._entry = self._frame = self._parents = self._source_analog = self._last_pc = None
        self._fixed_parents = None

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native low-bit tests, same-word echo, clobbers or caller code changed')

    def _context(self):
        _guard(self._ordinary(0x45B74, 8) == b'\0\0\0\0\x01\0\0\0'
               and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0, 2, 2)
               and self._ordinary(0x45BBC, 16) == struct.pack('<4I', 0x08184AF9, 0x20040, 0x080D97F5, 0)
               and self._ordinary(0x45B7C, 16) == struct.pack('<4I', 1, 1, ADDRESS, 0xFF),
               'native audio-off flags, consumed packets or unchanged first register queue changed')
        _guard(self._u32(FRAME_SP + 0x20) == 0x45B74
               and self._u32(FRAME_SP + 0x34) == 0x080E9673
               and self._u32(FRAME_SP + 0x54) == 0x081D79E1
               and self._u32(FRAME_SP + 0x5C) == 0x08101AE3,
               'native audio configuration/driver caller return chain changed')

    def _metadata(self):
        analog, first, afe, wt = self._analog(), self._first(), self._afe(), self._wt()
        for state, expected, name in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                          documented_rw_control_mask=KNOWN_MASK), 'pending analog output'),
            (first, dict(address=ADDRESS, read_pc=0x080D8EE8, clobber_gate=0x080D978A,
                         issued=True, completed=True, known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK), 'completed first opaque read'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'pending AFE start'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                      completed_native_tick_events=7, event_stage=7, native_state2_observed=True), 'native stop')):
            _guard(isinstance(state, dict) and state.get('enabled') is True
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256 and state.get('sequence_pending') is False
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        request = dict(address=ADDRESS, width=2, value=0xFF, pc=0x080D8EAA)
        _guard(analog.get('captured_request') == request
               and all(type(analog['captured_request'].get(k)) is int for k in request)
               and wt.get('invalidating_stop_write') is None
               and isinstance(wt.get('request'), dict) and wt['request'].get('source') == 'continuously-observed-native-store',
               'initial FF history or continuous native stop provenance changed')
        for key, expected in (
                ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
                ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(wt.get(key) == expected and all(type(wt[key].get(k)) is int for k in expected),
                   'native control3 or passive VBI839 predecessor changed')
        value = CLEAR_REPRESENTATIVE if self._global_store else 0xFF
        _guard(type(self._word()) is int and self._word() == value
               and type(analog.get('authored_configuration_word')) is int and analog['authored_configuration_word'] == value,
               'authoritative analog representative is stale or unexpectedly reconfigured')
        if self._global_store:
            expected = copy.deepcopy(self._source_analog)
            expected.update(authored_configuration_word=CLEAR_REPRESENTATIVE,
                mcu_partial_low2_clears=1,
                captured_partial_low2_clear=dict(address=ADDRESS, width=2, value=CLEAR_REPRESENTATIVE,
                    pc=STORE_PC, source_known_value=REPRESENTATIVE, known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK),
                partial_control_word=dict(representative=CLEAR_REPRESENTATIVE, known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK))
            _guard(analog == expected, 'partial publication changed initial history or promoted unknown reserved bits')
        else:
            _guard('partial_control_word' not in analog and 'captured_partial_low2_clear' not in analog,
                   'the same-word clear has already been published')
        if self._fixed_parents is not None:
            _guard(_digest((first, afe, wt)) == self._fixed_parents,
                   'first-read, AFE or WT history changed during partial publication')
        return _digest((analog, first, afe, wt))

    def _unchanged(self):
        self._code()
        self._context()
        _guard(self._ordinary(FRAME_SP, 0x60) == self._frame and self._metadata() == self._parents,
               'native frame or pending-output provenance changed while unknown bits were live')

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address != ADDRESS or not self.enabled or self._issued:
            return None
        first = self._first()
        if not (isinstance(first, dict) and first.get('issued') is True and first.get('completed') is True):
            return None  # Earlier cold/startup and first-read phases retain their actual owner.
        _guard(all(type(v) is int for v in (address, width, pc, sp))
               and (address, width, pc, sp) == (ADDRESS, 2, READ_PC, FRAME_SP),
               'only this exact native halfword same-word clear is supported')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 4, 1: 0x80500200, 2: 0, 3: 0, 4: 0x45BA4,
                    5: 0x45B24, 6: 0, 7: 0, 13: FRAME_SP, 14: 0x081AD6EB}
        _guard(all(type(v) is int for v in entry) and self._regs(15) == READ_PC
               and all(entry[n] == v for n, v in expected.items())
               and (r2 is None or type(r2) is int and r2 == 0),
               'native analog-base operands, audio manager or callback frame changed')
        self._code()
        self._context()
        parents = self._metadata()
        self._source_analog = copy.deepcopy(self._analog())
        self._fixed_parents = _digest((self._first(), self._afe(), self._wt()))
        self._entry, self._frame, self._parents = entry, self._ordinary(FRAME_SP, 0x60), parents
        self._issued, self._step = True, 0
        return REPRESENTATIVE  # Only low5 known; every upper11 choice remains represented.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step, expected = self._step, list(self._entry)
        expected[0] = REPRESENTATIVE if step < 6 else 7 if step == 6 else CLEAR_REPRESENTATIVE if step < 9 else 0x80500200 if step < 11 else ADDRESS
        expected[2] = 0 if step == 0 else 0xC0000000 if step < 3 else 0xF0000000 if step == 3 else 3
        if step >= 10:
            expected[3] = FRAME_SP
        flags = 0x60000033 if step == 0 else 0xA0000033 if step < 4 else 0x20000033 if step < 7 else 0x33 if step < 11 else 0x80000033
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp))
               and pc == PATH[step] and self._regs(15) == pc
               and tuple(self._regs(n) for n in range(15)) == tuple(expected)
               and (r0, r1, r2, sp, cpsr) == (expected[0], expected[1], expected[2], FRAME_SP, flags),
               'unknown reserved bits escaped the native tests, same-word echo or register/flags clobbers')
        self._unchanged()
        if step >= 8:
            _guard(self._board_store and self._global_store,
                   'same-word clear lacks both Board and global accepted-store observations')
        self._last_pc = pc
        if step == len(PATH) - 1:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def _store(self, address, width, value, pc, sp):
        _guard(self.sequence_pending and self._last_pc == STORE_PC
               and all(type(v) is int for v in (address, width, value, pc, sp))
               and (address, width, value, pc, sp) == (ADDRESS, 2, CLEAR_REPRESENTATIVE, STORE_PC, FRAME_SP),
               'only the same-word native low2 clear may echo unknown reserved lanes')
        self._unchanged()

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        self._store(address, width, value, pc, sp)
        _guard(not self._board_store, 'duplicate Board masked-clear observation')
        self._board_store = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc, self._regs(13))
        _guard(not self._global_store, 'duplicate global masked-clear observation')
        self._record(value=CLEAR_REPRESENTATIVE, pc=STORE_PC)
        self._global_store = True
        self._parents = self._metadata()

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: one known-low5 AAPDN same-word low2 clear; upper11 remain opaque',
            address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=PATH[-1],
            issued=self._issued, sequence_pending=self.sequence_pending, completed=self._completed,
            board_store_validated=self._board_store, global_store_observed=self._global_store,
            known_mask=KNOWN_MASK if self._issued else 0, unknown_mask=UNKNOWN_MASK if self._issued else 0xFFFF,
            representative=(CLEAR_REPRESENTATIVE if self._global_store else REPRESENTATIVE) if self._issued else None,
            persistent_unknown_bits='upper11 retained only by same-word MMIO echo; no ordinary RAM taint',
            physical_power_full_word_readback_completion='UNKNOWN; no result, IRQ or hardware input supplied',
            queued_zero_requests_future_reads_and_reconfiguration='unsupported; diagnostic')
