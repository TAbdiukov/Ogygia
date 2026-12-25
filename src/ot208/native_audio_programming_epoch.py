"""Finite CPU programming epochs after a fresh native WT shutdown token.

The queue cursor and wrapped slot come from actual captured native work. The
FIR/config/opaque-OP/prefix algorithms retain their original finite bounds.
"""
from copy import deepcopy
import hashlib
import struct
from phoneemu.errors import Trap

from .audio_programming_cycle import (NativeAudioProgrammingCycle, _guard, _digest, _matches,
    AM_BASE, PRODUCER, CONSUMER, ENQUEUE_PCS, ENQUEUE_COMMIT, DEQUEUE_PC, DEQUEUE_COMMIT,
    ENQUEUE_SP, MANAGER_SP, CONFIGURATION, OPERATION, VBI_PORT, VBI_PC, MED_SP, FIR_PC, SOURCE, DESTINATION)
from .variant import UNLOCKED_IMAGE_SHA256
from .sherif import audio_map_digest
from . import game_midi_request, program_pending_tone, programming_epoch_request, wt_cycle_object
from .afe_med_configuration_cycle import RETURN_PC as MED_RETURN
from .virtual_wt_stop_cycle import live_stop_snapshot


def _guard(condition, detail):
    if not condition: raise Trap('Unsupported OT208 native programming epoch: '+detail)


class NativeAudioProgrammingEpoch(NativeAudioProgrammingCycle):
    ordinary_write_range = (PRODUCER-63, AM_BASE+16+8*8-1)

    def __init__(self, firmware_data, afe_backing, *, cycle_serial, memory_read, registers,
                 previous_programming_snapshots, third_wt_snapshot, third_audio_off_snapshot,
                 analog_shutdown_snapshot, analog_power_snapshot, afe_start_snapshot,
                 sherif_snapshot, sherif_words, sherif_write_count, device_clock, enabled=False):
        if type(cycle_serial) is not int or cycle_serial < 5:
            raise ValueError('A fresh programming epoch must follow the independently retained first four jobs')
        super().__init__(firmware_data, afe_backing, memory_read=memory_read, registers=registers,
            previous_programming_snapshots=previous_programming_snapshots, third_wt_snapshot=third_wt_snapshot,
            third_audio_off_snapshot=third_audio_off_snapshot, analog_shutdown_snapshot=analog_shutdown_snapshot,
            analog_power_snapshot=analog_power_snapshot, afe_start_snapshot=afe_start_snapshot,
            sherif_snapshot=sherif_snapshot, sherif_words=sherif_words, sherif_write_count=sherif_write_count,
            device_clock=device_clock, enabled=enabled)
        self.cycle_serial = cycle_serial
        self._native_am_before = self._native_register_queue_before = self._native_am_cursor = self._native_am_slot = None

    def _ready(self):
        stop, shutdown = live_stop_snapshot(self._wt), self._shutdown()
        return (_matches(stop, dict(cycle_serial=self.cycle_serial-1, issued_notifications=7, native_state2_observed=True))
            and ((_matches(shutdown, dict(cycle_serial=self.cycle_serial-1, representative=0x1C, sequence_pending=False))
                and _matches(shutdown.get('low2_clear'), dict(completed=True)))
                or program_pending_tone.retained_audio(stop)))

    def _known_configuration(self, *, stop=None):
        if stop is None:
            stop = live_stop_snapshot(self._wt)
        if program_pending_tone.retained_audio(stop):
            return 0x13C if len(self._med_records) in (2,3) else 0x93C
        return super()._known_configuration()

    def _parents(self):
        menu = game_midi_request.is_exit_stop(live_stop_snapshot(self._wt))
        game = (self._request or {}).get(game_midi_request.MENU_KEY if menu else game_midi_request.KEY)
        source = game_midi_request.source(self, menu=menu) if game is not None or self._request is None else None
        if source is not None:
            analog = self._analog()
            game_midi_request.require((game is None or game['prior'] == source)
                and analog.get('authored_configuration_word') == 0
                and analog.get('partial_control_word') == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
                and self.backing.get(OPERATION) == int(self._operation._board_op and self._operation._global_op)
                and self.backing.get(CONFIGURATION) == self._known_configuration(),
                'queued zero or known AFE command lanes changed before the native F1 start')
            parents = _digest((source, analog))
            game_midi_request.require(self._parents_hash is None or self._parents_hash == parents,
                'the actual F1 MIDI predecessor changed')
            return parents
        previous, stop, off, shutdown, analog, afe = (self._previous(), live_stop_snapshot(self._wt), self._off(),
            self._shutdown(), self._analog(), self._afe())
        known_configuration = self._known_configuration(stop=stop)
        pending_tone=program_pending_tone.source(self, stop=stop)
        analog_word = 0x1C
        if pending_tone is not None:
            analog_word = 0x13 if pending_tone['tag'] == program_pending_tone.VOICE_TAG else 0xFF
        initial_order=programming_epoch_request.initial_order(self)
        if initial_order:
            if self._request is None:programming_epoch_request._previous(self)
            else:programming_epoch_request.from_request(self)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        counts = {'fir': self.cycle_serial-1, 'med': self.cycle_serial-2,
            'operation': self.cycle_serial-2, 'vbi': self.cycle_serial-1}
        _guard(isinstance(previous, dict) and set(previous) == set(counts)
            and all(isinstance(previous[k], (tuple, list)) and len(previous[k]) == count for k, count in counts.items()),
            'every earlier independent programming history must remain present in order')
        # Build new containers only for the values normalized in this proof.
        fixed = dict(previous, med=list(previous['med']), vbi=list(previous['vbi']))
        fir_rows = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._fir._source[2*n:2*n+2], 'little'), pc=FIR_PC) for n in range(16)]
        for row in previous['fir']:
            _guard(_matches(row, common | dict(captured_halfwords=16, mcu_copy_stores_complete=True,
                source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=FIR_PC))
                and row.get('captured_writes') == fir_rows
                and all(all(type(value) is int for value in item.values()) for item in row['captured_writes'])
                and row.get('source_sha256') == hashlib.sha256(self._fir._source).hexdigest(),
                'earlier native FIR outputs were reset, reordered or changed')
        for n, row in enumerate(previous['med']):
            earlier_program = previous['vbi'][n+1].get('captured_native_request')
            retained = type(earlier_program) is dict and program_pending_tone.KEY in earlier_program
            high, low = (0x93C, 0x13C) if retained else (0x900, 0x100)
            accesses = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p) for d, p, v in
                (('read', 0x080D8FDE, high), ('write', 0x080D8FE6, low),
                    ('read', 0x080D8FE8, low), ('write', 0x080D8FF0, high))]
            _guard(_matches(row, common | dict(completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=known_configuration, shared_pending_operation_word=1))
                and row.get('captured_accesses') == accesses
                and all(all(type(item.get(key)) is type(value) for key, value in expected.items())
                    for item, expected in zip(row['captured_accesses'], accesses)),
                'earlier MED records or live shared configuration changed')
            fixed['med'][n] = dict(row, shared_configuration_word=high)
        for row in previous['operation']:
            _guard(_matches(row, common | dict(issued=True, completed=True, known_mask=1, unknown_mask=0xFFFE,
                operation_board_store_validated=True, operation_global_store_observed=True,
                configuration_read_verified=True, configuration_board_store_validated=True, configuration_global_store_observed=True))
                and _matches(row.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE)),
                'earlier operation unknown upper15 or actual clobber history changed')
        for n, row in enumerate(previous['vbi']):
            if 'captured_notification' in row:
                _guard(_matches(row, common | dict(completed=True, phase='complete', invalidating_native_observation=None))
                    and _matches(row.get('captured_notification'), dict(address=VBI_PORT, width=2, value=0x838, pc=VBI_PC)),
                    'an earlier aggregate notification/causal history is incomplete')
                _guard(n > 0 and n-1 < len(fixed['med']) and type(row.get('med')) is dict,
                    'earlier notification lost its own MED programming record')
                normalized = dict(row, med=dict(row['med'],
                    shared_configuration_word=fixed['med'][n-1]['shared_configuration_word']))
                normalized.pop('observed_absolute_writes', None)
                fixed['vbi'][n] = normalized
                proof = row['captured_notification'].get('proof')
                _guard(isinstance(proof, dict) and all(proof.get(key) == _digest(normalized[source])
                    for key, source in (('request_sha256', 'captured_native_request'),
                        ('enqueue_sha256', 'captured_am_enqueue'), ('dequeue_sha256', 'captured_am_dequeue'),
                        ('fir_sha256', 'fir'), ('med_sha256', 'med'), ('operation_sha256', 'operation'))),
                    'earlier aggregate838 is detached from its captured FIR/config/AM/OP records')
            else:
                _guard(_matches(row, common | dict(mcu_notification_requests=1, pending_notification=True))
                    and _matches(row.get('captured_request'), dict(address=VBI_PORT, width=2, value=0x838, pc=VBI_PC)),
                    'an earlier independent pending838 was replaced or falsely completed')
        serial = self.cycle_serial-1
        _guard(_matches(stop, common | dict(cycle_serial=serial, issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
            and _matches(stop.get('invalidating_stop_write'), dict(
                address=programming_epoch_request.player(self)+1 if initial_order else 0x12749,
                width=1, value=0, pc=0x080E8F50))
            and _matches(off, common | dict(cycle_serial=serial, issued=True, completed=True, known_mask=3, unknown_mask=0xFFFC,
                board_store_validated=True, global_store_observed=True))
            and (pending_tone is not None or _matches(shutdown, common | dict(cycle_serial=serial, representative=0x1C,
                known_mask=0x1F, unknown_mask=0xFFE0))
            and _matches(shutdown.get('nonzero_read'), dict(issued=True, completed=True))
            and _matches(shutdown.get('low2_clear'), dict(issued=True, completed=True,
                board_store_validated=True, global_store_observed=True)))
            and _matches(analog, common | dict(authored_configuration_word=analog_word, documented_rw_control_mask=0x1F))
            and _matches(analog.get('partial_control_word'), dict(representative=analog_word & 0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
            'fresh native stop/off/shutdown source or original AFE ownership is incomplete')
        _guard(_matches(stop.get('request'), dict(source='continuously-observed-native-stop-cycle', cycle_serial=serial))
            and off.get('stop_request_sha256') == _digest(stop['request'])
            and (pending_tone is not None or shutdown.get('stop_request_sha256') == _digest(stop['request']))
            and isinstance(stop.get('virtual_inputs'), list) and len(stop['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(stop['virtual_inputs'])),
            'current cleanup and seven-input history must bind this same actual stop request')
        ledger = analog.get('captured_shutdown_cycle_low2')
        expected = dict(cycle_serial=serial, address=0x80500208, width=2, value=0x1C, pc=0x081842BC,
            source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        _guard((pending_tone is not None or isinstance(ledger, list) and len(ledger) == serial-2 and ledger[-1] == expected
            and type(analog.get('mcu_shutdown_cycle_low2_clears')) is int
            and analog['mcu_shutdown_cycle_low2_clears'] == len(ledger))
            and all(type(self.backing.get(a)) is int and self.backing[a] == v for a, v in
                {0x80400000: 1 if pending_tone else 0, OPERATION: 1, CONFIGURATION: known_configuration,
                    0x80500208: analog_word}.items()),
            'fresh append-only shutdown ledger or current authored/opaque AFE knowledge changed')
        result = _digest((fixed, stop, off, shutdown, analog, afe))
        if pending_tone is not None:result=_digest((fixed,stop,off,shutdown,analog,afe,pending_tone))
        _guard(self._parents_hash is None or result == self._parents_hash,
            'this epoch\'s actual programming source histories changed after its first accepted store')
        return result

    def _med_context(self):
        menu = game_midi_request.is_exit_stop(live_stop_snapshot(self._wt))
        game = (game_midi_request.MENU_KEY if menu else game_midi_request.KEY) in (self._request or {})
        game = game or self._request is None and game_midi_request.source(self, menu=menu) is not None
        if game:
            game_midi_request.live(self, menu=menu)
        elif programming_epoch_request.initial_order(self):
            _guard(self._u32(0x40006594)==0x280AC
                and self._ordinary(0x280AC+0xC,8)==struct.pack('<I',0x5441534B)+b'MED\0',
                'original-order programming lacks its actual MED task')
            programming_epoch_request.live_player(self)
            programming_epoch_request.live_context(self)
        else:
            stop = live_stop_snapshot(self._wt)
            catalog = wt_cycle_object.catalog_asset(self._fir._image, stop)
            replacement = stop.get(wt_cycle_object.REPLACEMENT_PLAY)
            owned = wt_cycle_object.owned_play_packet(replacement)
            address, size = catalog or (0x082929AC, 0x84)
            tracks = struct.unpack_from('>H', self._fir._image, address-0x08000000+10)[0]
            if catalog is not None:
                frame = struct.pack('<9I', address, size, 2, 0, 0xFFFFFFFF, 2, 0, 0x11, 0x081B623F)
                source_frame = (self._ordinary(MED_SP+0x7C, len(frame)) == frame
                    and self._u32(MED_SP+0xA4) == self._u32(0x28080)
                    and self._u32(0xFE10) == wt_cycle_object.CATALOG_BASE
                    and self._u32(0x1C54C+8) == address + 0x5F)
            else:
                parameter = 0x127D8
                if owned is not None:
                    parameter, packet, payload = owned
                    _guard(stop['request'].get('owned_replacement_play_sha256') == _digest(replacement)
                        and self._ordinary(0x28078, 16) == packet
                        and self._ordinary(parameter, 36) == payload,
                        'relocated play lost the actual MED packet retained at the stop')
                    programming_epoch_request._live_identifier(self, parameter)
                source_frame = (self._ordinary(MED_SP+0x8C, 20) == struct.pack('<5I', address, 2, size, 0x11, 0x081B62D3)
                    and self._u32(MED_SP+0xA4) == parameter
                    and self._u32(0x1C54C+8) == 0x082929EE)
            _guard(self._u32(0x40006594) == 0x280AC
                and self._ordinary(0x280AC+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
                and self._ordinary(0x12748, 4) == b'\x03\0\x01\x64'
                and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', address, size, 1)
                and (owned is not None or self._ordinary(0x127D8, 24) == struct.pack(
                    '<6I', 0x240000 if catalog else 0x240001, 0, 0x082929AC, 0x84, 0x11, 0))
                and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
                and self._ordinary(MED_SP+0x14, 8) == struct.pack('<2I', 0x1C54C, tracks)
                and self._u32(MED_SP+0x24) == 0x12748
                and source_frame, 'fresh native MED asset/format/null channels/caller changed')
        producer, consumer = self._u32(PRODUCER), self._u32(CONSUMER)
        pending_tone=program_pending_tone.source(self)
        dequeue = live_stop_snapshot(self._wt).get('native_shutdown_dequeue')
        _guard(producer == consumer and _matches(dequeue, dict(cycle_serial=self.cycle_serial-1, cursor=consumer))
            and self._u16_am_state() == (2 if pending_tone else 0)
            and self._ordinary(0x45B74, 8) == bytes.fromhex(
                '0001000000000000' if game else '0001000001000000'),
            'fresh consumed native shutdown token or pending-start flags changed')
        am, queue = self._ordinary(AM_BASE, 80), self._ordinary(0x45B7C, 40)
        words = struct.unpack('<10I', queue)
        if game:
            source = game_midi_request.source(self, menu=menu)
            _guard(list(words) == source['register_queue'] and producer == source['am_cursor'],
                'the F1 MIDI request lost its fully drained hardware and AM queues')
        elif pending_tone is not None and pending_tone['tag'] == program_pending_tone.VOICE_TAG:
            _guard(queue.hex() == pending_tone['register_queue_before_hex'],
                'the native pending standalone13 producer changed')
        else:
            _guard(((words[0]-words[1])&0xFFFFFFFF) == (0 if pending_tone else 1)
                and all(words[2+2*n] == 0x80500208 and words[3+2*n] in (0, 0xFF) for n in range(4))
                and words[3+2*((words[0]-1)&3)] == (0xFF if pending_tone else 0),
                'new actual wrapped queued-zero producer/source is absent')
        slot = AM_BASE+16+8*(producer&7)
        if self._native_am_before is None:
            self._native_am_before, self._native_register_queue_before = am, queue
            self._native_am_cursor, self._native_am_slot = producer, slot
        else:
            _guard((am, queue, producer, slot) == (self._native_am_before, self._native_register_queue_before,
                self._native_am_cursor, self._native_am_slot), 'actual queue baseline changed during MED programming')
        self._code()

    def _u16_am_state(self):
        return struct.unpack('<H', self._ordinary(AM_BASE, 2))[0]

    def write_override(self, address, width, value, *, pc, sp=None):
        fresh = self._request is None
        pending_tone=(program_pending_tone.source(self) if self.enabled and fresh and pc==FIR_PC and self._ready() else None)
        proof=None
        game = None
        if self.enabled and fresh and pc == FIR_PC and self._ready():
            menu = game_midi_request.is_exit_stop(live_stop_snapshot(self._wt))
            if game_midi_request.source(self, menu=menu) is not None:
                game = game_midi_request.live(self, menu=menu)
            elif programming_epoch_request.initial_order(self):
                self._med_context()
                proof=programming_epoch_request.capture(self,address=address,width=width,value=value,pc=pc,sp=sp,
                    predecessor_history_sha256=self._parents())
        result = super().write_override(address, width, value, pc=pc, sp=sp)
        if result and fresh and self._request is not None:
            self._request.update(source='continuously-observed-native-programming-store', cycle_serial=self.cycle_serial)
            if pending_tone is not None:self._request[program_pending_tone.KEY]=pending_tone
            if proof is not None:self._request[programming_epoch_request.KEY]=proof
            if game is not None:
                self._request[game_midi_request.MENU_KEY if menu else game_midi_request.KEY] = game
        return result

    def validate_state(self):
        program_pending_tone.validate(self)
        programming_epoch_request.validate_retained(self)

    def _admit_med(self,direction,address,width,value,pc,sp):
        if not program_pending_tone.retained_audio(live_stop_snapshot(self._wt)):
            return super()._admit_med(direction,address,width,value,pc,sp)
        index=len(self._med_records)
        steps=(('read',0x080D8FDE,0x93C),('write',0x080D8FE6,0x13C),
            ('read',0x080D8FE8,0x13C),('write',0x080D8FF0,0x93C))
        _guard(self._request is not None and index<4 and len(self._fir._writes)==16 and self._invalid is None,
            'pending-tone MED configuration requires its actual sixteen-word copy')
        _guard(all(type(v)is int for v in(address,width,value,pc,sp))
            and (address,width,direction,pc,value,sp)==(CONFIGURATION,2,*steps[index],MED_SP),
            'only the native known93C/13C R/W configuration sequence is supported')
        r1,r2=((SOURCE+32,DESTINATION+32),(0x13C,0xC00),(0x13C,0xC00),(0x93C,0x800))[index]
        expected={0:CONFIGURATION,1:r1,2:r2,3:0x88,4:64,5:2,13:MED_SP,14:MED_RETURN|1,15:pc}
        _guard(all(type(self._regs(n))is int and self._regs(n)==v for n,v in expected.items()),
            'native pending-tone configuration operands changed')
        self._med_context();self._parents()
        if direction=='write':self.backing[CONFIGURATION]=value
        self._med_records.append(dict(direction=direction,address=address,width=width,value=value,pc=pc))
        self._phase='await-enqueue' if len(self._med_records)==4 else 'med'

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        if (address == CONFIGURATION and self.enabled and self._request is not None
                and len(self._med_records) < 4 and program_pending_tone.retained_audio(live_stop_snapshot(self._wt))):
            value = (0x93C, 0x13C, 0x13C, 0x93C)[len(self._med_records)]
            _guard(r2 is None or type(r2) is int and r2 == self._regs(2), 'configuration read operands changed')
            self._admit_med('read', address, width, value, pc, sp)
            return value
        return super().read_override(address,width,pc=pc,sp=sp,r2=r2)

    def _notification_proof(self, sp):
        proof = super()._notification_proof(sp)
        proof['cycle_serial'] = self.cycle_serial
        proof['audio_map_sha256'] = audio_map_digest(self._words())
        return proof

    def observe_native_store(self, address, width, value, *, pc, sp=None):
        if self._request is None or self._notification is not None: return False
        targets = (self._native_am_slot, self._native_am_slot+4, PRODUCER, CONSUMER)
        if not any(address < target+4 and target < address+width for target in targets): return False
        _guard(all(type(v) is int for v in (address, width, value, pc, sp)) and width == 4
            and self._invalid is None and self._regs(15) == pc and self._regs(13) == sp,
            'only exact fresh native AM word stores are owned')
        self._code(); self._parents()
        stamp, before = self._stamp(), self._native_am_cursor
        after = (before+1)&0xFFFFFFFF
        if address != CONSUMER:
            index = len(self._queue_stores)
            expected = ((self._native_am_slot, 0x08184AF9, ENQUEUE_PCS[0]),
                (self._native_am_slot+4, 0x20040, ENQUEUE_PCS[1]), (PRODUCER, after, ENQUEUE_PCS[2]))
            _guard(self._phase == 'await-enqueue' and self._enqueue is None and index < 3
                and (address, value, pc) == expected[index] and sp == ENQUEUE_SP
                and self._u32(PRODUCER) == self._u32(CONSUMER) == before
                and self._regs(0) == (after if index == 2 else AM_BASE+8*(before&7))
                and self._regs(4) == 0x08184AF9 and self._regs(5) == 0x20040 and self._regs(7) == AM_BASE
                and self._regs(14) == 0x080D9F5B
                and self._ordinary(ENQUEUE_SP+20, 20) == struct.pack('<5I', 64, 2, 0x08247F90, 0, 0x080D97DD),
                'fresh actual wrapped function/argument/producer stores or MED caller changed')
            frame = hashlib.sha256(self._ordinary(sp, 40)).hexdigest()
            _guard(not index or frame == self._queue_stores[0]['frame_sha256'], 'native enqueue frame changed between actual stores')
            self._queue_stores.append(dict(address=address, width=width, value=value, pc=pc,
                frame_sp=sp, frame_sha256=frame, **stamp)); return True
        _guard(self._phase == 'await-dequeue' and self._enqueue is not None and self._dequeue_store is None
            and (value, pc, sp) == (after, DEQUEUE_PC, MANAGER_SP)
            and self._u32(PRODUCER) == after and self._u32(CONSUMER) == before
            and self._regs(0) == 0x20040 and self._regs(1) == 0x08184AF9 and self._regs(4) == AM_BASE
            and self._u32(self._native_am_slot) == 0x08184AF9 and self._u32(self._native_am_slot+4) == 0x20040,
            'actual callback dequeue lacks this same fresh native producer token')
        self._dequeue_store = dict(address=address, width=width, value=value, pc=pc, frame_sp=sp,
            frame_sha256=hashlib.sha256(self._ordinary(sp, 32)).hexdigest(), enqueue_sha256=_digest(self._enqueue), **stamp)
        return True

    def observe_native_instruction(self, pc):
        if self._request is None or self._notification is not None or pc not in self.hook_pcs: return False
        _guard(type(pc) is int and self._regs(15) == pc and self._invalid is None, 'queue observer lost its actual native instruction')
        if pc in (*ENQUEUE_PCS, DEQUEUE_PC): return False
        self._code(); self._parents()
        stamp, before = self._stamp(), self._native_am_cursor
        after = (before+1)&0xFFFFFFFF
        if pc == ENQUEUE_COMMIT:
            _guard(self._phase == 'await-enqueue' and len(self._queue_stores) == 3 and self._enqueue is None
                and self._u32(PRODUCER) == after and self._u32(CONSUMER) == before,
                'held wrapped producer cannot reconstruct three absent actual enqueue stores')
            self._enqueue = dict(source='continuously-observed-native-programming-enqueue', cycle_serial=self.cycle_serial,
                callback=0x08184AF9, argument=0x20040, queue_function=self._native_am_slot, queue_argument=self._native_am_slot+4,
                producer_before=before, producer_after=after, consumer_before=before, commit_pc=pc,
                request_sha256=_digest(self._request), stores=deepcopy(self._queue_stores), **stamp)
            self._phase = 'await-dequeue'; return True
        _guard(self._phase == 'await-dequeue' and self._enqueue is not None and self._dequeue_store is not None
            and self._dequeue is None and self._u32(PRODUCER) == self._u32(CONSUMER) == after
            and self._regs(0) == 0x20040 and self._regs(1) == 0x08184AF9,
            'held consumed wrapped cursor cannot reconstruct absent actual dequeue/commit')
        self._dequeue = dict(source='continuously-observed-native-programming-dequeue', cycle_serial=self.cycle_serial,
            callback=0x08184AF9, argument=0x20040, producer=after, consumer_before=before, consumer_after=after,
            commit_pc=pc, enqueue_sha256=_digest(self._enqueue), store=deepcopy(self._dequeue_store), **stamp)
        self._phase = 'operation'; return True

    def _callback_context(self):
        _guard(self._enqueue is not None and self._dequeue is not None and self._invalid is None,
            'callback requires this actual programming enqueue/dequeue token')
        expected = bytearray(self._native_am_before)
        initial_order=programming_epoch_request.initial_order(self)
        handle=0x12748
        if initial_order:
            programming_epoch_request.from_request(self)
            handle=programming_epoch_request.live_player(self)
        game = game_midi_request.idle_descriptor(dict(captured_native_request=self._request))
        stop = live_stop_snapshot(self._wt)
        address, size = wt_cycle_object.catalog_asset(self._fir._image, stop) or (0x082929AC, 0x84)
        if game is not None:
            handle = game['player']
            game_midi_request.registered(self, handle, menu=game.get('menu') is True)
        after = (self._native_am_cursor+1)&0xFFFFFFFF
        struct.pack_into('<2I', expected, 8, after, after)
        struct.pack_into('<2I', expected, self._native_am_slot-AM_BASE, 0x08184AF9, 0x20040)
        _guard(self._ordinary(AM_BASE, 80) == bytes(expected)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == self._native_register_queue_before
            and (game is not None or self._ordinary(handle, 4) == b'\x03\0\x01\x64')
            and (game is not None or self._ordinary(0x1C9EC, 12) == struct.pack('<3I', address, size, 1))
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(0x40005C14+0x14, 20) == struct.pack('<5I', AM_BASE, 1, 0x580002A4, 0, 0x080D977F)
            and self._u32(0x40005C14+0x44) == 0x40003255,
            'actual wrapped callback slot, pending zero, active asset or native copied caller changed')
        self._code()

    def _snapshot(self, copy_record):
        state = super()._snapshot(copy_record)
        state.update(cycle_serial=self.cycle_serial,
            policy='CPU OUTPUT CONFINEMENT: one continuously observed native programming epoch',
            native_queue_baseline=None if self._native_am_before is None else dict(
                am_words=list(struct.unpack('<20I', self._native_am_before)),
                register_queue_words=list(struct.unpack('<10I', self._native_register_queue_before)),
                am_cursor=self._native_am_cursor, queue_function=self._native_am_slot))
        return state
