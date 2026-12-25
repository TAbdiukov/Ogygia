"""Fresh-request analog control confinement; no physical power result."""
from copy import deepcopy
import struct

from .analog_shutdown_output_cycle import (AnalogShutdownOutputCycle, _guard, _matches,
    _exact, ADDRESS, NONZERO_PC, NONZERO_SP, NONZERO_PATH, LOW2_PC, LOW2_SP, STORE_PC,
    LOW2_PATH, _digest)
from .opaque_analog_audio_power_read import OpaqueAnalogAudioPowerRead
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_cycle_object import stop_byte as captured_stop_byte
from .game_midi_request import keytone_serials


class AnalogShutdownCycle(AnalogShutdownOutputCycle):
    def __init__(self, firmware_data, *, cycle_serial, memory_read, registers,
                 authored_power_word, analog_power_snapshot, stop_snapshot,
                 audio_off_snapshot, afe_start_snapshot, prior_shutdown_snapshots,
                 stop_register_queue, record_partial_clear, enabled=False):
        if (type(cycle_serial) is not int or cycle_serial < 4
                or type(prior_shutdown_snapshots) is not tuple
                or len(prior_shutdown_snapshots) != cycle_serial-3
                or any(not callable(fn) for fn in (*prior_shutdown_snapshots,
                    audio_off_snapshot, stop_register_queue, record_partial_clear))):
            raise ValueError('Analog shutdown requires its fresh serial and all independent prior histories')
        OpaqueAnalogAudioPowerRead.__init__(self, firmware_data, memory_read=memory_read,
            registers=registers, analog_power_snapshot=analog_power_snapshot,
            authored_power_word=authored_power_word, afe_start_snapshot=afe_start_snapshot,
            wt_stop_snapshot=stop_snapshot, enabled=enabled)
        self.cycle_serial=cycle_serial
        self._off,self._previous,self._stop_queue,self._record=(audio_off_snapshot,
            prior_shutdown_snapshots,stop_register_queue,record_partial_clear)
        self._phase=None
        self._nonzero_done=self._low2_issued=self._low2_done=False
        self._board_store=self._global_store=False
        self._source_analog=self._fixed_parents=self._last_pc=self._nonzero_history=None
        self._source_queue_hash=self._stop_request_hash=None

    def _context_for(self,phase):
        stop=self._wt();dequeue=stop.get('native_shutdown_dequeue')
        stop_byte=self._native_stop_byte(stop)
        cursor=stop.get('am_cursor_before');slot=stop.get('shutdown_slot')
        queue=self._stop_queue()
        _guard(type(cursor) is int and 0<=cursor<0xFFFFFFFF
            and type(slot) is int and slot==0x45BBC+8*(cursor&7)
            and _matches(dequeue,dict(cycle_serial=self.cycle_serial,cursor=cursor+1))
            and self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor+1,cursor+1)
            and self._ordinary(slot,8)==struct.pack('<2I',0x080D97F5,0)
            and self._ordinary(0x45B74,8)==bytes.fromhex('0000000001000000')
            and self._ordinary(stop_byte-1,2)==b'\x02\0'
            and self._ordinary(0x6B63C,2)==b'\x04\x04',
            'fresh consumed shutdown token, native state2, flags or drained WT ring changed')
        _guard(isinstance(queue,(bytes,bytearray)) and len(queue)==40
            and self._ordinary(0x45B7C,40)==bytes(queue),
            'current register queue differs from the continuously observed native stop baseline')
        words=struct.unpack('<10I',queue)
        _guard(words[0]==words[1] and all(words[2+2*n]==ADDRESS
            and words[3+2*n] in (0,0xFF) for n in range(4)),
            'the retained register queue is not drained authored zero/FF work')
        queue_hash=_digest(list(words))
        _guard(self._source_queue_hash is None or queue_hash==self._source_queue_hash,
            'captured native register queue changed between the two proofs')
        if phase=='nonzero':
            _guard(self._ordinary(NONZERO_SP+0x18,16)==struct.pack('<4I',
                0x45BAC,1,0x580002A4,0x080D9785)
                and self._u32(NONZERO_SP+0x44)==0x40003255,
                'native manager/copied-frame return chain changed')
        else:
            _guard(self._u32(LOW2_SP+0x20)==0x45B74
                and self._u32(LOW2_SP+0x34)==0x080E9673
                and self._u32(LOW2_SP+0x54)==0x081D79E1
                and self._u32(LOW2_SP+0x5C)==0x08101AE3,
                'native L1AUDIO driver/configuration return chain changed')

    def _native_stop_byte(self,stop):
        request=stop.get('request') if isinstance(stop,dict) else None
        if isinstance(request,dict) and request.get('address')==0x12749:
            return 0x12749
        return captured_stop_byte(stop)

    def _publication(self):
        return dict(cycle_serial=self.cycle_serial,address=ADDRESS,width=2,value=0x1C,pc=STORE_PC,
            source_known_value=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)

    def _metadata(self):
        analog,stop,off,afe=self._analog(),self._wt(),self._off(),self._afe()
        prior=tuple(fn() for fn in self._previous)
        source=analog if self._source_analog is None else self._source_analog
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        _guard(_matches(source,common|dict(mcu_power_requests=1,pending_analog_power_request=True,
            authored_configuration_word=0xFF,documented_rw_control_mask=0x1F))
            and _exact(source.get('partial_control_word'),dict(representative=0x1F,
                known_mask=0x1F,unknown_mask=0xFFE0)),
            'source is not an intact authored FF with unknown upper11')
        ledger=source.get('captured_shutdown_cycle_low2');outputs=source.get('captured_keytone_cycle_outputs')
        serials = keytone_serials(source, self.cycle_serial)
        _guard(type(ledger) is list and len(ledger)==self.cycle_serial-3
            and type(source.get('mcu_shutdown_cycle_low2_clears')) is int
            and source['mcu_shutdown_cycle_low2_clears']==len(ledger)
            and all(_exact(row,dict(self._publication(),cycle_serial=n+3)) for n,row in enumerate(ledger))
            and type(outputs) is list and len(outputs)==2*len(serials)
            and type(source.get('mcu_keytone_cycle_outputs')) is int
            and source['mcu_keytone_cycle_outputs']==len(outputs),
            'earlier independent shutdown and queued-output ledger is incomplete or reordered')
        for n, serial in enumerate(serials):
            zero,ff=outputs[2*n:2*n+2]
            _guard(all(_matches(row,dict(address=ADDRESS,width=2,value=value,pc=0x080D8EAA))
                and set(row)=={'address','width','value','pc','proof'}
                and _matches(row.get('proof'),dict(cycle_serial=serial)) for row,value in ((zero,0),(ff,0xFF)))
                and ff['proof'].get('zero_request_sha256')==_digest(zero)
                and all(type(zero['proof'].get(k)) is type(ff['proof'].get(k))
                    and zero['proof'].get(k)==ff['proof'].get(k) for k in
                    ('keytone_request_sha256','keytone_sleep_call_sha256','keytone_request_write_ordinal')),
                'historical zero/FF records no longer identify the same separately observed request')
        for serial,state in enumerate(prior,3):
            _guard(_matches(state,common|dict(cycle_serial=serial,known_mask=0x1F,
                unknown_mask=0xFFE0,representative=0x1C))
                and _matches(state.get('nonzero_read'),dict(issued=True,completed=True))
                and _matches(state.get('low2_clear'),dict(issued=True,completed=True,
                    board_store_validated=True,global_store_observed=True)),
                'an earlier independent analog shutdown proof changed')
        request=stop.get('request');request_hash=_digest(request)
        _guard(_matches(stop,common|dict(cycle_serial=self.cycle_serial,recorded_native_stop_requests=1,
            issued_notifications=7,completed_native_tick_events=7,event_stage=7,native_state2_observed=True,
            invalidating_stop_write=None,next_deadline=None))
            and _matches(request,dict(source='continuously-observed-native-stop-cycle',cycle_serial=self.cycle_serial))
            and isinstance(request.get('parents'),dict) and request['parents'].get('analog')==_digest(source)
            and _matches(off,common|dict(cycle_serial=self.cycle_serial,issued=True,completed=True,
                board_store_validated=True,global_store_observed=True,known_mask=3,unknown_mask=0xFFFC,
                representative=0,stop_request_sha256=request_hash))
            and _matches(afe,common|dict(mcu_start_requests=1,pending_engine_request=True,
                mcu_configuration_reads=1,mcu_configuration_reasserts=1,shared_operation_bus_word=1)),
            'fresh native stop/off request or original pending AFE ownership changed')
        events=stop.get('virtual_inputs')
        _guard(type(events) is list and len(events)==7
            and type(request.get('commit_device_tick')) is int,
            'the seven separately retained stop inputs are absent')
        tick=request['commit_device_tick']
        for ordinal,event in enumerate(events,1):
            _guard(_matches(event,dict(ordinal=ordinal,logical_source=31,mailbox=0x58000008,
                notification=19,control=2 if ordinal<7 else 0))
                and type(event.get('device_tick')) is int and event['device_tick']>tick,
                'spent stop values or monotonic native-request chronology changed')
            tick=event['device_tick']
        for key,record in (
            ('captured_native_stop_clear',dict(address=self._native_stop_byte(stop),width=1,value=0,pc=0x0813D390)),
            ('captured_native_control3',dict(address=0x5800041C,width=2,value=3,pc=0x080DCCA8)),
            ('captured_pending_vbi839',dict(address=0x80320004,width=2,value=0x839,pc=0x080D9844))):
            _guard(_exact(stop.get(key),record),'fresh native stop/output sequence changed')
        expected=deepcopy(source)
        if self._global_store:
            expected.update(authored_configuration_word=0x1C,
                mcu_shutdown_cycle_low2_clears=len(ledger)+1,
                captured_shutdown_cycle_low2=[*ledger,self._publication()],
                partial_control_word=dict(representative=0x1C,known_mask=0x1F,unknown_mask=0xFFE0))
        _guard(analog==expected and type(self._word()) is int
            and self._word()==(0x1C if self._global_store else 0xFF),
            'analog source changed beyond this accepted same-word echo')
        fixed=_digest((stop,off,afe,prior))
        _guard(self._fixed_parents is None or fixed==self._fixed_parents,
            'fresh stop or immutable predecessor histories changed during confinement')
        return _digest((analog,stop,off,afe,prior)),fixed

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        result=super().read_override(address,width,pc=pc,sp=sp,r2=r2)
        if result is not None:
            if self._source_queue_hash is None:
                self._source_queue_hash=_digest(list(struct.unpack('<10I',self._stop_queue())))
                self._stop_request_hash=_digest(self._wt()['request'])
        return result

    def snapshot(self):
        state=super().snapshot()
        state.update(stop_request_sha256=self._stop_request_hash,
            native_register_queue_sha256=self._source_queue_hash,
            future_cycles_zero_reads_replies_irqs='unsupported without a separate fresh request/owner')
        return state

    def validate_state(self):
        """Validate owned history without reading expired guest RAM or clocks."""
        def sha(value):
            return type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)
        def same(a,b):
            if type(a) is not type(b):return False
            if type(a) is dict:
                return a.keys()==b.keys() and all(same(value,b[key]) for key,value in a.items())
            if type(a) in (tuple,list):
                return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
            return a==b
        flags=(self.enabled,self._issued,self._completed,self._nonzero_done,self._low2_issued,
            self._low2_done,self._board_store,self._global_store)
        _guard(all(type(flag) is bool for flag in flags)
            and self._completed==self._nonzero_done
            and (not self._nonzero_done or self._issued)
            and (not self._low2_issued or self._nonzero_done)
            and (not self._low2_done or self._low2_issued and self._board_store and self._global_store)
            and (self._low2_issued or not self._board_store and not self._global_store),
            'retained native analog stages or dual-store observations changed')
        if not self._issued:
            _guard(not any(flags[2:]) and all(value is None for value in
                (self._phase,self._step,self._entry,self._frame,self._parents,self._source_analog,
                 self._fixed_parents,self._last_pc,self._nonzero_history,self._source_queue_hash,self._stop_request_hash)),
                'an unissued analog owner imported source or native proof history')
            return
        _guard(self.enabled and type(self.cycle_serial) is int and self.cycle_serial>=4
            and self._phase in ('nonzero','low2') and (self._phase=='low2')==self._low2_issued
            and type(self._entry) is tuple and len(self._entry)==15
            and all(type(v) is int and 0<=v<=0xFFFFFFFF for v in self._entry)
            and type(self._frame) is bytes and len(self._frame)==(0x60 if self._low2_issued else 0x48)
            and type(self._parents) is tuple and len(self._parents)==2 and all(sha(v) for v in self._parents)
            and sha(self._fixed_parents) and self._parents[1]==self._fixed_parents
            and sha(self._stop_request_hash) and sha(self._source_queue_hash),
            'issued analog proof lost its owned frame, register or source hashes')
        path=LOW2_PATH if self._low2_issued else NONZERO_PATH
        _guard(self._step is None or type(self._step) is int and 0<=self._step<len(path),
            'retained opaque instruction progress has an invalid type or range')
        expected=({0:4,1:0x80500200,2:0,3:0,4:0x45BA4,5:0x45B24,6:0,7:0,13:LOW2_SP,14:0x081AD6EB}
            if self._low2_issued else {0:0x80000300,1:0x80500200,2:0,4:0x45B74,5:0x45B64,6:0,13:NONZERO_SP})
        _guard(all(self._entry[n]==value for n,value in expected.items()),
            'owned native analog entry operands changed')
        frame_words=(((0x20,0x45B74),(0x34,0x080E9673),(0x54,0x081D79E1),(0x5C,0x08101AE3))
            if self._low2_issued else ((0x18,0x45BAC),(0x1C,1),(0x20,0x580002A4),
                (0x24,0x080D9785),(0x44,0x40003255)))
        _guard(all(struct.unpack_from('<I',self._frame,offset)[0]==value for offset,value in frame_words),
            'owned native analog saved-return frame changed')
        if self._low2_done:
            _guard(self._step is None and type(self._last_pc) is int and self._last_pc==LOW2_PATH[-1],
                'completed low2 proof lost its actual clobber gate')
        stop,analog=self._wt(),self._analog()
        request=stop.get('request') if type(stop) is dict else None
        _guard(_matches(request,dict(source='continuously-observed-native-stop-cycle',cycle_serial=self.cycle_serial,
            address=self._native_stop_byte(stop),width=1,value=1,pc=0x080E90CE))
            and self._stop_request_hash==_digest(request),
            'owned analog proof lost its immutable actual stop request')
        queue=self._stop_queue()
        _guard(isinstance(queue,(bytes,bytearray)) and len(queue)==40
            and self._source_queue_hash==_digest(list(struct.unpack('<10I',queue))),
            'owned analog queue hash differs from the actual retained producer baseline')
        source=self._source_analog
        _guard(_matches(source,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            mcu_power_requests=1,pending_analog_power_request=True,authored_configuration_word=0xFF,
            documented_rw_control_mask=0x1F,sequence_pending=False))
            and _exact(source.get('partial_control_word'),dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
            and type(request.get('parents')) is dict and request['parents'].get('analog')==_digest(source),
            'owned analog source no longer matches the actual stop-time authority')
        if self._nonzero_done:
            history=self._nonzero_history
            _guard(type(history) is dict and set(history)=={'read_pc','clobber_gate',
                'source_analog_history_sha256','predecessor_history_sha256'}
                and _matches(history,dict(read_pc=NONZERO_PC,clobber_gate=NONZERO_PATH[-1],
                    source_analog_history_sha256=_digest(source)))
                and sha(history.get('predecessor_history_sha256')),
                'owned nonzero history lost its actual source or native clobber proof')
            if not self._low2_issued:
                _guard(self._step is None and self._last_pc is None
                    and history['predecessor_history_sha256']==self._parents[0],
                    'completed nonzero proof lost its owned gate or actual predecessor hash')
        else:
            _guard(self._nonzero_history is None,'an incomplete nonzero path imported a completion proof')
        ledger=source.get('captured_shutdown_cycle_low2');outputs=source.get('captured_keytone_cycle_outputs')
        current=analog.get('captured_shutdown_cycle_low2') if type(analog) is dict else None
        current_outputs=analog.get('captured_keytone_cycle_outputs') if type(analog) is dict else None
        _guard(type(ledger) is list and len(ledger)==self.cycle_serial-3
            and all(_exact(row,dict(self._publication(),cycle_serial=n+3)) for n,row in enumerate(ledger))
            and type(outputs) is list and len(outputs)==2*len(keytone_serials(source, self.cycle_serial))
            and type(current) is list and len(current)>=len(ledger)+int(self._global_store)
            and (self._global_store or len(current)==len(ledger))
            and type(analog.get('mcu_shutdown_cycle_low2_clears')) is int
            and analog['mcu_shutdown_cycle_low2_clears']==len(current)
            and same(current[:len(ledger)],ledger)
            and (not self._global_store or _exact(current[len(ledger)],self._publication()))
            and type(current_outputs) is list and len(current_outputs)>=len(outputs)
            and type(analog.get('mcu_keytone_cycle_outputs')) is int
            and analog['mcu_keytone_cycle_outputs']==len(current_outputs)
            and same(current_outputs[:len(outputs)],outputs)
            and _matches(analog.get('partial_control_word'),dict(known_mask=0x1F,unknown_mask=0xFFE0)),
            'owned shutdown/output prefix or actual dual-store publication was lost or rewritten')
        mutable={'authored_configuration_word','partial_control_word','mcu_shutdown_cycle_low2_clears',
            'captured_shutdown_cycle_low2','mcu_keytone_cycle_outputs','captured_keytone_cycle_outputs'}
        _guard(all(key in analog and same(value,analog[key]) for key,value in source.items() if key not in mutable),
            'an older immutable analog source record changed after the native proof')
