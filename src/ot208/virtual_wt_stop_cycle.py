"""Fresh-request WT stop epochs, each with its own seven/42 input budget.

Reuse the original native IRQ/HISR/task/ring algorithm. Completed epochs and
start histories are retained separately; no GUI key or screen selects credit.
"""
from copy import deepcopy
from functools import lru_cache
import marshal
import struct
from types import MethodType

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .sherif import live_write_authority
from . import game_midi_request,wt_pending_tone,wt_call_stop_context,wt_cycle_object
from .wt_tone_off_completion import native_completion
from .virtual_wt_stop_service import (VirtualWTStopService, STOP_PC, STOP_COMMIT_PC, STOP_BYTE,
    OBJECT, FRAME_SP, MED_TCB, CONTROL, MAILBOX, VBI_STOP, END_COMMIT, _digest)


AM_BASE, PRODUCER, CONSUMER = 0x45BAC, 0x45BB4, 0x45BB8
ENQUEUE_PCS = (0x080D9F86, 0x080D9F88, 0x080D9F8E)
ENQUEUE_COMMIT, DEQUEUE_PC, DEQUEUE_COMMIT = 0x080D9F90, 0x080D977A, 0x080D977C


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 fresh WT stop cycle: '+detail)


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items())


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


@lru_cache(maxsize=4)
def _history_digests(encoded):
    return tuple(_digest(record) for record in marshal.loads(encoded))


class VirtualWTStopCycle(VirtualWTStopService):
    hook_pcs = (*VirtualWTStopService.hook_pcs, *ENQUEUE_PCS, ENQUEUE_COMMIT, DEQUEUE_PC, DEQUEUE_COMMIT,
        wt_pending_tone.STATE_RETURN)
    ordinary_write_range = (PRODUCER-63, AM_BASE+16+8*8-1)

    def __init__(self, firmware_data, *, memory_read, registers, completed_stop_snapshots,
                 completed_start_snapshots, initial_ack_snapshot, programming_snapshot,
                 analog_power_snapshot, afe_start_snapshot, vbi_snapshot, sherif_snapshot,
                 authored_word, device_clock, on_irq, enabled=False):
        if (type(completed_stop_snapshots) is not tuple or type(completed_start_snapshots) is not tuple
            or len(completed_stop_snapshots) < 3 or len(completed_start_snapshots) != len(completed_stop_snapshots)
            or any(not callable(fn) for fn in (*completed_stop_snapshots, *completed_start_snapshots, programming_snapshot))):
            raise ValueError('Fresh WT cycles require every separate completed stop/start history and current programming source')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            initial_ack_snapshot=initial_ack_snapshot, afe_start_snapshot=afe_start_snapshot,
            vbi_snapshot=vbi_snapshot, analog_power_snapshot=analog_power_snapshot,
            sherif_snapshot=sherif_snapshot, authored_word=authored_word, device_clock=device_clock,
            on_irq=on_irq, enabled=enabled)
        self.cycle_serial = len(completed_stop_snapshots)+1
        self._previous_stops, self._previous_starts = completed_stop_snapshots, completed_start_snapshots
        self._programming = programming_snapshot
        self._am_before = self._register_queue_before = self._am_cursor = self._am_slot = None
        self._shutdown_stores = []
        self._shutdown_enqueue = self._shutdown_dequeue_store = self._shutdown_dequeue = None

    def _ready(self):
        stops, _ = self._history()
        return all(_matches(fn(), dict(issued_notifications=7, native_state2_observed=True)) for fn in stops)

    def _history(self):
        return self._previous_stops, self._previous_starts

    def _prior_stop_byte(self, stop, *, captured):
        return wt_cycle_object.stop_byte(stop) if captured or game_midi_request.is_exit_stop(stop) else STOP_BYTE

    def _code(self):
        super()._code()
        for start,size in ((0x080D9740,0x40),(0x0810BE30,0x38),(0x081B5E92,0x30)):
            _guard(self._ordinary(start,size)==self._image[start-0x08000000:start-0x08000000+size],
                'native AM consumer or evidenced MED stop caller changed')

    def _registered(self, replacement=None):
        game = game_midi_request.stop_source(self)
        if game is not None:
            self._registered_player()
            header = b'\x05\0' if self._native_clear is not None else b'\x03\x01' if self._saw_store else b'\x03\0'
            game_midi_request.registered(self, game[1]['player'], stop_header=header, menu=game[1].get('menu') is True)
            return
        if wt_cycle_object.registered(self):
            return
        super()._registered()
        frame_sp=(self._pre['registers'][13] if self._pre is not None else self._regs(13))
        catalog = (wt_cycle_object.is_catalog_replacement(self._pre.get(wt_cycle_object.REPLACEMENT_PLAY))
            if self._pre is not None else
            frame_sp == FRAME_SP and self._u32(frame_sp+0x64) == wt_cycle_object.CATALOG_STOP_RETURN)
        request_header=0x240000 if frame_sp in (FRAME_SP+8, wt_cycle_object.PREVIEW_STOP_SP) or catalog else 0x240001
        call_stop=wt_call_stop_context.current(self)
        if self._pre is not None:
            replacement = self._pre.get(wt_cycle_object.REPLACEMENT_PLAY)
        previous_catalog = wt_cycle_object.catalog_asset(self._image, live_stop_snapshot(self._previous_stops[-1]))
        address, size = previous_catalog or (0x082929AC, 0x84)
        _guard(self._ordinary(0x1C9EC, 12) == struct.pack('<3I', address, size, 1)
            and (call_stop is not None or replacement is not None
                or self._ordinary(0x127D8, 24) == struct.pack('<6I', request_header, 0, 0x082929AC, 0x84, 0x11, 0))
            and self._u32(0x1C54C+8) == address+(0x5F if previous_catalog else 0x42)
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64),
            'current native MIDI source/parser/format or null channels changed')

    def _object_address(self):
        return wt_cycle_object.object_address(self)

    def _parents(self):
        from .audio_programming_cycle import live_programming_snapshot
        from .virtual_keytone_epoch import live_keytone_snapshot
        if self._pre is not None:wt_pending_tone.validate(self)
        call = wt_call_stop_context.current(self)
        if call is not None and 'early_sos_start_sha256' in call:
            stops, starts = self._history()
            snapshots = [fn() for fn in stops]
            _guard(all(_matches(state, dict(native_state2_observed=True, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7)) for state in snapshots),
                'the early SOS follow-up requires each spent prior native stop')
            for snapshot in snapshots:
                snapshot.pop('invalidating_stop_write', None)
            fixed_starts = [fn() for fn in starts]
            for snapshot in fixed_starts:
                snapshot.pop('invalidating_native_write', None)
                snapshot.pop('observed_absolute_writes', None)
            ack = self._ack()
            ack.pop('invalidating_native_write', None)
            return dict(completed_stops=_digest(snapshots), completed_starts=_digest(fixed_starts),
                initial_reply=_digest(ack), afe=_digest(self._afe()), vbi=_digest(self._vbi()),
                analog=_digest(self._analog()), programming=_digest(call))
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        previous_stops, previous_starts = self._history()
        stops = tuple(live_stop_snapshot(fn) for fn in previous_stops)
        starts = tuple(live_keytone_snapshot(fn) for fn in previous_starts)
        _guard(type(self.cycle_serial) is int and self.cycle_serial == len(stops)+1
            and len(starts) == len(stops), 'native epoch serial or immutable prior history prefix changed')
        fixed_stops, fixed_starts = [], []
        captured_handles = (game_midi_request.stop_source(self) is not None
            or wt_cycle_object.descriptor(self, detached=False) is not None)
        for stop in stops:
            _guard(_matches(stop, common | dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
                and isinstance(stop.get('request'), dict)
                and isinstance(stop.get('virtual_inputs'), list) and len(stop['virtual_inputs']) == 7
                and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=MAILBOX,
                    notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(stop['virtual_inputs'])),
                'a prior independent seven-event stop budget or native request was reset or changed')
            for key, expected in (
                ('captured_native_stop_clear', dict(address=self._prior_stop_byte(stop, captured=captured_handles),
                    width=1, value=0, pc=0x0813D390)),
                ('captured_native_control3', dict(address=CONTROL, width=2, value=3, pc=0x080DCCA8)),
                ('captured_pending_vbi839', dict(address=VBI_STOP, width=2, value=0x839, pc=0x080D9844))):
                _guard(_matches(stop.get(key), expected)or key=='captured_pending_vbi839'
                    and stop.get(key)is None and wt_call_stop_context.previous_tone_stop(self,stop),
                    'prior native stop producer/control3/839 history changed')
            fixed = dict(stop)
            fixed.pop('invalidating_stop_write', None)  # Live retirement metadata, never a new request/budget.
            fixed_stops.append(fixed)
        authority = live_write_authority(self._sherif)
        total = authority.get('counts', {}).get('writes') if isinstance(authority, dict) else None
        _guard(_matches(authority, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256))
            and type(total) is int, 'actual authoritative MCU write cursor is unavailable')
        last_ordinal = 0
        for start in starts:
            _guard(_matches(start, common | dict(issued_idle_inputs=1, issued_start_replies=1, issued_test_inputs=2,
                recorded_native_requests=1, initial_authored_polls=1))
                and all(isinstance(start.get(k), dict) for k in ('idle_input', 'request', 'initial_authored_poll',
                    'native_sleep_call', 'native_sleep_return', 'start_reply'))
                and _matches(start['request'], dict(address=CONTROL, width=2, value=1, pc=0x08188108))
                and type(start['request'].get('write_ordinal')) is int and start['request']['write_ordinal'] > last_ordinal
                and _matches(start['start_reply'], dict(address=CONTROL, width=2, value=2, pc=0x08188112, iteration=1))
                and start['start_reply'].get('request_write_ordinal') == start['request']['write_ordinal']
                and _sha(start['request'].get('frame_sha256')) and _sha(start['request'].get('predecessor_history_sha256'))
                and type(start.get('observed_absolute_writes')) is int and start['observed_absolute_writes'] == total,
                'a prior fresh start request/first wait/two-input budget or continuous cursor changed')
            sleep, returned = start['native_sleep_call'], start['native_sleep_return']
            _guard(_matches(sleep, dict(pc=0x08188136)) and _matches(returned, dict(pc=0x0818813A))
                and type(sleep.get('kernel_clock')) is int and type(returned.get('kernel_clock')) is int
                and 2 <= ((returned['kernel_clock']-sleep['kernel_clock']) & 0xFFFFFFFF) < 0x80000000,
                'a prior start lacks its actual first native Sleep2 call/return')
            expected_rewrite = self._control_stop or dict(address=CONTROL, width=2, value=1, pc=0x08188108)
            _guard(start.get('invalidating_native_write') == (self._control_stop if start is starts[-1] else expected_rewrite),
                'actual previous-start retirement does not follow this native control transition')
            fixed = dict(start)
            fixed.pop('invalidating_native_write', None)
            fixed.pop('observed_absolute_writes', None)
            fixed_starts.append(fixed)
            last_ordinal = start['request']['write_ordinal']
        ack, afe, vbi, analog = self._ack(), self._afe(), self._vbi(), self._analog()
        program = live_programming_snapshot(self._programming)
        _guard(_matches(ack, common | dict(recorded_native_requests=1, issued_test_inputs=1))
            and _matches(ack.get('latest_input'), dict(address=CONTROL, width=2, value=2, pc=0x08188112, iteration=1))
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1))
            and _matches(vbi, common | dict(mcu_notification_requests=1, pending_notification=True))
            and (_matches(analog, common | dict(authored_configuration_word=0xFF, documented_rw_control_mask=0x1F))
                and _matches(analog.get('partial_control_word'), dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
                or wt_call_stop_context.current(self)is not None)
            and _matches(program, common | dict(cycle_serial=self.cycle_serial, phase='complete', completed=True,
                invalidating_native_observation=None))
            and type(program.get('observed_absolute_writes')) is int and program['observed_absolute_writes'] == total,
            'actual current programming/analog source or original pending-output/input history changed')
        latest = starts[-1]
        _guard(latest.get('accepted_native_store') == latest['request']
            and _matches(latest.get('native_request_pre'), dict(pc=0x08188108))
            and _matches(latest.get('native_request_commit'), dict(pc=0x0818810A))
            and all(record.get('frame_sha256') == latest['request']['frame_sha256'] for record in
                (latest['native_request_pre'], latest['native_request_commit'], latest['native_sleep_call'], latest['native_sleep_return'])),
            'the active playback lost its genuine original pre/store/commit/first-wait history')
        fixed_ack, fixed_program = dict(ack), dict(program)
        fixed_ack.pop('invalidating_native_write', None)
        fixed_program.pop('observed_absolute_writes', None)
        # Live predicates above still run for each input. Reuse canonical
        # JSON digests only on an exact typed match of the normalized records.
        records = (fixed_stops, fixed_starts, fixed_ack, afe, vbi, analog, fixed_program)
        try:
            encoded = marshal.dumps(records, 2)
        except ValueError:
            digests = tuple(_digest(record) for record in records)
        else:
            digests = _history_digests(encoded)
        return dict(zip(('completed_stops', 'completed_starts', 'initial_reply', 'afe', 'vbi',
                         'analog', 'programming'), digests))

    def _first_context(self, *, committed):
        frame_sp=self._regs(13)
        object_=self._object_address()
        call_stop=wt_call_stop_context.admission(self)
        string_stop = (None if call_stop is not None and 'early_sos_start_sha256' in call_stop
            else wt_cycle_object.admit_stop_by_string(self))
        preview_stop=wt_cycle_object.admit_preview_stop(self)
        replacement = wt_cycle_object.admit_replacement_play(self) if call_stop is None else None
        game = game_midi_request.stop_source(self)
        if game is not None and not game[1].get('menu'):
            _guard(string_stop is not None and call_stop is None
                and self._ordinary(0x712C6, 4) == b'\xc3\xb0\xc2\xb0',
                'F1 exit requires its native MED stop-by-string and menu transition')
        if self._pre is not None:
            _guard(replacement == self._pre.get(wt_cycle_object.REPLACEMENT_PLAY),
                'replacement MED packet changed between actual pre/store/commit')
            _guard(string_stop == self._pre.get(wt_cycle_object.STRING_STOP),
                'stop-by-string MED packet changed between actual pre/store/commit')
            _guard(preview_stop == self._pre.get(wt_cycle_object.PREVIEW_STOP),
                'preview stop packet changed between actual pre/store/commit')
        callers={FRAME_SP:0x081B6761,FRAME_SP+8:0x0810BE55}
        if wt_cycle_object.is_catalog_replacement(replacement):
            callers[FRAME_SP] = wt_cycle_object.CATALOG_STOP_RETURN
        if preview_stop is not None:
            callers[wt_cycle_object.PREVIEW_STOP_SP] = wt_cycle_object.PREVIEW_STOP_RETURN
        _guard(type(frame_sp) is int and frame_sp in callers,
            'native MED stop frame is not a proved keytone or shutdown caller')
        if frame_sp==FRAME_SP+8 and call_stop is None and string_stop is None:
            _guard(self._ordinary(0x96A38,8)==bytes.fromhex('0000000000010000')
                and self._ordinary(0x712C6,4)==bytes(4),
                'distinct native shutdown caller lacks its actual shutdown flag and cleared screen route')
        expected = {0: 1, 1: 1, 2: 0, 3: 6, 4: object_, 5: 0x1C54C, 6: 0, 7: 0x082482D8,
            10: 0x274B0, 11: MED_TCB-8, 13: frame_sp, 14: 0x081B5EA9,
            15: STOP_COMMIT_PC if committed else STOP_PC}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in expected.items())
            and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._ordinary(object_, 2) == (b'\x03\x01' if committed else b'\x03\0')
            and self._ordinary(0x6B63C, 2) == bytes(2)
            and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0)
            and all(self._u32(frame_sp+o) == v for o, v in
                ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, callers[frame_sp])))
            and (call_stop is not None or string_stop is not None or replacement is not None or preview_stop is not None
                or self._u32(0x46510) == 0x080E9195 and self._u32(0x293E8) == 0x08030E65),
            'actual MED native stop/caller/untouched ring differs; no GUI key supplies credit')
        self._registered(replacement); self._code(); self._known_control(1)
        producer, consumer = self._u32(PRODUCER), self._u32(CONSUMER)
        program = self._programming()
        dequeue = program.get('captured_am_dequeue') if isinstance(program, dict) else None
        am=self._ordinary(AM_BASE,80);flags=self._ordinary(0x45B74,8)
        pending_tone=wt_pending_tone.admission(self,am,flags,dequeue) if producer!=consumer else None
        _guard((call_stop is not None or (pending_tone is not None or producer == consumer and _matches(dequeue, dict(producer=producer, consumer_after=consumer,
            callback=0x08184AF9, argument=0x20040, commit_pc=DEQUEUE_COMMIT))
            and (flags == bytes(8) or string_stop is not None and flags == bytes.fromhex('0001000000000000')))
            and self._u16(AM_BASE) == 0x10),
            'the actual currently consumed playback callback/cursor or cleared analog flags changed')
        am, queue = self._ordinary(AM_BASE, 80), self._ordinary(0x45B7C, 40)
        if game is not None:
            game_midi_request.stop_queues(self, *game, am, queue)
        q = struct.unpack('<10I', queue)
        _guard(call_stop is not None or q[0] == q[1] and all(q[2+2*n] == 0x80500208 and q[3+2*n] in (0, 0xFF) for n in range(4))
            and (q[3+2*((q[1]-1)&3)] == 0xFF
                 or replacement is not None and q == wt_cycle_object.REPLACEMENT_QUEUE),
            'actual wrapped analog queue is not drained with the evidenced native output slots')
        slot = AM_BASE+16+8*(producer&7)
        baseline=am[16+8*(producer&7):24+8*(producer&7)]
        _guard((producer<8 and baseline==bytes(8)) or (producer>=8 and baseline in
            (struct.pack('<2I',0x080D97F5,0),struct.pack('<2I',0x08184AF9,0x20040))),
            'unused wrapped AM slot does not retain a supported native callback/argument baseline')
        if self._am_before is None:
            self._am_before, self._register_queue_before = am, queue
            self._am_cursor, self._am_slot = producer, slot
        else:
            _guard((am, queue, producer, slot) == (self._am_before, self._register_queue_before, self._am_cursor, self._am_slot),
                'native queue baseline changed between actual pre/store/commit')
        return self._parents()

    def observe_native_instruction(self, pc):
        if pc in (*ENQUEUE_PCS, ENQUEUE_COMMIT, DEQUEUE_PC, DEQUEUE_COMMIT,wt_pending_tone.STATE_RETURN):
            return self._observe_am_instruction(pc)
        if pc == STOP_PC and not self._ready(): return False
        if pc == END_COMMIT and self._end_store:
            if self._invalid is not None: return False
            tone=native_completion(self)
            _guard(tone or self._event == self._completed == 7 and self._stage == 7 and len(self._inputs) == 7
                and self._tick_done and self._hisr_done and self._shutdown_dequeue is not None
                and self._ordinary(self._object_address(), 2) == b'\x02\0' and self._u16(AM_BASE) == 0
                and self._u32(PRODUCER) == self._u32(CONSUMER) == (self._am_cursor+1)&0xFFFFFFFF
                and self._vbi_stop is not None, 'native state2 lacks this actual fresh queued shutdown and839')
            self._native_state2 = True
            return True
        accepted = super().observe_native_instruction(pc)
        if pc==STOP_PC and accepted:
            wt_pending_tone.seal(self)
            wt_call_stop_context.seal(self)
            call = wt_call_stop_context.proof(self)
            string_stop = (None if call is not None and 'early_sos_start_sha256' in call
                else wt_cycle_object.admit_stop_by_string(self))
            if string_stop is not None:
                self._pre[wt_cycle_object.STRING_STOP] = string_stop
            replacement = (wt_cycle_object.admit_replacement_play(self)
                if wt_call_stop_context.proof(self) is None else None)
            if replacement is not None:
                self._pre[wt_cycle_object.REPLACEMENT_PLAY] = replacement
            preview_stop = wt_cycle_object.admit_preview_stop(self)
            if preview_stop is not None:
                self._pre[wt_cycle_object.PREVIEW_STOP] = preview_stop
        if pc == STOP_COMMIT_PC and accepted and self._request is not None:
            self._request.update(source='continuously-observed-native-stop-cycle', cycle_serial=self.cycle_serial,
                frame_sp=self._pre['registers'][13],am_cursor_before=self._am_cursor, shutdown_slot=self._am_slot)
            if wt_pending_tone.proof(self)is not None:
                self._request['pending_tone_on_admission_sha256']=_digest(wt_pending_tone.proof(self)['admission'])
            if wt_call_stop_context.proof(self)is not None:
                self._request['native_call_stop_sha256']=_digest(wt_call_stop_context.proof(self))
            if wt_cycle_object.STRING_STOP in self._pre:
                self._request['owned_stop_by_string_sha256'] = _digest(self._pre[wt_cycle_object.STRING_STOP])
            if wt_cycle_object.REPLACEMENT_PLAY in self._pre:
                self._request['owned_replacement_play_sha256'] = _digest(self._pre[wt_cycle_object.REPLACEMENT_PLAY])
            if wt_cycle_object.PREVIEW_STOP in self._pre:
                self._request['owned_preview_stop_sha256'] = _digest(self._pre[wt_cycle_object.PREVIEW_STOP])
        return accepted

    def observe_native_store(self, address, width, value, *, pc, sp=None):
        if self._native_state2:
            # A completed stop retains its player byte for a later native reopen.
            # Its AM enqueue and dequeue are closed, so subsequent AM work belongs
            # to its own producer, even when the player is never reopened.
            stop_byte = self._request['address']
            if address <= stop_byte < address + width:
                return super().observe_native_store(address, width, value, pc=pc, sp=sp)
            return False
        if wt_pending_tone.observe_store(self,address,width,value,pc,sp):return True
        if self._pre is None and self._request is None:return False
        stop_byte=self._object_address()+1
        if address <= stop_byte < address+width:
            if self._request is None and self._pre is not None:
                frame_sp=self._pre['registers'][13]
                _guard(all(type(v) is int for v in (address,width,value,pc,sp))
                    and (address,width,value,pc,sp)==(stop_byte,1,1,STOP_PC,frame_sp)
                    and (frame_sp in (FRAME_SP,FRAME_SP+8) or wt_cycle_object.PREVIEW_STOP in self._pre)
                    and self._ordinary(stop_byte,1)==b'\0' and not self._saw_store,
                    'the fresh stop store lost its actually observed native caller frame')
                self._saw_store=True
                return True
            return super().observe_native_store(address, width, value, pc=pc, sp=sp)
        if self._request is None or self._invalid is not None or self._am_slot is None: return False
        targets = (self._am_slot, self._am_slot+4, PRODUCER, CONSUMER)
        if not any(address < a+4 and a < address+width for a in targets): return False
        _guard(self._event == 7 and self._stage == 7 and self._control_stop is not None
            and all(type(v) is int for v in (address, width, value, pc, sp)) and width == 4
            and self._regs(15) == pc and self._regs(13) == sp,
            'only actual seventh-event native shutdown AM word stores are owned')
        self._code(); self._parents()
        next_cursor = (self._am_cursor+1)&0xFFFFFFFF
        if address != CONSUMER:
            index = len(self._shutdown_stores)
            expected = ((self._am_slot, 0x080D97F5, ENQUEUE_PCS[0]),
                (self._am_slot+4, 0, ENQUEUE_PCS[1]), (PRODUCER, next_cursor, ENQUEUE_PCS[2]))
            _guard(index < 3 and (address, value, pc) == expected[index]
                and self._shutdown_enqueue is None and self._u32(PRODUCER) == self._am_cursor
                and wt_pending_tone.consumer_allowed(self,self._u32(CONSUMER))
                and self._regs(4) == 0x080D97F5 and self._regs(5) == 0 and self._regs(7) == AM_BASE
                and self._regs(14) == 0x080D9F5B,
                'actual ordered shutdown function/argument/producer token changed')
            baseline=self._am_before[16+8*(self._am_cursor&7):24+8*(self._am_cursor&7)]
            expected_slot=(baseline if index==0 else struct.pack('<I',0x080D97F5)+baseline[4:]
                if index==1 else struct.pack('<2I',0x080D97F5,0))
            _guard(self._ordinary(self._am_slot,8)==expected_slot,
                'wrapped native slot changed outside its three actual fresh enqueue stores')
            self._shutdown_stores.append(dict(address=address, width=width, value=value, pc=pc, sp=sp,
                device_tick=self._tick(), request_sha256=_digest(self._request)))
            return True
        _guard((value, pc) == (next_cursor, DEQUEUE_PC) and self._shutdown_enqueue is not None
            and self._shutdown_dequeue_store is None and self._u32(PRODUCER) == next_cursor
            and self._u32(CONSUMER) == self._am_cursor and self._regs(0) == 0
            and self._regs(1) == 0x080D97F5 and self._regs(4) == AM_BASE,
            'native shutdown dequeue lacks this exact actual new producer token')
        self._shutdown_dequeue_store = dict(address=address, width=width, value=value, pc=pc, sp=sp,
            device_tick=self._tick(), enqueue_sha256=_digest(self._shutdown_enqueue))
        return True

    def _observe_am_instruction(self, pc):
        if self._request is None or self._invalid is not None or self._native_state2: return False
        if wt_pending_tone.observe_instruction(self,pc):return True
        _guard(self._regs(15) == pc, 'native AM observer is not at the actual instruction')
        if pc in (*ENQUEUE_PCS, DEQUEUE_PC): return False
        next_cursor = (self._am_cursor+1)&0xFFFFFFFF
        if pc == ENQUEUE_COMMIT:
            _guard(len(self._shutdown_stores) == 3 and self._shutdown_enqueue is None
                and self._u32(PRODUCER) == next_cursor and wt_pending_tone.consumer_allowed(self,self._u32(CONSUMER))
                and self._u32(self._am_slot) == 0x080D97F5 and self._u32(self._am_slot+4) == 0,
                'held next AM producer cannot reconstruct absent native shutdown stores')
            self._shutdown_enqueue = dict(cycle_serial=self.cycle_serial, cursor_before=self._am_cursor,
                cursor_after=next_cursor, slot=self._am_slot, request_sha256=_digest(self._request),
                stores=deepcopy(self._shutdown_stores), device_tick=self._tick())
            return True
        _guard(self._shutdown_dequeue_store is not None and self._shutdown_enqueue is not None
            and self._shutdown_dequeue is None and self._u32(PRODUCER) == self._u32(CONSUMER) == next_cursor
            and self._regs(0) == 0 and self._regs(1) == 0x080D97F5,
            'held next AM consumer cannot reconstruct absent native shutdown dequeue')
        self._shutdown_dequeue = dict(cycle_serial=self.cycle_serial, cursor=next_cursor,
            enqueue_sha256=_digest(self._shutdown_enqueue), store=deepcopy(self._shutdown_dequeue_store), device_tick=self._tick())
        return True

    def preflight_native_control_output(self, address, width, value, *, pc, sp=None):
        if address != CONTROL or not self._event: return False
        _guard(self.enabled is True and self._invalid is None and (width, value, pc, self._event, self._stage) == (2, 3, 0x080DCCA8, 6, 7)
            and self._control_stop is None and self._regs(15) == pc and self._regs(0) == 3 and self._regs(5) == 0x58000400,
            'only this fresh event6 native command3 may pass retired output owners')
        self._progress(6)
        return True

    def write_override(self, address, width, value, *, pc, sp=None):
        if address == CONTROL and self._event:
            self.preflight_native_control_output(address, width, value, pc=pc, sp=sp)
            self._control_stop = dict(address=address, width=width, value=value, pc=pc)
            return False
        if address != VBI_STOP or not self._event:
            return super().write_override(address, width, value, pc=pc, sp=sp)
        next_cursor = (self._am_cursor+1)&0xFFFFFFFF
        _guard(self.enabled is True and self._invalid is None and all(type(v) is int for v in (address, width, value, pc, sp))
            and (width, value, pc, self._event, self._stage) == (2, 0x839, 0x080D9844, 7, 7)
            and self._completed == 7 and self._tick_done and self._hisr_done and self._shutdown_dequeue is not None
            and self._vbi_stop is None and self._regs(15) == pc and self._regs(13) == sp
            and self._ordinary(AM_BASE, 16) == struct.pack('<4I', 0, 0, next_cursor, next_cursor)
            and self._ordinary(0x45B78, 1) == b'\x01' and self._u32(self._am_slot) == 0x080D97F5
            and self._u32(self._am_slot+4) == 0 and self._regs(0) == 0 and self._regs(1) == 0x839
            and self._regs(2) == 0x80320000 and self._regs(4) == AM_BASE
            and 0x400054B0 <= sp < sp+40 <= 0x40005CB0
            and self._u32(sp) == AM_BASE and self._u32(sp+4) == 0x080D977F and self._u32(sp+36) == 0x40003255,
            '839 requires this actual next AM token, dequeued callback and unchanged native frame')
        self._code(); self._parents()
        self._vbi_stop = dict(address=address, width=width, value=value, pc=pc)
        return True

    def _snapshot(self, copy_record):
        state = super()._snapshot(copy_record)
        stops, starts = self._history()
        state.update(cycle_serial=self.cycle_serial,
            policy='EXPLICIT VIRTUAL POLICY: seven notifications/42 reads for this fresh native playing-stop epoch',
            previous_stop_count=len(stops), previous_start_count=len(starts),
            native_shutdown_enqueue=copy_record(self._shutdown_enqueue), native_shutdown_dequeue=copy_record(self._shutdown_dequeue),
            native_shutdown_stores=copy_record(self._shutdown_stores), native_shutdown_dequeue_store=copy_record(self._shutdown_dequeue_store),
            am_cursor_before=self._am_cursor, shutdown_slot=self._am_slot,
            subsequent_notifications_restarts_reads='this epoch is finite; another requires a separate fresh native request/ledger entry')
        tone=wt_pending_tone.snapshot(self, copy_record=copy_record)
        if tone is not None:state['pending_native_tone_on']=tone
        call_stop=wt_call_stop_context.proof(self)
        if call_stop is not None:state['native_call_stop']=copy_record(call_stop)
        if self._request is not None and self._pre is not None:
            string = self._pre.get(wt_cycle_object.STRING_STOP)
            if string is not None and string.get('f1_exit') is True:
                state[wt_cycle_object.STRING_STOP] = copy_record(string)
        replacement = self._pre.get(wt_cycle_object.REPLACEMENT_PLAY) if self._pre is not None else None
        if self._request is not None and (wt_cycle_object.is_catalog_replacement(replacement)
                or wt_cycle_object.owned_play_packet(replacement) is not None):
            state[wt_cycle_object.REPLACEMENT_PLAY] = copy_record(replacement)
        if self._request is not None and self._pre is not None and wt_cycle_object.PREVIEW_STOP in self._pre:
            state[wt_cycle_object.PREVIEW_STOP] = copy_record(self._pre[wt_cycle_object.PREVIEW_STOP])
        return state

    def validate_state(self):
        wt_pending_tone.validate(self)
        wt_call_stop_context.validate(self)
        wt_cycle_object.validate_retained(self)


_STOP_SNAPSHOT = VirtualWTStopService.snapshot


def live_stop_snapshot(snapshot):
    """Borrow the standard WT histories for an immediate, read-only proof."""
    if (type(snapshot) is MethodType and snapshot.__func__ is _STOP_SNAPSHOT
            and type(snapshot.__self__) in (VirtualWTStopService, VirtualWTStopCycle)):
        return snapshot.__self__._snapshot(lambda value: value)
    return snapshot()
