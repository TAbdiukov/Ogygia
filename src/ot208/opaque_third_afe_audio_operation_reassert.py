"""Third native AAFEON OR1 echo; only bit0 is known, upper15 stay opaque.

The original operation owner and pending start are retained. This owner binds
the same native clobber path to the actual third FIR/MED and AM5/5 context.
No DSP reply, engine status, physical readback or interrupt is supplied.
"""
import hashlib
import struct

from .variant import UNLOCKED_IMAGE_SHA256
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, WORD_COUNT, STORE_PC as FIR_STORE_PC
from .opaque_afe_audio_operation_reassert import (
    OpaqueAFEAudioOperationReassert, OPERATION, CONFIGURATION, FRAME_SP,
    READ_PC, STORE_PC, CONFIG_READ_PC, CONFIG_STORE_PC, PATH, _digest)
from phoneemu.errors import Trap
from . import third_tone_native_request as native_request


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 third opaque AFE operation reassert: ' + detail)


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class OpaqueThirdAFEAudioOperationReassert(OpaqueAFEAudioOperationReassert):
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 third_fir_snapshot, third_med_snapshot, previous_cycle_snapshot,
                 second_low2_snapshot, second_wt_snapshot, previous_operation_snapshot,
                 afe_start_snapshot, analog_power_snapshot, enabled=False):
        if any(not callable(fn) for fn in (previous_cycle_snapshot, second_low2_snapshot,
                                          previous_operation_snapshot)):
            raise ValueError('Third opaque operation requires preserved previous-cycle/operation and second-clear histories')
        super().__init__(firmware_data, backing_dict, memory_read=memory_read, registers=registers,
            second_fir_snapshot=third_fir_snapshot, med_cycle_snapshot=third_med_snapshot,
            afe_start_snapshot=afe_start_snapshot, analog_power_snapshot=analog_power_snapshot,
            wt_stop_snapshot=second_wt_snapshot, enabled=enabled)
        self._previous_cycle, self._low2 = previous_cycle_snapshot, second_low2_snapshot
        self._previous_operation = previous_operation_snapshot

    def _pending_ff_proof(self, third, cycle, analog):
        # This actual later phase has completed a second-shutdown low2 clear;
        # it must not reuse the first operation's historical pre-cleanup branch.
        return None

    def _context(self, pending_ff=None):
        request,proof=native_request.from_fir(self,self._wt(),self._second())
        handle=proof['handle_address']if proof is not None else 0x12748
        queue=((4,3,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if proof is not None else
            (3,2,0x80500208,255,0x80500208,255,0x80500208,0,0,0))
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*queue)
            and self._ordinary(0x45BAC, 56) == struct.pack('<14I',
                0, 0, 5, 5, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
            'native fifth AM packet, FF/FF/pending-zero queue or refresh flags changed')
        _guard(self._ordinary(handle, 4) == b'\x03\0\x01\x64'
            and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and (proof is not None or native_request.request_matches(self,request,proof)),
            'third native Wood_mid parser, active parameters or playing handle changed')
        _guard(self._ordinary(FRAME_SP + 0x14, 20) == struct.pack('<5I',
                0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
            and self._ordinary(FRAME_SP + 0x44, 4) == struct.pack('<I', 0x40003255),
            'third dequeued callback/dispatcher/copied-frame return chain changed')

    def _metadata(self):
        third, cycle, previous, low2, wt, afe, analog, old_op = (
            self._second(), self._cycle(), self._previous_cycle(), self._low2(),
            self._wt(), self._afe(), self._analog(), self._previous_operation())
        if third.get('initial_followup_request')is not None:
            return self._initial_metadata(third,cycle,previous,low2,wt,afe,analog,old_op)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        for state, expected, name in (
            (third, dict(captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                destination_start=DESTINATION, copy_store_pc=FIR_STORE_PC,
                phase='second-stop-low2-cleared-before-pending-zero-dequeue'), 'completed third FIR'),
            (cycle, dict(address=CONFIGURATION, completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=0x900, shared_pending_operation_word=1,
                phase='second-stop-low2-cleared-before-pending-zero-dequeue'), 'completed third MED cycle'),
            (previous, dict(address=CONFIGURATION, completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=0x900, shared_pending_operation_word=1),
                'preserved earlier MED cycle'),
            (low2, dict(issued=True, completed=True, board_store_validated=True, global_store_observed=True,
                address=0x80500208, read_pc=0x081842AC, store_pc=0x081842BC, clobber_gate=0x081842C4,
                known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'completed second low2 clear'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                event_stage=7, native_state2_observed=True), 'spent second native stop'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE request'),
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0x1C, documented_rw_control_mask=0x1F,
                mcu_pending_ff_restart_requests=1, mcu_second_shutdown_low2_clears=1), 'retained FF/FF/1C output history'),
            (old_op, dict(operation_address=OPERATION, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=PATH[-1],
                issued=True, completed=True, operation_board_store_validated=True,
                operation_global_store_observed=True, configuration_read_verified=True,
                configuration_board_store_validated=True, configuration_global_store_observed=True,
                known_mask=1, unknown_mask=0xFFFE, representative=1), 'completed previous operation echo')):
            _guard(_matches(state, common | expected), 'actual ' + name + ' predecessor is missing or changed')
        _guard(old_op.get('operation_partial_word') == dict(representative=1, known_mask=1, unknown_mask=0xFFFE),
               'the previous operation must retain its opaque upper15')
        expected_writes = [dict(index=n, address=DESTINATION + 2*n, width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2], 'little'),
            pc=FIR_STORE_PC) for n in range(WORD_COUNT)]
        expected_cycle = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
            for d, p, v in (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
                           ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(third.get('captured_writes') == expected_writes
            and all(all(type(row.get(k)) is int for k in row) for row in third['captured_writes'])
            and third.get('source_sha256') == hashlib.sha256(
                self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and _sha(third.get('predecessor_history_sha256')),
            'the third16 exact source outputs or immutable predecessor proof changed')
        for state in (cycle, previous):
            _guard(state.get('captured_accesses') == expected_cycle
                and all(all(type(row.get(k)) is type(v) for k, v in expected.items())
                    for row, expected in zip(state['captured_accesses'], expected_cycle))
                and _sha(state.get('predecessor_history_sha256')),
                'the exact previous or third900/100/900 configuration records changed')
        _guard(cycle['predecessor_history_sha256'] == _digest((third, previous, analog, low2, wt, afe)),
            'the third MED cycle is not bound to these actual immutable predecessor histories')
        for state, key, expected in (
            (afe, 'captured_start', dict(address=OPERATION, width=2, value=1, pc=STORE_PC)),
            (afe, 'captured_configuration_read', dict(address=CONFIGURATION, width=2, value=0x900, pc=CONFIG_READ_PC)),
            (afe, 'captured_configuration_reassert', dict(address=CONFIGURATION, width=2, value=0x900, pc=CONFIG_STORE_PC)),
            (analog, 'captured_request', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog, 'captured_pending_ff_restart', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog, 'captured_second_shutdown_low2_clear', dict(address=0x80500208, width=2, value=0x1C,
                pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),
            (wt, 'invalidating_stop_write', dict(address=0x12749, width=1, value=0, pc=0x080E8F50)),
            (wt, 'captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt, 'captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(_matches(state.get(key), expected) and set(state[key]) == set(expected),
                   'the preserved request, analog control or fresh native-open record changed')
        _guard(analog.get('partial_control_word') == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
            and not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                'mcu_third_queued_ff_requests', 'captured_third_queued_ff'))
            and _matches(wt.get('request'), dict(source='continuously-observed-second-native-store',
                address=0x12749, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(wt['virtual_inputs'])),
            'analog uncertainty or the distinct spent second-stop input history changed')
        _guard(all(type(self.backing.get(a)) is int and self.backing[a] == value for a, value in
            {0x80400000: 0, OPERATION: 1, CONFIGURATION: 0x900, 0x80500208: 0x1C}.items()),
            'shared pending operation, known900 configuration or opaque analog1C changed')
        return _digest((third, cycle, previous, low2, wt, afe, analog, old_op))

    def _initial_metadata(self,third,cycle,previous,low2,wt,afe,analog,old_op):
        _,proof=native_request.from_fir(self,wt,third)
        native_request.validate_cleanup(proof,analog,low2,wt,afe)
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        for state,expected in((third,dict(captured_halfwords=16,mcu_copy_stores_complete=True,source_address=SOURCE,
                destination_start=DESTINATION,copy_store_pc=FIR_STORE_PC)),
            (old_op,dict(operation_address=OPERATION,read_pc=READ_PC,store_pc=STORE_PC,clobber_gate=PATH[-1],
                issued=True,completed=True,operation_board_store_validated=True,operation_global_store_observed=True,
                configuration_read_verified=True,configuration_board_store_validated=True,configuration_global_store_observed=True,
                known_mask=1,unknown_mask=0xFFFE,representative=1))):
            _guard(_matches(state,common|expected),'initial-order prior copy/operation history is missing')
        _guard(native_request._exact(old_op.get('operation_partial_word'),dict(representative=1,known_mask=1,unknown_mask=0xFFFE)),
            'previous operation upper15 uncertainty changed')
        expected_writes=[dict(index=n,address=DESTINATION+2*n,width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2],'little'),pc=FIR_STORE_PC)for n in range(16)]
        expected_cycle=[dict(direction=d,address=CONFIGURATION,width=2,value=v,pc=p)for d,p,v in
            (('read',0x080D8FDE,0x900),('write',0x080D8FE6,0x100),('read',0x080D8FE8,0x100),('write',0x080D8FF0,0x900))]
        _guard(type(third.get('captured_writes'))is list and len(third['captured_writes'])==16
            and all(native_request._exact(row,wanted)for row,wanted in zip(third['captured_writes'],expected_writes))
            and third.get('source_sha256')==hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest(),
            'the actual initial-order third16 ROM-derived output records changed')
        for state in(cycle,previous):
            _guard(_matches(state,common|dict(address=CONFIGURATION,completed=True,mcu_configuration_reads=2,
                mcu_configuration_writes=2,shared_configuration_word=0x900,shared_pending_operation_word=1))
                and type(state.get('captured_accesses'))is list and len(state['captured_accesses'])==4
                and all(native_request._exact(row,wanted)for row,wanted in zip(state['captured_accesses'],expected_cycle))
                and _sha(state.get('predecessor_history_sha256'))
                and 'pending_analog_ff_before_cleanup'not in state,
                'initial-order current/previous MED configuration records changed')
        candidate=cycle.get('initial_followup_request')
        _guard(_digest(candidate)==_digest(proof),'third MED lost its same sealed native request')
        native_request.validate(self,candidate,wt)
        _guard(cycle['predecessor_history_sha256']==_digest((third,previous,analog,low2,wt,afe)),
            'third MED is not bound to these actual initial-order parents')
        for key,wanted in(('captured_start',dict(address=OPERATION,width=2,value=1,pc=STORE_PC)),
            ('captured_configuration_read',dict(address=CONFIGURATION,width=2,value=0x900,pc=CONFIG_READ_PC)),
            ('captured_configuration_reassert',dict(address=CONFIGURATION,width=2,value=0x900,pc=CONFIG_STORE_PC))):
            _guard(native_request._exact(afe.get(key),wanted),'original pending AFE records changed')
        _guard(all(type(self.backing.get(a))is int and self.backing[a]==v for a,v in
            {0x80400000:0,OPERATION:1,CONFIGURATION:0x900,0x80500208:28}.items()),
            'actual shared AFE/analog backing changed')
        return _digest((third,cycle,previous,low2,wt,afe,analog,old_op))

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='MCU OUTPUT CONFINEMENT: third known-bit0 AAFEON OR1 echo; upper15 remain opaque',
            request_scope='third completed FIR/MED plus consumed fifth AM packet only; earlier operation unchanged',
            phase='second-stop-low2-cleared-before-pending-zero-dequeue',
            predecessor_history_sha256=self._parents)
        if self._issued:
            proof=self._second().get('initial_followup_request')
            if proof is not None:
                from copy import deepcopy
                state.update(initial_followup_request=deepcopy(proof),
                    phase='initial-order-second-stop-low2-cleared-before-pending-zero-dequeue')
        return state
