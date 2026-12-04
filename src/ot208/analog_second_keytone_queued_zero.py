"""One MCU queued-zero output during the continuously observed second-tone wait.

This appends the real output to FF/FF/second1C history. The low5 controls become
zero; upper11 readback, physical power and playback completion remain unknown.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import PORT, STORE_PC, FRAME_SP, CODE_WINDOWS, queued_med_sleep_is_current
from .virtual_second_keytone_start import PHASE, INITIAL_PHASE
from . import third_tone_native_request as native_request
from .virtual_keytone_start import ADDRESS, REQUEST_PC, SLEEP_CALL, SETUP_WRITES
from .dsp_upsample_fir_copy import SOURCE, DESTINATION, STORE_PC as FIR_STORE_PC
from .vbi_pending_audio_notification import IDLE_ROW, PREFIX_OUTPUTS


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second-keytone queued-zero request: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class AnalogSecondKeytoneQueuedZeroRequest:
    def __init__(self, firmware_data, *, memory_read, registers, analog_power_snapshot,
                 keytone_snapshot, second_low2_snapshot, second_wt_snapshot,
                 third_vbi_snapshot, third_fir_snapshot, third_med_snapshot,
                 third_operation_snapshot, afe_start_snapshot, record_queued_zero, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Second-keytone queued-zero enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Second-keytone queued zero requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Second-keytone queued-zero unlocked image identity mismatch')
        callbacks = (memory_read, registers, analog_power_snapshot, keytone_snapshot,
            second_low2_snapshot, second_wt_snapshot, third_vbi_snapshot, third_fir_snapshot,
            third_med_snapshot, third_operation_snapshot, afe_start_snapshot, record_queued_zero)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Second-keytone queued zero requires actual native histories and publication callback')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._analog, self._keytone, self._low2, self._wt = (
            analog_power_snapshot, keytone_snapshot, second_low2_snapshot, second_wt_snapshot)
        self._vbi, self._fir, self._med, self._operation, self._afe = (
            third_vbi_snapshot, third_fir_snapshot, third_med_snapshot, third_operation_snapshot, afe_start_snapshot)
        self._record, self._request = record_queued_zero, None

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
        keytone = self._keytone()
        initial_order = isinstance(keytone, dict) and keytone.get('phase') == INITIAL_PHASE
        phase = INITIAL_PHASE if initial_order else PHASE
        expected = {0: 0, 1: PORT, 2: 0, 3: FRAME_SP, 4: 0x45B24, 5: 0x45B64,
                    6: 0, 7: 0, 13: FRAME_SP, 14: 0x080D9785, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(type(self._regs(n)) is int and self._regs(n) == v
            for n, v in expected.items()), 'native zero address/value, dequeue operands or caller changed')
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *(
                (4, 4, PORT, 0xFF, PORT, 0, PORT, 0xFF, PORT, 0) if initial_order else
                (3, 3, PORT, 0xFF, PORT, 0xFF, PORT, 0, 0, 0)))
            and self._ordinary(0x45BAC, 56) == struct.pack('<14I',
                0x10, 0, 5, 5, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
            'actual FF/FF/dequeued-zero3/3, flags or AM5/5 state changed')
        _guard(self._ordinary(FRAME_SP + 0x10, 24) == struct.pack('<6I',
                PORT, 0, 0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP + 0x44) == 0x40003255,
            'native copied zero item/helper/manager frame changed')
        for address, size in (*CODE_WINDOWS, (0x080E94C8, 0x30), (0x081880E6, 0x56), (0x08101B04, 0x28)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native dequeue/write/wait/flag producer or caller code changed')
        analog, keytone, low2, wt, vbi, fir, med, operation, afe = (
            self._analog(), keytone, self._low2(), self._wt(), self._vbi(),
            self._fir(), self._med(), self._operation(), self._afe())
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        analog_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0x1C, documented_rw_control_mask=0x1F,
                mcu_second_shutdown_low2_clears=1)
        if not initial_order:
            analog_expected['mcu_pending_ff_restart_requests'] = 1
        for state, values, name in (
            (analog, analog_expected, 'original analog/second1C'),
            (keytone, dict(issued_idle_inputs=1, issued_start_replies=0, issued_test_inputs=1,
                recorded_native_requests=1, initial_authored_polls=1, phase=phase), 'actual second-tone wait'),
            (low2, dict(issued=True, completed=True, board_store_validated=True, global_store_observed=True,
                known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'completed second low2'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True), 'spent second stop'),
            (vbi, dict(mcu_notification_requests=1, pending_notification=True, phase=phase), 'pending third838'),
            (fir, dict(captured_halfwords=16, mcu_copy_stores_complete=True,
                source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=FIR_STORE_PC, phase=phase), 'third FIR'),
            (med, dict(completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
                shared_configuration_word=0x900, shared_pending_operation_word=1, phase=phase), 'third MED'),
            (operation, dict(issued=True, completed=True, known_mask=1, unknown_mask=0xFFFE,
                representative=1, operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True,
                configuration_global_store_observed=True, phase=phase), 'third operation echo'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE')):
            _guard(_matches(state, common | values), 'actual ' + name + ' predecessor is absent or changed')
        ff = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        if initial_order:
            _, descriptor = native_request.from_fir(self, wt, fir)
            _guard(descriptor is not None, 'initial-order zero lacks its actual sealed native request')
            native_request.validate_cleanup(descriptor, analog, low2, wt, afe)
            for state in (keytone, med, operation, vbi):
                candidate = state.get('initial_followup_request')
                _guard(_digest(candidate) == _digest(descriptor),
                    'initial-order wait/programming source descriptors differ')
                native_request.validate(self, candidate, wt)
            candidate = vbi.get('captured_request', {}).get('proof', {}).get('initial_followup_request')
            _guard(_digest(candidate) == _digest(descriptor), 'the actual838 lost its captured native source')
            native_request.validate(self, candidate, wt)
        else:
            _guard(all(_matches(analog.get(k), expected) and set(analog[k]) == set(expected)
                for k, expected in (('captured_request', ff), ('captured_pending_ff_restart', ff),
                                   ('captured_second_shutdown_low2_clear', partial)))
            and _matches(analog.get('partial_control_word'), dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
            and not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero', 'mcu_third_queued_ff_requests',
                'captured_third_queued_ff', 'mcu_second_keytone_zero_requests', 'captured_second_keytone_zero')),
            'retained FF/FF/second1C history or unknown analog/operation lanes changed')
        _guard(_matches(operation.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE)),
            'the completed operation cannot promote unknown upper15 lanes')
        writes = [dict(index=n, address=DESTINATION + 2*n, width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2], 'little'), pc=FIR_STORE_PC)
            for n in range(16)]
        cycle = [dict(direction=d, address=0x80400024, width=2, value=v, pc=p) for d, p, v in
            (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
             ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(fir.get('captured_writes') == writes
            and all(all(type(row.get(k)) is int for k in row) for row in fir['captured_writes'])
            and med.get('captured_accesses') == cycle
            and all(all(type(row.get(k)) is type(v) for k, v in expected.items()) for row, expected in zip(med['captured_accesses'], cycle))
            and all(_sha(state.get('predecessor_history_sha256')) for state in (fir, med, operation)),
            'complete native third FIR/configuration or immutable predecessor proof changed')
        stop_byte = native_request.handle_from_stop(wt) + 1 if initial_order else 0x12749
        _guard(_matches(wt.get('request'), dict(source='continuously-observed-second-native-store',
                address=stop_byte, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and _matches(wt.get('invalidating_stop_write'), dict(address=stop_byte, width=1, value=0, pc=0x080E8F50))
            and _matches(wt.get('captured_pending_vbi839'), dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))
            and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(wt['virtual_inputs'])),
            'distinct second-stop native request or spent seven-input history changed')
        notification = vbi.get('captured_request')
        prefix = notification.get('proof') if isinstance(notification, dict) else None
        source_row = struct.unpack_from('<3H', self._image, IDLE_ROW - 0x08000000)
        expected_prefix = [dict(address=a, width=2, value=source_row[n-5] if v is None else v, pc=p)
            for n, (a, v, p) in enumerate(PREFIX_OUTPUTS)]
        _guard(_matches(notification, dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86))
            and _matches(prefix, dict(retained_mcu_playback_control=3, native_parameter_prefix=expected_prefix))
            and _sha(prefix.get('predecessor_history_sha256'))
            and type(prefix.get('native_prefix_final_write_count')) is int,
            'actual third838 output/prefix provenance changed')
        request, sleep, pre, accepted, commit = (keytone.get(k) for k in
            ('request', 'native_sleep_call', 'native_request_pre', 'accepted_native_store', 'native_request_commit'))
        _guard(keytone.get('invalidating_native_write') is None and keytone.get('native_sleep_return') is None
            and keytone.get('start_reply') is None
            and _matches(request, dict(source='continuously-observed-second-keytone-store',
                address=ADDRESS, width=2, value=1, pc=REQUEST_PC))
            and _matches(pre, dict(pc=REQUEST_PC)) and _matches(commit, dict(pc=0x0818810A))
            and isinstance(accepted, dict) and accepted == request and _digest(accepted) == _digest(request)
            and _matches(sleep, dict(pc=SLEEP_CALL)) and _sha(request.get('frame_sha256'))
            and all(record.get('frame_sha256') == request['frame_sha256'] for record in (pre, sleep, commit))
            and _sha(request.get('predecessor_history_sha256'))
            and pre.get('predecessor_history_sha256') == request['predecessor_history_sha256']
            and type(request.get('write_ordinal')) is int
            and type(keytone.get('observed_absolute_writes')) is int
            and request['write_ordinal'] <= keytone['observed_absolute_writes']
            and _matches(keytone.get('idle_input'), dict(address=ADDRESS, width=2, value=0, pc=0x081880E6))
            and type(keytone['idle_input'].get('write_baseline')) is int
            and request['write_ordinal'] == keytone['idle_input']['write_baseline'] + 1
            and pre.get('write_baseline') == keytone['idle_input']['write_baseline']
            and keytone['idle_input']['write_baseline'] >= prefix['native_prefix_final_write_count'] + len(SETUP_WRITES)
            and _matches(keytone.get('initial_authored_poll'), dict(pc=0x08188112, value=1)),
            'fresh native second-keytone pre/store/commit/authored poll/Sleep2 history is incomplete')
        stages = (keytone['idle_input'], pre, request, commit, keytone['initial_authored_poll'], sleep)
        _guard(all(type(record.get('device_tick')) is int and type(record.get('kernel_clock')) is int for record in stages)
            and [record['device_tick'] for record in stages] == sorted(record['device_tick'] for record in stages)
            and all(record['kernel_clock'] == sleep['kernel_clock'] for record in stages)
            and isinstance(sleep.get('registers'), (tuple, list)) and len(sleep['registers']) == 15
            and all(type(v) is int for v in sleep['registers'])
            and all(sleep['registers'][n] == v for n, v in ((0, 2), (5, 0), (6, 0x08247F90),
                (7, 0), (10, 0x274B0), (11, 0x280A4), (13, 0x27FA4))),
            'actual second-keytone request/wait chronology or native call registers changed')
        _guard(queued_med_sleep_is_current(
            self._ordinary, self._u32, self._image, sleep['kernel_clock'], elapsed=0,
            original_successor=0x2F5DC),
            'actual other task/current kernel or MED Sleep2 timer changed before the queued output')
        return dict(keytone_request_sha256=_digest(request), keytone_sleep_call_sha256=_digest(sleep),
            keytone_request_write_ordinal=request['write_ordinal'],
            keytone_observed_write_count=keytone['observed_absolute_writes'], source_analog_history_sha256=_digest(analog),
            predecessor_history_sha256=_digest((keytone, low2, wt, vbi, fir, med, operation, afe)))

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the queued zero is already captured; later requests remain unsupported')
            return False
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        keytone = self._keytone()
        if not (isinstance(keytone, dict) and keytone.get('native_sleep_call') is not None):
            return False
        _guard(all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (PORT, 2, 0, STORE_PC), 'only the exact native H16 zero store is captured')
        proof, before = self._proof(sp), copy.deepcopy(self._analog())
        self._record(value=0, pc=STORE_PC)
        expected = before | dict(authored_configuration_word=0, mcu_second_keytone_zero_requests=1,
            captured_second_keytone_zero=dict(address=PORT, width=2, value=0, pc=STORE_PC),
            partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(self._analog() == expected and _digest(self._analog()) == _digest(expected),
               'zero publication changed historical records or promoted unknown upper11 readback')
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'full-word readzero and physical power completion remain UNKNOWN')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED queued MCU zero during second-keytone Sleep2; physical power UNKNOWN',
            mcu_zero_requests=int(self._request is not None), pending_power_request=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            representative=0 if self._request else None, known_mask=0x1F if self._request else 0,
            unknown_mask=0xFFE0 if self._request else 0xFFFF,
            request_scope='one FF/FF/second1C/dequeued-zero output; earlier histories and inputs stay spent',
            physical_readback_power_stabilization_samples_irqs='UNKNOWN; no input, readzero, completion or IRQ supplied',
            future_reads_requests_and_reconfiguration='unsupported; diagnostic')

    def trace_snapshot(self):
        return self.snapshot()
