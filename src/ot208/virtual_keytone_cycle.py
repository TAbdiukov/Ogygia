"""Finite cycle3 idle0/start2 convention with fresh native ownership.

The common pre/store/commit/Sleep2 engine is reused. This descriptor is not
permission for future cycles, DSP execution, sound, IRQs or missing-history
adoption. Exact current native context must be checked before selecting it.
"""
from copy import deepcopy
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_keytone_start import (
    VirtualKeytoneStart, ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC, SLEEP_CALL, SLEEP_RETURN,
    FRAME_SP, MED_TCB, CODE_WINDOWS, SAVED_RETURNS, SETUP_WRITES, _digest)
from .virtual_second_keytone_start import VirtualSecondKeytoneStart, REQUEST_COMMIT
from .dsp_upsample_fir_copy import SOURCE, DESTINATION, STORE_PC as FIR_PC
from .vbi_pending_audio_notification import PREFIX_OUTPUTS, IDLE_ROW
from . import programming_cycle_request as native_request


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual keytone cycle3: ' + detail)


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class VirtualKeytoneCycle(VirtualSecondKeytoneStart):
    hook_pcs = (REQUEST_PC, REQUEST_COMMIT, SLEEP_CALL, SLEEP_RETURN)

    def __init__(self, firmware_data, *, cycle_serial=3, memory_read, registers,
                 authored_word, sherif_snapshot, programming_snapshot, shutdown_snapshot,
                 analog_power_snapshot, stop_snapshot, prior_stop_snapshots,
                 prior_start_snapshots, initial_ack_snapshot, afe_start_snapshot,
                 device_clock, sherif_write_count=None, queued_zero_snapshot=None,
                 queued_ff_snapshot=None, enabled=False):
        if type(cycle_serial) is not int or cycle_serial != 3:
            raise ValueError('Only the finite third-keytone descriptor is prepared')
        if (type(prior_stop_snapshots) is not tuple or len(prior_stop_snapshots) != 2
                or type(prior_start_snapshots) is not tuple or len(prior_start_snapshots) != 2
                or any(not callable(fn) for fn in (*prior_stop_snapshots, *prior_start_snapshots,
                    programming_snapshot, shutdown_snapshot, analog_power_snapshot))):
            raise ValueError('Keytone cycle requires exact prior histories and fresh programming/shutdown callbacks')
        # These role aliases all consult the same genuine aggregate. The new
        # predecessor validator joins its nested records; it invents no view.
        VirtualKeytoneStart.__init__(self, firmware_data, memory_read=memory_read, registers=registers,
            authored_word=authored_word, sherif_snapshot=sherif_snapshot,
            second_vbi_snapshot=programming_snapshot, operation_snapshot=programming_snapshot,
            med_cycle_snapshot=programming_snapshot, second_fir_snapshot=programming_snapshot,
            afe_start_snapshot=afe_start_snapshot, initial_ack_snapshot=initial_ack_snapshot,
            wt_stop_snapshot=stop_snapshot, device_clock=device_clock,
            sherif_write_count=sherif_write_count, queued_zero_snapshot=queued_zero_snapshot,
            queued_ff_snapshot=queued_ff_snapshot, enabled=enabled)
        self.cycle_serial = cycle_serial
        self._program, self._shutdown, self._analog = programming_snapshot, shutdown_snapshot, analog_power_snapshot
        self._prior_stops, self._prior_starts = prior_stop_snapshots, prior_start_snapshots
        self._pre = self._accepted_request = self._request_commit = None

    def _ready(self):
        return _matches(self._program(), dict(cycle_serial=4, phase='complete', completed=True))

    def _pending_ff_proof(self, *unused):
        return None  # The current descriptor binds the actual published shutdown3 ledger.

    def _initial_request(self, program=None, stop=None):
        # Later epoch subclasses own their separate source contracts.
        if type(self) is not VirtualKeytoneCycle:
            return None
        program=self._program() if program is None else program
        stop=self._wt() if stop is None else stop
        request=program.get('captured_native_request') if type(program) is dict else None
        proof=request.get('initial_followup_request') if type(request) is dict else None
        stop_request=stop.get('request') if type(stop) is dict else None
        address=stop_request.get('address') if type(stop_request) is dict else None
        if proof is None:
            _guard(address is None or type(address) is int and address==0x12749,
                'issued original-order program lost its owned cycle4 request')
            return None
        native_request.validate_descriptor(self._image,stop,proof)
        _guard(proof['source_history_sha256']==request.get('predecessor_history_sha256')
            and proof['source_history_sha256']==program.get('predecessor_history_sha256'),
            'owned cycle4 packet is detached from its actual programming source')
        return proof

    def _output_proof(self, state, *, kind, source, zero=None):
        count, value = ('mcu_zero_requests', 0) if kind == 'zero' else ('mcu_ff_requests', 0xFF)
        _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            cycle_serial=3, sequence_pending=False, pending_power_request=True,
            representative=value & 0x1F, known_mask=0x1F, unknown_mask=0xFFE0, **{count: 1})),
            'actual separate queued-' + kind + ' output proof is absent or partial')
        record = state.get('captured_request')
        _guard(_matches(record, dict(address=0x80500208, width=2, value=value, pc=0x080D8EAA))
            and set(record) == {'address', 'width', 'value', 'pc', 'proof'}
            and isinstance(record.get('proof'), dict), 'queued output is not the exact typed native store')
        proof = record['proof']
        _guard(self._request is not None and self._sleep_call is not None
            and self._pre is not None and self._request_commit is not None
            and self._accepted_request == self._request and self._invalidated is None,
            'queued output cannot reconstruct missing actual pre/store/commit/first-wait history')
        _guard(_matches(proof, dict(cycle_serial=3, keytone_request_sha256=_digest(self._request),
            keytone_sleep_call_sha256=_digest(self._sleep_call),
            keytone_request_write_ordinal=self._request['write_ordinal'],
            source_analog_history_sha256=_digest(source))),
            'queued output is detached from this exact request/first wait/source authority')
        observed = proof.get('keytone_observed_write_count')
        _guard(type(observed) is int and self._request['write_ordinal'] <= observed <= self._cursor(),
            'queued output cursor is not within actual continuous accepted writes')
        # Historical hash-only views of two actual captured counters. Neither
        # source is changed, and no request/time/input credit is reconstructed.
        wait_view = self._waiting_view(observed)
        program = self._program()
        _guard(type(program.get('observed_absolute_writes')) is int
            and program['observed_absolute_writes'] == self._cursor(),
            'programming collector lost current accepted-write continuity')
        program_view = dict(program, observed_absolute_writes=observed)
        shutdown, stop, afe = self._shutdown(), self._wt(), self._afe()
        for key, item in (('programming_history_sha256', program_view), ('shutdown_history_sha256', shutdown),
                          ('stop_history_sha256', stop)):
            _guard(proof.get(key) == _digest(item), 'queued output predecessor changed: ' + key)
        predecessors = (wait_view, program_view, shutdown, stop, afe)
        if kind == 'ff':
            _guard(isinstance(zero, dict) and isinstance(zero.get('captured_request'), dict)
                and proof.get('zero_request_sha256') == _digest(zero['captured_request'])
                and type(proof.get('known_gain_word')) is int and proof['known_gain_word'] == 0x44,
                'queued FF does not bind the actual same-cycle zero and known gain44')
            predecessors = (zero, *predecessors)
        _guard(proof.get('predecessor_history_sha256') == _digest(predecessors),
               'queued output full predecessor chain changed')
        tick, kernel = self._clock_state()
        _guard(type(proof.get('device_tick')) is int and self._sleep_call['device_tick'] <= proof['device_tick'] <= tick
            and type(proof.get('kernel_clock')) is int and 0 <= proof['kernel_clock'] <= 0xFFFFFFFF
            and ((proof['kernel_clock']-self._sleep_call['kernel_clock']) & 0xFFFFFFFF) < 0x80000000
            and ((kernel-proof['kernel_clock']) & 0xFFFFFFFF) < 0x80000000,
            'queued output timing is not actual chronology within this first native wait')
        return record

    def _analog_phase(self):
        analog = self._analog()
        _guard(isinstance(analog, dict), 'actual analog authority is unavailable')
        zero = self._queued_zero() if callable(self._queued_zero) else None
        ff = self._queued_ff() if callable(self._queued_ff) else None
        present = []
        for state, count in ((zero, 'mcu_zero_requests'), (ff, 'mcu_ff_requests')):
            captured = _matches(state, {count: 1}) and isinstance(state.get('captured_request'), dict)
            _guard(captured or state is None or _matches(state, {count: 0, 'captured_request': None}),
                   'malformed queued-output history cannot restore an earlier phase')
            present.append(captured)
        _guard(not present[1] or present[0], 'queued FF cannot exist without this cycle\'s actual zero')
        if not any(present):
            _guard(not any(k in analog for k in ('mcu_keytone_cycle_outputs', 'captured_keytone_cycle_outputs')),
                   'later analog publication has no separate actual output owner')
            return 'pending-zero', analog
        records = analog.get('captured_keytone_cycle_outputs')
        count = 2 if present[1] else 1
        _guard(type(analog.get('mcu_keytone_cycle_outputs')) is int
            and analog['mcu_keytone_cycle_outputs'] == count and type(records) is list and len(records) == count
            and _matches(analog, dict(authored_configuration_word=0xFF if present[1] else 0))
            and _matches(analog.get('partial_control_word'),
                dict(representative=0x1F if present[1] else 0, known_mask=0x1F, unknown_mask=0xFFE0)),
            'queued-output authority count, current word or reserved uncertainty changed')
        baseline = deepcopy(analog)
        baseline.pop('mcu_keytone_cycle_outputs')
        baseline.pop('captured_keytone_cycle_outputs')
        baseline.update(authored_configuration_word=0x1C,
            partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        zero_record = self._output_proof(zero, kind='zero', source=baseline)
        _guard(records[0] == zero_record and _digest(records[0]) == _digest(zero_record),
               'the published zero differs from the actual captured output record')
        after_zero = deepcopy(baseline)
        after_zero.update(authored_configuration_word=0, mcu_keytone_cycle_outputs=1,
            captured_keytone_cycle_outputs=[deepcopy(zero_record)],
            partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        if present[1]:
            ff_record = self._output_proof(ff, kind='ff', source=after_zero, zero=zero)
            _guard(records[1] == ff_record and _digest(records[1]) == _digest(ff_record),
                   'the published FF differs from the actual same-cycle output record')
        return ('queued-ff' if present[1] else 'queued-zero'), baseline

    def _program_proof(self, program, analog, stop):
        # The existing power-output owner borrows this proof routine directly.
        # Only this exact finite input owner adopts the new request context.
        VirtualKeytoneCycle._initial_request(self,program,stop)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        _guard(_matches(program, common | dict(cycle_serial=4, phase='complete', completed=True,
            invalidating_native_observation=None)), 'actual fourth programming collector is incomplete or invalid')
        fir, med, op = (program.get(k) for k in ('fir', 'med', 'operation'))
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._image[SOURCE-0x08000000+2*n:SOURCE-0x08000000+2*n+2], 'little'),
            pc=FIR_PC) for n in range(16)]
        expected_med = [dict(direction=d, address=0x80400024, width=2, value=v, pc=p) for d, p, v in
            (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
             ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        _guard(_matches(fir, common | dict(captured_halfwords=16, mcu_copy_stores_complete=True,
            source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=FIR_PC))
            and fir.get('captured_writes') == expected_fir
            and all(all(type(row.get(k)) is int for k in expected) for row, expected in zip(fir['captured_writes'], expected_fir))
            and fir.get('source_sha256') == hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and _matches(med, common | dict(completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
                shared_configuration_word=0x900, shared_pending_operation_word=1))
            and med.get('captured_accesses') == expected_med
            and all(all(type(row.get(k)) is type(v) for k, v in expected.items())
                for row, expected in zip(med['captured_accesses'], expected_med))
            and _matches(op, common | dict(issued=True, completed=True, known_mask=1, unknown_mask=0xFFFE,
                representative=1, operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True,
                configuration_global_store_observed=True))
            and _matches(op.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE)),
            'source-derived FIR/known configuration/opaque operation records changed')
        request, enqueue, dequeue, notification = (program.get(k) for k in
            ('captured_native_request', 'captured_am_enqueue', 'captured_am_dequeue', 'captured_notification'))
        _guard(_matches(request, dict(source='continuously-observed-fourth-first-FIR-store', cycle_serial=4,
            address=DESTINATION, width=2, value=expected_fir[0]['value'], pc=FIR_PC))
            and isinstance(enqueue, dict) and isinstance(dequeue, dict)
            and _matches(notification, dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86)),
            'continuously observed programming/AM enqueue/dequeue/838 tokens are missing')
        proof = notification.get('proof')
        row = struct.unpack_from('<3H', self._image, IDLE_ROW-0x08000000)
        prefix = [dict(address=a, width=2, value=row[n-5] if v is None else v, pc=p)
                  for n, (a, v, p) in enumerate(PREFIX_OUTPUTS)]
        _guard(_matches(proof, dict(cycle_serial=4, retained_mcu_playback_control=3,
                                   native_parameter_prefix=prefix))
            and all(all(type(record.get(k)) is int for k in ('address', 'width', 'value', 'pc'))
                    for record in proof['native_parameter_prefix']),
            'actual native parameter prefix/control3 changed')
        for key, value in (('request_sha256', request), ('enqueue_sha256', enqueue), ('dequeue_sha256', dequeue),
                           ('fir_sha256', fir), ('med_sha256', med), ('operation_sha256', op)):
            _guard(proof.get(key) == _digest(value), 'programming notification was detached from ' + key)
        for key, value in (('source_analog_history_sha256', _digest(analog)),
                           ('third_stop_history_sha256', _digest(stop))):
            _guard(_sha(program.get(key)) and program[key] == value and proof.get(key) == value,
                   'programming source analog or actual stop history changed')
        _guard(_sha(program.get('predecessor_history_sha256'))
            and proof.get('predecessor_history_sha256') == program['predecessor_history_sha256']
            and type(proof.get('native_prefix_final_write_count')) is int and proof['native_prefix_final_write_count'] >= 9
            and type(proof.get('sherif_known_word_count')) is int and proof['sherif_known_word_count'] > 0
            and _sha(proof.get('sherif_known_words_sha256')),
            'fresh native absolute prefix cursor/map proof is missing')
        return proof

    def _predecessors(self, *, after_request=False):
        _guard(type(self.cycle_serial) is int and self.cycle_serial == 3, 'descriptor serial changed')
        _, analog = self._analog_phase()
        program, shutdown, stop, initial, afe = (
            self._program(), self._shutdown(), self._wt(), self._initial(), self._afe())
        prior_stops = tuple(fn() for fn in self._prior_stops)
        prior_starts = tuple(fn() for fn in self._prior_starts)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        initial_order=self._initial_request(program,stop) is not None
        spent_stop = dict(recorded_native_stop_requests=1, issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, native_state2_observed=True)
        for item in (*prior_stops, stop):
            request=item.get('request') if type(item) is dict else None
            stop_byte=request.get('address') if initial_order and type(request) is dict else 0x12749
            if initial_order:
                _guard(type(stop_byte) is int and 0<stop_byte-1<stop_byte+0x33<=0x100000 and not (stop_byte-1)&3
                    and _matches(request,dict(width=1,value=1,pc=0x080E90CE,frame_sp=0x27FE4)),
                    'a prior stop lost its actual captured native player request')
            _guard(_matches(item, common | spent_stop)
                and _matches(item.get('invalidating_stop_write'), dict(address=stop_byte, width=1, value=0, pc=0x080E8F50))
                and isinstance(item.get('virtual_inputs'), list) and len(item['virtual_inputs']) == 7
                and all(_matches(r, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                    notification=19, control=2 if n < 6 else 0)) for n, r in enumerate(item['virtual_inputs'])),
                'a spent stop was reset, reused or detached from its actual new-open retirement')
        for item in prior_starts:
            _guard(_matches(item, common | dict(issued_test_inputs=2, issued_idle_inputs=1,
                issued_start_replies=1, recorded_native_requests=1, initial_authored_polls=1))
                and all(isinstance(item.get(k), dict) for k in
                    ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply')),
                'earlier idle/request/wait/reply history was reset or incomplete')
        _guard(_matches(initial, common | dict(recorded_native_requests=1, issued_test_inputs=1))
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
            'original audio input/pending AFE histories changed')
        _guard(_matches(shutdown, common | dict(cycle_serial=3, known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C))
            and _matches(shutdown.get('nonzero_read'), dict(issued=True, completed=True))
            and _matches(shutdown.get('low2_clear'), dict(issued=True, completed=True,
                board_store_validated=True, global_store_observed=True))
            and _matches(analog, common | dict(authored_configuration_word=0x1C, mcu_shutdown_cycle_low2_clears=1))
            and _matches(analog.get('partial_control_word'), dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)),
            'actual shutdown3/retained analog1C or unknown upper11 changed')
        self._program_proof(program, analog, stop)
        expected_rewrite = dict(address=ADDRESS, width=2, value=1 if after_request else 3,
                                pc=REQUEST_PC if after_request else 0x080DCCA8)
        stable_initial = dict(initial)
        _guard(_matches(stable_initial.get('invalidating_native_write'), expected_rewrite),
               'original reply retirement did not follow this actual MCU write')
        stable_initial.pop('invalidating_native_write')
        stable_starts = []
        cursor = self._cursor()
        for state in prior_starts:
            _guard(_matches(state.get('invalidating_native_write'), expected_rewrite)
                and type(state.get('observed_absolute_writes')) is int and state['observed_absolute_writes'] == cursor,
                'old start retirement/cursor changed without the actual current store')
            stable = dict(state)
            stable.pop('invalidating_native_write')
            stable.pop('observed_absolute_writes')
            stable_starts.append(stable)
        _guard(type(program.get('observed_absolute_writes')) is int and program['observed_absolute_writes'] == cursor,
               'programming collector lost actual accepted-write continuity')
        stable_program = dict(program)
        stable_program.pop('observed_absolute_writes')
        digest = _digest((stable_program, shutdown, analog, stop, prior_stops, stable_starts, stable_initial, afe))
        _guard(self._parents is None or self._parents == digest,
               'finite-cycle predecessor histories changed after its idle input')
        return digest

    def _register_queue(self, phase):
        current, _ = self._analog_phase()
        if self._initial_request() is not None:
            if current=='queued-ff':
                _guard(phase in ('sleep-return','reply') and self._ordinary(0x45B74,8)==bytes(8)
                    and self._ordinary(0x45B7C,40)==struct.pack('<10I',7,7,
                        0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0),
                    'actual original-order zero/FF requires its own queue7/7 before first return/reply')
            else:
                _guard(current=='pending-zero' and phase not in ('sleep-return','reply'),
                    'original-order first return needs separately captured native zero/FF outputs')
                _guard(self._ordinary(0x45B74,8)==bytes.fromhex('0001000000000000')
                    and self._ordinary(0x45B7C,40)==struct.pack('<10I',6,5,
                        0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0),
                    'original-order current pending zero queue6/5 changed')
            return
        if current == 'queued-zero':
            _guard(False, 'actual queued zero is intermediate provenance; same-cycle FF must precede the first return/reply')
        if current == 'queued-ff':
            _guard(phase in ('sleep-return', 'reply')
                and self._ordinary(0x45B74, 8) == bytes(8)
                and self._ordinary(0x45B7C, 40) == struct.pack('<10I',
                    6, 6, 0x80500208, 0, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF),
                'actual zero/FF requires exact cleared flags and wrapped register queue6/6 only after its first wait')
            return
        _guard(phase not in ('sleep-return', 'reply'), 'first return/reply requires both actual queued outputs')
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',
                5, 4, 0x80500208, 0, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF),
            'descriptor requires its actual fifth queued-zero producer and fourth consumer')

    def _context(self, pc, sp, *, phase):
        descriptor=self._initial_request()
        handle=descriptor['handle_address'] if descriptor is not None else 0x12748
        if descriptor is not None:
            _guard(self._u32(FRAME_SP+0x14)==handle
                and self._u32(FRAME_SP+0x94)==descriptor['med_request_address']
                and self._u32(FRAME_SP+0x9C)==descriptor['ilm_address']
                and self._u32(FRAME_SP+0xA4)==0x081B67BB,
                'actual saved MED parent differs from the sealed cycle4 player/request/ILM')
        _guard(type(pc) is int and self._regs(15) == pc and type(sp) is int and sp == FRAME_SP
            and self._regs(13) == FRAME_SP and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._u32(MED_TCB+0x24) == 0x274B0 and self._u32(MED_TCB+0x30) == 0xBF8,
            'actual cycle3 MED task/frame changed')
        expected = {6: 0x08247F90, 7: 0, 10: 0x274B0, 11: MED_TCB-8}
        if phase == 'idle': expected.update({0: 0x58000440, 1: 1, 2: 1, 3: 1, 4: 0x58000400, 5: 0})
        elif phase in ('request', 'commit'): expected.update({0: 1, 4: 0x58000400, 5: 0})
        elif phase == 'initial-poll': expected.update({0: 0x58000400, 4: 0x2BD, 5: 0})
        elif phase == 'sleep-call': expected.update({0: 2, 4: 0x2BD, 5: 0})
        else: expected.update({4: 0x2BD, 5: 0 if phase == 'sleep-return' else 1})
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in expected.items()),
               'native operands, finite request caller or first iteration changed')
        _guard(all(self._u32(FRAME_SP+o) == v for o, v in SAVED_RETURNS)
            and self._ordinary(FRAME_SP+0x6C, 0x24) == struct.pack('<9I',
                0x082929AC, 0x84, 2, 0, 0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
            and (descriptor is not None or self._ordinary(0x127D8, 0x18) == struct.pack('<6I', 0x240001, 0, 0x082929AC, 0x84, 0x11, 0))
            and self._ordinary(handle, 4) == b'\x03\0\x01\x64'
            and self._ordinary(handle+0x14, 20) == struct.pack('<5I',
                0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._u32(0x1C54C+8) == 0x082929EE
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(0x6B63C, 2) == bytes(2)
            and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0),
            'active asset/null channels, fresh ring or native MED return chain changed')
        _guard(self._ordinary(0x45BAC, 72) == struct.pack('<18I',
            0x10, 0, 7, 7, *(0x08184AF9, 0x20040, 0x080D97F5, 0)*3, 0x08184AF9, 0x20040),
            'actual seventh AM callback/queue7/7 changed')
        self._register_queue(phase)
        for address, size in CODE_WINDOWS:
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size],
                   'native idle/store/poll/Sleep2/caller code changed')
        if phase in ('sleep-return', 'reply'):
            _guard(self._ordinary(MED_TCB+0x18, 1) == b'\0' and self._u32(MED_TCB+0x74) == 0
                and self._u32(MED_TCB+0x7C) == 0 and self._u32(MED_TCB+0x80) == MED_TCB,
                'actual MED timer has not expired and become runnable')
        frame = hashlib.sha256(self._ordinary(FRAME_SP, 0x60)).hexdigest()
        _guard(self._frame_hash is None or frame == self._frame_hash, 'actual request frame changed')
        return frame

    def _same_programming_map(self, state, proof):
        return state.get('full_known_words_sha256') == proof['sherif_known_words_sha256']

    def _history(self, expected_word):
        word, state = self._word(), self._sherif()
        total = state.get('counts', {}).get('writes') if isinstance(state, dict) else None
        _guard(isinstance(word, (tuple, list)) and len(word) == 2 and all(type(v) is int for v in word)
            and tuple(word) == (expected_word, 0xFFFF), 'actual authored MCU word/mask changed')
        _guard(_matches(state, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256))
            and type(total) is int and total >= 1 and total == self._cursor() and isinstance(state.get('recent'), list),
            'authoritative owner/history/cursor is unavailable')
        if self._idle is not None:
            _guard(self._observed_total == total and self._invalidated is None,
                   'accepted-store continuity was lost or this token invalidated')
        else:
            proof = self._program()['captured_notification']['proof']
            _guard(total >= proof['native_prefix_final_write_count']+len(SETUP_WRITES)
                and self._same_programming_map(state, proof)
                and state.get('known_word_count') == proof['sherif_known_word_count']
                and total > max(fn()['request']['write_ordinal'] for fn in self._prior_starts),
                'idle test must follow the fresh actual programming/setup prefix')
        return total, state['recent']

    def observe_native_request(self, address, width, value, *, pc, sp=None):
        accepted = super().observe_native_request(address, width, value, pc=pc, sp=sp)
        if accepted:
            # Descriptive metadata for this just-observed store, not adoption
            # or replacement of a retained request/timestamp/credit.
            self._accepted_request['source'] = 'continuously-observed-keytone-cycle-store'
            self._accepted_request['cycle_serial'] = self.cycle_serial
        return accepted

    def _snapshot(self, copy_record):
        state = VirtualKeytoneStart._snapshot(self, copy_record)
        state.update(policy='EMULATOR POLICY: finite virtual cycle3 idle0/start2; explicitly selected',
            cycle_serial=self.cycle_serial, native_request_pre=copy_record(self._pre),
            accepted_native_store=copy_record(self._accepted_request), native_request_commit=copy_record(self._request_commit),
            request_scope='third Wood_mid start only; previous1/7/2/7/2/7 histories remain spent',
            queued_output_scope='separate fresh output proofs required; no inferred zero/FF phase',
            future_requests_polls_and_held_bootstrap='unsupported; no missing pre/store/commit/wait reconstruction')
        return state
