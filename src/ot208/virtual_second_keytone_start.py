"""Two finite virtual inputs for the second Wood_mid start, after second stop.

This separate owner preserves the earlier 1/7/2/7 input histories. Idle0 and
post-Sleep2 start2 are labelled test conventions, never DSP execution or sound.
The MCU alone authors control1; pre/store/commit history cannot be reconstructed.
"""
import copy
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_keytone_start import (
    VirtualKeytoneStart, ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC,
    SLEEP_CALL, SLEEP_RETURN, FRAME_SP, MED_TCB, KERNEL_CLOCK,
    CODE_WINDOWS, SAVED_RETURNS, SETUP_WRITES, _digest)
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC as FIR_STORE_PC
from .vbi_pending_audio_notification import PREFIX_OUTPUTS, IDLE_ROW
from .analog_audio_power_request import CODE_WINDOWS as ANALOG_OUTPUT_WINDOWS
from . import third_tone_native_request as native_request


REQUEST_COMMIT = 0x0818810A
PHASE = 'second-stop-low2-cleared-before-pending-zero-dequeue'
INITIAL_PHASE = 'initial-order-second-stop-low2-cleared-before-pending-zero-dequeue'


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual second-keytone start: ' + detail)


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class VirtualSecondKeytoneStart(VirtualKeytoneStart):
    hook_pcs = (REQUEST_PC, REQUEST_COMMIT, SLEEP_CALL, SLEEP_RETURN)

    def __init__(self, firmware_data, *, memory_read, registers, authored_word,
                 sherif_snapshot, third_vbi_snapshot, third_operation_snapshot,
                 third_med_snapshot, third_fir_snapshot, analog_power_snapshot,
                 second_low2_snapshot, afe_start_snapshot, initial_ack_snapshot,
                 first_wt_snapshot, second_wt_snapshot, first_keytone_snapshot,
                 device_clock, sherif_write_count=None, enabled=False):
        if any(not callable(fn) for fn in (analog_power_snapshot, second_low2_snapshot,
                                          first_wt_snapshot, first_keytone_snapshot)):
            raise ValueError('Second keytone requires actual analog/clear/first-stop/first-keytone histories')
        if sherif_write_count is not None and not callable(sherif_write_count):
            raise ValueError('Second keytone SHERIF write-count callback must be callable or absent')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            authored_word=authored_word, sherif_snapshot=sherif_snapshot,
            second_vbi_snapshot=third_vbi_snapshot, operation_snapshot=third_operation_snapshot,
            med_cycle_snapshot=third_med_snapshot, second_fir_snapshot=third_fir_snapshot,
            afe_start_snapshot=afe_start_snapshot, initial_ack_snapshot=initial_ack_snapshot,
            wt_stop_snapshot=second_wt_snapshot, device_clock=device_clock, enabled=enabled)
        self._analog, self._low2 = analog_power_snapshot, second_low2_snapshot
        self._first_wt, self._first_keytone = first_wt_snapshot, first_keytone_snapshot
        self._write_count = sherif_write_count
        self._pre = self._accepted_request = self._request_commit = None

    def _ready(self):
        state=self._vbi()
        phase=INITIAL_PHASE if isinstance(state,dict)and state.get('initial_followup_request')is not None else PHASE
        return _matches(state, dict(mcu_notification_requests=1, pending_notification=True,phase=phase))

    def _pending_ff_proof(self, *unused):
        return None  # This later ordering has its own completed second low2 clear.

    def _cursor(self):
        if self._write_count is not None:
            total = self._write_count()
        else:
            state = self._sherif()
            total = state.get('counts', {}).get('writes') if isinstance(state, dict) else None
        _guard(type(total) is int and total >= 1, 'actual absolute accepted-write cursor is unavailable')
        return total

    def _waiting_view(self, observed_writes=None):
        """Compare later outputs with this already recorded first native wait.

        This is a hash-only historical view. It neither creates nor changes any
        request, timestamp, wait record, input credit or persistent owner field.
        """
        _guard(self._request is not None and self._sleep_call is not None
            and self._pre is not None and self._accepted_request == self._request
            and self._request_commit is not None and self._initial_poll is not None
            and self._invalidated is None,
            'queued outputs cannot reconstruct missing native request/commit/first-wait history')
        view = self.snapshot()
        observed = self._request['write_ordinal'] if observed_writes is None else observed_writes
        _guard(type(observed) is int and self._request['write_ordinal'] <= observed <= self._observed_total,
            'captured output cursor is not within the continuously observed native write history')
        view.update(native_sleep_return=None, start_reply=None, issued_start_replies=0,
            issued_test_inputs=1, observed_absolute_writes=observed)
        return view

    def _queued_output(self, state, *, kind, source, zero=None):
        count = 'mcu_zero_requests' if kind == 'zero' else 'mcu_ff_requests'
        value = 0 if kind == 'zero' else 0xFF
        _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            sequence_pending=False, pending_power_request=True, representative=value & 0x1F,
            known_mask=0x1F, unknown_mask=0xFFE0))
            and type(state.get(count)) is int and state[count] == 1,
            'the actual separate queued-' + kind + ' output owner is absent, partial or disabled')
        record = state.get('captured_request')
        _guard(_matches(record, dict(address=0x80500208, width=2, value=value, pc=0x080D8EAA))
            and set(record) == {'address', 'width', 'value', 'pc', 'proof'},
            'the actual queued-' + kind + ' record is not its exact native H16 output')
        proof = record.get('proof')
        expected = dict(keytone_request_sha256=_digest(self._request),
            keytone_sleep_call_sha256=_digest(self._sleep_call),
            keytone_request_write_ordinal=self._request['write_ordinal'])
        if kind == 'zero':
            observed = self._request['write_ordinal']
            if isinstance(proof, dict) and 'keytone_observed_write_count' in proof:
                observed = proof['keytone_observed_write_count']
                expected['keytone_observed_write_count'] = observed
            waiting = self._waiting_view(observed)
            expected['source_analog_history_sha256'] = _digest(source)
            expected['predecessor_history_sha256'] = _digest((waiting, self._low2(), self._wt(),
                self._vbi(), self._fir(), self._cycle(), self._operation(), self._afe()))
        else:
            _guard(isinstance(zero, dict), 'a later FF cannot replace the actual queued-zero predecessor')
            observed = proof.get('keytone_observed_write_count') if isinstance(proof, dict) else None
            _guard(type(observed) is int and self._request['write_ordinal'] <= observed <= self._observed_total,
                'the FF lacks its actual continuously observed SHERIF output cursor')
            waiting = self._waiting_view(observed)
            expected.update(zero_request_sha256=_digest(zero['captured_request']),
                source_analog_zero_history_sha256=_digest(source), known_gain_word=0x44,
                keytone_observed_write_count=observed,
                predecessor_history_sha256=_digest((zero, waiting, self._low2(), self._wt(),
                    self._vbi(), self._fir(), self._cycle(), self._operation(), self._afe())))
            _guard(_matches(state, dict(authored_bus_word=0xFF)), 'the FF output must retain its exact MCU bus word')
        _guard(_matches(proof, expected) and set(proof) == set(expected)
            and _sha(proof.get('predecessor_history_sha256')),
            'queued-' + kind + ' output belongs to another request, wait, source authority or predecessor history')
        for address, size in ANALOG_OUTPUT_WINDOWS:
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size],
                   'native queued-output/dequeue/caller code changed after capture')
        return record

    @staticmethod
    def _empty_output(state, count):
        return state is None or (_matches(state, {count: 0, 'pending_power_request': False})
                                 and state.get('captured_request') is None)

    def _analog_phase(self):
        """Return a verified phase and the immutable pre-zero analog history."""
        actual = self._analog()
        _guard(isinstance(actual, dict), 'actual analog authority snapshot is unavailable')
        zero = self._queued_zero() if callable(self._queued_zero) else None
        ff = self._queued_ff() if callable(self._queued_ff) else None
        zero_fields = ('mcu_second_keytone_zero_requests', 'captured_second_keytone_zero')
        ff_fields = ('mcu_second_keytone_ff_requests', 'captured_second_keytone_ff')
        zero_present, ff_present = (any(k in actual for k in keys) for keys in (zero_fields, ff_fields))
        if not zero_present:
            _guard(not ff_present and self._empty_output(zero, 'mcu_zero_requests')
                and self._empty_output(ff, 'mcu_ff_requests'),
                'an unbound, stale or out-of-order output cannot create a later queue phase')
            return 'pending-zero', actual
        _guard(all(k in actual for k in zero_fields)
            and _matches(actual, dict(mcu_second_keytone_zero_requests=1))
            and _matches(actual.get('captured_second_keytone_zero'),
                dict(address=0x80500208, width=2, value=0, pc=0x080D8EAA))
            and set(actual['captured_second_keytone_zero']) == {'address', 'width', 'value', 'pc'},
            'published queued-zero fields are incomplete or changed')
        after_zero = copy.deepcopy(actual)
        if ff_present:
            _guard(all(k in actual for k in ff_fields)
                and _matches(actual, dict(mcu_second_keytone_ff_requests=1, authored_configuration_word=0xFF))
                and _matches(actual.get('captured_second_keytone_ff'),
                    dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA))
                and set(actual['captured_second_keytone_ff']) == {'address', 'width', 'value', 'pc'}
                and _matches(actual.get('partial_control_word'),
                    dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),
                'published later FF fields or current known/unknown control lanes changed')
            for key in ff_fields:
                after_zero.pop(key)
            after_zero.update(authored_configuration_word=0,
                partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        else:
            _guard(self._empty_output(ff, 'mcu_ff_requests')
                and _matches(actual, dict(authored_configuration_word=0))
                and _matches(actual.get('partial_control_word'),
                    dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0)),
                'a queued zero cannot authorize a retained/new FF or promote unknown upper11')
        baseline = copy.deepcopy(after_zero)
        for key in zero_fields:
            baseline.pop(key)
        baseline.update(authored_configuration_word=0x1C,
            partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        self._queued_output(zero, kind='zero', source=baseline)
        if ff_present:
            self._queued_output(ff, kind='ff', source=after_zero, zero=zero)
        return ('queued-ff' if ff_present else 'queued-zero'), baseline

    def _predecessors(self, *, after_request=False):
        _, analog = self._analog_phase()
        vbi, op, med, fir, low2, afe, initial, first, second, keytone = (
            self._vbi(), self._operation(), self._cycle(), self._fir(), self._low2(),
            self._afe(), self._initial(), self._first_wt(), self._wt(), self._first_keytone())
        descriptor=fir.get('initial_followup_request')if isinstance(fir,dict)else None
        initial_order=descriptor is not None;phase=INITIAL_PHASE if initial_order else PHASE
        if initial_order:
            native_request.from_fir(self,second,fir)
            native_request.validate_cleanup(descriptor,analog,low2,second,afe)
            for state in(vbi,op,med):
                candidate=state.get('initial_followup_request')if isinstance(state,dict)else None
                _guard(_digest(candidate)==_digest(descriptor),'third programming owners lost the same actual native request')
                native_request.validate(self,candidate,second)
            nested=vbi.get('captured_request',{}).get('proof',{}).get('initial_followup_request')
            _guard(_digest(nested)==_digest(descriptor),'third notification lacks its actual stored source descriptor')
            native_request.validate(self,nested,second)
        analog_expected=dict(mcu_power_requests=1,pending_analog_power_request=True,
            authored_configuration_word=0x1C,documented_rw_control_mask=0x1F,mcu_second_shutdown_low2_clears=1)
        if not initial_order:analog_expected['mcu_pending_ff_restart_requests']=1
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        spent_stop = dict(recorded_native_stop_requests=1, issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, native_state2_observed=True)
        for state, expected, label in (
            (vbi, dict(mcu_notification_requests=1, pending_notification=True, phase=phase), 'third838'),
            (op, dict(issued=True, completed=True, known_mask=1, unknown_mask=0xFFFE,
                representative=1, operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True,
                configuration_global_store_observed=True, phase=phase), 'third partial operation echo'),
            (med, dict(address=0x80400024, completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=0x900,
                shared_pending_operation_word=1, phase=phase), 'third MED configuration'),
            (fir, dict(captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                destination_start=DESTINATION, copy_store_pc=FIR_STORE_PC, phase=phase), 'third FIR'),
            (analog, analog_expected, 'actual retained analog ordering'),
            (low2, dict(issued=True, completed=True, board_store_validated=True, global_store_observed=True,
                address=0x80500208, read_pc=0x081842AC, store_pc=0x081842BC, clobber_gate=0x081842C4,
                known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'second low2 clear'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE'),
            (initial, dict(recorded_native_requests=1, issued_test_inputs=1), 'spent initial reply'),
            (first, spent_stop, 'spent first stop'), (second, spent_stop, 'spent second stop'),
            (keytone, dict(issued_test_inputs=2, issued_idle_inputs=1, issued_start_replies=1,
                recorded_native_requests=1, initial_authored_polls=1), 'spent first keytone')):
            _guard(_matches(state, common | expected), 'actual ' + label + ' history is missing or changed')
        _guard(_matches(op.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE))
            and _matches(analog.get('partial_control_word'), dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
            and (initial_order or not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                'mcu_third_queued_ff_requests', 'captured_third_queued_ff'))),
            'unknown analog/operation lanes or this pending-zero ordering changed')
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2], 'little'),
            pc=FIR_STORE_PC) for n in range(16)]
        expected_cycle = [dict(direction=d, address=0x80400024, width=2, value=v, pc=p) for d, p, v in
            (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
             ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(fir.get('captured_writes') == expected_fir
            and all(all(type(row.get(k)) is int for k in row) for row in fir['captured_writes'])
            and fir.get('source_sha256') == hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and med.get('captured_accesses') == expected_cycle
            and all(all(type(row.get(k)) is type(v) for k, v in expected.items())
                for row, expected in zip(med['captured_accesses'], expected_cycle))
            and all(_sha(state.get('predecessor_history_sha256')) for state in (fir, med, op)),
            'actual third FIR/configuration records or immutable predecessor proofs changed')
        notification = vbi.get('captured_request')
        proof = notification.get('proof') if isinstance(notification, dict) else None
        row = struct.unpack_from('<3H', self._image, IDLE_ROW-0x08000000)
        prefix = [dict(address=a, width=2, value=row[n-5] if v is None else v, pc=p)
                  for n, (a, v, p) in enumerate(PREFIX_OUTPUTS)]
        _guard(_matches(notification, dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86))
            and _matches(proof, dict(retained_mcu_playback_control=3, native_parameter_prefix=prefix))
            and _sha(proof.get('predecessor_history_sha256'))
            and type(proof.get('native_prefix_final_write_count')) is int
            and type(proof.get('previous_prefix_final_write_count')) is int
            and proof['native_prefix_final_write_count'] > proof['previous_prefix_final_write_count']
            and _sha(proof.get('sherif_known_words_sha256'))
            and all(all(type(record.get(k)) is int for k in ('address', 'width', 'value', 'pc'))
                for record in proof['native_parameter_prefix']),
            'third838 source-derived prefix, retained control or fresh absolute cursor is absent')
        for state, source in ((first, 'continuously-observed-native-store'),
                              (second, 'continuously-observed-second-native-store')):
            request=state.get('request')if isinstance(state,dict)else None
            stop_byte=request.get('address')if isinstance(request,dict)else None
            _guard(type(stop_byte)is int and 0<stop_byte-1<stop_byte-1+0x34<=0x100000
                and not(stop_byte-1)&3 and (initial_order or stop_byte==0x12749),
                'a spent native stop lost its actual retained bounded object')
            _guard(_matches(state.get('request'), dict(source=source, address=stop_byte, width=1,
                value=1, pc=0x080E90CE, frame_sp=0x27FE4))
                and _matches(state.get('invalidating_stop_write'), dict(address=stop_byte, width=1,
                    value=0, pc=0x080E8F50)), 'a spent stop token was reset, repaired or replaced')
            for key, expected in (
                ('captured_native_stop_clear', dict(address=stop_byte, width=1, value=0, pc=0x0813D390)),
                ('captured_native_control3', dict(address=ADDRESS, width=2, value=3, pc=0x080DCCA8)),
                ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
                _guard(_matches(state.get(key), expected) and set(state[key]) == set(expected),
                       'a preserved native stop/clear/control3/839 record changed')
            inputs = state.get('virtual_inputs')
            _guard(isinstance(inputs, list) and len(inputs) == 7, 'spent seven-input stop history is incomplete')
            previous = -1
            for n, event in enumerate(inputs):
                _guard(_matches(event, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                    notification=19, control=2 if n < 6 else 0))
                    and type(event.get('device_tick')) is int and event['device_tick'] > previous,
                    'earlier stop input values or chronology changed')
                previous = event['device_tick']
        if not initial_order:
            for key, expected in (
                ('captured_request', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
                ('captured_pending_ff_restart', dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
                ('captured_second_shutdown_low2_clear', dict(address=0x80500208, width=2, value=0x1C,
                    pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))):
                _guard(_matches(analog.get(key), expected) and set(analog[key]) == set(expected),
                       'actual FF/FF/second1C authored history changed')
        expected_rewrite = dict(address=ADDRESS, width=2, value=1 if after_request else 3,
                                pc=REQUEST_PC if after_request else 0x080DCCA8)
        _guard(_matches(initial.get('invalidating_native_write'), expected_rewrite)
            and _matches(keytone.get('invalidating_native_write'), expected_rewrite)
            and isinstance(initial.get('request'), dict)
            and initial['request'].get('source') == 'observed-native-store'
            and _matches(initial.get('latest_input'), dict(address=ADDRESS, width=2, value=2, pc=POLL_PC, iteration=1)),
            'old control retirement must follow this actual new native write, without input reuse')
        stages = ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply')
        _guard(all(isinstance(keytone.get(k), dict) and type(keytone[k].get('device_tick')) is int for k in stages)
            and [keytone[k]['device_tick'] for k in stages] == sorted(keytone[k]['device_tick'] for k in stages)
            and _matches(keytone['request'], dict(source='continuously-observed-new-native-store',
                address=ADDRESS, width=2, value=1, pc=REQUEST_PC))
            and _matches(keytone['idle_input'], dict(address=ADDRESS, width=2, value=0, pc=IDLE_PC))
            and _matches(keytone['initial_authored_poll'], dict(pc=POLL_PC, value=1))
            and _matches(keytone['native_sleep_call'], dict(pc=SLEEP_CALL))
            and _matches(keytone['native_sleep_return'], dict(pc=SLEEP_RETURN))
            and _matches(keytone['start_reply'], dict(address=ADDRESS, width=2, value=2, pc=POLL_PC, iteration=1))
            and type(keytone['request'].get('write_ordinal')) is int
            and keytone['request']['write_ordinal'] == keytone['idle_input'].get('write_baseline', -1)+1
            and keytone['start_reply'].get('request_write_ordinal') == keytone['request']['write_ordinal']
            and type(keytone.get('observed_absolute_writes')) is int
            and keytone['observed_absolute_writes'] == self._cursor(),
            'earlier keytone input/request/wait or continuous authoritative cursor is incomplete')
        stable_initial, stable_keytone = dict(initial), dict(keytone)
        stable_initial.pop('invalidating_native_write')
        stable_keytone.pop('invalidating_native_write')
        stable_keytone.pop('observed_absolute_writes')
        digest = _digest((vbi, op, med, fir, analog, low2, afe, stable_initial, first, second, stable_keytone))
        if self._parents is not None:
            _guard(digest == self._parents, 'preserved native predecessor histories changed after this idle input')
        return digest

    def _register_queue(self, phase):
        current, _ = self._analog_phase()
        initial_order=self._fir().get('initial_followup_request')is not None
        pending=((4,3,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if initial_order else
            (3,2,0x80500208,255,0x80500208,255,0x80500208,0,0,0))
        after_zero=((4,4,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if initial_order else
            (3,3,0x80500208,255,0x80500208,255,0x80500208,0,0,0))
        after_ff=((5,5,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if initial_order else
            (4,4,0x80500208,255,0x80500208,255,0x80500208,0,0x80500208,255))
        if current == 'pending-zero':
            _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
                and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*pending),
                'exact FF/FF/pending-zero queue3/2 changed without its separate native output proof')
            _guard(phase not in ('sleep-return', 'reply'),
                'this observed branch requires the actual queued zero and following FF before its first Sleep2 return')
            return
        _guard(phase in ('sleep-return', 'reply') and self._request is not None and self._sleep_call is not None,
            'later queued outputs cannot authorize earlier idle/store/poll/call consumers')
        if current == 'queued-zero':
            _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
                and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*after_zero),
                'captured native zero requires its exact retained FF/FF/zero queue3/3')
            _guard(False, 'the captured zero is intermediate provenance only; the actual following FF must precede the first Sleep2 return')
        _guard(self._ordinary(0x45B74, 8) == bytes(8)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*after_ff),
            'captured native FF requires its exact FF/FF/zero/FF queue4/4 and cleared flags')

    def _context(self, pc, sp, *, phase):
        request,descriptor=native_request.from_fir(self,self._wt(),self._fir())
        handle=descriptor['handle_address']if descriptor is not None else 0x12748
        if descriptor is not None:
            _guard(self._u32(FRAME_SP+0x14)==handle and self._u32(FRAME_SP+0x94)==request
                and self._u32(FRAME_SP+0x9C)==descriptor['ilm_address']
                and self._u32(FRAME_SP+0xA4)==0x081B67BB,
                'actual saved MED parent does not retain its sealed request/ILM/player')
        _guard(type(pc) is int and self._regs(15) == pc and type(sp) is int and sp == FRAME_SP
            and self._regs(13) == FRAME_SP and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._u32(MED_TCB+0x24) == 0x274B0 and self._u32(MED_TCB+0x30) == 0xBF8,
            'actual second-keytone MED task/frame changed')
        expected = {6: 0x08247F90, 7: 0, 10: 0x274B0, 11: MED_TCB-8}
        if phase == 'idle': expected.update({0: 0x58000440, 1: 1, 2: 1, 3: 1, 4: 0x58000400, 5: 0})
        elif phase in ('request', 'commit'): expected.update({0: 1, 4: 0x58000400, 5: 0})
        elif phase == 'initial-poll': expected.update({0: 0x58000400, 4: 0x2BD, 5: 0})
        elif phase == 'sleep-call': expected.update({0: 2, 4: 0x2BD, 5: 0})
        else: expected.update({4: 0x2BD, 5: 0 if phase == 'sleep-return' else 1})
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in expected.items()),
               'native second-keytone operands, request caller or first iteration changed')
        _guard(all(self._u32(FRAME_SP+o) == v for o, v in SAVED_RETURNS)
            and self._ordinary(FRAME_SP+0x6C, 0x24) == struct.pack('<9I',
                0x082929AC, 0x84, 2, 0, 0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
            and (descriptor is not None or native_request.request_matches(self,request,None))
            and self._ordinary(handle, 4) == b'\x03\0\x01\x64'
            and self._ordinary(handle+0x14, 20) == struct.pack('<5I',
                0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._u32(0x1C54C+8) == 0x082929EE
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(0x6B63C, 2) == bytes(2)
            and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0),
            'active Wood_mid asset/format/null channels, new ring or saved MED parent chain changed')
        _guard(self._ordinary(0x45BAC, 56) == struct.pack('<14I',
            0x10, 0, 5, 5, 0x08184AF9, 0x20040, 0x080D97F5, 0,
            0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
            'actual native fifth AM callback/queue5/5 changed')
        self._register_queue(phase)
        for address, size in CODE_WINDOWS:
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size],
                   'native idle/store/poll/Sleep2/caller code changed')
        if phase in ('sleep-return', 'reply'):
            _guard(self._ordinary(MED_TCB+0x18, 1) == b'\0' and self._u32(MED_TCB+0x74) == 0
                and self._u32(MED_TCB+0x7C) == 0 and self._u32(MED_TCB+0x80) == MED_TCB,
                'actual MED Sleep2 timer has not expired and become runnable')
        frame = hashlib.sha256(self._ordinary(FRAME_SP, 0x60)).hexdigest()
        _guard(self._frame_hash is None or frame == self._frame_hash, 'observed native request frame changed')
        return frame

    def _history(self, expected_word):
        word, state = self._word(), self._sherif()
        total = state.get('counts', {}).get('writes') if isinstance(state, dict) else None
        _guard(isinstance(word, (tuple, list)) and len(word) == 2 and all(type(v) is int for v in word)
            and tuple(word) == (expected_word, 0xFFFF), 'actual authored MCU control word/mask changed')
        _guard(_matches(state, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256))
            and type(total) is int and total >= 1 and total == self._cursor() and isinstance(state.get('recent'), list),
            'authoritative SHERIF ownership/history/cursor is unavailable')
        if self._idle is not None:
            _guard(self._observed_total == total and self._invalidated is None,
                   'continuous accepted-write observation was lost or this token was invalidated')
        else:
            proof = self._vbi()['captured_request']['proof']
            same_parameters = (state.get('audio_map_sha256') == proof['audio_map_sha256']
                if 'audio_map_sha256' in proof
                else state.get('full_known_words_sha256') == proof['sherif_known_words_sha256'])
            _guard(total >= proof['native_prefix_final_write_count']+len(SETUP_WRITES)
                and same_parameters
                and state.get('known_word_count') == proof.get('sherif_known_word_count')
                and total > self._first_keytone()['request']['write_ordinal'],
                'new setup must follow the third838 absolute cursor and actual same-parameter MCU map')
        return total, state['recent']

    def preflight_native_request(self, address, width, value, *, pc, sp=None):
        if not self.enabled or self._idle is None or self._request is not None or self._reply is not None or address != ADDRESS:
            return False
        _guard(self._pre is not None and self._accepted_request is None,
               'fresh pre-instruction observation is required before the native request store')
        _guard(all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (ADDRESS, 2, 1, REQUEST_PC),
            'only this exact fresh native request1 may pass retired output owners')
        self._context(pc, sp, phase='request')
        self._predecessors()
        total, _ = self._history(3)
        _guard(total == self._idle['write_baseline'], 'accepted writes intervened before native request1')
        self._chronology(*self._clock_state(), self._pre)
        return True  # Permission is read-only; only accepted-store plus commit grants a token.

    def observe_native_request(self, address, width, value, *, pc, sp=None):
        total = self._cursor()  # No full snapshot on unrelated cold-boot writes when supplied.
        if self._idle is None:
            self._observed_total = total
            return False
        if self._observed_total is None or total != self._observed_total+1:
            self._invalidated = dict(reason='accepted-write observer gap', observed_total=total)
            _guard(False, 'an accepted write was missed or replayed after the idle input')
        self._observed_total = total
        if address != ADDRESS:
            return False
        record = dict(address=address, width=width, value=value, pc=pc)
        if self._accepted_request is not None or self._request is not None or self._reply is not None:
            self._invalidated = record
            return False  # Same-value rewrites permanently retire this token too.
        _guard(self._pre is not None and self._invalidated is None
            and all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (ADDRESS, 2, 1, REQUEST_PC)
            and total == self._idle['write_baseline']+1, 'native request lacks fresh pre/store history')
        frame = self._context(pc, sp, phase='request')
        parents = self._predecessors(after_request=True)
        actual, recent = self._history(1)
        _guard(recent and recent[-1] == dict(operation='write', address=ADDRESS, width=2, pc=REQUEST_PC),
               'this native control1 is not the actual latest accepted SHERIF write')
        tick, kernel = self._clock_state()
        self._chronology(tick, kernel, self._pre)
        self._accepted_request = dict(source='continuously-observed-second-keytone-store',
            address=ADDRESS, width=2, value=1, pc=REQUEST_PC, write_ordinal=actual,
            device_tick=tick, kernel_clock=kernel, frame_sha256=frame, predecessor_history_sha256=parents)
        return True

    def observe_native_instruction(self, pc):
        if self._idle is None or self._invalidated is not None or self._reply is not None:
            return False
        if pc == REQUEST_PC:
            _guard(self._accepted_request is None and self._request is None,
                   'repeated native request cannot create another keytone token')
            frame = self._context(pc, self._regs(13), phase='request')
            parents = self._predecessors()
            total, _ = self._history(3)
            tick, kernel = self._clock_state()
            self._chronology(tick, kernel, self._idle)
            record = dict(pc=pc, device_tick=tick, kernel_clock=kernel, frame_sha256=frame,
                predecessor_history_sha256=parents, write_baseline=total,
                registers=tuple(self._regs(n) for n in range(16)))
            _guard(self._pre is None or self._pre == record, 'changed/repeated pre-store observation cannot be rebased')
            self._pre = record
            return True
        if pc == REQUEST_COMMIT:
            _guard(self._pre is not None and self._accepted_request is not None,
                   'a retained MCU1 cannot reconstruct missing accepted-store or pre-instruction history')
            frame = self._context(pc, self._regs(13), phase='commit')
            self._predecessors(after_request=True)
            total, _ = self._history(1)
            _guard(total == self._accepted_request['write_ordinal'], 'new native output intervened before commit')
            tick, kernel = self._clock_state()
            self._chronology(tick, kernel, self._accepted_request)
            record = dict(pc=pc, device_tick=tick, kernel_clock=kernel, frame_sha256=frame)
            _guard(self._request_commit is None or self._request_commit == record,
                   'changed/repeated commit cannot rebase the new token')
            self._request_commit = record
            self._request = copy.deepcopy(self._accepted_request)
            return True
        if pc in (SLEEP_CALL, SLEEP_RETURN):
            _guard(self._request_commit is not None, 'actual native store commit must precede Sleep2')
            return super().observe_native_instruction(pc)
        return False

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address == ADDRESS:
            _guard(type(self.enabled) is bool, 'selected policy enable must remain boolean')
        if address == ADDRESS and self.enabled and self._idle is not None and pc == POLL_PC:
            _guard(self._request is not None and self._request_commit is not None,
                   'initial poll cannot reconstruct the missing native pre/store/commit token')
        return super().read_override(address, width, pc=pc, sp=sp, r2=r2)

    def _snapshot(self, copy_record):
        state = super()._snapshot(copy_record)
        state.update(policy='EMULATOR POLICY: one second-Wood_mid idle0 and one post-native-Sleep2 start2',
            request_scope='second keypad-tone start (third playback) only; earlier1/7/2/7 budgets preserved',
            phase=PHASE, native_request_pre=copy_record(self._pre),
            accepted_native_store=copy_record(self._accepted_request),
            native_request_commit=copy_record(self._request_commit),
            future_requests_polls_and_held_bootstrap='unsupported; no missing pre/store/commit/wait reconstruction')
        if self._idle is not None:
            fir=self._fir()
            descriptor=fir.get('initial_followup_request')if isinstance(fir,dict)else None
            if descriptor is not None:
                state.update(initial_followup_request=copy_record(descriptor),phase=INITIAL_PHASE)
        return state
