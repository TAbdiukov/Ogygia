"""Fresh-token DP_AUDIO_CTRL2 output confinement; upper14 remain unknown."""
import struct

from .opaque_audio_off_control import (OpaqueDSPAudioOffControl, ADDRESS, READ_PC,
    STORE_PC, AM_BASE, FLAG_ADDRESS, OFF_FLAG_ADDRESS, KNOWN_MASK, UNKNOWN_MASK, PATH)
from .opaque_second_audio_off_control import _digest, _matches
from .variant import UNLOCKED_IMAGE_SHA256
from . import audio_off_pending_tone,audio_off_call_stop
from .wt_cycle_object import stop_byte as captured_stop_byte
from phoneemu.errors import Trap


COUNTER = 'audio_ctrl2_cycle_clears'


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native audio-off cycle: '+detail)


def _sha(value):
    return type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)


class OpaqueDSPAudioOffCycle(OpaqueDSPAudioOffControl):
    def __init__(self, firmware_data, *, cycle_serial, memory_read, registers,
                 sherif_snapshot, record_partial, word_known_mask, stop_snapshot,
                 prior_clear_snapshots, enabled=False):
        if (type(cycle_serial) is not int or cycle_serial < 4
                or type(prior_clear_snapshots) is not tuple or len(prior_clear_snapshots)!=cycle_serial-1
                or any(not callable(fn) for fn in (*prior_clear_snapshots,stop_snapshot))):
            raise ValueError('Audio-off cycle requires its actual serial and all separate preceding clear histories')
        super().__init__(firmware_data,memory_read=memory_read,registers=registers,
            sherif_snapshot=sherif_snapshot,record_partial=record_partial,word_known_mask=word_known_mask,enabled=enabled)
        self.cycle_serial=cycle_serial
        self._stop,self._prior=stop_snapshot,prior_clear_snapshots
        self._parents_hash=self._request_hash=None

    def _retained_tone(self,stop=None):
        stop=self._stop()if stop is None else stop
        return stop.get('pending_native_tone_on')is not None or audio_off_call_stop.qualifies(self,stop)

    def _ready(self):
        stop=self._stop()
        return _matches(stop,dict(cycle_serial=self.cycle_serial,issued_notifications=7,
            completed_native_tick_events=7,event_stage=7,sequence_pending=False)) and isinstance(
                stop.get('captured_pending_vbi839'),dict) or (
                    _matches(stop,dict(cycle_serial=self.cycle_serial,issued_notifications=7,
                        completed_native_tick_events=7,event_stage=7,sequence_pending=False))
                    and (stop.get('pending_native_tone_on') is not None
                        and audio_off_pending_tone.completed(stop,self._image)
                        or audio_off_call_stop.qualifies(self,stop)))

    def _parents(self):
        previous=tuple(fn() for fn in self._prior[:self.cycle_serial-1]);stop=self._stop()
        completed=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,address=ADDRESS,
            read_pc=READ_PC,store_pc=STORE_PC,clobber_gate=PATH[-1],issued=True,completed=True,
            sequence_pending=False,board_store_validated=True,global_store_observed=True,
            known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK,representative=0)
        for index,state in enumerate(previous,1):
            _guard(_matches(state,completed),'an earlier independent opaque clear is incomplete or changed')
            if index>=4:
                _guard(_matches(state,dict(cycle_serial=index)) and _sha(state.get('stop_request_sha256')),
                    'an earlier generic clear lost its separate serial/request ownership')
        _guard(_matches(stop,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            cycle_serial=self.cycle_serial,recorded_native_stop_requests=1,issued_notifications=7,
            completed_native_tick_events=7,event_stage=7,sequence_pending=False,native_state2_observed=False,
            invalidating_stop_write=None,next_deadline=None,previous_stop_count=self.cycle_serial-1,
            previous_start_count=self.cycle_serial-1)), 'fresh finite WT epoch is not awaiting native cleanup')
        request=stop.get('request');cursor=stop.get('am_cursor_before');slot=stop.get('shutdown_slot')
        request_sp=request.get('frame_sp') if isinstance(request,dict) else None
        stop_byte=0x12749
        if isinstance(request,dict) and request.get('address')!=stop_byte:
            stop_byte=captured_stop_byte(stop)
        feeling_off=(request_sp==0x27FF4
            and _matches(stop,dict(phase='native-feeling-off-stop',program_serial=self.cycle_serial,resource_id=0x99)))
        from .wt_cycle_object import has_preview_stop
        _guard(type(cursor) is int and 0<=cursor<0xFFFFFFFF and type(slot) is int
            and slot==AM_BASE+16+8*(cursor&7)
            and _matches(request,dict(source='continuously-observed-native-stop-cycle',cycle_serial=self.cycle_serial,
                address=stop_byte,width=1,value=1,pc=0x080E90CE,frame_sp=request_sp,
                am_cursor_before=cursor,shutdown_slot=slot))
            and type(request_sp) is int and (request_sp in (0x27FE4,0x27FEC) or feeling_off or has_preview_stop(stop))
            and type(request.get('store_device_tick')) is int and type(request.get('commit_device_tick')) is int
            and 0<=request['store_device_tick']<=request['commit_device_tick']
            and type(request.get('parents')) is dict and all(_sha(v) for v in request['parents'].values())
            and set(request['parents'])=={'completed_stops','completed_starts','initial_reply','afe','vbi','analog','programming'},
            'actual fresh pre/store/commit request or retained queue baseline changed')
        request_hash=_digest(request);events=stop.get('virtual_inputs')
        _guard(type(events) is list and len(events)==7,'exactly seven spent notification records are required')
        tick=request['commit_device_tick']
        for ordinal,event in enumerate(events,1):
            _guard(_matches(event,dict(ordinal=ordinal,logical_source=31,mailbox=0x58000008,
                notification=19,control=2 if ordinal<7 else 0)) and type(event.get('device_tick')) is int
                and event['device_tick']>tick,'spent notification values or chronology changed')
            tick=event['device_tick']
        tone=audio_off_pending_tone.completed(stop,self._image)or audio_off_call_stop.qualifies(self,stop)
        for key,record in (
            ('captured_native_stop_clear',dict(address=stop_byte,width=1,value=0,pc=0x0813D390)),
            ('captured_native_control3',dict(address=0x5800041C,width=2,value=3,pc=0x080DCCA8)),
            *((('captured_pending_vbi839',dict(address=0x80320004,width=2,value=0x839,pc=0x080D9844)),)
                if not tone else ())):
            _guard(_matches(stop.get(key),record) and set(stop[key])==set(record),
                'fresh native stop clear/control3/839 output is missing or changed')
        enqueue,dequeue=stop.get('native_shutdown_enqueue'),stop.get('native_shutdown_dequeue')
        stores=stop.get('native_shutdown_stores');next_cursor=cursor+1
        expected=((slot,0x080D97F5,0x080D9F86),(slot+4,0,0x080D9F88),(AM_BASE+8,next_cursor,0x080D9F8E))
        _guard(type(stores) is list and len(stores)==3 and all(
            _matches(row,dict(address=a,width=4,value=v,pc=p,request_sha256=request_hash))
            and type(row.get('sp')) is int and type(row.get('device_tick')) is int
            for row,(a,v,p) in zip(stores,expected)),'actual shutdown callback/argument/producer stores changed')
        _guard(_matches(enqueue,dict(cycle_serial=self.cycle_serial,cursor_before=cursor,cursor_after=next_cursor,
                slot=slot,request_sha256=request_hash,stores=stores))
            and type(enqueue.get('device_tick')) is int and enqueue['device_tick']>=tick
            and [r['device_tick'] for r in stores]==sorted(r['device_tick'] for r in stores)
            and enqueue['device_tick']==stores[-1]['device_tick'], 'actual native enqueue token was not retained')
        dequeue_store=stop.get('native_shutdown_dequeue_store')
        _guard(_matches(dequeue_store,dict(address=AM_BASE+12,width=4,value=next_cursor,pc=0x080D977A,
                enqueue_sha256=_digest(enqueue))) and type(dequeue_store.get('sp')) is int
            and type(dequeue_store.get('device_tick')) is int
            and dequeue_store['device_tick']>=enqueue['device_tick']
            and _matches(dequeue,dict(cycle_serial=self.cycle_serial,cursor=next_cursor,
                enqueue_sha256=_digest(enqueue),store=dequeue_store,device_tick=dequeue_store['device_tick'])),
            'actual native dequeue store/commit is missing, stale or belongs to another request')
        return _digest((previous,stop)),request_hash,cursor,slot

    def _context(self):
        parents,request,cursor,slot=self._parents()
        tone=self._retained_tone()
        _guard(self._ordinary(AM_BASE,16)==struct.pack('<4I',2 if tone else 0,0,cursor+1,cursor+1)
            and self._ordinary(slot,8)==struct.pack('<2I',0x080D97F5,0)
            and self._word(FLAG_ADDRESS,1)==(0 if tone else 1) and self._word(OFF_FLAG_ADDRESS,1)==1,
            'this actual consumed shutdown callback, queue cursor or flag bytes changed')
        if tone:
            for address,size in audio_off_pending_tone.WINDOWS:
                _guard(self._ordinary(address,size)==self._image[address-0x08000000:address-0x08000000+size],
                    'native tone callback/queue code changed during confinement')
        if self._parents_hash is not None:
            _guard(parents==self._parents_hash and request==self._request_hash,
                'fresh stop token or earlier clear histories changed during opaque confinement')
        return parents,request

    def _metadata(self,expected_mask):
        digest=super()._metadata(KNOWN_MASK)
        count=self._sherif().get('counts',{}).get(COUNTER,0)
        _guard(type(count) is int and count==self.cycle_serial-4+int(self._global_store),
            'per-request partial clear publication was missed, replayed or already consumed')
        return digest

    def read_override(self,address,width,*,pc,sp,r2=None):
        if not self.enabled or address!=ADDRESS or self._issued or not self._ready():return None
        _guard(all(type(v) is int for v in (address,width,pc,sp)) and width==2 and pc==READ_PC
            and not sp&3 and 0x400054B0<=sp<sp+40<=0x40005CB0,'only the exact current native halfword clear is supported')
        entry=tuple(self._regs(n) for n in range(15))
        tone=self._retained_tone()
        cursor=self._stop().get('am_cursor_before')
        _guard(all(type(v) is int for v in entry) and self._regs(15)==READ_PC
            and entry[0]==ADDRESS and entry[1]==(0x400 if tone else 0x45B74)
            and entry[2]==(cursor+1 if tone and type(cursor)is int else 0x80320000)
            and entry[4]==AM_BASE and entry[5]==1 and entry[13]==sp
            and entry[14]==(0x080D983B if tone else 0x080D9853)
            and (r2 is None or type(r2) is int and r2==entry[2]),'native callback operands changed')
        _guard(self._word(sp)==AM_BASE and self._word(sp+4)==0x080D977F and self._word(sp+36)==0x40003255,
            'native dispatcher/copied-frame return chain changed')
        self._code();parents,request=self._context();known=self._metadata(KNOWN_MASK)
        self._entry,self._sp,self._frame=entry,sp,self._ordinary(sp,40)
        self._parents_hash,self._request_hash,self._known_hash=parents,request,known
        self._issued,self._step=True,0
        return 0  # Same-word representative only; upper14 are never learned.

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending or not self._retained_tone():
            return super().observe_instruction(pc,r0=r0,r1=r1,r2=r2,cpsr=cpsr,sp=sp)
        step=self._step;expected=list(self._entry)
        expected[1]=2 if step>=6 else 0
        expected[13]=self._sp if step<4 else self._sp+8
        expected[0]=1 if step>=7 else ADDRESS
        flags=0x20000033 if step in(0,8) else 0x00000033 if step==7 else 0x40000033
        _guard(all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp)) and pc==PATH[step]
            and self._regs(15)==pc and tuple(self._regs(n)for n in range(15))==tuple(expected)
            and (r0,r1,r2,sp)==(expected[0],expected[1],expected[2],expected[13]) and cpsr==flags,
            'opaque register/flags escaped the native remaining-tone clobber sequence')
        self._code();self._context()
        _guard(self._ordinary(self._sp,40)==self._frame,'native remaining-tone callback frame changed')
        if step>=3:
            _guard(self._board_store and self._global_store,'same-word clear lacks both actual store observations')
        self._metadata(KNOWN_MASK)
        self._last_pc=pc
        if step==len(PATH)-1:self._completed,self._step=True,None
        else:self._step+=1

    def snapshot(self):
        state=super().snapshot()
        state.update(cycle_serial=self.cycle_serial,
            policy='MCU OUTPUT CONFINEMENT: one fresh-request native audio-off clear; upper14 remain unknown',
            predecessor_history_sha256=self._parents_hash,stop_request_sha256=self._request_hash,
            source_known_mask=KNOWN_MASK,source_unknown_mask=UNKNOWN_MASK)
        return state

    def validate_state(self):
        if audio_off_call_stop.validate(self) or self.cycle_serial == 4:
            return
        if not self._issued:
            _guard(all(type(v) is bool for v in (self.enabled, self._issued, self._completed,
                    self._board_store, self._global_store))
                and not any((self._completed, self._board_store, self._global_store))
                and all(v is None for v in (self._step, self._last_pc, self._sp, self._entry,
                    self._frame, self._known_hash, self._parents_hash, self._request_hash)),
                'unissued clear imported captured confinement history')
            return
        stop = self._stop()
        request = stop.get('request') if type(stop) is dict else None
        if type(request) is dict and type(request.get('address')) is int and request['address'] == 0x12749:
            return  # The original B/NoSIM retained contract stays unchanged.
        # The retained request determines the native frame. Cycle 7 can be a
        # regular replacement play or a separately owned stop-by-string.
        stop_byte = captured_stop_byte(stop)
        _guard(all(type(v) is bool for v in (self.enabled, self._issued, self._completed,
                self._board_store, self._global_store))
            and self.enabled and self._completed and self._board_store and self._global_store
            and self._step is None and self._last_pc == PATH[-1]
            and type(self._last_pc) is int
            and _matches(request, dict(source='continuously-observed-native-stop-cycle', cycle_serial=self.cycle_serial,
                address=stop_byte, width=1, value=1, pc=0x080E90CE))
            and self._request_hash == _digest(request)
            and all(_sha(v) for v in (self._request_hash, self._parents_hash, self._known_hash))
            and type(self._entry) is tuple and len(self._entry) == 15
            and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in self._entry)
            and self._entry[:3] == (ADDRESS, 0x45B74, 0x80320000)
            and self._entry[4:6] == (AM_BASE, 1) and self._entry[13] == self._sp
            and self._entry[14] == 0x080D9853
            and type(self._sp) is int and not self._sp & 3
            and 0x400054B0 <= self._sp < self._sp+40 <= 0x40005CB0
            and type(self._frame) is bytes and len(self._frame) == 40
            and self._frame[:8] == struct.pack('<2I', AM_BASE, 0x080D977F)
            and self._frame[36:] == struct.pack('<I', 0x40003255),
            'retained clear lost its actual typed request/store/clobber/frame proof')
