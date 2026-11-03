"""Second queued FF output in the native before-cleanup audio ordering.

Preserve the first FF and the absence of partial1C/zero history. This captures
one MCU request only; low5 control fields are known, upper11 readback is not.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import PORT, STORE_PC, FRAME_SP, CODE_WINDOWS


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 pendingFF restart output: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class AnalogPendingFFRestartRequest:
    def __init__(self, firmware_data, *, memory_read, registers, analog_power_snapshot,
                 keytone_snapshot, afe_start_snapshot, operation_snapshot,
                 second_vbi_snapshot, known_gain_word, record_pending_ff_restart, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('PendingFF restart enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('PendingFF restart requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('PendingFF restart unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, analog_power_snapshot,
                keytone_snapshot, afe_start_snapshot, operation_snapshot, second_vbi_snapshot,
                known_gain_word, record_pending_ff_restart)):
            raise ValueError('PendingFF restart requires actual native/output/gain/publication callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._analog, self._keytone, self._afe = analog_power_snapshot, keytone_snapshot, afe_start_snapshot
        self._operation, self._vbi, self._gain = operation_snapshot, second_vbi_snapshot, known_gain_word
        self._record = record_pending_ff_restart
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
        expected = {0: 0xFF, 1: PORT, 2: 0, 3: FRAME_SP, 4: 0x45B24, 5: 0x45B64,
                    6: 0, 7: 0, 13: FRAME_SP, 14: 0x080D9785, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(type(self._regs(n)) is int and self._regs(n) == v
                for n, v in expected.items()), 'actual secondFF queue operands or native caller changed')
        _guard(self._ordinary(0x45B74, 8) == bytes(8)
               and self._ordinary(0x45B7C, 32) == struct.pack('<8I', 2, 2, PORT, 0xFF, PORT, 0xFF, 0, 0)
               and self._ordinary(0x45BAC, 40) == struct.pack('<10I',
                   0x10, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
               'the exact2/2 FF/FF queue, empty third slot, flags or consumed AM packets changed')
        _guard(self._ordinary(FRAME_SP + 0x10, 24) == struct.pack('<6I',
                   PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785)
               and self._u32(FRAME_SP + 0x44) == 0x40003255,
               'the actual dequeued secondFF local pair or copied-manager frame changed')
        for address, size in (*CODE_WINDOWS, (0x081840B6, 0x132), (0x081AD0F8, 0x38)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native FF producer, dequeue, gain helper or audio caller changed')
        gain = self._gain()
        _guard(type(gain) is int and gain == 0x44,
               'the actual retained MCU gain44 configuration is missing or changed')
        analog, keytone, afe, operation, vbi = self._analog(), self._keytone(), self._afe(), self._operation(), self._vbi()
        for state, expected_state, name in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                          authored_configuration_word=0xFF, documented_rw_control_mask=0x1F), 'unchanged originalFF'),
            (keytone, dict(issued_idle_inputs=1, issued_start_replies=0, issued_test_inputs=1,
                          recorded_native_requests=1, initial_authored_polls=1), 'pending keytone wait'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'pending original AFE'),
            (operation, dict(completed=True, issued=True, known_mask=1, unknown_mask=0xFFFE), 'completed OP echo'),
            (vbi, dict(mcu_notification_requests=1, pending_notification=True), 'second838')):
            _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected_state.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        _guard(analog.get('captured_request') == dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
               and all(type(analog['captured_request'].get(k)) is int for k in ('address', 'width', 'value', 'pc'))
               and not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                   'partial_control_word', 'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                   'mcu_third_queued_ff_requests', 'captured_third_queued_ff',
                   'mcu_pending_ff_restart_requests', 'captured_pending_ff_restart')),
               'pendingFF restart cannot invent or reuse partial1C/zero/thirdFF/restart history')
        key = 'pending_analog_ff_before_cleanup'
        phase = keytone.get(key)
        phase_expected = dict(phase='pending-firstFF-before-native-idle-refresh', flags_address=0x45B74,
            flags_hex='0001000101000000', register_queue_address=0x45B7C,
            register_queue_words=[1, 1, PORT, 0xFF, 0, 0], authored_bus_word=0xFF,
            documented_rw_control_mask=0x1F, unknown_mask=0xFFE0,
            original_analog_snapshot_sha256=_digest(analog))
        vbi_request = vbi.get('captured_request')
        vbi_proof = vbi_request.get('proof') if isinstance(vbi_request, dict) else None
        _guard(isinstance(phase, dict)
               and all(type(phase.get(k)) is type(v) and phase[k] == v for k, v in phase_expected.items())
               and all(type(word) is int for word in phase['register_queue_words'])
               and isinstance(phase.get('unissued_low2_snapshot_sha256'), str)
               and len(phase['unissued_low2_snapshot_sha256']) == 64
               and all(c in '0123456789abcdef' for c in phase['unissued_low2_snapshot_sha256'])
               and set(phase) == set(phase_expected) | {'unissued_low2_snapshot_sha256'}
               and all(state.get(key) == phase and _digest(state.get(key)) == _digest(phase) for state in (operation, vbi))
               and isinstance(vbi_proof, dict) and vbi_proof.get(key) == phase
               and _digest(vbi_proof.get(key)) == _digest(phase),
               'actual pendingFF phase is mixed or no longer bound to the original analog output')
        request, sleep = keytone.get('request'), keytone.get('native_sleep_call')
        _guard(keytone.get('invalidating_native_write') is None and keytone.get('native_sleep_return') is None
               and keytone.get('start_reply') is None and isinstance(request, dict) and isinstance(sleep, dict)
               and request.get('source') == 'continuously-observed-new-native-store'
               and all(type(request.get(k)) is int and request[k] == v for k, v in
                   dict(address=0x5800041C, width=2, value=1, pc=0x08188108).items())
               and type(request.get('write_ordinal')) is int and request['write_ordinal'] >= 1
               and sleep.get('pc') == 0x08188136 and sleep.get('frame_sha256') == request.get('frame_sha256')
               and isinstance(sleep.get('registers'), (tuple, list)) and len(sleep['registers']) == 15
               and all(type(sleep['registers'][n]) is int and sleep['registers'][n] == value for n, value in
                   ((0, 2), (5, 0), (13, 0x27FA4))),
               'the actual new native request/Sleep2 must remain pending with reply2 unused')
        kernel = self._u32(0x40005ED8)
        _guard(self._u32(0x40006594) == 0x29798 and self._ordinary(0x280AC + 0x18, 1) == b'\x02'
               and self._u32(0x280AC + 0x74) == 1 and self._u32(0x280AC + 0x7C) == 2
               and self._u32(0x280AC + 0x80) == 0x280AC and self._u32(0x280AC + 0x84) == 0x2F8A4
               and type(sleep.get('kernel_clock')) is int and kernel == (sleep['kernel_clock'] + 1) & 0xFFFFFFFF,
               'the actual interrupted task/MED timer/first subsequent kernel epoch changed')
        return dict(keytone_request_sha256=_digest(request), keytone_sleep_call_sha256=_digest(sleep),
            pending_analog_ff_before_cleanup=copy.deepcopy(phase), original_analog_history_sha256=_digest(analog),
            known_gain_word=gain, kernel_clock=kernel,
            predecessor_history_sha256=_digest((keytone, afe, operation, vbi)))

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the pendingFF restart output is captured; later requests remain unsupported')
            return False
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        keytone = self._keytone()
        if not (isinstance(keytone, dict) and keytone.get('native_sleep_call') is not None
                and isinstance(keytone.get('pending_analog_ff_before_cleanup'), dict)):
            return False  # Original startup and the prior cleanup ordering keep their owners.
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (PORT, 2, 0xFF, STORE_PC),
               'only this exact second dequeued native H16 FF output is captured')
        proof, before = self._proof(sp), copy.deepcopy(self._analog())
        self._record(value=0xFF, pc=STORE_PC)
        expected = copy.deepcopy(before)
        expected.update(mcu_pending_ff_restart_requests=1,
            captured_pending_ff_restart=dict(address=PORT, width=2, value=0xFF, pc=STORE_PC),
            partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(self._analog() == expected, 'restart publication changed firstFF history or promoted reserved readback')
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'reserved upper11 and full-word physical readback remain UNKNOWN after secondFF')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED second queued MCU FF in pending-before-cleanup ordering; physical operation UNKNOWN',
            mcu_restart_ff_requests=int(self._request is not None), pending_power_request=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            authored_bus_word=0xFF if self._request else None,
            representative=0x1F if self._request else None, known_mask=0x1F if self._request else 0,
            unknown_mask=0xFFE0 if self._request else 0xFFFF,
            physical_readback_power_samples_irqs='UNKNOWN; no readback, result, IRQ or new input supplied',
            further_requests_and_reconfiguration='unsupported; diagnostic')

    def trace_snapshot(self):
        return self.snapshot()
