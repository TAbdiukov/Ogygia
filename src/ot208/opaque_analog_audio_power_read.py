"""One known-nonzero AAPDN control read with eleven unknown reserved bits.

The MCU's documented R/W low5 controls remain1F after its actual FF request.
Every possible reserved value takes the same native branch. The unknown
register is then overwritten before the caller's branch; no power-ready,
analog completion, full-word readback, zero or new virtual input is supplied.
"""
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ADDRESS, READ_PC, FRAME_SP = 0x80500208, 0x080D8EE8, 0x40005C14
KNOWN_MASK, UNKNOWN_MASK, REPRESENTATIVE = 0x1F, 0xFFE0, 0x1F
PATH = (0x080D8EEA, 0x080D8EEC, 0x080D8F02, 0x080D8F04,
        0x080D9784, 0x080D9786, 0x080D9788, 0x080D978A)
WINDOWS = ((0x080D8E20, 0x104), (0x080D9650, 0x164),
           (0x080D9048, 0xC), (0x081844F4, 0xC))
COPIES = ((0x40003200, 0x0827F790, 0xE4), (0x40004A2C, 0x08280FBC, 0xC))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque analog-audio control read: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class OpaqueAnalogAudioPowerRead:
    def __init__(self, firmware_data, *, memory_read, registers,
                 analog_power_snapshot, authored_power_word, afe_start_snapshot,
                 wt_stop_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque analog control enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque analog control requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Opaque analog control unlocked image identity mismatch')
        callbacks = (memory_read, registers, analog_power_snapshot, authored_power_word,
                     afe_start_snapshot, wt_stop_snapshot)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Opaque analog control requires actual memory and pending-output callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._analog, self._word = analog_power_snapshot, authored_power_word
        self._afe, self._wt = afe_start_snapshot, wt_stop_snapshot
        self._issued = self._completed = False
        self._step = self._entry = self._frame = self._parents = None

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance lies outside bounded ordinary memory')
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
                   'native queue, known-nonzero branch or register/flag clobber code changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native frame caller or ARM thunk changed')

    def _context(self):
        _guard(self._ordinary(0x45B74, 8) == b'\0\0\0\0\x01\0\0\0'
               and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0, 2, 2)
               and self._ordinary(0x45BBC, 16) == struct.pack('<4I',
                   0x08184AF9, 0x20040, 0x080D97F5, 0)
               and self._u32(0x45B7C) == self._u32(0x45B80) == 1,
               'the exact audio-off request flags, consumed CPU queues or retained packets changed')
        _guard(self._ordinary(FRAME_SP + 0x18, 16) == struct.pack('<4I',
                   0x45BAC, 1, 0x580002A4, 0x080D9785)
               and self._u32(FRAME_SP + 0x44) == 0x40003255,
               'native queue-helper/manager/copied-frame return chain changed')

    def _metadata(self):
        analog, afe, wt = self._analog(), self._afe(), self._wt()
        for state, expected, name in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                          authored_configuration_word=0xFF, documented_rw_control_mask=KNOWN_MASK), 'analog FF'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True,
                       mcu_configuration_reads=1, mcu_configuration_reasserts=1,
                       shared_operation_bus_word=1), 'AFE start'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                      completed_native_tick_events=7, event_stage=7,
                      native_state2_observed=True), 'native software stop')):
            _guard(isinstance(state, dict) and state.get('enabled') is True
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and state.get('sequence_pending') is False
                   and all(type(state.get(key)) is type(value) and state[key] == value
                           for key, value in expected.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        record = analog.get('captured_request')
        expected = dict(address=ADDRESS, width=2, value=0xFF, pc=0x080D8EAA)
        _guard(isinstance(record, dict) and record == expected
               and all(type(record.get(key)) is int for key in expected),
               'the actual pending analog request is not the first queued FF')
        word = self._word()
        _guard(type(word) is int and word == 0xFF,
               'shared authored power word changed; zero or another request is not this proof')
        expected_outputs = (
            ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)))
        _guard(wt.get('invalidating_stop_write') is None and isinstance(wt.get('request'), dict)
               and wt['request'].get('source') == 'continuously-observed-native-store'
               and all(isinstance(wt.get(key), dict) and wt[key] == expected
                       and all(type(wt[key].get(field)) is int for field in expected)
                       for key, expected in expected_outputs),
               'actual bounded stop/control3/shutdown-output provenance is incomplete')
        return _digest((analog, afe, wt))

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address != ADDRESS or self._issued or not self.enabled:
            return None
        # Source-cold startup keeps its established zero/configuration owner.
        # Once FF is pending, unready/later callers still meet that owner's
        # strict retirement guard. No memory or register inspection is needed
        # until the exact post-stop phase has really been established.
        analog, wt = self._analog(), self._wt()
        if not (isinstance(analog, dict) and type(analog.get('mcu_power_requests')) is int
                and analog['mcu_power_requests'] == 1
                and analog.get('pending_analog_power_request') is True
                and isinstance(wt, dict) and wt.get('native_state2_observed') is True):
            return None
        _guard(type(self.enabled) is bool and all(type(v) is int for v in (address, width, pc, sp))
               and (address, width, pc, sp) == (ADDRESS, 2, READ_PC, FRAME_SP),
               'only the first exact native halfword configuration test is supported')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 0x80000300, 1: 0x80500200, 2: 0, 4: 0x45B74,
                    5: 0x45B64, 6: 0, 13: FRAME_SP}
        _guard(all(type(v) is int for v in entry) and self._regs(15) == READ_PC
               and all(entry[register] == value for register, value in expected.items())
               and (r2 is None or type(r2) is int and r2 == 0),
               'native analog-control base, manager operands or frame changed')
        self._code()
        self._context()
        parents = self._metadata()
        self._entry, self._frame, self._parents = entry, self._ordinary(FRAME_SP, 0x48), parents
        self._issued, self._step = True, 0
        return REPRESENTATIVE  # Only low5 are known. Upper11 remain opaque.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step, expected = self._step, list(self._entry)
        expected[1] = REPRESENTATIVE if step < 5 else 0
        if step >= 3:
            expected[13] = FRAME_SP + 0x18
        if step >= 4:
            expected[4:7] = [0x45BAC, 1, 0x580002A4]
            expected[13] = FRAME_SP + 0x28
        if step >= 6:
            expected[0] = 1
        flags = 0x60000033 if step == 7 else 0x33 if step == 6 else 0x20000033
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp))
               and pc == PATH[step] and self._regs(15) == pc
               and tuple(self._regs(n) for n in range(15)) == tuple(expected)
               and (r0, r1, r2, sp, cpsr) == (expected[0], expected[1], expected[2], expected[13], flags),
               'unknown reserved bits escaped the known branch/register/flags clobber path')
        self._code()
        self._context()
        _guard(self._ordinary(FRAME_SP, 0x48) == self._frame and self._metadata() == self._parents,
               'native frame or pending-output provenance changed before the clobber gate')
        if step == len(PATH) - 1:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def observe_guest_write(self, address, size, value, *, pc):
        if self.sequence_pending:
            _guard(False, 'the supported known-nonzero path performs no guest store')

    def write_override(self, address, width, value, *, pc, sp=None):
        if self.sequence_pending:
            _guard(False, 'the supported known-nonzero path performs no MMIO store')
        return False

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: known-nonzero authored AAPDN controls with opaque reserved bits',
            address=ADDRESS, read_pc=READ_PC, clobber_gate=PATH[-1],
            issued=self._issued, sequence_pending=self.sequence_pending, completed=self._completed,
            known_mask=KNOWN_MASK if self._issued else 0,
            unknown_mask=UNKNOWN_MASK if self._issued else 0xFFFF,
            representative=REPRESENTATIVE if self._issued else None,
            branch='nonzero for every reserved-bit combination while actual R/W low5 remain1F',
            persistent_unknown_ram='none; the read register and NZCV are overwritten before branch',
            physical_power_stabilization_full_word_readback='UNKNOWN; no result or ready value supplied',
            later_reads_zero_requests_audio20_and_new_hardware_inputs='unsupported; diagnostic')
