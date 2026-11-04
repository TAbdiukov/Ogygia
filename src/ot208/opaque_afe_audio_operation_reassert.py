"""One native AAFEON OR1 echo, upper15 opaque, with known configuration tail.

The existing pending MCU request establishes documented R/W bit0 only. Its
unknown lanes return solely to the same word, then native code overwrites R2
from known CON1. No engine status, reset completion, IRQ or DSP input is given.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_stop_object import followup_object
from .cold_first_tone_request import from_fir as cold_med_request,request_matches
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, WORD_COUNT, STORE_PC as FIR_STORE_PC


OPERATION, CONFIGURATION, FRAME_SP = 0x80400020, 0x80400024, 0x40005C14
READ_PC, STORE_PC, CONFIG_READ_PC, CONFIG_STORE_PC = 0x0818459C, 0x081845A2, 0x081845A4, 0x081845B0
KNOWN_MASK, UNKNOWN_MASK = 1, 0xFFFE
PATH = (0x0818459E, 0x081845A0, STORE_PC, CONFIG_READ_PC, 0x081845A6,
        0x081845A8, 0x081845AA, 0x081845AC, 0x081845AE, CONFIG_STORE_PC, 0x081845B2, 0x08184B36)
WINDOWS = ((0x0818458C, 0x34), (0x08184AF8, 0x10C), (0x080D9740, 0x54),
           (0x080D97CC, 0x2C), (0x080E8F38, 0x34))
COPIES = ((0x40003200, 0x0827F790, 0xE4), (0x40004A2C, 0x08280FBC, 0xC))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque AFE audio-operation reassert: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class OpaqueAFEAudioOperationReassert:
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 second_fir_snapshot, med_cycle_snapshot, afe_start_snapshot,
                 analog_power_snapshot, wt_stop_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque AFE operation reassert enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque AFE operation reassert requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Opaque AFE operation reassert unlocked image identity mismatch')
        if not isinstance(backing_dict, dict) or any(not callable(fn) for fn in
                (memory_read, registers, second_fir_snapshot, med_cycle_snapshot,
                 afe_start_snapshot, analog_power_snapshot, wt_stop_snapshot)):
            raise ValueError('Opaque AFE operation reassert requires shared backing and actual native parents')
        self.enabled, self.backing, self._read, self._regs = enabled, backing_dict, memory_read, registers
        self._second, self._cycle, self._afe = second_fir_snapshot, med_cycle_snapshot, afe_start_snapshot
        self._analog, self._wt = analog_power_snapshot, wt_stop_snapshot
        self._issued = self._completed = False
        self._board_op = self._global_op = self._config_read = self._board_config = self._global_config = False
        self._step = self._entry = self._frame = self._parents = self._last_pc = None
        self._pending_ff = None

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'native proof is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native operation echo, configuration tail, callback or caller changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native audio-frame caller or ARM thunk changed')

    def _pending_ff_proof(self, second, cycle, analog):
        _guard(all(isinstance(state, dict) for state in (second, cycle, analog)),
               'native operation predecessors must retain their actual snapshot records')
        key = 'pending_analog_ff_before_cleanup'
        if key not in second and key not in cycle:
            return None
        proof = second.get(key)
        expected = dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0,
            original_analog_snapshot_sha256=_digest(analog))
        _guard(isinstance(proof, dict) and cycle.get(key) == proof and _digest(cycle.get(key)) == _digest(proof)
               and all(type(proof.get(k)) is type(v) and proof[k] == v for k, v in expected.items())
               and all(type(word) is int for word in proof['register_queue_words'])
               and isinstance(proof.get('unissued_low2_snapshot_sha256'), str)
               and len(proof['unissued_low2_snapshot_sha256']) == 64
               and all(c in '0123456789abcdef' for c in proof['unissued_low2_snapshot_sha256'])
               and set(proof) == set(expected) | {'unissued_low2_snapshot_sha256'},
               'pendingFF requires the same immutable second-copy/configuration proof and original analog history')
        _guard(not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
            'partial_control_word', 'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
            'mcu_third_queued_ff_requests', 'captured_third_queued_ff')),
            'pendingFF cannot contain unexecuted partial clears or later queued outputs')
        return copy.deepcopy(proof)

    def _context(self, pending_ff=None):
        handle=followup_object(self._wt())
        med_request=cold_med_request(self,self._wt(),self._second())
        if pending_ff is None:
            pending_ff = getattr(self, '_pending_ff', None) is not None
        flags = b'\0\x01\0\x01\0\0\0\0' if pending_ff else b'\0\x01\0\0\0\0\0\0'
        queue = (1, 1, 0x80500208, 0xFF, 0, 0) if pending_ff else (2, 1, 0x80500208, 0xFF, 0x80500208, 0)
        _guard(self._ordinary(0x45B74, 8) == flags
               and self._ordinary(0x45B7C, 24) == struct.pack('<6I', *queue)
               and self._ordinary(0x45BAC, 40) == struct.pack('<10I',
                   0, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
               'the newly consumed third AM packet, pending zero queue or native request flags changed')
        _guard(self._ordinary(handle, 4) == b'\x03\0\x01\x64'
               and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
               and request_matches(self,med_request,self._second().get('cold_first_tone_request')),
               'the distinct second MED asset/parser/native playing handle changed')
        _guard(self._ordinary(FRAME_SP + 0x14, 20) == struct.pack('<5I', 0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
               and self._ordinary(FRAME_SP + 0x44, 4) == struct.pack('<I', 0x40003255),
               'native dequeued callback/dispatcher/copied-frame return chain changed')

    def _metadata(self):
        second, cycle, afe, analog, wt = self._second(), self._cycle(), self._afe(), self._analog(), self._wt()
        handle=followup_object(wt)
        proof = self._pending_ff_proof(second, cycle, analog)
        pending_ff = proof is not None
        if self._parents is not None:
            _guard(proof == getattr(self, '_pending_ff', None),
                   'the admitted analog scheduling proof changed during the operation echo')
        analog_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
            authored_configuration_word=0xFF if pending_ff else 0x1C, documented_rw_control_mask=0x1F)
        if not pending_ff:
            analog_expected['mcu_partial_low2_clears'] = 1
        for state, expected, name in (
            (second, dict(captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                          destination_start=DESTINATION, copy_store_pc=FIR_STORE_PC), 'completed second FIR'),
            (cycle, dict(address=CONFIGURATION, completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
                         shared_configuration_word=0x900, shared_pending_operation_word=1), 'completed MED configuration cycle'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                       mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE request'),
            (analog, analog_expected, 'pending firstFF' if pending_ff else 'pending partial analog output'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                      event_stage=7, native_state2_observed=True), 'spent first native stop')):
            _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        expected_writes = [dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(self._image[SOURCE - 0x08000000 + 2 * n:SOURCE - 0x08000000 + 2 * n + 2], 'little'),
            pc=FIR_STORE_PC) for n in range(WORD_COUNT)]
        expected_cycle = [dict(direction=direction, address=CONFIGURATION, width=2, value=value, pc=pc) for direction, pc, value in
            (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
             ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(second.get('captured_writes') == expected_writes
               and all(all(type(row.get(k)) is int for k in row) for row in second['captured_writes'])
               and cycle.get('captured_accesses') == expected_cycle
               and all(all(type(row.get(k)) is int for k in ('address', 'width', 'value', 'pc')) for row in cycle['captured_accesses']),
               'the exact second output prefix or MED900/100/900 transaction changed')
        for state, key, expected in (
            (afe, 'captured_start', dict(address=OPERATION, width=2, value=1, pc=STORE_PC)),
            (afe, 'captured_configuration_read', dict(address=CONFIGURATION, width=2, value=0x900, pc=CONFIG_READ_PC)),
            (afe, 'captured_configuration_reassert', dict(address=CONFIGURATION, width=2, value=0x900, pc=CONFIG_STORE_PC)),
            (analog, 'captured_request', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            *(((analog, 'captured_partial_low2_clear', dict(address=0x80500208, width=2, value=0x1C, pc=0x081842BC,
                 source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),) if not pending_ff else ()),
            (wt, 'invalidating_stop_write', dict(address=handle+1, width=1, value=0, pc=0x080E8F50)),
            (wt, 'captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt, 'captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(state.get(key) == expected and all(type(state[key].get(k)) is int for k in expected),
                   'preserved first-request or fresh native-open record changed')
        _guard((pending_ff or analog.get('partial_control_word') == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
               and all(type(self.backing.get(a)) is int and self.backing[a] == v for a, v in
                       {0x80400000: 0, OPERATION: 1, CONFIGURATION: 0x900, 0x80500208: 0xFF if pending_ff else 0x1C}.items()),
               'shared authored operation/configuration or opaque analog knowledge changed')
        _guard(cycle.get('predecessor_history_sha256') == _digest((second, afe, analog, wt)),
               'completed MED-cycle history no longer matches its actual preserved predecessors')
        return _digest((second, cycle, afe, analog, wt))

    def _unchanged(self):
        self._code()
        self._context()
        _guard(self._ordinary(FRAME_SP, 0x48) == self._frame and self._metadata() == self._parents,
               'native frame or pending-output history changed while reserved operation bits were live')

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if self.sequence_pending:
            _guard(all(type(v) is int for v in (address, width, pc, sp))
                   and (address, width, pc, sp) == (CONFIGURATION, 2, CONFIG_READ_PC, FRAME_SP)
                   and self._last_pc == CONFIG_READ_PC and not self._config_read
                   and self._board_op and self._global_op
                   and (r2 is None or type(r2) is int and r2 == 1),
                   'only the following known900 configuration read may clobber the opaque operation register')
            self._unchanged()
            self._config_read = True
            return 0x900
        if not self.enabled or address != OPERATION or self._issued:
            return None
        second, cycle = self._second(), self._cycle()
        if not (isinstance(second, dict) and second.get('mcu_copy_stores_complete') is True
                and isinstance(cycle, dict) and cycle.get('completed') is True):
            return None  # Earlier first-start phases keep their strict existing owner.
        _guard(all(type(v) is int for v in (address, width, pc, sp))
               and (address, width, pc, sp) == (OPERATION, 2, READ_PC, FRAME_SP),
               'only this second native halfword OR1 operation reassert is supported')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 0, 1: OPERATION, 2: 0x80000320, 3: 4, 4: 0, 5: 2,
                    6: 64, 7: 64, 13: FRAME_SP, 14: 0x08184B37}
        _guard(all(type(v) is int for v in entry) and self._regs(15) == READ_PC
               and all(entry[n] == v for n, v in expected.items())
               and (r2 is None or type(r2) is int and r2 == entry[2]),
               'native operation/callback operands, setup arguments or frame changed')
        self._code()
        proof = self._pending_ff_proof(second, cycle, self._analog())
        self._context(proof is not None)
        parents = self._metadata()
        self._entry, self._frame, self._parents = entry, self._ordinary(FRAME_SP, 0x48), parents
        self._pending_ff = proof
        self._issued, self._step = True, 0
        return 1  # Documented R/W bit0 only; all other15 bits remain opaque.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step, expected = self._step, list(self._entry)
        expected[2] = 1 if step < 4 else 0x240 if step == 5 else 0x900
        if step >= 1:
            expected[3] = 1
        if step >= 9:
            expected[0] = 0x900
        flags = 0x40000033 if step in (7, 8) else 0x33
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp))
               and pc == PATH[step] and self._regs(15) == pc
               and tuple(self._regs(n) for n in range(15)) == tuple(expected)
               and (r0, r1, r2, sp, cpsr) == (expected[0], OPERATION, expected[2], FRAME_SP, flags),
               'unknown operation bits escaped the exact same-word/configuration clobber path')
        self._unchanged()
        if step >= 3:
            _guard(self._board_op and self._global_op, 'operation echo lacks both Board and global store observations')
        if step >= 4:
            _guard(self._config_read, 'the real known configuration read has not clobbered R2')
        if step >= 10:
            _guard(self._board_config and self._global_config, 'configuration reassert lacks both accepted-store observations')
        self._last_pc = pc
        if step == len(PATH) - 1:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def _store(self, address, width, value, pc, sp):
        operation = pc == STORE_PC
        expected = (OPERATION, 2, 1, STORE_PC, FRAME_SP) if operation else (CONFIGURATION, 2, 0x900, CONFIG_STORE_PC, FRAME_SP)
        _guard(self.sequence_pending and all(type(v) is int for v in (address, width, value, pc, sp))
               and (address, width, value, pc, sp) == expected and self._last_pc == pc,
               'only the same-word OR1 echo and exact known900 configuration reassert are supported')
        self._unchanged()
        return operation

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        operation = self._store(address, width, value, pc, sp)
        _guard(not (self._board_op if operation else self._board_config), 'duplicate Board store observation')
        if operation:
            self._board_op = True
        else:
            self._board_config = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        operation = self._store(address, size, value, pc, self._regs(13))
        _guard(not (self._global_op if operation else self._global_config), 'duplicate global store observation')
        # Shared words already hold these representatives. Never replace the
        # original pending-request records or promote unknown upper15 to known.
        if operation:
            self._global_op = True
        else:
            self._global_config = True

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: one native known-bit0 AAFEON OR1 echo with upper15 opaque',
            operation_address=OPERATION, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=PATH[-1],
            issued=self._issued, sequence_pending=self.sequence_pending, completed=self._completed,
            operation_board_store_validated=self._board_op, operation_global_store_observed=self._global_op,
            configuration_read_verified=self._config_read,
            configuration_board_store_validated=self._board_config, configuration_global_store_observed=self._global_config,
            operation_partial_word=(dict(representative=1, known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK)
                                    if self._global_op else None),
            known_mask=KNOWN_MASK if self._issued else 0, unknown_mask=UNKNOWN_MASK if self._issued else 0xFFFF,
            representative=1 if self._issued else None,
            physical_engine_reset_samples_dsp_irqs_completion='UNKNOWN; none supplied',
            effects='same-word partial echo and known900 configuration only; original pending-start history unchanged',
            future_reads_requests_and_reconfiguration='unsupported; diagnostic')
        proof = getattr(self, '_pending_ff', None)
        if proof is not None:
            state['pending_analog_ff_before_cleanup'] = copy.deepcopy(proof)
        if self._issued:
            cold=self._second().get('cold_first_tone_request')
            if cold is not None:state['cold_first_tone_request']=copy.deepcopy(cold)
        return state
