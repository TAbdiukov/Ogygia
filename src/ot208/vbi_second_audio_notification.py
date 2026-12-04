"""Capture one second native838 output; earlier notifications stay pending.

The fresh CPU callback and nine actual SHERIF stores establish this output.
No DSP notification delivery, status, control zero, reply or IRQ is generated.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .sherif import audio_map_digest
from .wt_stop_object import followup_object
from .cold_first_tone_request import from_fir as cold_med_request,request_matches
from .vbi_pending_audio_notification import PORT, STORE_PC, FRAME_SP, IDLE_ROW, CODE_WINDOWS, PREFIX_OUTPUTS
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC as FIR_STORE_PC


COPIES = ((0x40003200, 0x0827F790, 0xE4), (0x40004A2C, 0x08280FBC, 0xC))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second VBI audio notification: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class VBISecondAudioNotification:
    def __init__(self, firmware_data, *, memory_read, registers,
                 operation_reassert_snapshot, second_fir_snapshot, med_cycle_snapshot,
                 afe_start_snapshot, first_vbi_snapshot, wt_stop_snapshot,
                 sherif_snapshot, sherif_words, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Second VBI notification enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Second VBI notification requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Second VBI notification unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, operation_reassert_snapshot,
                second_fir_snapshot, med_cycle_snapshot, afe_start_snapshot, first_vbi_snapshot,
                wt_stop_snapshot, sherif_snapshot, sherif_words)):
            raise ValueError('Second VBI notification requires actual native/output/SHERIF provenance callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._operation, self._second, self._cycle = operation_reassert_snapshot, second_fir_snapshot, med_cycle_snapshot
        self._afe, self._first, self._wt = afe_start_snapshot, first_vbi_snapshot, wt_stop_snapshot
        self._sherif, self._words = sherif_snapshot, sherif_words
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

    def _pending_ff_proof(self, operation, second, cycle):
        key = 'pending_analog_ff_before_cleanup'
        present = [isinstance(state, dict) and key in state for state in (operation, second, cycle)]
        if not any(present):
            return None
        _guard(all(present), 'pendingFF phase must be preserved by the FIR, MED cycle and operation echo')
        proof = second[key]
        expected = dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0)
        hashes = ('original_analog_snapshot_sha256', 'unissued_low2_snapshot_sha256')
        _guard(isinstance(proof, dict)
               and all(type(proof.get(k)) is type(v) and proof[k] == v for k, v in expected.items())
               and all(type(word) is int for word in proof['register_queue_words'])
               and all(isinstance(proof.get(k), str) and len(proof[k]) == 64
                       and all(c in '0123456789abcdef' for c in proof[k]) for k in hashes)
               and set(proof) == set(expected) | set(hashes)
               and operation[key] == proof and cycle[key] == proof
               and _digest(operation[key]) == _digest(proof) and _digest(cycle[key]) == _digest(proof),
               'pendingFF phase proof is malformed, mixed or no longer matches the completed native prefix')
        return copy.deepcopy(proof)

    def _context(self, sp, pending_ff):
        handle=followup_object(self._wt())
        med_request=cold_med_request(self,self._wt(),self._second())
        expected = {0: 0x838, 1: 0x80320000, 2: 10, 3: 10, 4: 0x360, 5: 2, 6: 0x40, 7: 0x40,
                    13: FRAME_SP, 14: 0x08184B83, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(type(self._regs(n)) is int and self._regs(n) == v
                for n, v in expected.items()), 'native second-notification operands or callback caller changed')
        flags = b'\0\x01\0\x01\0\0\0\0' if pending_ff else b'\0\x01\0\0\0\0\0\0'
        queue = (1, 1, 0x80500208, 0xFF, 0, 0) if pending_ff else (2, 1, 0x80500208, 0xFF, 0x80500208, 0)
        _guard(self._ordinary(0x45B74, 8) == flags
               and self._ordinary(0x45B7C, 24) == struct.pack('<6I', *queue)
               and self._ordinary(0x45BAC, 40) == struct.pack('<10I',
                   0, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
               'the third consumed AM callback, prior packets or selected analog-queue phase changed')
        _guard(self._ordinary(handle, 4) == b'\x03\0\x01\x64'
               and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
               and request_matches(self,med_request,self._second().get('cold_first_tone_request')),
               'the distinct Wood_mid native MED request or playing handle changed')
        _guard(self._ordinary(FRAME_SP + 0x14, 20) == struct.pack('<5I', 0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
               and self._ordinary(FRAME_SP + 0x44, 4) == struct.pack('<I', 0x40003255),
               'native callback/dispatcher/copied-frame return chain changed')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native audio/idle/WTDMA/caller code or selected ROM row changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native callback caller or ARM thunk changed')

    def _parents(self, pending_ff):
        operation, second, cycle, afe, first, wt = self._operation(), self._second(), self._cycle(), self._afe(), self._first(), self._wt()
        handle=followup_object(wt)
        _guard(self._pending_ff_proof(operation, second, cycle) == pending_ff,
               'the selected analog phase changed while checking notification provenance')
        for state, expected, name in (
            (operation, dict(issued=True, completed=True, operation_address=0x80400020,
                read_pc=0x0818459C, store_pc=0x081845A2, clobber_gate=0x08184B36,
                operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True,
                configuration_global_store_observed=True, known_mask=1, unknown_mask=0xFFFE), 'completed opaque OP echo'),
            (second, dict(captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                destination_start=DESTINATION, copy_store_pc=FIR_STORE_PC), 'second FIR'),
            (cycle, dict(address=0x80400024, completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
                shared_configuration_word=0x900, shared_pending_operation_word=1), 'second MED configuration cycle'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE'),
            (first, dict(mcu_notification_requests=1, pending_notification=True), 'original pending838'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                event_stage=7, native_state2_observed=True), 'spent first WT stop')):
            _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('sequence_pending') is False
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                   'actual ' + name + ' predecessor is missing or changed')
        _guard(operation.get('operation_partial_word') == dict(representative=1, known_mask=1, unknown_mask=0xFFFE),
               'the second operation echo must retain all unknown upper15 bits')
        expected_writes = [dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(self._image[SOURCE - 0x08000000 + 2 * n:SOURCE - 0x08000000 + 2 * n + 2], 'little'),
            pc=FIR_STORE_PC) for n in range(16)]
        expected_cycle = [dict(direction=direction, address=0x80400024, width=2, value=value, pc=pc) for direction, pc, value in
            (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100), ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(second.get('captured_writes') == expected_writes
               and all(all(type(row.get(k)) is int for k in row) for row in second['captured_writes'])
               and cycle.get('captured_accesses') == expected_cycle
               and all(all(type(row.get(k)) is int for k in ('address', 'width', 'value', 'pc')) for row in cycle['captured_accesses']),
               'the exact second FIR/900-100-900 output histories changed')
        for state, key, expected in (
            (afe, 'captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
            (afe, 'captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
            (afe, 'captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0)),
            (wt, 'invalidating_stop_write', dict(address=handle+1, width=1, value=0, pc=0x080E8F50)),
            (wt, 'captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt, 'captured_pending_vbi839', dict(address=PORT, width=2, value=0x839, pc=0x080D9844))):
            _guard(state.get(key) == expected and all(type(state[key].get(k)) is int for k in expected),
                   'original AFE/839/control3 or later native-open history changed')
        original = first.get('captured_request')
        _guard(isinstance(original, dict) and all(type(original.get(k)) is int and original[k] == v for k, v in
                   dict(address=PORT, width=2, value=0x838, pc=STORE_PC).items())
               and isinstance(original.get('proof'), dict) and original['proof'].get('afe_start_pending') is True,
               'the original838 request and pending-start proof must remain intact')
        saved_parents = wt.get('request', {}).get('parents') if isinstance(wt.get('request'), dict) else None
        _guard(isinstance(wt.get('request'), dict) and wt['request'].get('source') == 'continuously-observed-native-store'
               and isinstance(saved_parents, dict) and saved_parents.get('vbi') == _digest(first)
               and saved_parents.get('afe') == _digest(afe),
               'the original AFE/838 snapshots no longer match the continuously recorded first-stop history')
        return _digest((operation, second, cycle, afe, first, wt)), original['proof']

    def _prefix(self, original):
        state, words = self._sherif(), self._words()
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('active') is True
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256,
               'the actual authoritative MCU SHERIF owner is not active')
        _guard(isinstance(words, dict) and all(type(a) is int and 0 <= a <= 0xFFFFFFFF
               and type(v) is int and 0 <= v <= 0xFFFF for a, v in words.items()),
               'the fully known MCU-authored map is incomplete or ill-typed')
        digest = hashlib.sha256(b''.join(struct.pack('<IH', a, v) for a, v in sorted(words.items()))).hexdigest()
        _guard(type(state.get('known_word_count')) is int and state['known_word_count'] == len(words)
               and state.get('full_known_words_sha256') == digest
               and type(original.get('sherif_known_word_count')) is int and len(words) > original['sherif_known_word_count']
               and isinstance(original.get('sherif_known_words_sha256'), str)
               and len(original['sherif_known_words_sha256']) == 64 and digest != original['sherif_known_words_sha256'],
               'the current full map and preserved earlier838 proof are inconsistent or stale')
        row = struct.unpack_from('<3H', self._image, IDLE_ROW - 0x08000000)
        prefix, recent_prefix = [], []
        for n, (address, value, pc) in enumerate(PREFIX_OUTPUTS):
            value = row[n - 5] if value is None else value
            _guard(type(words.get(address)) is int and words[address] == value,
                   'a native audio/idle parameter is absent, partial or changed')
            prefix.append(dict(address=address, width=2, value=value, pc=pc))
            recent_prefix.append(dict(operation='write', address=address, width=2, pc=pc))
        _guard(original.get('native_parameter_prefix') == prefix and all(
                   all(type(record.get(k)) is int for k in ('address', 'width', 'value', 'pc'))
                   for record in original['native_parameter_prefix']),
               'the retained first838 prefix no longer describes its original source-derived parameters')
        recent = state.get('recent')
        _guard(isinstance(recent, list) and len(recent) >= 10
               and recent[-10] == dict(operation='read', address=0x50000230, width=2)
               and recent[-9:] == recent_prefix
               and all(all(type(record.get(k)) is int for k in ('address', 'width', 'pc')) for record in recent[-9:]),
               'the current native nine-store suffix after its frame-control read is missing, reordered or stale')
        writes = state.get('counts', {}).get('writes') if isinstance(state.get('counts'), dict) else None
        _guard(type(writes) is int and writes >= 9 and type(words.get(0x5800041C)) is int and words[0x5800041C] == 3,
               'the actual absolute output cursor or retained MCU control3 changed; no virtual0/2 is authority')
        return dict(native_parameter_prefix=prefix, sherif_known_words_sha256=digest,
                    audio_map_sha256=audio_map_digest(words), sherif_known_word_count=len(words),
                    native_prefix_final_write_count=writes,
                    retained_mcu_playback_control=3)

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the second output is already pending; third notifications/retries remain unsupported')
            return False
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        operation = self._operation()
        if not (isinstance(operation, dict) and operation.get('completed') is True):
            return False  # Earlier first-notification phases retain their actual owner.
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (PORT, 2, 0x838, STORE_PC),
               'only this exact second native halfword838 output is captured')
        pending_ff = self._pending_ff_proof(operation, self._second(), self._cycle())
        self._context(sp, pending_ff)
        parents, first_proof = self._parents(pending_ff)
        proof = self._prefix(first_proof)
        proof['predecessor_history_sha256'] = parents
        if pending_ff is not None:
            proof['pending_analog_ff_before_cleanup'] = pending_ff
        cold=self._second().get('cold_first_tone_request')
        if cold is not None:proof['cold_first_tone_request']=copy.deepcopy(cold)
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'second notification readback/self-clear/status remains UNKNOWN')
        return None

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED second MCU838 output; physical VBI delivery UNKNOWN',
            mcu_notification_requests=int(self._request is not None), pending_notification=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            first838_and839_history='preserved separately; no previous request/input token reset or completed',
            physical_status_irq_delivery_dsp_acknowledgements='UNKNOWN; none generated or supplied',
            playback_control='retained MCU3; no zero, response2 or extra input',
            third_notifications_reads_and_retries='unsupported; diagnostic')
        if self._request is not None:
            proof = self._request['proof'].get('pending_analog_ff_before_cleanup')
            if proof is not None:
                state['pending_analog_ff_before_cleanup'] = copy.deepcopy(proof)
            cold=self._request['proof'].get('cold_first_tone_request')
            if cold is not None:state['cold_first_tone_request']=copy.deepcopy(cold)
        return state

    def trace_snapshot(self):
        return self.snapshot()
