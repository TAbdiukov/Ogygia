"""One third native838 output; no delivery, readback or DSP input is supplied."""
import copy
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .sherif import audio_map_digest
from .vbi_second_audio_notification import VBISecondAudioNotification, COPIES, _digest
from .vbi_pending_audio_notification import PORT, STORE_PC, FRAME_SP, IDLE_ROW, CODE_WINDOWS, PREFIX_OUTPUTS
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC as FIR_STORE_PC
from .afe_third_med_configuration_cycle import _matches, _sha
from . import third_tone_native_request as native_request


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 third VBI audio notification: ' + detail)


class VBIThirdAudioNotification(VBISecondAudioNotification):
    def __init__(self, firmware_data, *, memory_read, registers, third_operation_snapshot,
                 third_fir_snapshot, third_med_snapshot, previous_vbi_snapshot,
                 first_vbi_snapshot, second_wt_snapshot, afe_start_snapshot,
                 analog_power_snapshot, second_low2_snapshot, sherif_snapshot,
                 sherif_words, enabled=False):
        if any(not callable(fn) for fn in (previous_vbi_snapshot, analog_power_snapshot, second_low2_snapshot)):
            raise ValueError('Third VBI notification requires preserved previous-VBI/analog/second-clear callbacks')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            operation_reassert_snapshot=third_operation_snapshot, second_fir_snapshot=third_fir_snapshot,
            med_cycle_snapshot=third_med_snapshot, afe_start_snapshot=afe_start_snapshot,
            first_vbi_snapshot=first_vbi_snapshot, wt_stop_snapshot=second_wt_snapshot,
            sherif_snapshot=sherif_snapshot, sherif_words=sherif_words, enabled=enabled)
        self._previous, self._analog, self._low2 = previous_vbi_snapshot, analog_power_snapshot, second_low2_snapshot

    def _context(self, sp):
        request,proof=native_request.from_fir(self,self._wt(),self._second())
        handle=proof['handle_address']if proof is not None else 0x12748
        queue=((4,3,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if proof is not None else
            (3,2,0x80500208,255,0x80500208,255,0x80500208,0,0,0))
        expected = {0: 0x838, 1: 0x80320000, 2: 10, 3: 10, 4: 0x360, 5: 2, 6: 0x40, 7: 0x40,
                    13: FRAME_SP, 14: 0x08184B83, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(type(self._regs(n)) is int and self._regs(n) == v
            for n, v in expected.items()), 'native third-notification operands or callback caller changed')
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*queue)
            and self._ordinary(0x45BAC, 56) == struct.pack('<14I',
                0, 0, 5, 5, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
            'the fifth consumed AM callback, actual flags or FF/FF/pending-zero queue3/2 changed')
        _guard(self._ordinary(handle, 4) == b'\x03\0\x01\x64'
            and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and (proof is not None or native_request.request_matches(self,request,proof)),
            'the active Wood_mid parameters, MED request or playing handle changed')
        _guard(self._ordinary(FRAME_SP + 0x14, 20) == struct.pack('<5I', 0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
            and self._ordinary(FRAME_SP + 0x44, 4) == struct.pack('<I', 0x40003255),
            'native callback/dispatcher/copied-frame return chain changed')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native audio/idle/WTDMA/caller code or source row changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native callback caller or ARM thunk changed')

    def _parents(self):
        operation, third, med, previous, first, wt, afe, analog, low2 = (
            self._operation(), self._second(), self._cycle(), self._previous(), self._first(),
            self._wt(), self._afe(), self._analog(), self._low2())
        if third.get('initial_followup_request')is not None:
            return self._initial_parents(operation,third,med,previous,first,wt,afe,analog,low2)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        for state, expected, name in (
            (operation, dict(issued=True, completed=True, operation_address=0x80400020,
                read_pc=0x0818459C, store_pc=0x081845A2, clobber_gate=0x08184B36,
                operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True,
                configuration_global_store_observed=True, known_mask=1, unknown_mask=0xFFFE, representative=1,
                phase='second-stop-low2-cleared-before-pending-zero-dequeue'), 'completed third opaque OP echo'),
            (third, dict(captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                destination_start=DESTINATION, copy_store_pc=FIR_STORE_PC,
                phase='second-stop-low2-cleared-before-pending-zero-dequeue'), 'third FIR'),
            (med, dict(address=0x80400024, completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=0x900, shared_pending_operation_word=1,
                phase='second-stop-low2-cleared-before-pending-zero-dequeue'), 'third MED configuration cycle'),
            (previous, dict(mcu_notification_requests=1, pending_notification=True), 'preserved second838'),
            (first, dict(mcu_notification_requests=1, pending_notification=True), 'preserved first838'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                event_stage=7, native_state2_observed=True), 'spent second WT stop'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE'),
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0x1C, documented_rw_control_mask=0x1F,
                mcu_pending_ff_restart_requests=1, mcu_second_shutdown_low2_clears=1), 'actual FF/FF/second1C history'),
            (low2, dict(issued=True, completed=True, board_store_validated=True, global_store_observed=True,
                address=0x80500208, read_pc=0x081842AC, store_pc=0x081842BC, clobber_gate=0x081842C4,
                known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'completed second low2 clear')):
            _guard(_matches(state, common | expected), 'actual ' + name + ' predecessor is missing or changed')
        _guard(_matches(operation.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE))
            and _sha(operation.get('predecessor_history_sha256')),
            'the third operation echo must retain its unknown upper15 and exact parent digest')
        expected_writes = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2], 'little'),
            pc=FIR_STORE_PC) for n in range(16)]
        expected_cycle = [dict(direction=d, address=0x80400024, width=2, value=v, pc=p) for d, p, v in
            (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
             ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(third.get('captured_writes') == expected_writes
            and all(all(type(row.get(k)) is int for k in row) for row in third['captured_writes'])
            and third.get('source_sha256') == hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and _sha(third.get('predecessor_history_sha256'))
            and med.get('captured_accesses') == expected_cycle
            and all(all(type(row.get(k)) is type(v) for k, v in expected.items())
                for row, expected in zip(med['captured_accesses'], expected_cycle))
            and _sha(med.get('predecessor_history_sha256')),
            'the third16 FIR outputs or four authored configuration records changed')
        for state, key, expected in (
            (afe, 'captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
            (afe, 'captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
            (afe, 'captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0)),
            (analog, 'captured_request', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog, 'captured_pending_ff_restart', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog, 'captured_second_shutdown_low2_clear', dict(address=0x80500208, width=2, value=0x1C,
                pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),
            (wt, 'invalidating_stop_write', dict(address=0x12749, width=1, value=0, pc=0x080E8F50)),
            (wt, 'captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt, 'captured_pending_vbi839', dict(address=PORT, width=2, value=0x839, pc=0x080D9844))):
            _guard(_matches(state.get(key), expected) and set(state[key]) == set(expected),
                   'preserved AFE, native analog, second839/control3 or fresh-open history changed')
        _guard(analog.get('partial_control_word') == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
            and not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                'mcu_third_queued_ff_requests', 'captured_third_queued_ff'))
            and _matches(wt.get('request'), dict(source='continuously-observed-second-native-store',
                address=0x12749, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(wt['virtual_inputs'])),
            'analog uncertainty or the distinct spent second-stop inputs changed')
        for state in (first, previous):
            request = state.get('captured_request')
            _guard(_matches(request, dict(address=PORT, width=2, value=0x838, pc=STORE_PC))
                and isinstance(request.get('proof'), dict), 'earlier838 request/history proof is missing or changed')
        _guard(first['captured_request']['proof'].get('afe_start_pending') is True,
            'the original838 pending-start proof changed')
        prior = previous['captured_request']['proof']
        _guard(_sha(prior.get('predecessor_history_sha256'))
            and type(prior.get('native_prefix_final_write_count')) is int
            and prior['native_prefix_final_write_count'] >= 9
            and _matches(prior, dict(retained_mcu_playback_control=3))
            and isinstance(previous.get('pending_analog_ff_before_cleanup'), dict)
            and _digest(previous['pending_analog_ff_before_cleanup']) == _digest(prior.get('pending_analog_ff_before_cleanup')),
            'the preceding838 absolute cursor or immutable pendingFF phase proof changed')
        self._pending_ff_proof(previous, previous, previous)  # Validate the preserved historical proof's exact shape/types.
        saved = wt['request'].get('parents')
        _guard(isinstance(saved, dict) and saved.get('vbi') == _digest(first) and saved.get('afe') == _digest(afe),
            'original AFE/838 records no longer match the genuine continuously observed second-stop request')
        return _digest((operation, third, med, previous, first, wt, afe, analog, low2)), prior

    def _initial_parents(self,operation,third,med,previous,first,wt,afe,analog,low2):
        _,proof=native_request.from_fir(self,wt,third)
        native_request.validate_cleanup(proof,analog,low2,wt,afe)
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        for state,expected in((operation,dict(issued=True,completed=True,operation_address=0x80400020,
                read_pc=0x0818459C,store_pc=0x081845A2,clobber_gate=0x08184B36,
                operation_board_store_validated=True,operation_global_store_observed=True,
                configuration_read_verified=True,configuration_board_store_validated=True,
                configuration_global_store_observed=True,known_mask=1,unknown_mask=0xFFFE,representative=1)),
            (third,dict(captured_halfwords=16,mcu_copy_stores_complete=True,source_address=SOURCE,
                destination_start=DESTINATION,copy_store_pc=FIR_STORE_PC)),
            (med,dict(address=0x80400024,completed=True,mcu_configuration_reads=2,mcu_configuration_writes=2,
                shared_configuration_word=0x900,shared_pending_operation_word=1)),
            (previous,dict(mcu_notification_requests=1,pending_notification=True)),
            (first,dict(mcu_notification_requests=1,pending_notification=True))):
            _guard(_matches(state,common|expected),'actual initial-order operation/copy/MED/earlier838 history changed')
        for state in(operation,med):
            candidate=state.get('initial_followup_request')
            _guard(_digest(candidate)==_digest(proof),'third output parents do not retain the same sealed native request')
            native_request.validate(self,candidate,wt)
            _guard(_sha(state.get('predecessor_history_sha256')),'third output predecessor digest is missing')
        _guard(native_request._exact(operation.get('operation_partial_word'),dict(representative=1,known_mask=1,unknown_mask=0xFFFE)),
            'third operation lost unknown upper15')
        expected_writes=[dict(index=n,address=DESTINATION+2*n,width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2],'little'),pc=FIR_STORE_PC)for n in range(16)]
        expected_cycle=[dict(direction=d,address=0x80400024,width=2,value=v,pc=p)for d,p,v in
            (('read',0x080D8FDE,0x900),('write',0x080D8FE6,0x100),('read',0x080D8FE8,0x100),('write',0x080D8FF0,0x900))]
        _guard(type(third.get('captured_writes'))is list and len(third['captured_writes'])==16
            and all(native_request._exact(row,wanted)for row,wanted in zip(third['captured_writes'],expected_writes))
            and third.get('source_sha256')==hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and type(med.get('captured_accesses'))is list and len(med['captured_accesses'])==4
            and all(native_request._exact(row,wanted)for row,wanted in zip(med['captured_accesses'],expected_cycle)),
            'third source-derived16 outputs or four authored configuration records changed')
        for state in(first,previous):
            record=state.get('captured_request')
            _guard(type(record)is dict and _matches(record,dict(address=PORT,width=2,value=0x838,pc=STORE_PC))
                and type(record.get('proof'))is dict,'preserved actual earlier838 output is missing')
        _guard(first['captured_request']['proof'].get('afe_start_pending')is True,
            'original838 pending-start proof changed')
        prior=previous['captured_request']['proof']
        _guard(_sha(prior.get('predecessor_history_sha256'))
            and type(prior.get('native_prefix_final_write_count'))is int and prior['native_prefix_final_write_count']>=9
            and _matches(prior,dict(retained_mcu_playback_control=3))
            and 'pending_analog_ff_before_cleanup'not in previous
            and 'pending_analog_ff_before_cleanup'not in prior,
            'the earlier initial-order838 prefix/cursor history changed or imported pendingFF')
        saved=wt['request'].get('parents')
        _guard(type(saved)is dict and saved.get('vbi')==_digest(first)and saved.get('afe')==_digest(afe),
            'original838/AFE no longer match the actual second-stop source')
        return _digest((operation,third,med,previous,first,wt,afe,analog,low2)),prior

    def _prefix(self, previous):
        state, words = self._sherif(), self._words()
        _guard(_matches(state, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256)),
            'the authoritative MCU SHERIF owner is inactive')
        _guard(isinstance(words, dict) and all(type(a) is int and 0 <= a <= 0xFFFFFFFF
            and type(v) is int and 0 <= v <= 0xFFFF for a, v in words.items()),
            'the full known MCU-authored map is missing or ill-typed')
        digest = hashlib.sha256(b''.join(struct.pack('<IH', a, v) for a, v in sorted(words.items()))).hexdigest()
        # The receive job updates the native frame tables between playbacks.
        # Older proofs contain only the full map digest and still require equality.
        audio_digest = audio_map_digest(words)
        same_parameters = (previous['audio_map_sha256'] == audio_digest if 'audio_map_sha256' in previous
            else previous.get('sherif_known_words_sha256') == digest)
        _guard(type(state.get('known_word_count')) is int and state['known_word_count'] == len(words)
            and state.get('full_known_words_sha256') == digest
            and _sha(previous.get('sherif_known_words_sha256'))
            and type(previous.get('sherif_known_word_count')) is int
            and previous['sherif_known_word_count'] == len(words) and same_parameters,
            'the actual map differs from its authoritative or retained same-parameter proof')
        row = struct.unpack_from('<3H', self._image, IDLE_ROW - 0x08000000)
        prefix, recent_prefix = [], []
        for n, (address, value, pc) in enumerate(PREFIX_OUTPUTS):
            value = row[n-5] if value is None else value
            _guard(type(words.get(address)) is int and words[address] == value,
                'a source-derived native audio/idle parameter is absent, partial or changed')
            prefix.append(dict(address=address, width=2, value=value, pc=pc))
            recent_prefix.append(dict(operation='write', address=address, width=2, pc=pc))
        _guard(previous.get('native_parameter_prefix') == prefix
            and all(all(type(record.get(k)) is int for k in ('address', 'width', 'value', 'pc'))
                for record in previous['native_parameter_prefix']), 'the preserved second838 source prefix changed')
        recent = state.get('recent')
        _guard(isinstance(recent, list) and len(recent) >= 10
            and recent[-10] == dict(operation='read', address=0x50000230, width=2)
            and recent[-9:] == recent_prefix
            and all(all(type(record.get(k)) is int for k in ('address', 'width', 'pc')) for record in recent[-9:]),
            'the fresh actual nine-store suffix after its native frame-control read is missing or reordered')
        writes = state.get('counts', {}).get('writes') if isinstance(state.get('counts'), dict) else None
        old_cursor = previous['native_prefix_final_write_count']
        _guard(type(writes) is int and writes >= old_cursor + 9
            and type(words.get(0x5800041C)) is int and words[0x5800041C] == 3,
            'fresh absolute MCU output cursor or retained control3 changed; no reply0/2 is authority')
        return dict(native_parameter_prefix=prefix, sherif_known_words_sha256=digest,
            audio_map_sha256=audio_digest, sherif_known_word_count=len(words), native_prefix_final_write_count=writes,
            previous_prefix_final_write_count=old_cursor, retained_mcu_playback_control=3)

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the third output is pending; fourth notifications/retries remain unsupported')
            return False
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        operation = self._operation()
        if not (isinstance(operation, dict) and operation.get('completed') is True):
            return False
        _guard(all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (PORT, 2, 0x838, STORE_PC),
            'only this exact third native halfword838 output is captured')
        self._context(sp)
        parents, previous = self._parents()
        proof = self._prefix(previous)
        proof['predecessor_history_sha256'] = parents
        descriptor=self._second().get('initial_followup_request')
        if descriptor is not None:proof['initial_followup_request']=copy.deepcopy(descriptor)
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'third notification readback/self-clear/status remains UNKNOWN')
        return None

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED third MCU838 output; physical VBI delivery UNKNOWN',
            mcu_notification_requests=int(self._request is not None), pending_notification=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            phase='second-stop-low2-cleared-before-pending-zero-dequeue',
            previous_notifications_and_input_histories='preserved separately; none reset or completed',
            physical_status_irq_delivery_dsp_acknowledgements='UNKNOWN; none generated or supplied',
            playback_control='retained MCU3; no zero, response2 or additional input',
            further_notifications_reads_and_retries='unsupported; diagnostic')
        if self._request is not None:
            descriptor=self._request['proof'].get('initial_followup_request')
            if descriptor is not None:
                state.update(initial_followup_request=copy.deepcopy(descriptor),
                    phase='initial-order-second-stop-low2-cleared-before-pending-zero-dequeue')
        return state
