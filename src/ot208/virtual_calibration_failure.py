"""Opt-in virtual measurement fault for the initial native calibration request.

The user approved these explicitly virtual failure inputs for unlocked bring-up.
Values are not hardware error codes, physical samples, or a recovered
absent-radio response. Strict profiles never enable them.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_bfe_backup import CALLER, CALLER_SOURCE, CALLER_SIZE, SAVED_RETURN, OUTER_RETURN


READS = ((0x500000B0, 0x080EB408, 0x7FFF),
         (0x500000B6, 0x080EB410, 0),
         (0x500000B8, 0x080EB414, 0))
FUNCTION, FUNCTION_SIZE = 0x080EB304, 0x788


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual calibration fault: ' + detail)


class VirtualCalibrationFailureInputs:
    def __init__(self, firmware_data, *, memory_read, registers, request_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual calibration fault enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual calibration fault requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Virtual calibration fault unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, request_snapshot)):
            raise ValueError('Virtual calibration fault requires ordinary memory, registers and request metadata')
        self.enabled, self._read, self._regs, self._request = enabled, memory_read, registers, request_snapshot
        self._next = 0
        self._frame_sp = None

    @property
    def sequence_pending(self):
        return False  # These would be explicitly virtual known inputs, not opaque representatives.

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x70 <= 0x4000A000,
               'native state1 frame is outside bounded SRAM')
        _guard(self._frame_sp is None or sp == self._frame_sp, 'consumer frame changed between test words')
        expected_regs = {0: 0x500000A0, 4: 0x459EC, 5: 0x080EB305, 13: sp}
        if self._next:
            expected_regs[1] = 0x459B8
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in expected_regs.items()),
               'native consumer registers changed')
        state = self._request()
        _guard(isinstance(state, dict) and type(state.get('requests')) is int and state['requests'] == 1
               and state.get('firmware_sha256') == UNLOCKED_SHA256
               and state.get('sequence_pending') is False, 'exact native command7 capture is required')
        request = state.get('request')
        _guard(isinstance(request, dict) and all(type(request.get(k)) is int and request[k] == v
            for k, v in dict(command=7, address=0x5000008A, width=2, pc=0x080EBC20,
                             state=0, external_table=0x08236D54).items()),
            'request is not the initial native command7')
        offset = FUNCTION - 0x08000000
        _guard(self._ordinary(FUNCTION, FUNCTION_SIZE) == self._image[offset:offset + FUNCTION_SIZE],
               'native consumer/failure branch code changed')
        offset = CALLER_SOURCE - 0x08000000
        _guard(self._ordinary(CALLER, CALLER_SIZE) == self._image[offset:offset + CALLER_SIZE],
               'copied native callback dispatcher changed')
        _guard(int.from_bytes(self._ordinary(sp + 0x44, 4), 'little') == SAVED_RETURN
               and int.from_bytes(self._ordinary(sp + 0x6C, 4), 'little') == OUTER_RETURN,
               'native callback frame changed')
        _guard(self._ordinary(0x459EC, 2) == b'\x01\0', 'only the exact native state1 consumer is supported')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address not in {read[0] for read in READS}:
            return None
        request = self._request()
        if (self._next == 0 and isinstance(request, dict)
                and type(request.get('requests')) is int and request['requests'] == 0):
            return None  # Bootstrap values remain owned by their original provenance.
        _guard(self._next < len(READS), 'the single test input sequence was already consumed')
        expected_address, expected_pc, value = READS[self._next]
        _guard(type(address) is int and address == expected_address and type(width) is int and width == 2
               and type(pc) is int and pc == expected_pc, 'test words require the exact ordered native halfword reads')
        self._context(sp)
        self._frame_sp = sp
        self._next += 1
        return value

    def write_override(self, address, width, value, *, pc, sp=None):
        return False

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: explicit virtual calibration-failure inputs', enabled=self.enabled,
                    firmware_sha256=UNLOCKED_SHA256,
                    selection='requires explicit calibration_policy=virtual-failure; default strict',
                    classification='virtual test inputs, not physical measurements or documented error codes',
                    values=[dict(address=a, pc=pc, value=value) for a, pc, value in READS],
                    issued_test_words=self._next, frame_sp=self._frame_sp, sequence_pending=False,
                    adc_dsp_and_radio_state='UNKNOWN; no real producer or absent-radio response established',
                    expected_native_branch='signed B0 >1280 selects restore then state12',
                    cleanup_and_gui_progress='not supplied; live restore and later dependencies remain guarded')
