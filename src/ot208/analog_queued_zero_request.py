"""One native second queued analog-zero output during the genuine keytone wait.

Low5 R/W control requests become0. Upper11 readback and physical power remain
unknown; firstFF/partial1C histories survive. No full read0 or input is supplied.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import PORT, STORE_PC, FRAME_SP, CODE_WINDOWS


MED_TCB, KERNEL_CLOCK = 0x280AC, 0x40005ED8


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second queued analog-zero request: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class AnalogQueuedZeroRequest:
    def __init__(self, firmware_data, *, memory_read, registers, analog_power_snapshot,
                 keytone_snapshot, afe_start_snapshot, operation_snapshot,
                 second_vbi_snapshot, record_queued_zero, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Queued analog-zero capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Queued analog zero requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Queued analog-zero unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, analog_power_snapshot, keytone_snapshot,
                afe_start_snapshot, operation_snapshot, second_vbi_snapshot, record_queued_zero)):
            raise ValueError('Queued analog zero requires actual memory, pending parents and authoritative publication')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._analog, self._keytone, self._afe = analog_power_snapshot, keytone_snapshot, afe_start_snapshot
        self._operation, self._vbi, self._record = operation_snapshot, second_vbi_snapshot, record_queued_zero
        self._request = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'native proof is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _proof(self, sp):
        expected = {0: 0, 1: PORT, 2: 0, 3: FRAME_SP, 4: 0x45B24, 5: 0x45B64,
                    6: 0, 7: 0, 13: FRAME_SP, 14: 0x080D9785, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(type(self._regs(n)) is int and self._regs(n) == v
               for n, v in expected.items()), 'native second queued address/value or caller operands changed')
        _guard(self._ordinary(0x45B74, 8) == b'\0\x01\0\0\0\0\0\0'
               and self._ordinary(0x45B7C, 24) == struct.pack('<6I', 2, 2, PORT, 0xFF, PORT, 0)
               and self._ordinary(0x45BAC, 40) == struct.pack('<10I',
                   0x10, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
               'actual dequeued zero, unchanged payload slots, flags or AM3/3 state changed')
        _guard(self._ordinary(FRAME_SP + 0x10, 24) == struct.pack('<6I',
                   PORT, 0, 0x45BAC, 1, 0x580002A4, 0x080D9785)
               and self._u32(FRAME_SP + 0x44) == 0x40003255,
               'native copied zero item/helper/manager frame changed')
        for address, size in (*CODE_WINDOWS, (0x080E94C8, 0x30)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native dequeue/write/flag producer/caller code changed')
        analog, keytone, afe, operation, vbi = self._analog(), self._keytone(), self._afe(), self._operation(), self._vbi()
        for state, expected_state, name in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True, authored_configuration_word=0x1C,
                          documented_rw_control_mask=0x1F, mcu_partial_low2_clears=1), 'original analog1C'),
            (keytone, dict(issued_idle_inputs=1, issued_start_replies=0, issued_test_inputs=1,
                          recorded_native_requests=1, initial_authored_polls=1), 'currently waiting keytone'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'pending original AFE'),
            (operation, dict(completed=True, issued=True, known_mask=1, unknown_mask=0xFFFE), 'partial operation echo'),
            (vbi, dict(mcu_notification_requests=1, pending_notification=True), 'second pending838')):
            _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected_state.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        _guard(analog.get('captured_request') == dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
               and analog.get('captured_partial_low2_clear') == dict(address=PORT, width=2, value=0x1C,
                   pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
               and analog.get('partial_control_word') == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
               and 'captured_second_queued_zero' not in analog,
               'the intact firstFF/partial1C histories are required before the second zero')
        request, sleep = keytone.get('request'), keytone.get('native_sleep_call')
        _guard(keytone.get('invalidating_native_write') is None and keytone.get('native_sleep_return') is None
               and keytone.get('start_reply') is None and isinstance(request, dict) and isinstance(sleep, dict)
               and request.get('source') == 'continuously-observed-new-native-store'
               and all(type(request.get(k)) is int and request[k] == v for k, v in
                   dict(address=0x5800041C, width=2, value=1, pc=0x08188108).items())
               and type(request.get('write_ordinal')) is int and request['write_ordinal'] >= 1
               and sleep.get('pc') == 0x08188136 and sleep.get('frame_sha256') == request.get('frame_sha256')
               and isinstance(sleep.get('registers'), (tuple, list)) and len(sleep['registers']) == 15
               and sleep['registers'][0] == 2 and sleep['registers'][5] == 0 and sleep['registers'][13] == 0x27FA4,
               'the exact actual new request and observed Sleep2 call must still be pending')
        _guard(self._u32(0x40006594) == 0x29798 and self._ordinary(MED_TCB + 0x18, 1) == b'\x02'
               and self._u32(MED_TCB + 0x74) == 1 and self._u32(MED_TCB + 0x7C) == 2
               and self._u32(MED_TCB + 0x80) == MED_TCB and self._u32(MED_TCB + 0x84) == 0x2F8A4
               and type(sleep.get('kernel_clock')) is int and self._u32(KERNEL_CLOCK) == sleep['kernel_clock'],
               'the actual native MED Sleep2 timer/current other task changed before this zero output')
        return dict(keytone_request_sha256=_digest(request), keytone_sleep_call_sha256=_digest(sleep),
                    keytone_request_write_ordinal=request['write_ordinal'],
                    original_analog_history_sha256=_digest(analog),
                    predecessor_history_sha256=_digest((keytone, afe, operation, vbi)))

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the second queued zero is captured; future overwrites remain unsupported')
            return False
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        keytone = self._keytone()
        if not (isinstance(keytone, dict) and keytone.get('native_sleep_call') is not None):
            return False  # Earlier firstFF/copy phases retain their actual owner.
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (PORT, 2, 0, STORE_PC),
               'only this exact second dequeued native H16 zero output is captured')
        proof = self._proof(sp)
        before = copy.deepcopy(self._analog())
        self._record(value=0, pc=STORE_PC)
        expected = copy.deepcopy(before)
        expected.update(authored_configuration_word=0,
            partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0),
            mcu_second_queued_zero_requests=1, captured_second_queued_zero=dict(address=PORT, width=2, value=0, pc=STORE_PC))
        _guard(self._analog() == expected, 'zero publication changed old histories or promoted reserved readback')
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'full-word readzero and physical power-down remain UNKNOWN after the queued request')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED second queued MCU zero power-control request; physical power UNKNOWN',
            mcu_zero_requests=int(self._request is not None), pending_power_request=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            representative=0 if self._request else None, known_mask=0x1F if self._request else 0,
            unknown_mask=0xFFE0 if self._request else 0xFFFF,
            physical_readback_power_stabilization_samples_irqs='UNKNOWN; no result, readzero, IRQ or input supplied',
            future_reads_requests_and_reconfiguration='unsupported; diagnostic')

    def trace_snapshot(self):
        return self.snapshot()
