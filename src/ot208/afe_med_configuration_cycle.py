"""One native MED900->100->900 R/W configuration cycle after its second FIR.

These are established authored configuration latches, not engine status. The
original AAFEON1 request stays pending; no samples, DSP input or IRQ is given.
"""
import hashlib
import json
import struct
import copy

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_stop_object import followup_object
from .cold_first_tone_request import from_fir as cold_med_request
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, WORD_COUNT, STORE_PC


CONFIGURATION, OPERATION, FRAME_SP = 0x80400024, 0x80400020, 0x27F94
STEPS = (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
         ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))
RETURN_PC = 0x080D97D2
WINDOWS = ((0x080D8FDC, 0x1C), (0x080D97B4, 0x40), (0x0818807E, 0x1C), (0x080E8F38, 0x34))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second MED AFE configuration cycle: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class AFEMEDConfigurationCycle:
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 second_fir_snapshot, afe_start_snapshot, analog_power_snapshot,
                 wt_stop_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Second MED AFE configuration enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Second MED AFE configuration requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Second MED AFE configuration unlocked image identity mismatch')
        if not isinstance(backing_dict, dict) or any(not callable(fn) for fn in
                (memory_read, registers, second_fir_snapshot, afe_start_snapshot, analog_power_snapshot, wt_stop_snapshot)):
            raise ValueError('Second MED AFE configuration requires shared backing and actual native parents')
        self.enabled, self.backing, self._read, self._regs = enabled, backing_dict, memory_read, registers
        self._second, self._afe, self._analog, self._wt = second_fir_snapshot, afe_start_snapshot, analog_power_snapshot, wt_stop_snapshot
        self._records, self._parents = [], None

    @property
    def sequence_pending(self):
        return False  # No unknown CPU value is published or instruction-gated.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'native proof source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _ready(self):
        second = self._second()
        return isinstance(second, dict) and second.get('mcu_copy_stores_complete') is True

    def _pending_ff_proof(self, second, analog):
        if not isinstance(second, dict) or 'pending_analog_ff_before_cleanup' not in second:
            return None
        proof = second['pending_analog_ff_before_cleanup']
        _guard(isinstance(proof, dict) and isinstance(analog, dict),
               'pendingFF alternative needs the actual immutable second-copy proof')
        expected = dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0,
            original_analog_snapshot_sha256=_digest(analog))
        _guard(all(type(proof.get(k)) is type(v) and proof[k] == v for k, v in expected.items())
               and all(type(word) is int for word in proof['register_queue_words'])
               and isinstance(proof.get('unissued_low2_snapshot_sha256'), str)
               and len(proof['unissued_low2_snapshot_sha256']) == 64
               and all(c in '0123456789abcdef' for c in proof['unissued_low2_snapshot_sha256'])
               and set(proof) == set(expected) | {'unissued_low2_snapshot_sha256'},
               'pendingFF proof is malformed or no longer matches the original analog history')
        return copy.deepcopy(proof)

    def _context(self, stage, pc, sp, pending_ff):
        handle=followup_object(self._wt())
        med_request=cold_med_request(self,self._wt(),self._second())
        values = ((SOURCE + 32, DESTINATION + 32), (0x100, 0xC00), (0x100, 0xC00), (0x900, 0x800))
        r1, r2 = values[stage]
        expected = {0: CONFIGURATION, 1: r1, 2: r2, 3: 0x88, 4: 0x40, 5: 2,
                    13: FRAME_SP, 14: RETURN_PC | 1, 15: pc}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
            'native configuration operands, completed FIR endpoints or MED caller changed')
        _guard(self._ordinary(FRAME_SP, 16) == struct.pack('<4I', 0x6B634, 0, 0, 0x08188097)
               and self._ordinary(FRAME_SP + 0x14, 0x1C) == struct.pack('<7I',
                   0x1C54C, 3, 0x0816CC6D, 0x6B5F4, handle, 0x0813D2F9, 0x0813D36D)
               and self._ordinary(FRAME_SP + 0x8C, 0x14) == struct.pack('<5I', 0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
               and self._ordinary(FRAME_SP + 0xA4, 4) == struct.pack('<I', med_request),
               'distinct second asset/parser/format and native MED return chain changed')
        _guard(self._ordinary(med_request, 0x18) == struct.pack('<6I', 0x240001, 0, 0x082929AC, 0x84, 0x11, 0)
               and self._ordinary(handle, 4) == b'\x03\0\x01\x64'
               and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC),
               'the second native playing request has not retained its distinct asset and handle')
        flags = b'\0\x01\0\x01\x01\0\0\0' if pending_ff else b'\0\x01\0\0\x01\0\0\0'
        queue = (1, 1, 0x80500208, 0xFF, 0, 0) if pending_ff else (2, 1, 0x80500208, 0xFF, 0x80500208, 0)
        _guard(self._ordinary(0x45B74, 8) == flags
               and self._ordinary(0x45B7C, 24) == struct.pack('<6I', *queue)
               and self._ordinary(0x45BAC, 32) == struct.pack('<8I', 0, 0, 2, 2, 0x08184AF9, 0x20040, 0x080D97F5, 0),
               'selected native register-queue phase or consumed AM packets changed')
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native configuration helper, copy return, caller or new-open code changed')

    def _metadata(self, stage, pending_ff):
        second, afe, analog, wt = self._second(), self._afe(), self._analog(), self._wt()
        handle=followup_object(wt)
        proof = self._pending_ff_proof(second, analog)
        _guard((proof is not None) == pending_ff,
               'the captured second-copy scheduling phase changed')
        analog_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
            authored_configuration_word=0xFF if pending_ff else 0x1C, documented_rw_control_mask=0x1F)
        if not pending_ff:
            analog_expected['mcu_partial_low2_clears'] = 1
        for state, expected, name in (
            (second, dict(captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                          destination_start=DESTINATION, copy_store_pc=STORE_PC), 'completed second FIR'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE start'),
            (analog, analog_expected, 'original pendingFF' if pending_ff else 'partial analog output'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                      event_stage=7, native_state2_observed=True), 'spent first software stop')):
            _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        expected_writes = [dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(self._image[SOURCE - 0x08000000 + 2 * n:SOURCE - 0x08000000 + 2 * n + 2], 'little'),
            pc=STORE_PC) for n in range(WORD_COUNT)]
        _guard(second.get('captured_writes') == expected_writes
               and all(all(type(row.get(k)) is int for k in row) for row in second['captured_writes'])
               and isinstance(second.get('first_copy_and_predecessor_history_sha256'), str)
               and len(second['first_copy_and_predecessor_history_sha256']) == 64,
               'actual second sixteen-word output/history proof is incomplete')
        expected_source = self._image[SOURCE - 0x08000000:SOURCE - 0x08000000 + 2 * WORD_COUNT]
        _guard(second.get('source_sha256') == hashlib.sha256(expected_source).hexdigest(),
               'the completed second copy is not bound to this external ROM source')
        for key, record in (
            ('captured_start', dict(address=OPERATION, width=2, value=1, pc=0x081845A2)),
            ('captured_configuration_read', dict(address=CONFIGURATION, width=2, value=0x900, pc=0x081845A4)),
            ('captured_configuration_reassert', dict(address=CONFIGURATION, width=2, value=0x900, pc=0x081845B0))):
            _guard(afe.get(key) == record and all(type(afe[key].get(k)) is int for k in record),
                   'original AFE start/configuration records changed')
        if pending_ff:
            _guard(not any(key in analog for key in (
                'mcu_partial_low2_clears', 'captured_partial_low2_clear', 'partial_control_word',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                'mcu_third_queued_ff_requests', 'captured_third_queued_ff')),
                'pendingFF configuration cannot invent an analog partial clear or later output')
        _guard((pending_ff or analog.get('partial_control_word') ==
                    dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
               and wt.get('invalidating_stop_write') == dict(address=handle+1, width=1, value=0, pc=0x080E8F50),
               'opaque analog knowledge or the fresh native-open record changed')
        records = [
            (analog.get('captured_request'), dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (wt.get('captured_native_control3'), dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt.get('captured_pending_vbi839'), dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))]
        if not pending_ff:
            records.append((analog.get('captured_partial_low2_clear'), dict(address=0x80500208, width=2, value=0x1C,
                pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)))
        for record, expected in records:
            _guard(isinstance(record, dict) and record == expected
                   and all(type(record.get(k)) is int for k in expected),
                   'the preserved analog/first-stop MCU output records changed')
        _guard(isinstance(wt.get('request'), dict) and wt['request'].get('source') == 'continuously-observed-native-store'
               and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
               and all(isinstance(row, dict) and all(type(row.get(k)) is int and row[k] == v for k, v in
                   dict(ordinal=n + 1, logical_source=31, mailbox=0x58000008, notification=19,
                        control=2 if n < 6 else 0).items()) for n, row in enumerate(wt['virtual_inputs'])),
               'the seven spent input records or continuously observed first request changed')
        current = 0x100 if stage in (2, 3) else 0x900
        _guard(all(type(self.backing.get(address)) is int and self.backing[address] == value for address, value in
                   {0x80400000: 0, OPERATION: 1, CONFIGURATION: current,
                    0x80500208: 0xFF if pending_ff else 0x1C}.items()),
               'shared pending operation, known configuration or opaque analog representative changed')
        digest = _digest((second, afe, analog, wt))
        if self._parents is not None:
            _guard(digest == self._parents, 'original request and completed-copy history changed during the configuration cycle')
            _guard(proof == getattr(self, '_pending_analog_ff', None),
                   'immutable pendingFF proof changed during the configuration cycle')
        return digest, proof

    def _admit(self, direction, address, width, value, pc, sp):
        stage = len(self._records)
        expected_direction, expected_pc, expected_value = STEPS[stage]
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and address == CONFIGURATION and width == 2
               and (direction, pc, value) == (expected_direction, expected_pc, expected_value),
               'only the ordered native read900/write100/read100/write900 cycle is supported')
        proof = self._pending_ff_proof(self._second(), self._analog())
        self._context(stage, pc, sp, proof is not None)
        parents, proof = self._metadata(stage, proof is not None)
        if direction == 'write':
            self.backing[CONFIGURATION] = value
        self._records.append(dict(direction=direction, address=address, width=width, value=value, pc=pc))
        if self._parents is None:
            self._parents = parents
            if proof is not None:
                self._pending_analog_ff = proof

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if not self.enabled or address != CONFIGURATION or len(self._records) == len(STEPS) or not self._ready():
            return None
        stage = len(self._records)
        expected = STEPS[stage][2]
        _guard(r2 is None or type(r2) is int and r2 == self._regs(2), 'read operands disagree with the real CPU')
        self._admit('read', address, width, expected, pc, sp)
        return expected  # Retained R/W configuration only; operation status remains unknown.

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or len(self._records) == len(STEPS) or not self._ready():
            return False
        if address != CONFIGURATION and pc not in (STEPS[1][1], STEPS[3][1]):
            return False
        self._admit('write', address, width, value, pc, sp)
        return True

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED one native second-MED R/W AFE configuration cycle; engine operation UNKNOWN',
            address=CONFIGURATION, mcu_configuration_reads=sum(row['direction'] == 'read' for row in self._records),
            mcu_configuration_writes=sum(row['direction'] == 'write' for row in self._records),
            captured_accesses=[dict(row) for row in self._records], completed=len(self._records) == len(STEPS),
            shared_configuration_word=self.backing.get(CONFIGURATION),
            shared_pending_operation_word=self.backing.get(OPERATION),
            predecessor_history_sha256=self._parents, sequence_pending=False,
            physical_operation_stabilization_samples_irqs_dsp_replies='UNKNOWN; none supplied',
            later_configuration_operations_starts_and_queued_zero='unsupported; diagnostic')
        proof = getattr(self, '_pending_analog_ff', None)
        if proof is not None:
            state['pending_analog_ff_before_cleanup'] = copy.deepcopy(proof)
        if self._records:
            cold=self._second().get('cold_first_tone_request')
            if cold is not None:state['cold_first_tone_request']=copy.deepcopy(cold)
        return state

    def trace_snapshot(self):
        return self.snapshot()
