"""One idle0/start2 convention for each separately recorded native keytone.

Earlier budgets remain independent. Queue slots and counters are joined to the
actual programming epoch; no key code, GUI screen or retained word creates credit.
"""
from copy import deepcopy
import hashlib
import struct
from types import MethodType

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import keytone_wait_timer_pair_matches
from .virtual_keytone_start import (VirtualKeytoneStart, ADDRESS, REQUEST_PC, FRAME_SP,
    MED_TCB, CODE_WINDOWS, SAVED_RETURNS, _digest)
from .virtual_keytone_cycle import VirtualKeytoneCycle, _matches, _sha
from .virtual_second_keytone_start import VirtualSecondKeytoneStart
from .dsp_upsample_fir_copy import SOURCE, DESTINATION, STORE_PC as FIR_PC
from .vbi_pending_audio_notification import PREFIX_OUTPUTS, IDLE_ROW
from . import game_midi_request, keytone_pending_tone
from . import keytone_epoch_request


def _guard(condition, detail):
    if not condition: raise Trap('Unsupported OT208 fresh keytone epoch: '+detail)


class VirtualKeytoneEpoch(VirtualKeytoneCycle):
    def __init__(self, firmware_data, *, cycle_serial, memory_read, registers, authored_word,
                 sherif_snapshot, programming_snapshot, shutdown_snapshot, analog_power_snapshot,
                 stop_snapshot, prior_stop_snapshots, prior_start_snapshots, initial_ack_snapshot,
                 afe_start_snapshot, device_clock, sherif_write_count=None, queued_zero_snapshot=None,
                 queued_ff_snapshot=None, enabled=False):
        if (type(cycle_serial) is not int or cycle_serial < 4
            or type(prior_stop_snapshots) is not tuple or type(prior_start_snapshots) is not tuple
            or len(prior_stop_snapshots) != cycle_serial-1 or len(prior_start_snapshots) != cycle_serial-1
            or any(not callable(fn) for fn in (*prior_stop_snapshots, *prior_start_snapshots,
                programming_snapshot, shutdown_snapshot, analog_power_snapshot))):
            raise ValueError('Fresh keytone epoch needs its integer descriptor and every prior independent stop/start source')
        VirtualKeytoneStart.__init__(self, firmware_data, memory_read=memory_read, registers=registers,
            authored_word=authored_word, sherif_snapshot=sherif_snapshot,
            second_vbi_snapshot=programming_snapshot, operation_snapshot=programming_snapshot,
            med_cycle_snapshot=programming_snapshot, second_fir_snapshot=programming_snapshot,
            afe_start_snapshot=afe_start_snapshot, initial_ack_snapshot=initial_ack_snapshot,
            wt_stop_snapshot=stop_snapshot, device_clock=device_clock, sherif_write_count=sherif_write_count,
            queued_zero_snapshot=queued_zero_snapshot, queued_ff_snapshot=queued_ff_snapshot, enabled=enabled)
        self.cycle_serial = cycle_serial
        self._program, self._shutdown, self._analog = programming_snapshot, shutdown_snapshot, analog_power_snapshot
        self._prior_stops, self._prior_starts = prior_stop_snapshots, prior_start_snapshots
        self._pre = self._accepted_request = self._request_commit = None

    def _ready(self):
        return _matches(self._program(), dict(cycle_serial=self.cycle_serial+1, phase='complete', completed=True))

    def _same_programming_map(self, state, proof):
        audio_hash = proof.get('audio_map_sha256')
        return super()._same_programming_map(state, proof) or (
            _sha(audio_hash) and state.get('audio_map_sha256') == audio_hash)

    def _program_proof(self, program, analog, stop):
        pending_tone=keytone_pending_tone.closure(self,program=program,analog=analog,stop=stop)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        _guard(_matches(program, common | dict(cycle_serial=self.cycle_serial+1, completed=True,
            phase='complete', invalidating_native_observation=None)), 'this actual native programming epoch is incomplete')
        request, enqueue, dequeue, notification = (program.get(k) for k in
            ('captured_native_request', 'captured_am_enqueue', 'captured_am_dequeue', 'captured_notification'))
        _guard(_matches(request, dict(source='continuously-observed-native-programming-store',
            cycle_serial=self.cycle_serial+1, address=DESTINATION, width=2, pc=FIR_PC))
            and isinstance(enqueue, dict) and isinstance(dequeue, dict)
            and _matches(notification, dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86)),
            'actual native copy/enqueue/dequeue/838 records are absent')
        proof = notification.get('proof')
        _guard(_matches(proof, dict(cycle_serial=self.cycle_serial+1, retained_mcu_playback_control=3)),
            'current native838 is not this programming descriptor')
        for key, source in (('request_sha256', 'captured_native_request'), ('enqueue_sha256', 'captured_am_enqueue'),
            ('dequeue_sha256', 'captured_am_dequeue'), ('fir_sha256', 'fir'), ('med_sha256', 'med'), ('operation_sha256', 'operation')):
            _guard(proof.get(key) == _digest(program.get(source)), 'current programming proof detached from '+source)
        fir, med, op = (program.get(k) for k in ('fir', 'med', 'operation'))
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2], 'little'), pc=FIR_PC)
            for n in range(16)]
        _guard(_matches(fir, common | dict(captured_halfwords=16, mcu_copy_stores_complete=True,
            source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=FIR_PC))
            and fir.get('captured_writes') == expected_fir
            and fir.get('source_sha256') == hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and _matches(med, common | dict(completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
                shared_configuration_word=0x93C if pending_tone else 0x900, shared_pending_operation_word=1))
            and _matches(op, common | dict(issued=True, completed=True, known_mask=1, unknown_mask=0xFFFE,
                operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True, configuration_global_store_observed=True))
            and _matches(op.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE)),
            'current native FIR/MED/opaque-operation work is incomplete or unknown lanes changed')
        high,low=(0x93C,0x13C) if pending_tone else (0x900,0x100)
        accesses = [dict(direction=d, address=0x80400024, width=2, value=v, pc=p) for d, p, v in
            (('read', 0x080D8FDE, high), ('write', 0x080D8FE6, low),
                ('read', 0x080D8FE8, low), ('write', 0x080D8FF0, high))]
        _guard(med.get('captured_accesses') == accesses
            and all(all(type(item.get(k)) is type(v) for k, v in expected.items())
                for item, expected in zip(med['captured_accesses'], accesses)), 'actual four native MED accesses changed')
        row = struct.unpack_from('<3H', self._image, IDLE_ROW-0x08000000)
        prefix = [dict(address=a, width=2, value=row[n-5] if v is None else v, pc=p)
            for n, (a, v, p) in enumerate(PREFIX_OUTPUTS)]
        _guard(proof.get('native_parameter_prefix') == prefix
            and type(proof.get('native_prefix_final_write_count')) is int
            and _sha(proof.get('sherif_known_words_sha256')) and type(proof.get('sherif_known_word_count')) is int
            and proof.get('source_analog_history_sha256') == program.get('source_analog_history_sha256') == _digest(analog)
            and proof.get('third_stop_history_sha256') == program.get('third_stop_history_sha256') == _digest(stop),
            'actual fresh prefix/map or immutable programming analog/stop source changed')
        baseline = program.get('native_queue_baseline')
        _guard(isinstance(baseline, dict) and isinstance(baseline.get('am_words'), list) and len(baseline['am_words']) == 20
            and isinstance(baseline.get('register_queue_words'), list) and len(baseline['register_queue_words']) == 10
            and all(type(v) is int for v in (*baseline['am_words'], *baseline['register_queue_words']))
            and type(baseline.get('am_cursor')) is int and type(baseline.get('queue_function')) is int,
            'actual captured AM/register queue baseline is absent or untyped')
        _guard(enqueue.get('producer_before') == baseline['am_cursor']
            and enqueue.get('producer_after') == dequeue.get('consumer_after') == (baseline['am_cursor']+1)&0xFFFFFFFF
            and enqueue.get('queue_function') == baseline['queue_function']
            and dequeue.get('enqueue_sha256') == _digest(enqueue),
            'actual fresh wrapped AM token is detached from its captured baseline')
        return proof

    def _output_proof(self, state, *, kind, source, zero=None):
        field, value = ('mcu_zero_requests', 0) if kind == 'zero' else ('mcu_ff_requests', 0xFF)
        _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, cycle_serial=self.cycle_serial,
            sequence_pending=False, pending_power_request=True, representative=value&0x1F,
            known_mask=0x1F, unknown_mask=0xFFE0, **{field: 1})), 'this epoch\'s actual separate power-output proof is missing')
        record = state.get('captured_request')
        _guard(_matches(record, dict(address=0x80500208, width=2, value=value, pc=0x080D8EAA))
            and isinstance(record.get('proof'), dict) and self._request is not None and self._sleep_call is not None
            and self._pre is not None and self._request_commit is not None and self._accepted_request == self._request
            and self._invalidated is None, 'power output cannot reconstruct missing native request/first wait history')
        proof = record['proof']
        _guard(_matches(proof, dict(cycle_serial=self.cycle_serial, keytone_request_sha256=_digest(self._request),
            keytone_sleep_call_sha256=_digest(self._sleep_call), keytone_request_write_ordinal=self._request['write_ordinal'],
            source_analog_history_sha256=_digest(source))) and type(proof.get('native_timer_entry')) is int
            and 0 < proof['native_timer_entry'] < 0x100000 and proof['native_timer_entry']&3 == 0,
            'power output belongs to another request/wait/analog source or lacks the actual native timer link')
        observed = proof.get('keytone_observed_write_count')
        _guard(type(observed) is int and self._request['write_ordinal'] <= observed <= self._cursor(),
            'power output cursor is not inside this actually observed request history')
        program = self._program()
        _guard(program.get('observed_absolute_writes') == self._cursor(), 'current programming observer lost accepted writes')
        program_view = dict(program, observed_absolute_writes=observed)
        shutdown, stop, afe = self._shutdown(), self._wt(), self._afe()
        for key, item in (('programming_history_sha256', program_view), ('shutdown_history_sha256', shutdown), ('stop_history_sha256', stop)):
            _guard(proof.get(key) == _digest(item), 'actual power predecessor changed: '+key)
        parents = (self._waiting_view(observed), program_view, shutdown, stop, afe)
        if kind == 'ff':
            from .wt_cycle_object import catalog_asset
            gain = 0x77 if catalog_asset(self._image, stop) is not None else 0x44
            _guard(isinstance(zero, dict) and isinstance(zero.get('captured_request'), dict)
                and proof.get('zero_request_sha256') == _digest(zero['captured_request'])
                and type(proof.get('known_gain_word')) is int and proof['known_gain_word'] == gain
                and keytone_wait_timer_pair_matches(zero['captured_request']['proof'], proof),
                'native FF does not retain this actual zero, source gain and same first-wait timer')
            parents = (zero, *parents)
        _guard(proof.get('predecessor_history_sha256') == _digest(parents), 'actual power-output full predecessor chain changed')
        tick, kernel = self._clock_state()
        _guard(type(proof.get('device_tick')) is int and self._sleep_call['device_tick'] < proof['device_tick'] <= tick
            and type(proof.get('kernel_clock')) is int and 0 <= proof['kernel_clock'] <= 0xFFFFFFFF
            and ((proof['kernel_clock']-self._sleep_call['kernel_clock'])&0xFFFFFFFF) < 0x80000000
            and ((kernel-proof['kernel_clock'])&0xFFFFFFFF) < 0x80000000,
            'power-output proof is not inside this actual first native wait chronology')
        _guard(proof['kernel_clock'] == (self._sleep_call['kernel_clock']+(kind == 'ff'))&0xFFFFFFFF,
            'power output is not the actual initial/first-subsequent wait epoch')
        return record

    def _analog_phase(self):
        analog = self._analog()
        _guard(isinstance(analog, dict), 'actual analog authority is unavailable')
        game = game_midi_request.idle_descriptor(self._program())
        if game is not None:
            menu = game.get('menu') is True
            source = game_midi_request.exit_zero_view(analog) if menu else game_midi_request.zero_view(analog)
            zero_key = 'captured_game_exit_zero' if menu else 'captured_shutdown_zero'
            _guard(_matches(source, dict(authored_configuration_word=0))
                and source.get('partial_control_word') == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
                and _digest(source.get(zero_key)) == game['prior']['zero_sha256'],
                'the native start from idle lost its actual cleanup zero')
            power = analog.get('captured_post_f1_keytone_ff' if menu else 'captured_game_midi_power')
            if power is None:
                return 'game-from-zero', source
            _guard(_matches(power, dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA,
                start_request_sha256=_digest(self._request), sleep_sha256=_digest(self._sleep_call)))
                and self._sleep_call['device_tick'] < power['device_tick'] <= self._clock(),
                'F1 power-on does not belong to this actual request and first wait')
            return 'queued-ff', source
        source,voice_route=keytone_pending_tone.analog_source(self,analog,self._program())
        pending_tone=keytone_pending_tone.closure(self,analog=source)
        if pending_tone is not None:
            for callback,count in((self._queued_zero,'mcu_zero_requests'),(self._queued_ff,'mcu_ff_requests')):
                state=callback() if callable(callback) else None
                _guard(state is None or _matches(state,{count:0,'captured_request':None}),
                    'a retained-tone start cannot import unobserved same-cycle zero/FF outputs')
            if pending_tone['tag'] == keytone_pending_tone.VOICE_TAG:
                return 'standalone-voice-13', source
            return ('voice-dac-route13' if voice_route is not None else 'retained-tone-ff'),source
        zero = self._queued_zero() if callable(self._queued_zero) else None
        ff = self._queued_ff() if callable(self._queued_ff) else None
        present = []
        for state, field in ((zero, 'mcu_zero_requests'), (ff, 'mcu_ff_requests')):
            captured = _matches(state, {field: 1}) and isinstance(state.get('captured_request'), dict)
            _guard(captured or state is None or _matches(state, {field: 0, 'captured_request': None}),
                'malformed power output cannot restore an earlier phase')
            present.append(captured)
        _guard(not present[1] or present[0], 'same-cycle native FF requires the actual preceding zero')
        prior_count = 2*len(game_midi_request.keytone_serials(analog, self.cycle_serial))
        rows = analog.get('captured_keytone_cycle_outputs')
        current_count = int(present[0])+int(present[1])
        _guard(type(analog.get('mcu_keytone_cycle_outputs')) is int
            and analog['mcu_keytone_cycle_outputs'] == prior_count+current_count
            and isinstance(rows, list) and len(rows) == prior_count+current_count,
            'append-only prior/current native power outputs were lost or reordered')
        baseline = deepcopy(analog)
        baseline.update(authored_configuration_word=0x1C, mcu_keytone_cycle_outputs=prior_count,
            captured_keytone_cycle_outputs=deepcopy(rows[:prior_count]),
            partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        if not current_count:
            _guard(analog == baseline, 'current baseline is not the actual completed shutdown1C')
            return 'pending-zero', baseline
        _guard(_matches(analog, dict(authored_configuration_word=0xFF if present[1] else 0))
            and _matches(analog.get('partial_control_word'), dict(representative=0x1F if present[1] else 0,
                known_mask=0x1F, unknown_mask=0xFFE0)), 'current low5 knowledge changed without its actual output proof')
        zero_record = self._output_proof(zero, kind='zero', source=baseline)
        _guard(rows[prior_count] == zero_record, 'authority zero differs from its actual current owner')
        if present[1]:
            after_zero = deepcopy(baseline)
            after_zero.update(authored_configuration_word=0, mcu_keytone_cycle_outputs=prior_count+1,
                captured_keytone_cycle_outputs=[*deepcopy(rows[:prior_count]), deepcopy(zero_record)],
                partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
            ff_record = self._output_proof(ff, kind='ff', source=after_zero, zero=zero)
            _guard(rows[-1] == ff_record, 'authority FF differs from its actual same-cycle owner')
        return ('queued-ff' if present[1] else 'queued-zero'), baseline

    def _predecessors(self, *, after_request=False):
        _, analog = self._analog_phase()
        program, shutdown, stop, initial, afe = self._program(), self._shutdown(), self._wt(), self._initial(), self._afe()
        pending_tone=keytone_pending_tone.closure(self,program=program,analog=analog,stop=stop,shutdown=shutdown)
        game = game_midi_request.idle_descriptor(program)
        analog_word = 0 if game is not None else 0x1C
        clears = self.cycle_serial - 2
        if pending_tone is not None:
            standalone = pending_tone['tag'] == keytone_pending_tone.VOICE_TAG
            analog_word = 0x13 if standalone else 0xFF
            clears = keytone_pending_tone.shutdown_count(self.cycle_serial, standalone=standalone, stop=stop)
        prior_stops, prior_starts = tuple(fn() for fn in self._prior_stops), tuple(fn() for fn in self._prior_starts)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        owned_request = keytone_epoch_request.descriptor(self, program, stop)
        _guard(len(prior_stops) == len(prior_starts) == self.cycle_serial-1,
            'the exact completed stop/start prefix is required for this separate epoch')
        for item in (*prior_stops, stop):
            if game is not None:
                retained = dict(item, invalidating_stop_write=None) if game.get('menu') else item
                retired = item is not stop or _digest(retained) == game['prior']['stop_sha256']
            else:
                retired = (game_midi_request.is_exit_stop(item) or _matches(item.get('invalidating_stop_write'),
                    keytone_epoch_request.retirement(self, item, owned_request)))
            _guard(_matches(item, common | dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
                and retired
                and isinstance(item.get('virtual_inputs'), list) and len(item['virtual_inputs']) == 7
                and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                    notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(item['virtual_inputs'])),
                'an earlier independently spent stop budget/native retirement changed')
        expected_rewrite = dict(address=ADDRESS, width=2, value=1 if after_request else 3,
            pc=REQUEST_PC if after_request else 0x080DCCA8)
        fixed_starts, cursor, previous_ordinal = [], self._cursor(), 0
        for item in prior_starts:
            _guard(_matches(item, common | dict(issued_test_inputs=2, issued_idle_inputs=1, issued_start_replies=1,
                recorded_native_requests=1, initial_authored_polls=1))
                and all(isinstance(item.get(k), dict) for k in ('idle_input', 'request', 'initial_authored_poll',
                    'native_sleep_call', 'native_sleep_return', 'start_reply'))
                and type(item['request'].get('write_ordinal')) is int and item['request']['write_ordinal'] > previous_ordinal
                and _matches(item.get('invalidating_native_write'), expected_rewrite)
                and item.get('observed_absolute_writes') == cursor, 'prior start history/budget or live retirement/cursor changed')
            stages = [item[k] for k in ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply')]
            _guard(_matches(item['idle_input'], dict(address=ADDRESS, width=2, value=0, pc=0x081880E6))
                and _matches(item['request'], dict(address=ADDRESS, width=2, value=1, pc=REQUEST_PC))
                and _matches(item['initial_authored_poll'], dict(pc=0x08188112, value=1))
                and _matches(item['native_sleep_call'], dict(pc=0x08188136))
                and _matches(item['native_sleep_return'], dict(pc=0x0818813A))
                and _matches(item['start_reply'], dict(address=ADDRESS, width=2, value=2, pc=0x08188112, iteration=1))
                and item['start_reply'].get('request_write_ordinal') == item['request']['write_ordinal']
                and all(type(row.get('device_tick')) is int and type(row.get('kernel_clock')) is int for row in stages)
                and [row['device_tick'] for row in stages] == sorted(row['device_tick'] for row in stages)
                and 2 <= ((item['native_sleep_return']['kernel_clock']-item['native_sleep_call']['kernel_clock'])&0xFFFFFFFF) < 0x80000000,
                'earlier independent start lacks its actual original first native wait/reply chronology')
            previous_ordinal = item['request']['write_ordinal']
            fixed = deepcopy(item); fixed.pop('invalidating_native_write'); fixed.pop('observed_absolute_writes')
            fixed_starts.append(fixed)
        _guard(_matches(initial, common | dict(recorded_native_requests=1, issued_test_inputs=1))
            and _matches(initial.get('invalidating_native_write'), expected_rewrite)
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1))
            and (pending_tone is not None or _matches(shutdown, common | dict(cycle_serial=self.cycle_serial,
                representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
            and _matches(shutdown.get('nonzero_read'), dict(issued=True, completed=True))
            and _matches(shutdown.get('low2_clear'), dict(issued=True, completed=True,
                board_store_validated=True, global_store_observed=True)))
            and _matches(analog, common | dict(authored_configuration_word=analog_word,
                mcu_shutdown_cycle_low2_clears=clears))
            and _matches(analog.get('partial_control_word'), dict(representative=analog_word & 0x1F,
                known_mask=0x1F, unknown_mask=0xFFE0)),
            'fresh current shutdown/retained initial input/AFE/analog source changed')
        self._program_proof(program, analog, stop)
        _guard(program.get('observed_absolute_writes') == cursor, 'programming collector lost actual accepted-write continuity')
        fixed_program, fixed_initial = deepcopy(program), deepcopy(initial)
        fixed_program.pop('observed_absolute_writes'); fixed_initial.pop('invalidating_native_write')
        digest = _digest((fixed_program, shutdown, analog, stop, prior_stops, fixed_starts, fixed_initial, afe))
        _guard(self._parents is None or self._parents == digest, 'immutable predecessor histories changed after this idle input')
        return digest

    def _register_queue(self, phase):
        current, _ = self._analog_phase()
        baseline = self._program().get('native_queue_baseline')
        _guard(isinstance(baseline, dict) and isinstance(baseline.get('register_queue_words'), list),
            'actual programming queue baseline is unavailable')
        words = list(baseline['register_queue_words'])
        if current == 'game-from-zero':
            _guard(phase not in ('sleep-return', 'reply')
                and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
                and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *words),
                'the F1 start lacks the drained game-start zero baseline')
            return
        if current == 'standalone-voice-13':
            returned = phase in ('sleep-return', 'reply')
            if returned:
                slot = 2 + 2 * (words[0] & 3)
                words[slot:slot+2] = [0x80500208, 0x13]
                words[0] = words[1] = words[0] + 1
            flags = bytes(8) if returned else bytes.fromhex('0001000000000000')
            _guard(self._ordinary(0x45B74, 8) == flags
                and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *words),
                'the first native wait lost the owned pending or consumed standalone13 item')
            return
        if current=='voice-dac-route13':
            words[2+2*(words[0]&3):4+2*(words[0]&3)]=[0x80500208,0x13]
            words[0]=words[1]=(words[0]+1)&0xFFFFFFFF
            _guard(phase in ('sleep-return','reply') and self._ordinary(0x45B74,8)==bytes(8)
                and self._ordinary(0x45B7C,40)==struct.pack('<10I',*words),
                'first return requires the actual captured native13 queue and cleared producer flags')
            return
        if current=='retained-tone-ff':
            _guard(self._ordinary(0x45B74,8)==bytes.fromhex('0001000000000000')
                and self._ordinary(0x45B7C,40)==struct.pack('<10I',*words),
                'retained-tone start requires the unchanged actual drained FF queue')
            return
        if current == 'queued-zero': _guard(False, 'native zero is intermediate provenance; actual FF must precede first return')
        if current == 'queued-ff':
            cursor = (words[0]+1)&0xFFFFFFFF
            words[2+2*(words[0]&3):4+2*(words[0]&3)] = [0x80500208, 0xFF]
            words[0] = words[1] = cursor
            _guard(phase in ('sleep-return', 'reply') and self._ordinary(0x45B74, 8) == bytes(8)
                and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *words),
                'first return requires this exact actual current zero/FF wrapped queue')
            return
        _guard(phase not in ('sleep-return', 'reply')
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *words),
            'only the actual newly queued zero phase may reach initial request/poll/wait')

    def _context(self, pc, sp, *, phase):
        owned_request = keytone_epoch_request.descriptor(self)
        _guard(type(pc) is int and self._regs(15) == pc and type(sp) is int and sp == FRAME_SP
            and self._regs(13) == sp and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._u32(MED_TCB+0x24) == 0x274B0 and self._u32(MED_TCB+0x30) == 0xBF8,
            'actual native MED task/frame differs from this fresh request')
        expected = {6: 0x08247F90, 7: 0, 10: 0x274B0, 11: MED_TCB-8}
        if phase == 'idle': expected.update({0: 0x58000440, 1: 1, 2: 1, 3: 1, 4: 0x58000400, 5: 0})
        elif phase in ('request', 'commit'): expected.update({0: 1, 4: 0x58000400, 5: 0})
        elif phase == 'initial-poll': expected.update({0: 0x58000400, 4: 0x2BD, 5: 0})
        elif phase == 'sleep-call': expected.update({0: 2, 4: 0x2BD, 5: 0})
        else: expected.update({4: 0x2BD, 5: 0 if phase == 'sleep-return' else 1})
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in expected.items()),
            'fresh native caller operands or first iteration changed')
        from . import wt_cycle_object
        stop = self._wt()
        catalog = wt_cycle_object.catalog_asset(self._image, stop)
        address, size = catalog or (0x082929AC, 0x84)
        game = game_midi_request.idle_descriptor(self._program())
        if game is not None:
            live_source = game_midi_request.live_start(self, game, FRAME_SP)
        elif catalog is not None:
            receipt = stop[wt_cycle_object.REPLACEMENT_PLAY]
            packet, parameter = (bytes.fromhex(receipt[key]) for key in ('packet', 'parameter'))
            local = int.from_bytes(packet[8:12], 'little')
            catalog_frame = struct.pack('<9I', address, size, 2, 0, 0xFFFFFFFF, 2, 0, 0x11, 0x081B623F)
            live_source = (self._ordinary(FRAME_SP+0x6C, len(catalog_frame)) == catalog_frame
                and self._u32(FRAME_SP+0x94) == local and self._u32(FRAME_SP+0xA4) == 0x081B6713
                and self._ordinary(wt_cycle_object.ILM, 16) == packet
                and self._ordinary(local, len(parameter)) == parameter
                and self._ordinary(0x12748, 4) == b'\x03\0\x01\x64'
                and self._u32(0x1C54C+8) == address+0x5F)
        else:
            live_source = (self._ordinary(FRAME_SP+0x6C, 0x24) == struct.pack('<9I',
                address, size, 2, 0, address, 2, size, 0x11, 0x081B62D3)
                and keytone_epoch_request.live_context(self, owned_request)
                and self._u32(0x1C54C+8) == 0x082929EE)
        _guard(all(self._u32(FRAME_SP+offset) == value for offset, value in SAVED_RETURNS)
            and live_source and (game is not None
                or self._ordinary(0x1C9EC, 12) == struct.pack('<3I', address, size, 1))
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(0x6B63C, 2) == bytes(2) and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0),
            'active native MIDI source/null channels/ring or saved MED caller changed')
        baseline = self._program().get('native_queue_baseline')
        _guard(isinstance(baseline, dict), 'fresh actual queue baseline is missing')
        words = list(baseline['am_words']); after = (baseline['am_cursor']+1)&0xFFFFFFFF
        pending_tone=keytone_pending_tone.closure(self)
        words[0], words[2], words[3] = (0x12 if pending_tone else 0x10), after, after
        index = (baseline['queue_function']-0x45BAC)//4
        words[index:index+2] = [0x08184AF9, 0x20040]
        _guard(self._ordinary(0x45BAC, 80) == struct.pack('<20I', *words),
            'current actual wrapped playback callback/token changed')
        self._register_queue(phase)
        for address, size in CODE_WINDOWS:
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size], 'native request/poll/Sleep2/caller code changed')
        if phase in ('sleep-return', 'reply'):
            _guard(self._ordinary(MED_TCB+0x18, 1) == b'\0' and self._u32(MED_TCB+0x74) == 0
                and self._u32(MED_TCB+0x7C) == 0 and self._u32(MED_TCB+0x80) == MED_TCB,
                'actual first native Sleep2 has not expired and become runnable')
        frame = hashlib.sha256(self._ordinary(FRAME_SP, 0x60)).hexdigest()
        _guard(self._frame_hash is None or frame == self._frame_hash, 'actual fresh request frame changed')
        return frame

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        seal=(keytone_pending_tone.closure(self) if self.enabled and address==ADDRESS
            and self._idle is None and self._ready() else None)
        result=super().read_override(address,width,pc=pc,sp=sp,r2=r2)
        if seal is not None and result==0 and self._idle is not None:
            self._idle[keytone_pending_tone.KEY]=seal
        return result

    def validate_state(self):
        keytone_pending_tone.validate(self)
        keytone_epoch_request.validate_retained(self)

    def _snapshot(self, copy_record):
        state = super()._snapshot(copy_record)
        state.update(policy='EXPLICIT VIRTUAL POLICY: one idle0 and one post-actual-first-Sleep2 reply2 for this fresh native epoch',
            request_scope='one native keytone epoch; every earlier request/input history remains separately retained')
        return state


_KEYTONE_SNAPSHOT = VirtualKeytoneStart.snapshot


def live_keytone_snapshot(snapshot):
    """Borrow known producer records for one synchronous history proof."""
    if (type(snapshot) is MethodType and snapshot.__func__ is _KEYTONE_SNAPSHOT
            and type(snapshot.__self__) in (VirtualKeytoneStart, VirtualSecondKeytoneStart,
                                            VirtualKeytoneCycle, VirtualKeytoneEpoch)):
        return snapshot.__self__._snapshot(lambda value: value)
    return snapshot()
