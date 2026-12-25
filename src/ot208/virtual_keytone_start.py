"""PROPOSED, disabled finite idle0/start2 inputs for one native Wood_mid call.

No old input is reused. A new request must be continuously observed after
the selected idle test input, and a native Sleep2 call/return must precede2.
The authoritative MCU word remains3, then its own1; no DSP engine or IRQ runs.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_stop_object import followup_object
from .cold_first_tone_request import from_fir,validate as validate_cold_descriptor,request_matches


ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC = 0x5800041C, 0x081880E6, 0x08188108, 0x08188112
SLEEP_CALL, SLEEP_RETURN = 0x08188136, 0x0818813A
FRAME_SP, MED_TCB, KERNEL_CLOCK = 0x27FA4, 0x280AC, 0x40005ED8
CODE_WINDOWS = ((0x08187EFC, 0x27C), (0x0816CC50, 0x24), (0x081D4458, 0xC),
                (0x081AB5C0, 0x24), (0x08101B04, 0x28))
SAVED_RETURNS = ((0xC, 0x0816CC6D), (0x18, 0x0813D2F9), (0x1C, 0x0813D36D),
                 (0x34, 0x080E8FD5), (0x54, 0x081B6389))
SETUP_WRITES = ((0x5800044A, 0x08188098), (0x58000422, 0x081880A0),
    (0x58000440, 0x081880A6), (0x58000442, 0x081880AC), (0x58000434, 0x081880B0),
    (0x58000436, 0x081880B4), (0x58000438, 0x081880B8), (0x5800043A, 0x081880BC),
    (0x5800043C, 0x081880C2), (0x5800043E, 0x081880C6), (0x58000444, 0x081880D0),
    (0x58000446, 0x081880D4), (0x58000448, 0x081880E0))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 proposed virtual first-keytone start: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class VirtualKeytoneStart:
    hook_pcs = (SLEEP_CALL, SLEEP_RETURN)

    def __init__(self, firmware_data, *, memory_read, registers, authored_word,
                 sherif_snapshot, second_vbi_snapshot, operation_snapshot,
                 med_cycle_snapshot, second_fir_snapshot, afe_start_snapshot,
                 initial_ack_snapshot, wt_stop_snapshot, device_clock,
                 queued_zero_snapshot=None, queued_ff_snapshot=None,
                 pending_ff_restart_snapshot=None, sherif_write_count=None, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual keytone-start enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual keytone start requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual keytone-start unlocked image identity mismatch')
        callbacks = (memory_read, registers, authored_word, sherif_snapshot, second_vbi_snapshot,
            operation_snapshot, med_cycle_snapshot, second_fir_snapshot, afe_start_snapshot,
            initial_ack_snapshot, wt_stop_snapshot, device_clock)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Virtual keytone start requires actual native/output/history/clock callbacks')
        if queued_zero_snapshot is not None and not callable(queued_zero_snapshot):
            raise ValueError('Virtual keytone queued-zero callback must be callable or absent')
        if queued_ff_snapshot is not None and not callable(queued_ff_snapshot):
            raise ValueError('Virtual keytone queued-FF callback must be callable or absent')
        if pending_ff_restart_snapshot is not None and not callable(pending_ff_restart_snapshot):
            raise ValueError('Virtual keytone pendingFF-restart callback must be callable or absent')
        if sherif_write_count is not None and not callable(sherif_write_count):
            raise ValueError('Virtual keytone SHERIF write-count callback must be callable or absent')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._word, self._sherif, self._vbi, self._operation = authored_word, sherif_snapshot, second_vbi_snapshot, operation_snapshot
        self._cycle, self._fir, self._afe = med_cycle_snapshot, second_fir_snapshot, afe_start_snapshot
        self._initial, self._wt, self._clock = initial_ack_snapshot, wt_stop_snapshot, device_clock
        self._idle = self._request = self._initial_poll = self._reply = None
        self._sleep_call = self._sleep_return = self._invalidated = None
        self._observed_total = self._parents = self._frame_hash = None
        self._queued_zero = queued_zero_snapshot
        self._queued_ff = queued_ff_snapshot
        self._pending_ff_restart = pending_ff_restart_snapshot
        self._write_count = sherif_write_count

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

    def _clock_state(self):
        tick = self._clock()
        _guard(type(tick) is int and tick >= 0, 'the real device clock is unavailable')
        return tick, self._u32(KERNEL_CLOCK)

    @staticmethod
    def _chronology(tick, kernel, previous):
        _guard(tick >= previous['device_tick']
               and ((kernel - previous['kernel_clock']) & 0xFFFFFFFF) < 0x80000000,
               'actual device/kernel chronology rolled back across native stages')

    def _ready(self):
        state = self._vbi()
        return isinstance(state, dict) and type(state.get('mcu_notification_requests')) is int and state['mcu_notification_requests'] == 1 and state.get('pending_notification') is True

    def _pending_ff_proof(self, vbi, operation, cycle, fir):
        key = 'pending_analog_ff_before_cleanup'
        states = (vbi, operation, cycle, fir)
        present = [isinstance(state, dict) and key in state for state in states]
        if not any(present):
            return None
        _guard(all(present), 'pendingFF phase must match all four completed native output owners')
        proof = fir[key]
        expected = dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0)
        hashes = ('original_analog_snapshot_sha256', 'unissued_low2_snapshot_sha256')
        notification = vbi.get('captured_request')
        _guard(isinstance(proof, dict)
               and all(type(proof.get(k)) is type(v) and proof[k] == v for k, v in expected.items())
               and all(type(word) is int for word in proof['register_queue_words'])
               and all(isinstance(proof.get(k), str) and len(proof[k]) == 64
                       and all(c in '0123456789abcdef' for c in proof[k]) for k in hashes)
               and set(proof) == set(expected) | set(hashes)
               and all(state[key] == proof and _digest(state[key]) == _digest(proof) for state in states)
               and isinstance(notification, dict) and isinstance(notification.get('proof'), dict)
               and notification['proof'].get(key) == proof
               and _digest(notification['proof'].get(key)) == _digest(proof),
               'pendingFF proof is malformed, mixed or detached from the actual second838 request')
        return copy.deepcopy(proof)

    def _programming_identity(self,vbi,operation,cycle,fir,wt):
        """Reuse the actual first-FIR seal; no new allocation or input credit."""
        handle=followup_object(wt)
        med_request=from_fir(self,wt,fir)
        descriptor=fir.get('cold_first_tone_request')
        notification=vbi.get('captured_request')if isinstance(vbi,dict)else None
        proof=notification.get('proof')if isinstance(notification,dict)else None
        for state in(vbi,operation,cycle):
            candidate=state.get('cold_first_tone_request')if isinstance(state,dict)else None
            _guard(candidate==descriptor and _digest(candidate)==_digest(descriptor),
                'first tone programming actors changed their one sealed native request')
            if candidate is not None:validate_cold_descriptor(self,candidate,wt)
        nested=proof.get('cold_first_tone_request')if isinstance(proof,dict)else None
        _guard(nested==descriptor and _digest(nested)==_digest(descriptor),
            'the actual second838 did not retain the same sealed first-tone request')
        return handle,med_request

    def _predecessors(self, *, after_request=False):
        vbi, operation, cycle, fir, afe, initial, wt = self._vbi(), self._operation(), self._cycle(), self._fir(), self._afe(), self._initial(), self._wt()
        handle,_=self._programming_identity(vbi,operation,cycle,fir,wt)
        pending_ff = self._pending_ff_proof(vbi, operation, cycle, fir)
        for state, expected, name in (
            (vbi, dict(mcu_notification_requests=1, pending_notification=True), 'second838'),
            (operation, dict(completed=True, issued=True, known_mask=1, unknown_mask=0xFFFE), 'partial operation echo'),
            (cycle, dict(completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
                         shared_configuration_word=0x900, shared_pending_operation_word=1), 'second MED configuration'),
            (fir, dict(captured_halfwords=16, mcu_copy_stores_complete=True), 'second FIR'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE'),
            (initial, dict(recorded_native_requests=1, issued_test_inputs=1), 'spent initial reply'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                      event_stage=7, native_state2_observed=True), 'spent first stop')):
            _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                   'actual ' + name + ' history is missing or changed')
        _guard(operation.get('operation_partial_word') == dict(representative=1, known_mask=1, unknown_mask=0xFFFE),
               'operation upper15 must remain unknown')
        notification = vbi.get('captured_request')
        _guard(isinstance(notification, dict) and all(type(notification.get(k)) is int and notification[k] == v for k, v in
            dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86).items())
            and isinstance(notification.get('proof'), dict) and notification['proof'].get('retained_mcu_playback_control') == 3,
            'the current second native838 output is not established')
        expected_invalid = dict(address=ADDRESS, width=2, value=1 if after_request else 3,
                                pc=REQUEST_PC if after_request else 0x080DCCA8)
        _guard(initial.get('invalidating_native_write') == expected_invalid
               and all(type(initial['invalidating_native_write'].get(k)) is int for k in expected_invalid)
               and wt.get('invalidating_stop_write') == dict(address=handle+1, width=1, value=0, pc=0x080E8F50)
               and isinstance(initial.get('request'), dict) and isinstance(initial.get('latest_input'), dict),
               'old inputs were reset/reused or the genuine new control-write transition changed')
        # The old observer legitimately changes only its invalidation metadata
        # on the new write1. Preserve its actual request/input/spent history.
        normalized_initial = dict(initial)
        normalized_initial.pop('invalidating_native_write')
        digest = _digest((vbi, operation, cycle, fir, afe, normalized_initial, wt))
        if self._parents is not None:
            _guard(digest == self._parents, 'keytone predecessor histories changed after the idle input')
            _guard(pending_ff == getattr(self, '_pending_analog_ff', None),
                   'the native analog scheduling phase changed after the idle input')
        return digest

    def configure_queued_zero_snapshot(self, callback):
        """Bind only the passive output proof; never reset input/request history."""
        if not callable(callback) or getattr(self, '_queued_zero', None) is not None or self._reply is not None:
            raise ValueError('Keytone queued-zero callback must be a single actual passive owner binding')
        self._queued_zero = callback

    def configure_queued_ff_snapshot(self, callback):
        """Bind the actual third output without changing input/request history."""
        if not callable(callback) or getattr(self, '_queued_ff', None) is not None or self._reply is not None:
            raise ValueError('Keytone queued-FF callback must be a single actual passive owner binding')
        self._queued_ff = callback

    def configure_pending_ff_restart_snapshot(self, callback):
        """Bind one actual secondFF output; input/request history stays intact."""
        if not callable(callback) or getattr(self, '_pending_ff_restart', None) is not None or self._reply is not None:
            raise ValueError('PendingFF restart callback must be one actual passive owner binding')
        self._pending_ff_restart = callback

    def _register_queue(self, phase):
        data = self._ordinary(0x45B7C, 24)
        callback = getattr(self, '_queued_zero', None)
        state = callback() if callable(callback) else None
        ff_callback = getattr(self, '_queued_ff', None)
        ff_state = ff_callback() if callable(ff_callback) else None
        restart_callback = getattr(self, '_pending_ff_restart', None)
        restart = restart_callback() if callable(restart_callback) else None
        pending_ff = self._pending_ff_proof(self._vbi(), self._operation(), self._cycle(), self._fir())
        if pending_ff is not None:
            for output, count in ((state, 'mcu_zero_requests'), (ff_state, 'mcu_ff_requests')):
                _guard(output is None or isinstance(output, dict)
                       and type(output.get(count)) is int and output[count] == 0
                       and output.get('captured_request') is None,
                       'pendingFF keytone cannot reuse a later zero/thirdFF output or roll its queue backward')
            if isinstance(restart, dict) and type(restart.get('mcu_restart_ff_requests')) is int and restart['mcu_restart_ff_requests'] == 1:
                _guard(phase in ('sleep-return', 'reply') and self._request is not None and self._sleep_call is not None
                       and self._ordinary(0x45B7C, 32) == struct.pack('<8I',
                           2, 2, 0x80500208, 0xFF, 0x80500208, 0xFF, 0, 0)
                       and self._ordinary(0x45B74, 8) == bytes(8),
                       'a captured pendingFF restart requires exact2/2 FF/FF after the actual wait; no1/1 rollback')
                expected = dict(mcu_restart_ff_requests=1, pending_power_request=True,
                    authored_bus_word=0xFF, representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
                _guard(restart.get('enabled') is True and restart.get('sequence_pending') is False
                       and restart.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                       and all(type(restart.get(k)) is type(v) and restart[k] == v for k, v in expected.items()),
                       'actual pendingFF restart owner/proof is missing or changed')
                record = restart.get('captured_request')
                _guard(isinstance(record, dict) and all(type(record.get(k)) is int and record[k] == v for k, v in
                           dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA).items())
                       and isinstance(record.get('proof'), dict)
                       and record['proof'].get('keytone_request_sha256') == _digest(self._request)
                       and record['proof'].get('keytone_sleep_call_sha256') == _digest(self._sleep_call)
                       and record['proof'].get('pending_analog_ff_before_cleanup') == pending_ff
                       and _digest(record['proof'].get('pending_analog_ff_before_cleanup')) == _digest(pending_ff)
                       and type(record['proof'].get('known_gain_word')) is int and record['proof']['known_gain_word'] == 0x44,
                       'pendingFF restart belongs to another native request/wait/phase/gain')
                return
            _guard(restart is None or isinstance(restart, dict)
                   and type(restart.get('mcu_restart_ff_requests')) is int and restart['mcu_restart_ff_requests'] == 0
                   and restart.get('captured_request') is None,
                   'malformed pendingFF output proof cannot restore the earlier queue phase')
            _guard(data == struct.pack('<6I', 1, 1, 0x80500208, 0xFF, 0, 0)
                   and self._ordinary(0x45B74, 8) == b'\0\x01\0\x01\0\0\0\0',
                   'pendingFF keytone requires its exact1/1 queue and native request flags; future changes remain diagnostic')
            return
        _guard(restart is None or isinstance(restart, dict)
               and type(restart.get('mcu_restart_ff_requests')) is int and restart['mcu_restart_ff_requests'] == 0
               and restart.get('captured_request') is None,
               'the prior cleanup ordering cannot borrow a pendingFF restart output')
        third_captured = isinstance(ff_state, dict) and type(ff_state.get('mcu_ff_requests')) is int and ff_state['mcu_ff_requests'] == 1
        if third_captured:
            _guard(phase in ('sleep-return', 'reply')
                   and self._ordinary(0x45B7C, 32) == struct.pack('<8I',
                       3, 3, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF),
                   'a captured thirdFF requires its exact3/3 queue; earlier consumers cannot be replayed')
            self._queued_zero_proof(state)
            expected = dict(mcu_ff_requests=1, pending_power_request=True, authored_bus_word=0xFF,
                            representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
            _guard(ff_state.get('enabled') is True and ff_state.get('sequence_pending') is False
                   and ff_state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(ff_state.get(k)) is type(v) and ff_state[k] == v for k, v in expected.items()),
                   'the actual third queuedFF output proof is missing or changed')
            record = ff_state.get('captured_request')
            _guard(isinstance(record, dict) and all(type(record.get(k)) is int and record[k] == v for k, v in
                       dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA).items())
                   and isinstance(record.get('proof'), dict)
                   and record['proof'].get('keytone_request_sha256') == _digest(self._request)
                   and record['proof'].get('keytone_sleep_call_sha256') == _digest(self._sleep_call)
                   and record['proof'].get('second_zero_request_sha256') == _digest(state['captured_request']),
                   'the thirdFF is not bound to this same request/Sleep2/actual secondzero history')
            return
        if data == struct.pack('<6I', 2, 1, 0x80500208, 0xFF, 0x80500208, 0):
            _guard(not (isinstance(state, dict) and type(state.get('mcu_zero_requests')) is int
                        and state['mcu_zero_requests'] == 1),
                   'a genuinely captured zero dequeue cannot roll its consumer back to1')
            return
        _guard(phase in ('sleep-return', 'reply') and callable(callback)
               and data == struct.pack('<6I', 2, 2, 0x80500208, 0xFF, 0x80500208, 0)
               and self._request is not None and self._sleep_call is not None,
               'pending analog-zero queue changed outside its proved native wait/dequeue phase')
        self._queued_zero_proof(state)

    def _queued_zero_proof(self, state):
        _guard(self._request is not None and self._sleep_call is not None,
               'passive queue outputs cannot create missing keytone request/wait history')
        expected = dict(mcu_zero_requests=1, pending_power_request=True, representative=0, known_mask=0x1F, unknown_mask=0xFFE0)
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
               'the actual passive queued-zero output proof is missing or changed')
        record = state.get('captured_request')
        _guard(isinstance(record, dict) and all(type(record.get(k)) is int and record[k] == v for k, v in
                   dict(address=0x80500208, width=2, value=0, pc=0x080D8EAA).items())
               and isinstance(record.get('proof'), dict)
               and record['proof'].get('keytone_request_sha256') == _digest(self._request)
               and record['proof'].get('keytone_sleep_call_sha256') == _digest(self._sleep_call),
               'the zero output is not bound to this actual request and observed Sleep2 call')

    def _context(self, pc, sp, *, phase):
        fir=self._fir()
        handle,med_request=self._programming_identity(self._vbi(),self._operation(),self._cycle(),fir,self._wt())
        _guard(type(pc) is int and self._regs(15) == pc and type(sp) is int and sp == FRAME_SP
               and self._regs(13) == FRAME_SP and self._u32(0x40006594) == MED_TCB
               and self._ordinary(MED_TCB + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0'
               and self._u32(MED_TCB + 0x24) == 0x274B0 and self._u32(MED_TCB + 0x30) == 0xBF8,
               'the current native task/frame is not the actual MED owner')
        expected = {6: 0x08247F90, 7: 0, 11: MED_TCB - 8}
        if phase == 'idle': expected.update({0: 0x58000440, 1: 1, 2: 1, 3: 1, 4: 0x58000400, 5: 0})
        elif phase == 'request': expected.update({0: 1, 4: 0x58000400, 5: 0})
        elif phase == 'initial-poll': expected.update({0: 0x58000400, 4: 0x2BD, 5: 0})
        elif phase == 'sleep-call': expected.update({0: 2, 4: 0x2BD, 5: 0})
        else: expected.update({4: 0x2BD, 5: 0 if phase == 'sleep-return' else 1})
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in expected.items()),
               'native MED operands, actual first iteration or request caller changed')
        _guard(all(self._u32(FRAME_SP + offset) == value for offset, value in SAVED_RETURNS)
               and self._ordinary(FRAME_SP + 0x6C, 0x24) == struct.pack('<9I',
                   0x082929AC, 0x84, 2, 0, 0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
               and request_matches(self,med_request,fir.get('cold_first_tone_request'))
               and self._ordinary(handle, 4) == b'\x03\0\x01\x64',
               'the distinct Wood_mid asset/format/handle or saved MED parent chain changed')
        if fir.get('cold_first_tone_request')is not None:
            descriptor=fir['cold_first_tone_request']
            _guard(self._u32(FRAME_SP+0x14)==handle and self._u32(FRAME_SP+0x94)==med_request
                and self._ordinary(med_request,36)==struct.pack('<9I',*descriptor['request_words']),
                'the native idle/request frame lost its actual sealed MED primitive')
        _guard(self._ordinary(0x45BAC, 40) == struct.pack('<10I',
                   0x10, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
               'current native audio callback/queue changed')
        self._register_queue(phase)
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native idle/request/poll/Sleep2/caller code changed')
        if phase in ('sleep-return', 'reply'):
            _guard(self._ordinary(MED_TCB + 0x18, 1) == b'\0'
                   and self._u32(MED_TCB + 0x74) == 0 and self._u32(MED_TCB + 0x7C) == 0
                   and self._u32(MED_TCB + 0x80) == MED_TCB,
                   'the actual MED wait timer is not expired and runnable')
        frame = hashlib.sha256(self._ordinary(FRAME_SP, 0x60)).hexdigest()
        if self._frame_hash is not None:
            _guard(frame == self._frame_hash, 'the observed native request frame changed')
        return frame

    def _history(self, expected_word):
        known, state = self._word(), self._sherif()
        _guard(isinstance(known, (tuple, list)) and len(known) == 2
               and all(type(v) is int for v in known) and tuple(known) == (expected_word, 0xFFFF),
               'the actual authored MCU control word/mask changed')
        counts = state.get('counts') if isinstance(state, dict) else None
        total = counts.get('writes') if isinstance(counts, dict) else None
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('active') is True
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and type(total) is int and total >= 1 and isinstance(state.get('recent'), list),
               'actual authoritative SHERIF ownership/cursor is unavailable')
        if self._idle is not None:
            _guard(self._observed_total == total and self._invalidated is None,
                   'continuous observation was lost or a later native write invalidated the request')
        return total, state['recent']

    def preflight_native_request(self, address, width, value, *, pc, sp=None):
        """Read-only permission for the exact new MCU output, never capture1.

        The Board may bypass only the retired WT output guard on True, then
        must perform its usual authoritative write and both store observers.
        """
        if self._idle is None or self._request is not None or self._reply is not None or address != ADDRESS:
            return False
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (ADDRESS, 2, 1, REQUEST_PC),
               'only the exact fresh native request1 may pass the retired WT output boundary')
        self._context(pc, sp, phase='request')
        self._predecessors()
        total, _ = self._history(3)
        _guard(total == self._idle['write_baseline'],
               'unexpected accepted writes occurred between the new idle test and native request1')
        self._chronology(*self._clock_state(), self._idle)
        return True

    def observe_native_request(self, address, width, value, *, pc, sp=None):
        """Observe EVERY accepted SHERIF write after the old ACK observer."""
        # This observer consumes only the accepted-write cursor. Fresh request,
        # poll and wait boundaries still call _history for the complete proof.
        write_count = getattr(self, '_write_count', None)
        if write_count is None:
            state = self._sherif()
            total = state.get('counts', {}).get('writes') if isinstance(state, dict) else None
        else:
            total = write_count()
        _guard(type(total) is int and total >= 1, 'accepted write has no actual absolute cursor')
        if self._idle is None:
            self._observed_total = total  # No input/request credit before the second idle read.
            return False
        if self._observed_total is None or total != self._observed_total + 1:
            self._invalidated = dict(reason='accepted-write observer gap', observed_total=total)
            _guard(False, 'an accepted write was missed or replayed after the idle input')
        self._observed_total = total
        if address != ADDRESS:
            return False
        record = dict(address=address, width=width, value=value, pc=pc)
        if self._request is not None or self._reply is not None:
            self._invalidated = record  # Same-value rewrites also permanently retire this token.
            return False
        _guard(self._invalidated is None and all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (ADDRESS, 2, 1, REQUEST_PC)
               and total == self._idle['write_baseline'] + 1,
               'only the next actual native request1 may follow the selected idle0')
        frame = self._context(pc, sp, phase='request')
        parents = self._predecessors(after_request=True)
        actual, recent = self._history(1)
        _guard(recent and recent[-1] == dict(operation='write', address=ADDRESS, width=2, pc=REQUEST_PC),
               'the fresh native control1 is not the last accepted store')
        tick, kernel = self._clock_state()
        self._chronology(tick, kernel, self._idle)
        self._request = dict(source='continuously-observed-new-native-store', address=ADDRESS, width=2,
            value=1, pc=REQUEST_PC, write_ordinal=actual, device_tick=tick, kernel_clock=kernel,
            frame_sha256=frame, predecessor_history_sha256=parents)
        return True

    def observe_native_instruction(self, pc):
        if self._request is None or self._invalidated is not None or self._reply is not None:
            return
        if pc not in self.hook_pcs:
            return
        _guard(self._initial_poll is not None, 'Sleep2 was reached before the real initial pending poll')
        phase = 'sleep-call' if pc == SLEEP_CALL else 'sleep-return'
        frame = self._context(pc, self._regs(13), phase=phase)
        self._predecessors(after_request=True)
        self._history(1)
        tick, kernel = self._clock_state()
        registers = tuple(self._regs(n) for n in range(15))
        _guard(all(type(v) is int for v in registers), 'native sleep registers are incomplete')
        record = dict(pc=pc, device_tick=tick, kernel_clock=kernel, registers=registers, frame_sha256=frame)
        if pc == SLEEP_CALL:
            self._chronology(tick, kernel, self._initial_poll)
            if self._sleep_call is not None:
                _guard(self._sleep_return is None and self._sleep_call == record,
                       'repeated/different native Sleep2 cannot create another input token')
                return
            self._sleep_call = record
            return
        _guard(self._sleep_call is not None, 'a native sleep return was not preceded by the actual Sleep2 call')
        advance = (kernel - self._sleep_call['kernel_clock']) & 0xFFFFFFFF
        _guard(tick > self._sleep_call['device_tick'] and 2 <= advance < 0x80000000,
               'the actual native Sleep2 has not returned after its requested kernel wait')
        if self._sleep_return is not None:
            _guard(self._sleep_return == record, 'a different/repeated native return cannot rebase the first wait')
            return
        self._sleep_return = record

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address != ADDRESS:
            return None
        if self._reply is not None:
            _guard(False, 'both finite test inputs are spent; later playback reads remain diagnostic')
        if not self.enabled:
            return None
        if self._idle is None and not self._ready():
            return None  # Source-cold original startup keeps its separate approved owner.
        _guard(all(type(v) is int for v in (address, width, pc, sp)) and width == 2,
               'only exact native H16 keytone consumers are candidates')
        _guard(r2 is None or type(r2) is int and r2 == self._regs(2),
               'candidate read operands disagree with the actual CPU')
        if self._idle is None:
            _guard(pc == IDLE_PC, 'a held future request/poll cannot bootstrap missing idle history')
            frame = self._context(pc, sp, phase='idle')
            parents = self._predecessors()
            total, recent = self._history(3)
            expected = [dict(operation='write', address=a, width=2, pc=p) for a, p in SETUP_WRITES]
            _guard(len(recent) >= 13 and recent[-13:] == expected
                   and all(all(type(row.get(k)) is int for k in ('address', 'width', 'pc')) for row in recent[-13:]),
                   'the actual new keytone parameter stores are missing/reordered')
            tick, kernel = self._clock_state()
            pending_ff = self._pending_ff_proof(self._vbi(), self._operation(), self._cycle(), self._fir())
            self._idle = dict(address=ADDRESS, width=2, value=0, pc=pc,
                device_tick=tick, kernel_clock=kernel, write_baseline=total)
            self._observed_total, self._parents, self._frame_hash = total, parents, frame
            if pending_ff is not None:
                self._pending_analog_ff = pending_ff
            return 0  # PROPOSED explicit virtual idle test; authored MCU3 remains3.
        _guard(pc == POLL_PC and self._request is not None and self._invalidated is None,
               'a new continuously observed native request is required; idle0 cannot be replayed')
        self._predecessors(after_request=True)
        self._history(1)
        if self._initial_poll is None:
            self._context(pc, sp, phase='initial-poll')
            tick, kernel = self._clock_state()
            self._chronology(tick, kernel, self._request)
            self._initial_poll = dict(pc=pc, value=1, device_tick=tick, kernel_clock=kernel)
            return 1  # Actual authored MCU request read; no virtual input credit.
        _guard(self._sleep_return is not None, 'the actual first native Sleep2 return has not been observed')
        self._context(pc, sp, phase='reply')
        expected = list(self._sleep_return['registers'])
        expected[0], expected[5] = 0x58000400, 1
        _guard(tuple(self._regs(n) for n in range(15)) == tuple(expected),
               'the first poll does not follow the unchanged native sleep-return/R5 increment path')
        tick, kernel = self._clock_state()
        self._chronology(tick, kernel, self._sleep_return)
        self._reply = dict(address=ADDRESS, width=2, value=2, pc=pc, iteration=1,
            device_tick=tick, kernel_clock=kernel, request_write_ordinal=self._request['write_ordinal'])
        return 2  # PROPOSED explicit virtual test, not DSP execution/completion.

    def write_override(self, address, width, value, *, pc, sp=None):
        return False  # Real request1 is authored by KnownMCUSherif before observation.

    def validate_retained_reply(self):
        """Validate spent input receipts without claiming ownership of live ports.

        Later native audio configuration may change shared backing while this
        actor retains its original request and finite input history. A spent
        reply cannot acquire fresh credit by revalidating that later state.
        """
        if self._reply is None:
            return
        stages = (self._idle, self._request, self._initial_poll,
                  self._sleep_call, self._sleep_return, self._reply)
        _guard(self.enabled is True and all(type(row) is dict for row in stages),
               'a spent reply lost its original idle/request/poll/wait receipts')
        idle, request, poll, call, returned, reply = stages
        def fields(row, expected):
            return all(type(row.get(k)) is type(v) and row[k] == v
                       for k, v in expected.items())
        def integer(value):
            return type(value) is int and value >= 0
        def sealed(value):
            return (type(value) is str and len(value) == 64
                    and all(c in '0123456789abcdef' for c in value))
        _guard(fields(idle, dict(address=ADDRESS, width=2, value=0, pc=IDLE_PC))
               and fields(request, dict(source='continuously-observed-new-native-store',
                   address=ADDRESS, width=2, value=1, pc=REQUEST_PC))
               and fields(poll, dict(pc=POLL_PC, value=1))
               and fields(call, dict(pc=SLEEP_CALL))
               and fields(returned, dict(pc=SLEEP_RETURN))
               and fields(reply, dict(address=ADDRESS, width=2, value=2,
                   pc=POLL_PC, iteration=1)), 'spent input/request identities changed')
        _guard(integer(idle.get('write_baseline'))
               and fields(request, dict(write_ordinal=idle['write_baseline'] + 1))
               and fields(reply, dict(request_write_ordinal=request['write_ordinal']))
               and integer(self._observed_total)
               and self._observed_total >= request['write_ordinal'],
               'spent request lost its original accepted-store ordinal')
        _guard(sealed(self._parents) and sealed(self._frame_hash)
               and request.get('predecessor_history_sha256') == self._parents
               and all(row.get('frame_sha256') == self._frame_hash
                       for row in (request, call, returned)),
               'spent request/frame seals changed')
        previous = None
        for row in stages:
            _guard(integer(row.get('device_tick')) and integer(row.get('kernel_clock'))
                   and row['kernel_clock'] <= 0xFFFFFFFF,
                   'spent receipt has invalid device/kernel chronology')
            if previous is not None:
                self._chronology(row['device_tick'], row['kernel_clock'], previous)
            previous = row
        _guard(returned['device_tick'] > call['device_tick']
               and 2 <= ((returned['kernel_clock'] - call['kernel_clock']) & 0xFFFFFFFF) < 0x80000000
               and reply['device_tick'] > returned['device_tick']
               and reply['kernel_clock'] == returned['kernel_clock'],
               'spent reply lacks its original expired Sleep2 return')
        for row in (call, returned):
            registers = row.get('registers')
            _guard(type(registers) in (tuple, list) and len(registers) == 15
                   and all(type(n) is int and 0 <= n <= 0xFFFFFFFF for n in registers)
                   and registers[13] == FRAME_SP,
                   'spent native wait lost its actual saved-register receipt')
        _guard(call['registers'][0] == 2, 'spent native wait is not the requested Sleep2')

    def snapshot(self):
        return self._snapshot(copy.deepcopy)

    def _snapshot(self, copy_record):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='PROPOSED EMULATOR POLICY: one Wood_mid idle0 and one post-native-Sleep2 start2',
            issued_idle_inputs=int(self._idle is not None), issued_start_replies=int(self._reply is not None),
            issued_test_inputs=int(self._idle is not None) + int(self._reply is not None),
            recorded_native_requests=int(self._request is not None), initial_authored_polls=int(self._initial_poll is not None),
            idle_input=copy_record(self._idle), request=copy_record(self._request), initial_authored_poll=copy_record(self._initial_poll),
            native_sleep_call=copy_record(self._sleep_call), native_sleep_return=copy_record(self._sleep_return),
            start_reply=copy_record(self._reply), invalidating_native_write=copy_record(self._invalidated),
            observed_absolute_writes=self._observed_total, sequence_pending=False,
            authoritative_mcu_word='3 retained at idle0; only actual MCUstore changes it to1; test2 never overwrites it',
            physical_dsp_audio_samples_irqs_completion='UNKNOWN; none supplied',
            future_requests_polls_and_held_bootstrap='unsupported; diagnostic; no existing-request capture method')
        pending_ff = getattr(self, '_pending_analog_ff', None)
        if pending_ff is not None:
            state['pending_analog_ff_before_cleanup'] = copy_record(pending_ff)
        return state

    def trace_snapshot(self):
        return self.snapshot()
