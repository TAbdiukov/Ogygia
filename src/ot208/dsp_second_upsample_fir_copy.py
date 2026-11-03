"""A second, separately guarded native MCU FIR copy after the first stop.

Retain the original sixteen-store owner and its immutable history. This owner
captures only a fresh native MED invocation's next sixteen output halfwords;
it supplies no DSP result, engine restart, readback, acknowledgement or IRQ.
"""
import hashlib
import json
import struct
import copy

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_stop_object import followup_object
from .cold_first_tone_request import capture as capture_cold_request,validate as validate_cold_request
from .dsp_upsample_fir_copy import (DSPUpsampleFIRCopy, DESTINATION, SOURCE,
    WORD_COUNT, STORE_PC, FRAME_SP)


WINDOWS = ((0x080E8F38, 0x34), (0x0813D2F8, 0x34), (0x08188068, 0x30))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second native upsampling FIR copy: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class DSPSecondUpsampleFIRCopy:
    def __init__(self, firmware_data, *, memory_read, registers, first_copy_snapshot,
                 analog_power_snapshot, low2_clear_snapshot, wt_stop_snapshot,
                 afe_start_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Second FIR-copy capture enable must be boolean')
        if any(not callable(fn) for fn in (memory_read, registers, first_copy_snapshot,
                analog_power_snapshot, low2_clear_snapshot, wt_stop_snapshot, afe_start_snapshot)):
            raise ValueError('Second FIR-copy capture requires native and preserved predecessor callbacks')
        # The existing bounded loop guard validates image identity and every
        # source/caller operand. Its private store list belongs to this second
        # owner only; the original owner is never cleared or reused.
        self._copy = DSPUpsampleFIRCopy(firmware_data, memory_read=memory_read, registers=registers, enabled=True)
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._first, self._analog, self._low2 = first_copy_snapshot, analog_power_snapshot, low2_clear_snapshot
        self._wt, self._afe = wt_stop_snapshot, afe_start_snapshot
        self._parents = None
        self._cold_followup_request = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        return self._copy._ordinary(address, size)

    def _context(self, pending_ff, cold_request=None):
        handle=followup_object(self._wt())
        med_request=validate_cold_request(self,cold_request,self._wt())
        flags = b'\0\x01\0\x01\x01\0\0\0' if pending_ff else b'\0\x01\0\0\x01\0\0\0'
        queue = (1, 1, 0x80500208, 0xFF, 0, 0) if pending_ff else (2, 1, 0x80500208, 0xFF, 0x80500208, 0)
        _guard(self._ordinary(0x45B74, 8) == flags
               and self._ordinary(0x45B7C, 24) == struct.pack('<6I', *queue)
               and self._ordinary(0x45BAC, 32) == struct.pack('<8I', 0, 0, 2, 2, 0x08184AF9, 0x20040, 0x080D97F5, 0),
               'native refresh/off flags, selected register-queue phase or consumed audio packets changed')
        _guard(self._ordinary(handle, 4) == b'\x03\0\x01\x64'
               and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
               and self._ordinary(FRAME_SP + 0x14, 8) == struct.pack('<2I', 0x1C54C, 3)
               and self._ordinary(FRAME_SP + 0x24, 4) == struct.pack('<I', handle),
               'the fresh native playing handle, cleared stop flag or MED request frame changed')
        _guard(self._ordinary(med_request, 0x18) == struct.pack('<6I', 0x240001, 0, 0x082929AC, 0x84, 0x11, 0)
               and self._ordinary(0x1C54C + 8, 4) == struct.pack('<I', 0x082929EE)
               and self._ordinary(FRAME_SP + 0x8C, 0x14) == struct.pack('<5I',
                   0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
               and self._ordinary(FRAME_SP + 0xA4, 4) == struct.pack('<I', med_request),
               'the distinct second MED asset/length/format or originating request frame changed')
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._copy._image[offset:offset + size],
                   'native new-open, software-stop or second MED caller code changed')
        if pending_ff:
            # The dequeued off callback returns without executing the later
            # empty-queue idle/refresh visit. Preserve that actual scheduling
            # phase; never manufacture its unexecuted read/clear/zero output.
            for address, size in ((0x080D9740, 0x52), (0x080D9048, 0xC),
                                  (0x081844F4, 0xC), (0x080E94C8, 0x30)):
                offset = address - 0x08000000
                _guard(self._ordinary(address, size) == self._copy._image[offset:offset + size],
                       'native off-flag producer or deferred idle/refresh scheduling code changed')

    def _metadata(self, pending_ff):
        first, analog, low2, wt, afe = self._first(), self._analog(), self._low2(), self._wt(), self._afe()
        handle=followup_object(wt)
        analog_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
            authored_configuration_word=0xFF if pending_ff else 0x1C, documented_rw_control_mask=0x1F)
        low2_expected = dict(issued=False, completed=False, board_store_validated=False,
            global_store_observed=False, known_mask=0, unknown_mask=0xFFFF, representative=None,
            address=0x80500208, read_pc=0x081842AC, store_pc=0x081842BC, clobber_gate=0x081842C4)
        if not pending_ff:
            analog_expected['mcu_partial_low2_clears'] = 1
            low2_expected.update(issued=True, completed=True, board_store_validated=True,
                global_store_observed=True, known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C)
        for state, expected, name in (
            (first, dict(captured_halfwords=16, mcu_copy_stores_complete=True,
                         source_address=SOURCE, source_size=32,
                         source_sha256=hashlib.sha256(self._copy._source).hexdigest(),
                         destination_start=DESTINATION, copy_store_pc=STORE_PC), 'first FIR copy'),
            (analog, analog_expected, 'pending originalFF' if pending_ff else 'pending partial analog output'),
            (low2, low2_expected, 'unissued native low2 echo' if pending_ff else 'completed native low2 echo'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                      completed_native_tick_events=7, event_stage=7, native_state2_observed=True), 'spent native first stop'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'pending AFE start')):
            _guard(isinstance(state, dict) and state.get('enabled') is True
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256 and state.get('sequence_pending') is False
                   and all(type(state.get(key)) is type(value) and state[key] == value for key, value in expected.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        writes = first.get('captured_writes')
        expected_writes = [dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(self._copy._source[2 * n:2 * n + 2], 'little'), pc=STORE_PC) for n in range(16)]
        _guard(writes == expected_writes and all(all(type(row.get(k)) is int for k in row) for row in writes),
               'the original sixteen source-derived output records must remain intact')
        records = [
            (analog.get('captured_request'), dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (wt.get('invalidating_stop_write'), dict(address=handle+1, width=1, value=0, pc=0x080E8F50)),
            (wt.get('captured_native_control3'), dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt.get('captured_pending_vbi839'), dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))]
        if pending_ff:
            _guard(not any(key in analog for key in (
                'mcu_partial_low2_clears', 'captured_partial_low2_clear', 'partial_control_word',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                'mcu_third_queued_ff_requests', 'captured_third_queued_ff')),
                'pendingFF phase cannot contain an invented partial clear or later queued output')
        else:
            records.append((analog.get('captured_partial_low2_clear'), dict(address=0x80500208,
                width=2, value=0x1C, pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)))
        _guard(all(isinstance(record, dict) and record == expected
                   and all(type(record.get(k)) is int for k in expected) for record, expected in records)
               and (pending_ff or analog.get('partial_control_word') ==
                    dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)),
               'new native open or preserved first-stop/partial-output provenance changed')
        _guard(isinstance(wt.get('request'), dict) and wt['request'].get('source') == 'continuously-observed-native-store'
               and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
               and all(isinstance(row, dict) and all(type(row.get(k)) is int and row[k] == v for k, v in
                   dict(ordinal=n + 1, logical_source=31, mailbox=0x58000008, notification=19,
                        control=2 if n < 6 else 0).items()) for n, row in enumerate(wt['virtual_inputs'])),
               'the first seven spent notification records must retain their original bounded convention')
        digest = _digest((first, analog, low2, wt, afe))
        if self._parents is not None:
            _guard(digest == self._parents, 'predecessor histories changed during the second copy')
        proof = (dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0,
            original_analog_snapshot_sha256=_digest(analog), unissued_low2_snapshot_sha256=_digest(low2))
            if pending_ff else None)
        return digest, proof

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled:
            return False
        owned = type(address) is int and DESTINATION <= address < DESTINATION + 2 * WORD_COUNT
        if pc != STORE_PC and not owned:
            return False
        first, wt, low2 = self._first(), self._wt(), self._low2()
        if not (isinstance(first, dict) and first.get('mcu_copy_stores_complete') is True
                and isinstance(wt, dict) and wt.get('native_state2_observed') is True):
            return False  # Earlier first-copy phases retain their established owner.
        pending_ff = isinstance(low2, dict) and low2.get('issued') is False and low2.get('completed') is False
        _guard(len(self._copy._writes) < WORD_COUNT,
               'the second bounded copy is complete; a third invocation remains unsupported')
        cold_request=self._cold_followup_request
        if self._parents is None:
            cold_request=capture_cold_request(self,wt)
        self._context(pending_ff,cold_request)
        parents, proof = self._metadata(pending_ff)
        if self._parents is not None:
            _guard(proof == getattr(self, '_pending_analog_ff', None),
                   'the selected native analog scheduling phase cannot change within the copy')
        # All new-context checks finish before the original ordered-loop guard
        # can append a record. Any failure preserves both copies' histories.
        accepted = self._copy.write_override(address, width, value, pc=pc, sp=sp)
        if accepted and self._parents is None:
            self._parents = parents
            self._cold_followup_request=copy.deepcopy(cold_request)
            if proof is not None:
                self._pending_analog_ff = proof
        return accepted

    def validate_state(self):
        wt=self._wt();rows=self._copy._writes
        _guard(type(rows)is list and 0<=len(rows)<=WORD_COUNT,'captured FIR prefix has an invalid container or count')
        captured=len(rows)
        source=self._copy._image[SOURCE-0x08000000:SOURCE-0x08000000+2*WORD_COUNT]
        _guard(self._copy._source==source and all(type(row)is dict
            and row==dict(index=n,address=DESTINATION+2*n,width=2,
                value=int.from_bytes(source[2*n:2*n+2],'little'),pc=STORE_PC)
            and all(type(v)is int for v in row.values())for n,row in enumerate(rows)),
            'captured second FIR history lost its exact immutable ROM-derived prefix')
        if not captured:
            _guard(self._cold_followup_request is None and self._parents is None,
                'unissued copy cannot import a cold descriptor or predecessor history')
            return
        validate_cold_request(self,self._cold_followup_request,wt)
        _guard(type(self._parents)is str and len(self._parents)==64
            and all(c in '0123456789abcdef'for c in self._parents),
            'captured copy lost its actual predecessor digest')

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        return None

    def snapshot(self):
        copy_state = self._copy.snapshot()
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED second MCU-authored FIR output copy after native first-stop cleanup',
            scope='one further16-halfword copy only; original sixteen-store history remains separate',
            source_address=SOURCE, source_sha256=copy_state['source_sha256'],
            destination_start=DESTINATION, copy_store_pc=STORE_PC,
            captured_halfwords=copy_state['captured_halfwords'],
            mcu_copy_stores_complete=copy_state['mcu_copy_stores_complete'],
            captured_writes=copy_state['captured_writes'],
            first_copy_and_predecessor_history_sha256=self._parents, sequence_pending=False,
            pending_register_queue='2/1 with second80500208/0 still queued; never consumed by host',
            physical_dsp_memory_readback='UNKNOWN; no reads supplied',
            dsp_restarts_execution_outputs_acknowledgements_irqs='unsupported; no new hardware input or completion',
            further_copies_and_queued_zero='unsupported; diagnostic')
        proof = getattr(self, '_pending_analog_ff', None)
        if proof is not None:
            state['pending_analog_ff_before_cleanup'] = copy.deepcopy(proof)
            state['pending_register_queue'] = '1/1 with originalFF retained; no zero enqueued or partial clear executed'
        if self._cold_followup_request is not None:
            state['cold_first_tone_request']=copy.deepcopy(self._cold_followup_request)
        return state

    def trace_snapshot(self):
        return self.snapshot()
