"""One native FF output after the second-keytone zero; no power readback."""
import copy
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import PORT, STORE_PC, FRAME_SP, CODE_WINDOWS
from .analog_second_keytone_queued_zero import _digest, _matches, _sha
from .virtual_second_keytone_start import INITIAL_PHASE
from . import third_tone_native_request as native_request


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second-keytone queued-FF request: ' + detail)


class AnalogSecondKeytoneQueuedFFRequest:
    def __init__(self, firmware_data, *, memory_read, registers, analog_power_snapshot,
                 keytone_snapshot, second_low2_snapshot, second_wt_snapshot,
                 third_vbi_snapshot, third_fir_snapshot, third_med_snapshot,
                 third_operation_snapshot, afe_start_snapshot, zero_snapshot,
                 known_gain_word, record_queued_ff, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Second-keytone queued-FF enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Second-keytone queued FF requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Second-keytone queued-FF unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, analog_power_snapshot, keytone_snapshot,
                second_low2_snapshot, second_wt_snapshot, third_vbi_snapshot, third_fir_snapshot,
                third_med_snapshot, third_operation_snapshot, afe_start_snapshot, zero_snapshot,
                known_gain_word, record_queued_ff)):
            raise ValueError('Second-keytone queued FF requires actual histories, gain and publication callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._analog, self._keytone, self._low2, self._wt = (
            analog_power_snapshot, keytone_snapshot, second_low2_snapshot, second_wt_snapshot)
        self._vbi, self._fir, self._med, self._operation, self._afe = (
            third_vbi_snapshot, third_fir_snapshot, third_med_snapshot, third_operation_snapshot, afe_start_snapshot)
        self._zero, self._gain, self._record, self._request = zero_snapshot, known_gain_word, record_queued_ff, None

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
        expected = {0: 0xFF, 1: PORT, 2: 0, 3: FRAME_SP, 4: 0x45B24, 5: 0x45B64,
                    6: 0, 7: 0, 13: FRAME_SP, 14: 0x080D9785, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(type(self._regs(n)) is int and self._regs(n) == v
            for n, v in expected.items()), 'native FF address/value, dequeue operands or caller changed')
        _guard(self._ordinary(0x45B74, 8) == bytes(8)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *(
                (5, 5, PORT, 0xFF, PORT, 0, PORT, 0xFF, PORT, 0) if initial_order else
                (4, 4, PORT, 0xFF, PORT, 0xFF, PORT, 0, PORT, 0xFF)))
            and self._ordinary(0x45BAC, 56) == struct.pack('<14I',
                0x10, 0, 5, 5, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
            'actual FF/FF/zero/FF queue4/4, flags or AM5/5 state changed')
        _guard(self._ordinary(FRAME_SP + 0x10, 24) == struct.pack('<6I',
                PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP + 0x44) == 0x40003255,
            'native copied FF item/helper/manager frame changed')
        for address, size in (*CODE_WINDOWS, (0x081840B6, 0x132), (0x081AD108, 0x10)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native FF producer/gain/consumer or caller code changed')
        gain = self._gain()
        _guard(type(gain) is int and gain == 0x44, 'the actual authored analog gain44 changed')
        analog, keytone, low2, wt, vbi, fir, med, operation, afe, zero = (
            self._analog(), keytone, self._low2(), self._wt(), self._vbi(),
            self._fir(), self._med(), self._operation(), self._afe(), self._zero())
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        analog_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0, documented_rw_control_mask=0x1F,
                mcu_second_shutdown_low2_clears=1, mcu_second_keytone_zero_requests=1)
        if not initial_order:
            analog_expected['mcu_pending_ff_restart_requests'] = 1
        _guard(_matches(analog, common | analog_expected)
            and _matches(zero, common | dict(mcu_zero_requests=1, pending_power_request=True,
                representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
            and _matches(analog.get('partial_control_word'), dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
            and not any(k in analog for k in ('mcu_second_keytone_ff_requests', 'captured_second_keytone_ff')),
            'actual complete zero output/current low5 knowledge is missing or changed')
        request, sleep, zero_request = keytone.get('request'), keytone.get('native_sleep_call'), zero.get('captured_request')
        _guard(_matches(keytone, common | dict(issued_idle_inputs=1, issued_start_replies=0,
                issued_test_inputs=1, recorded_native_requests=1, initial_authored_polls=1))
            and keytone.get('invalidating_native_write') is None and keytone.get('native_sleep_return') is None
            and keytone.get('start_reply') is None
            and _matches(request, dict(source='continuously-observed-second-keytone-store',
                address=0x5800041C, width=2, value=1, pc=0x08188108))
            and _matches(sleep, dict(pc=0x08188136))
            and _matches(zero_request, dict(address=PORT, width=2, value=0, pc=STORE_PC))
            and _matches(analog.get('captured_second_keytone_zero'), dict(address=PORT, width=2, value=0, pc=STORE_PC)),
            'this exact continuously observed second-keytone request/wait/zero must remain pending')
        proof = zero_request.get('proof')
        _guard(isinstance(proof, dict) and proof.get('keytone_request_sha256') == _digest(request)
            and proof.get('keytone_sleep_call_sha256') == _digest(sleep)
            and type(request.get('write_ordinal')) is int
            and proof.get('keytone_request_write_ordinal') == request['write_ordinal']
            and all(_sha(proof.get(k)) for k in ('keytone_request_sha256', 'keytone_sleep_call_sha256',
                'source_analog_history_sha256', 'predecessor_history_sha256')),
            'the preceding zero proof belongs to another native request/wait or lacks captured provenance')
        # Compare the actual zero's immutable proof with its current predecessors.
        # No owner history is edited, reset, accepted or reconstructed here.
        _guard(type(keytone.get('observed_absolute_writes')) is int
            and keytone['observed_absolute_writes'] >= request['write_ordinal'],
            'the continuously observed native write cursor regressed before this FF')
        # The zero guard required its live cursor to equal this actual request
        # ordinal. Later unrelated accepted writes remain in the live owner.
        zero_keytone = dict(keytone, observed_absolute_writes=request['write_ordinal'])
        parents = (keytone, low2, wt, vbi, fir, med, operation, afe)
        _guard(_digest((zero_keytone, *parents[1:])) == proof['predecessor_history_sha256'],
               'the previously proved zero predecessors changed before this FF')
        source_analog = copy.deepcopy(analog)
        source_analog.pop('mcu_second_keytone_zero_requests')
        source_analog.pop('captured_second_keytone_zero')
        source_analog.update(authored_configuration_word=0x1C,
            partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(_digest(source_analog) == proof['source_analog_history_sha256'],
               'FF/FF/second1C history differs from the actual zero publication source')
        if initial_order:
            _, descriptor = native_request.from_fir(self, wt, fir)
            _guard(descriptor is not None, 'the original-cleanup FF lacks its sealed native source')
            native_request.validate_cleanup(descriptor, source_analog, low2, wt, afe)
            for state in (keytone, med, operation, vbi):
                candidate = state.get('initial_followup_request') if isinstance(state, dict) else None
                _guard(_digest(candidate) == _digest(descriptor),
                    'the same actual request must remain bound through zero and FF')
                native_request.validate(self, candidate, wt)
            candidate = vbi.get('captured_request', {}).get('proof', {}).get('initial_followup_request')
            _guard(_digest(candidate) == _digest(descriptor), 'the real838 lost its owned original-cleanup request')
            native_request.validate(self, candidate, wt)
        _guard(self._u32(0x40006594) == 0x29798 and self._ordinary(0x280AC + 0x18, 1) == b'\x02'
            and self._u32(0x280AC + 0x74) == 1 and self._u32(0x280AC + 0x7C) == 2
            and self._u32(0x280AC + 0x80) == 0x280AC and self._u32(0x280AC + 0x84) == 0x2F5DC
            and type(sleep.get('kernel_clock')) is int
            and self._u32(0x40005ED8) == (sleep['kernel_clock'] + 1) & 0xFFFFFFFF,
            'actual other task/MED timer or first subsequent native kernel epoch changed')
        return dict(keytone_request_sha256=_digest(request), keytone_sleep_call_sha256=_digest(sleep),
            keytone_request_write_ordinal=request['write_ordinal'], zero_request_sha256=_digest(zero_request),
            keytone_observed_write_count=keytone['observed_absolute_writes'],
            source_analog_zero_history_sha256=_digest(analog), known_gain_word=gain,
            predecessor_history_sha256=_digest((zero, *parents)))

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the FF is already captured; later requests remain unsupported')
            return False
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        zero = self._zero()
        if not _matches(zero, dict(mcu_zero_requests=1)):
            return False
        _guard(all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (PORT, 2, 0xFF, STORE_PC), 'only this exact native H16 FF store is captured')
        proof, before = self._proof(sp), copy.deepcopy(self._analog())
        self._record(value=0xFF, pc=STORE_PC)
        expected = before | dict(authored_configuration_word=0xFF, mcu_second_keytone_ff_requests=1,
            captured_second_keytone_ff=dict(address=PORT, width=2, value=0xFF, pc=STORE_PC),
            partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(self._analog() == expected and _digest(self._analog()) == _digest(expected),
               'FF publication changed old records or promoted unknown physical readback')
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'full-word readFF and physical power completion remain UNKNOWN')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED queued MCU FF after second-keytone zero; physical power UNKNOWN',
            mcu_ff_requests=int(self._request is not None), pending_power_request=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            authored_bus_word=0xFF if self._request else None,
            representative=0x1F if self._request else None, known_mask=0x1F if self._request else 0,
            unknown_mask=0xFFE0 if self._request else 0xFFFF,
            request_scope='one FF/FF/second1C/zero/FF output; earlier records and inputs stay spent',
            physical_readback_power_stabilization_samples_irqs='UNKNOWN; no input, readback, completion or IRQ supplied',
            future_reads_requests_and_reconfiguration='unsupported; diagnostic')

    def trace_snapshot(self):
        return self.snapshot()
