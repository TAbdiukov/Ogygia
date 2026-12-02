"""One known13/nonzero read; upper11 are discarded by unchanged native code."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .opaque_analog_audio_power_read import OpaqueAnalogAudioPowerRead,ADDRESS,READ_PC,FRAME_SP,PATH
from .voice_dac_route_requests import checked_analog_record,_digest,_matches,_uint,_sha
from .wt_early_sos_stop import retained_voice
from .wt_call_stop_context import TAG as CALL_TAG,LINEAGE_KEYS,WIRED_TAG
from .voice_dac_standalone import KEY as STANDALONE_VOICE
from .variant import UNLOCKED_IMAGE_SHA256

REPRESENTATIVE,KNOWN_MASK,UNKNOWN_MASK=0x13,0x1F,0xFFE0
SOURCE_KEYS={'stop','off','analog','voice'}
IDENTITIES={'stop_request_sha256','call_source_sha256','off_history_sha256',
    'voice_route_sha256','voice_analog_request_sha256'}
REPEAT_KEYS={'entry_registers','frame_hex','source_history_sha256','source_analog_history_sha256',
    'register_queue','device_tick','entry_cpsr','last_pc','completed'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 opaque native13 nonzero read: '+detail)


class OpaqueVoiceAnalogNonzeroRead(OpaqueAnalogAudioPowerRead):
    hook_pcs=PATH

    def __init__(self,image,*,memory_read,registers,source_snapshot,authored_word,device_clock,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Native13 confinement requires the verified external unlocked image')
        if type(enabled)is not bool or any(not callable(c)for c in
            (memory_read,registers,source_snapshot,authored_word,device_clock)):
            raise ValueError('Native13 confinement needs boolean capability and actual source callbacks')
        self._image,self.enabled=image,enabled
        self._read,self._regs,self._source,self._word,self._clock=memory_read,registers,source_snapshot,authored_word,device_clock
        self._issued=self._completed=False
        self._step=self._entry=self._frame=self._parents=self._last_pc=self._receipt=None

    def _sources(self,*,fresh,sources=None):
        sources=self._source() if sources is None else sources
        _guard(type(sources)is dict and set(sources)==SOURCE_KEYS and all(type(s)is dict for s in sources.values()),
            'the getter lost its uniquely owned current stop/cleanup/voice source')
        stop,off,analog,voice=(sources[k]for k in('stop','off','analog','voice'))
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        serial=stop.get('cycle_serial');request=stop.get('request');call=stop.get('native_call_stop')
        wired = _matches(call, dict(tag=WIRED_TAG)) and call.get('frame_sp') in (0x27FE4, 0x27FEC)
        play_stop = wired and 'native_play_packet' in call
        registered_string = (wired and serial == 7 and call['frame_sp'] == 0x27FEC
            and type(request) is dict and _sha(request.get('owned_stop_by_string_sha256')))
        fixed_menu_player = (play_stop and type(call.get('completed_analog_shutdowns')) is int
            and _matches(request, dict(address=0x12749)))
        stop_byte = 0x127D9 if (play_stop and not fixed_menu_player) or registered_string else 0x12749
        string_stop = (_matches(call, dict(tag=CALL_TAG, frame_sp=0x27FEC, packet_address=0x28078))
            and all(_sha(call.get(key)) for key in LINEAGE_KEYS))
        if type(serial) is int and serial in (2, 3):
            return self._early_sources(sources, common, serial, fresh=fresh)
        _guard(all(_matches(s,common)for s in sources.values())and type(serial)is int and serial>=4
            and _matches(stop,dict(recorded_native_stop_requests=1,issued_notifications=7,
                completed_native_tick_events=7,event_stage=7,native_state2_observed=True))
            and (wired or string_stop)
            and _matches(request,dict(cycle_serial=serial,frame_sp=call['frame_sp'],
                address=stop_byte,width=1,value=1,pc=0x080E90CE,source='continuously-observed-native-stop-cycle'))
            and request.get('native_call_stop_sha256')==_digest(call)
            and call.get('evidence_sha256')==_digest({k:v for k,v in call.items()if k!='evidence_sha256'})
            and stop.get('captured_pending_vbi839')is None,
            'the actual native2 call-stop lineage is absent or changed')
        for key,value in(('captured_native_stop_clear',dict(address=stop_byte,width=1,value=0,pc=0x0813D390)),
            ('captured_native_control3',dict(address=0x5800041C,width=2,value=3,pc=0x080DCCA8))):
            _guard(_matches(stop.get(key),value),'the real stop clear/control3 output is missing')
        _guard(_matches(off,dict(cycle_serial=serial,issued=True,completed=True,
            board_store_validated=True,global_store_observed=True,known_mask=3,unknown_mask=0xFFFC,
            stop_request_sha256=_digest(request))), 'the own closed opaque cleanup is missing')
        record=checked_analog_record(analog.get('captured_voice_dac_route_request'))
        proof = record['proof']
        if wired:
            keys = {'tag', 'frame_sp', 'voice_analog_request_sha256', 'playback_dequeue_sha256',
                'am_before_hex', 'register_queue_before_hex', 'evidence_sha256'}
            if 'early_sos_start_sha256' in call:
                keys.remove('playback_dequeue_sha256')
                keys.add('early_sos_start_sha256')
            if call['frame_sp'] == 0x27FEC:
                keys.add('native_packet')
            if play_stop:
                keys.add('native_play_packet')
                if 'completed_analog_shutdowns' in call:
                    count = call['completed_analog_shutdowns']
                    _guard(type(count) is int and (serial == 4 and count == 1 or 4 <= count <= serial-3)
                           and analog.get('mcu_shutdown_cycle_low2_clears') == count,
                           'the menu stop lost its retained analog shutdown count')
                    keys.add('completed_analog_shutdowns')
            _guard(STANDALONE_VOICE in proof
                and set(call) == keys
                and (_sha(call.get('playback_dequeue_sha256')) or _sha(call.get('early_sos_start_sha256')))
                and ('early_sos_start_sha256' in call or serial > 4 or call['am_before_hex'] == struct.pack('<20I', *proof['am_queue']).hex()
                    and call['register_queue_before_hex'] == struct.pack('<10I', *proof['register_queue']).hex()),
                'the native MIDI stop lost its independent VoiceOn queue baseline')
        else:
            _guard(call['previous_start_request_sha256'] == proof.get('tone_request_sha256'),
                'the native stop lost its earlier keypad tone startup')
        _guard(_matches(analog,dict(documented_rw_control_mask=KNOWN_MASK,mcu_voice_dac_route_requests=1))
            and _matches(analog.get('partial_control_word'),dict(known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK))
            and _matches(voice,dict(mcu_vapdn_requests=1,mcu_analog_requests=1,known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK))
            and voice.get('captured_analog_request')==record and type(voice.get('captured_route'))is dict
            and call['voice_analog_request_sha256']==_digest(record),
            'the original native13 authority/voice receipt or reserved uncertainty changed')
        if fresh:
            _guard(_matches(analog,dict(authored_configuration_word=REPRESENTATIVE))
                and _matches(analog['partial_control_word'],dict(representative=REPRESENTATIVE))
                and stop.get('invalidating_stop_write')is None,
                'the first proof requires its actual current13 and unretired native stop')
        ids=dict(stop_request_sha256=_digest(request),call_source_sha256=_digest(call),
            off_history_sha256=_digest(off),voice_route_sha256=_digest(voice['captured_route']),
            voice_analog_request_sha256=_digest(record))
        return ids,sources

    @staticmethod
    def _early_sources(sources, common, serial, *, fresh):
        stop, off, analog, voice = (sources[k] for k in ('stop', 'off', 'analog', 'voice'))
        request = stop.get('request')
        phase = 'second' if serial == 2 else 'third'
        call = stop.get('native_call_stop')
        early_string = _matches(call, dict(tag=WIRED_TAG, frame_sp=0x27FEC)) and _sha(call.get('early_sos_start_sha256'))
        _guard(all(_matches(s, common) for s in sources.values()) and retained_voice(stop, serial * 2)
            and _matches(stop, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
            and _matches(request, dict(source=f'continuously-observed-{phase}-native-store',
                address=0x12749, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FEC if early_string else 0x27FE4))
            and _matches(stop.get('captured_native_stop_clear'),
                dict(address=0x12749, width=1, value=0, pc=0x0813D390))
            and _matches(stop.get('captured_native_control3'),
                dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8))
            and _matches(off, dict(issued=True, completed=True, board_store_validated=True,
                global_store_observed=True, known_mask=3, unknown_mask=0xFFFC))
            and _sha(off.get('predecessor_history_sha256')),
            'the early SOS stop lacks its native end-store and masked clear')
        record = checked_analog_record(analog.get('captured_voice_dac_route_request'))
        proof = record['proof']
        receipt = request['sos_voice_stop']
        _guard(STANDALONE_VOICE in proof and receipt['source_sha256'] == _digest(proof)
            and proof['am_queue'][:4] == (0x12, 0, 4 if early_string else serial * 2, 4 if early_string else serial * 2)
            and proof['register_queue'][:2] == ((4, 4) if early_string else (serial * 2, serial * 2))
            and (not early_string or request.get('native_call_stop_sha256') == _digest(call)
                and call['voice_analog_request_sha256'] == _digest(record))
            and _matches(analog, dict(documented_rw_control_mask=KNOWN_MASK, mcu_voice_dac_route_requests=1))
            and _matches(analog.get('partial_control_word'), dict(known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK))
            and _matches(voice, dict(mcu_vapdn_requests=1, mcu_analog_requests=1,
                known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK))
            and voice.get('captured_analog_request') == record and type(voice.get('captured_route')) is dict,
            'the early SOS stop lost its original standalone voice route')
        if fresh:
            _guard(stop.get('invalidating_stop_write') is None
                and _matches(analog, dict(authored_configuration_word=REPRESENTATIVE))
                and _matches(analog['partial_control_word'], dict(representative=REPRESENTATIVE)),
                'the early SOS stop requires native13 before voice cleanup')
        ids = dict(stop_request_sha256=_digest(request), call_source_sha256=_digest(receipt),
            off_history_sha256=_digest(off), voice_route_sha256=_digest(voice['captured_route']),
            voice_analog_request_sha256=_digest(record))
        return ids, sources

    @staticmethod
    def _observed_queue(words,baseline):
        # These are current native RAM bytes. This does not reconstruct or
        # assert observation of the intervening producer/consumer stores.
        if not(type(words)is list and len(words)==10 and all(_uint(v)for v in words)
            and words[0]==words[1]>=baseline[0] and words[0]>0
            and all(baseline[2+2*n]==ADDRESS for n in range(4))):return False
        expected=list(baseline);expected[0]=expected[1]=words[0]
        # Deterministic final ring contents, bounded to the last four slots.
        # This is not a receipt for any unobserved intermediate instruction.
        for cursor in range(max(baseline[0],words[0]-4),words[0]):
            index=2+2*(cursor&3);expected[index:index+2]=[ADDRESS,REPRESENTATIVE]
        return(words==expected
            and words[2+2*((words[0]-1)&3):4+2*((words[0]-1)&3)]==[ADDRESS,REPRESENTATIVE])

    @staticmethod
    def _frame_valid(frame,*,require_item=True):
        return (type(frame)is bytes and len(frame)==0x48
            and(not require_item or frame[0x10:0x18]==struct.pack('<2I',ADDRESS,REPRESENTATIVE))
            and frame[0x18:0x28]==struct.pack('<4I',0x45BAC,1,0x580002A4,0x080D9785)
            and frame[0x44:]==struct.pack('<I',0x40003255))

    def _context(self,sources,*,repeat=False):
        stop = sources['stop']
        serial = stop['cycle_serial']
        if serial in (2, 3):
            cursor = serial * 2
            slot = 0x45BBC + 8 * cursor
            call = stop.get('native_call_stop')
            if call is not None:
                am = list(struct.unpack('<20I', bytes.fromhex(call['am_before_hex'])))
                queue = list(struct.unpack('<10I', bytes.fromhex(call['register_queue_before_hex'])))
                return self._queues_and_frame(stop, cursor, slot, am, queue, standalone=True, repeat=repeat)
            proof = checked_analog_record(sources['analog']['captured_voice_dac_route_request'])['proof']
            return self._queues_and_frame(stop, cursor, slot, list(proof['am_queue']),
                list(proof['register_queue']), standalone=True, repeat=repeat)
        call = stop['native_call_stop']
        cursor = stop.get('am_cursor_before')
        slot = stop.get('shutdown_slot')
        dequeue = stop.get('native_shutdown_dequeue')
        _guard(type(cursor)is int and type(slot)is int and slot==0x45BBC+8*(cursor&7)
            and _matches(dequeue,dict(cycle_serial=stop['cycle_serial'],cursor=cursor+1)),
            'the real current request lost its own consumed MIDI-off callback')
        try:
            am=list(struct.unpack('<20I',bytes.fromhex(call['am_before_hex'])))
            queue=list(struct.unpack('<10I',bytes.fromhex(call['register_queue_before_hex'])))
        except(ValueError,KeyError,struct.error)as exc:
            raise Trap('Unsupported OT208 native13 nonzero: malformed captured queue')from exc
        return self._queues_and_frame(stop, cursor, slot, am, queue,
            standalone=call['tag'] == WIRED_TAG, repeat=repeat)

    def _queues_and_frame(self, stop, cursor, slot, am, queue, *, standalone, repeat):
        am[0]=2;am[2]=am[3]=cursor+1
        index=(slot-0x45BAC)//4;am[index:index+2]=[0x080D97F5,0]
        queue[1]=queue[0]
        observed=list(struct.unpack('<10I',self._ordinary(0x45B7C,40)))
        player = stop['request']['address'] - 1
        _guard(self._observed_queue(observed,queue)and(repeat or observed==queue)
            and self._ordinary(0x45BAC,80)==struct.pack('<20I',*am)
            and self._ordinary(0x45B74,8)==bytes.fromhex('0000000001000000')
            and self._ordinary(player,2)==b'\x02\0'and self._ordinary(0x6B63C,2)==b'\x04\x04',
            'the actual AM2/native2/drained13 queue or flag bytes changed')
        frame=self._ordinary(FRAME_SP,0x48)
        # The standalone writer completed before this stop. Its consumed item
        # survives in the owned queue receipt, with no live item on this stack.
        require_item = not repeat and not standalone
        _guard(self._frame_valid(frame, require_item=require_item),
            'the real consumed13 item/manager/copied-frame chain changed')
        return frame,observed

    def read_override(self,address,width,*,pc=None,sp=None,r2=None):
        if not self.enabled or address!=ADDRESS or pc!=READ_PC:return None
        word=self._word()
        if not(type(word)is tuple and len(word)==2 and all(type(v)is int for v in word)
            and word==(REPRESENTATIVE,KNOWN_MASK)):return None
        _guard(all(type(v)is int for v in(address,width,pc,sp))and width==2 and sp==FRAME_SP,
            'only the actual halfword nonzero consumer has this confinement proof')
        _guard(not self.sequence_pending,'another read cannot interrupt live unknown lanes')
        if self._issued:self._validate_retained(full_history=False)
        entry=tuple(self._regs(n)for n in range(15))
        expected={0:0x80000300,1:0x80500200,4:0x45B74,5:0x45B64,6:0,13:FRAME_SP}
        _guard(all(_uint(v)for v in entry)and self._regs(15)==pc
            and all(entry[n]==value for n,value in expected.items())
            and(r2 is None or type(r2)is int and r2==entry[2]),
            'actual reader registers or retained native operands changed')
        previous = self._receipt.get('repeated_reads', []) if self._issued else []
        sources = self._source()
        stop = sources.get('stop') if type(sources) is dict else None
        wired = type(stop) is dict and _matches(stop.get('native_call_stop'), dict(tag=WIRED_TAG))
        early_followup_ready = self._issued and len(self._receipt.get('early_keytone', ())) == 7
        if self._issued and (wired or early_followup_ready):
            sources = self._source(active=True)
            wired = _matches(sources['stop'].get('native_call_stop'), dict(tag=WIRED_TAG))
        self._code();ids,sources=self._sources(fresh=True,sources=sources)
        serial = sources['stop']['cycle_serial']
        lineage = dict(cycle_serial=serial, **ids)
        previous_source = previous[-1].get('source', self._receipt) if previous else self._receipt
        fresh_stop = self._issued and serial != previous_source['cycle_serial']
        _guard(not fresh_stop or wired and serial == previous_source['cycle_serial'] + 1
            and _matches(sources['stop'].get('native_call_stop'), dict(tag=WIRED_TAG))
            and ids['voice_analog_request_sha256'] == previous_source['voice_analog_request_sha256'],
            'a fresh stop requires its own previously unconsumed standalone-voice source')
        frame,queue=self._context(sources,repeat=self._issued and not fresh_stop)
        tick=self._clock();_guard(_uint(tick,0xFFFFFFFFFFFFFFFF),'device clock is unavailable')
        if self._issued:
            _guard((fresh_stop or ids=={k:previous_source[k]for k in IDENTITIES})
                and tick>(previous[-1]['device_tick']if previous else self._receipt['device_tick'])
                and(not previous or queue[0]>=previous[-1]['register_queue'][0]),
                'a fresh repeated read lost its original owner or clock chronology')
            # No retained first-read field changes. This proposed row is not
            # published until the unknown register/flags reach the real gate.
            self._step=dict(entry_registers=list(entry),frame_hex=frame.hex(),
                source_history_sha256=_digest(sources),source_analog_history_sha256=_digest(sources['analog']),
                register_queue=queue,device_tick=tick,entry_cpsr=None,last_pc=None,completed=False,path_index=0)
            if serial != self._receipt['cycle_serial']:
                self._step['source'] = lineage
            return REPRESENTATIVE
        self._entry,self._frame,self._parents=entry,frame,_digest(sources)
        self._receipt=dict(**ids,cycle_serial=sources['stop']['cycle_serial'],device_tick=tick,
            source_analog_history_sha256=_digest(sources['analog']),entry_cpsr=None)
        self._issued,self._step=True,0
        return REPRESENTATIVE

    def early_sos_fir(self, address, width, value, *, pc, sp):
        from .dsp_upsample_fir_copy import DESTINATION, FRAME_SP as FIR_SP, STORE_PC, WORD_COUNT, DSPUpsampleFIRCopy
        if (not self._completed or self._receipt['cycle_serial'] not in (2, 3)
                or pc != STORE_PC and not DESTINATION <= address < DESTINATION + 2 * WORD_COUNT):
            return False
        rows = self._receipt.get('early_fir_writes', [])
        if len(rows) == WORD_COUNT:
            return False
        ids, sources = self._sources(fresh=False)
        _guard(ids == {k:self._receipt[k] for k in IDENTITIES}
            and self._word() == (REPRESENTATIVE, KNOWN_MASK)
            and _matches(sources['stop'].get('invalidating_stop_write'),
                dict(address=0x12749, width=1, value=0, pc=0x080E8F50)),
            'the early SOS FIR copy lacks its fresh native replacement')
        serial = sources['stop']['cycle_serial']
        record = checked_analog_record(sources['analog']['captured_voice_dac_route_request'])
        expected = list(record['proof']['register_queue'])
        slot = 2 + 2 * (expected[0] & 3)
        expected[slot:slot + 2] = [ADDRESS, REPRESENTATIVE]
        expected[0] += 1
        _guard(self._ordinary(0x45B7C, 40) == struct.pack('<10I', *expected)
            and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 2, 0, serial * 2 + 1, serial * 2 + 1)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000001000000')
            and self._ordinary(0x40006594, 4) == struct.pack('<I', 0x280AC)
            and self._ordinary(0x280AC + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0'
            and self._ordinary(FIR_SP + 0x8C, 28) == struct.pack('<7I',
                0x082929AC, 2, 0x84, 0x11, 0x081B62D3, 0x11, 0x127D8)
            and self._ordinary(0x127D8, 24) == struct.pack('<6I', 0x240001, 0, 0x082929AC, 0x84, 0x11, 0),
            'the early SOS FIR copy lost its queued13 or native MED packet')
        capture = DSPUpsampleFIRCopy(self._image, memory_read=self._read, registers=self._regs, enabled=True)
        capture._writes = rows
        if not capture.write_override(address, width, value, pc=pc, sp=sp):
            return False
        self._receipt['early_fir_writes'] = rows
        return True

    def early_sos_configuration(self, backing, address, width, value, *, pc, sp):
        from .afe_med_configuration_cycle import CONFIGURATION, FRAME_SP as MED_SP, RETURN_PC
        if (address != CONFIGURATION or pc not in (0x080D8FE6, 0x080D8FF0)
                or not self._completed or len(self._receipt.get('early_fir_writes', ())) != 16):
            return False
        writes = self._receipt.get('early_med_writes', [])
        if len(writes) == 2:
            return False
        previous, expected_pc, expected_value, r2 = (
            (0x93C, 0x080D8FE6, 0x13C, 0xC00), (0x13C, 0x080D8FF0, 0x93C, 0x800))[len(writes)]
        _guard((width, pc, value, sp, backing.get(address)) == (2, expected_pc, expected_value, MED_SP, previous)
            and all(self._regs(n) == word for n, word in
                {0: CONFIGURATION, 1: value, 2: r2, 3: 0x88, 4: 64, 5: 2, 13: MED_SP, 14: RETURN_PC | 1, 15: pc}.items()),
            'the original SOS MED configuration store/operands changed')
        offset = 0x080D8FDC - 0x08000000
        _guard(self._ordinary(0x080D8FDC, 0x1C) == self._image[offset:offset + 0x1C]
            and self._ordinary(MED_SP + 0xA4, 4) == struct.pack('<I', 0x127D8)
            and self._ordinary(0x40006594, 4) == struct.pack('<I', 0x280AC),
            'the original SOS MED configuration code/caller changed')
        backing[address] = value
        writes.append(dict(pc=pc, width=width, value=value))
        self._receipt['early_med_writes'] = writes
        return True

    def early_sos_configuration_read(self, backing, address, width, *, pc, sp):
        if (address != 0x80400024 or pc != 0x080D8FE8 or not self._completed
                or self._receipt.get('early_med_writes') != [dict(pc=0x080D8FE6, width=2, value=0x13C)]):
            return None
        _guard(width == 2 and sp == 0x27F94 and backing.get(address) == 0x13C
            and self._regs(0) == address and self._regs(1) == 0x13C and self._regs(2) == 0xC00
            and self._regs(14) == 0x080D97D3,
            'the original SOS MED configuration read/operands changed')
        return backing[address]

    @property
    def sequence_pending(self):
        return self._step is not None or getattr(self, '_sos_operation', None) is not None

    def _fir_snapshot(self):
        return dict(mcu_copy_stores_complete=len(self._receipt.get('early_fir_writes', ())) == 16)

    def _med_snapshot(self):
        return dict(completed=len(self._receipt.get('early_med_writes', ())) == 2)

    def _afe(self):
        return self._source()['voice']

    def _analog(self):
        return self._source()['analog']

    def _wt(self):
        return self._source()['stop']

    def _operation_metadata(self):
        ids, _ = self._sources(fresh=False)
        _guard(ids == {k:self._receipt[k] for k in IDENTITIES}
            and self._fir_snapshot()['mcu_copy_stores_complete'] and self._med_snapshot()['completed'],
            'the early SOS operation lacks the exact replacement FIR and configuration')
        return _digest((ids, self._receipt['early_fir_writes'], self._receipt['early_med_writes']))

    def _callback_context(self):
        from .opaque_afe_audio_operation_reassert import FRAME_SP as OP_SP
        serial = self._receipt['cycle_serial']
        record = checked_analog_record(self._analog()['captured_voice_dac_route_request'])
        am = list(record['proof']['am_queue'])
        queue = list(record['proof']['register_queue'])
        cursor = serial * 2
        am[:4] = [2, 0, cursor + 2, cursor + 2]
        slot = 4 + 2 * cursor
        am[slot:slot+4] = [0x080D97F5, 0, 0x08184AF9, 0x20040]
        index = 2 + 2 * (queue[0] & 3)
        queue[index:index+2] = [ADDRESS, REPRESENTATIVE]
        queue[0] += 1
        _guard(self._ordinary(0x45BAC, 80) == struct.pack('<20I', *am)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *queue)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(OP_SP + 0x14, 20) == struct.pack('<5I', 0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
            and self._ordinary(OP_SP + 0x44, 4) == struct.pack('<I', 0x40003255)
            and self._ordinary(0x12748, 4) == b'\x03\0\x01\x64',
            'the early SOS operation lost its consumed native replacement callback')

    def early_sos_operation_read(self, backing, address, width, *, pc, sp, r2):
        from .audio_programming_cycle import _ProgrammingOperation
        from .opaque_afe_audio_operation_reassert import OPERATION, CONFIGURATION, READ_PC
        operation = getattr(self, '_sos_operation', None)
        if operation is not None:
            if address in (OPERATION, CONFIGURATION):
                return operation.read_override(address, width, pc=pc, sp=sp, r2=r2)
            return None
        if (address != OPERATION or pc != READ_PC or not self._completed
                or not self._med_snapshot()['completed'] or 'early_operation' in self._receipt):
            return None
        _guard(backing.get(OPERATION) == 1 and backing.get(CONFIGURATION) == 0x93C,
            'the early SOS operation lacks its known bit0 and authored configuration')
        operation = _ProgrammingOperation(self._image, backing, program=self)
        operation._early_sos_tone = True
        value = operation.read_override(address, width, pc=pc, sp=sp, r2=r2)
        if value is not None:
            self._sos_operation = operation
        return value

    def early_sos_notification(self, sherif, address, width, value, *, pc, sp):
        from .audio_programming_cycle import PREFIX_OUTPUTS, IDLE_ROW, VBI_PORT, VBI_PC, VBI_SP
        if (address != VBI_PORT or pc != VBI_PC or not self._completed
                or 'early_operation' not in self._receipt or 'early_notification' in self._receipt):
            return False
        expected_registers = (0x838, 0x80320000, 10, 10, 0x360, 2, 64, 64, 0x13, 1,
                              0x400054B0, 0x40007BD4, 0x080D9651, VBI_SP, 0x08184B83, VBI_PC)
        self._callback_context()
        self._operation_metadata()
        _guard((width, value, sp) == (2, 0x838, VBI_SP)
            and tuple(self._regs(n) for n in range(16)) == expected_registers
            and sherif.known_words.get(0x5800041C) == 3
            and sherif.word_known_mask(0x5800041C) == 0xFFFF,
            'native early SOS replacement notification operands or control3 changed')
        recent = list(sherif.recent)
        prefix = [dict(operation='read', address=0x50000230, width=2)]
        idle = struct.unpack_from('<3H', self._image, IDLE_ROW - 0x08000000)
        for index, (port, data, writer) in enumerate(PREFIX_OUTPUTS):
            expected = idle[index - 5] if data is None else data
            _guard(sherif.known_words.get(port) == expected and sherif.word_known_mask(port) == 0xFFFF,
                'the accepted native SOS notification prefix changed')
            prefix.append(dict(operation='write', address=port, width=2, pc=writer))
        _guard(recent[-len(prefix):] == prefix, 'the native SOS notification lacks its contiguous store prefix')
        self._receipt['early_notification'] = dict(address=address, width=width, value=value, pc=pc)
        return True

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        operation = getattr(self, '_sos_operation', None)
        if operation is not None:
            operation.observe_instruction(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)
            if operation._completed:
                self._receipt['early_operation'] = operation.snapshot()
                del self._sos_operation
            return
        repeated=type(self._step)is dict
        proposed=self._step if repeated else None
        step=proposed['path_index']if repeated else self._step
        expected=list(proposed['entry_registers']if repeated else self._entry)
        expected[1]=REPRESENTATIVE if step<5 else 2
        if step>=3:expected[13]=FRAME_SP+0x18
        if step>=4:expected[4:7]=[0x45BAC,1,0x580002A4];expected[13]=FRAME_SP+0x28
        if step>=6:expected[0]=1
        _guard(all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp))and pc==PATH[step]
            and self._regs(15)==pc and tuple(self._regs(n)for n in range(15))==tuple(expected)
            and(r0,r1,r2,sp)==(expected[0],expected[1],expected[2],expected[13])
            and((cpsr&0x0FFFFFFF)==0x33 if step==0 else cpsr==(0x33 if step==6 else 0x20000033)),
            'unknown upper lanes escaped the native nonzero/known-AM2 clobber path')
        source = proposed.get('source') if repeated else None
        supplied = self._source(stop_request_sha256=source['stop_request_sha256']) if source is not None else None
        self._code();ids,sources=self._sources(fresh=True,sources=supplied)
        frame,queue=self._context(sources,repeat=repeated)
        actual = self._receipt if source is None else source
        _guard(ids=={k:actual[k]for k in IDENTITIES}
            and frame==(bytes.fromhex(proposed['frame_hex'])if repeated else self._frame)
            and(not repeated or queue==proposed['register_queue'])
            and _digest(sources)==(proposed['source_history_sha256']if repeated else self._parents)
            and self._word()==(REPRESENTATIVE,KNOWN_MASK),
            'the actual source changed while unknown bits were live')
        if repeated:
            if step==0:proposed['entry_cpsr']=cpsr
            proposed['last_pc']=pc
            if step==len(PATH)-1:
                proposed['completed']=True
                self._receipt.setdefault('repeated_reads',[]).append({k:v for k,v in proposed.items()if k!='path_index'})
                self._step=None
            else:proposed['path_index']+=1
        else:
            if step==0:self._receipt['entry_cpsr']=cpsr
            self._last_pc=pc
            if step==len(PATH)-1:self._completed,self._step=True,None
            else:self._step+=1

    def observe_guest_write(self,address,size,value,*,pc):
        operation = getattr(self, '_sos_operation', None)
        if operation is not None:
            return operation.observe_guest_write(address, size, value, pc=pc)
        if self.sequence_pending:_guard(False,'this read/clobber proof permits no guest store')

    def write_override(self,address,width,value,*,pc,sp=None):
        operation = getattr(self, '_sos_operation', None)
        if operation is not None:
            return operation.write_override(address, width, value, pc=pc, sp=sp)
        if self.sequence_pending:_guard(False,'this read/clobber proof permits no device store')
        return False

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,address=ADDRESS,read_pc=READ_PC,
            clobber_gate=PATH[-1],issued=self._issued,completed=self._completed,sequence_pending=self.sequence_pending,
            representative=REPRESENTATIVE if self._issued else None,known_mask=KNOWN_MASK if self._issued else 0,
            unknown_mask=UNKNOWN_MASK if self._issued else 0xFFFF,captured_source=deepcopy(self._receipt),
            effects='known13 nonzero branch only; upper11 discarded before knownAM2 branch; no power result/IRQ/write')

    def validate_state(self):
        self._validate_retained(full_history=True)

    def _validate_retained(self,*,full_history):
        def valid(ok):
            if not ok:raise ValueError('Invalid OT208 native13 nonzero confinement history')
        valid(type(self.enabled)is bool and type(self._issued)is bool and type(self._completed)is bool
            and not hasattr(self, '_sos_operation'))
        if not self._issued:
            valid(not self._completed and all(v is None for v in
                (self._step,self._entry,self._frame,self._parents,self._last_pc,self._receipt)));return
        keys=IDENTITIES|{'cycle_serial','device_tick','source_analog_history_sha256','entry_cpsr'}
        repeated=self._receipt.get('repeated_reads')if type(self._receipt)is dict else None
        early_fir = self._receipt.get('early_fir_writes') if type(self._receipt) is dict else None
        if early_fir is not None:
            from .dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC, WORD_COUNT
            valid(self._receipt.get('cycle_serial') in (2, 3) and type(early_fir) is list
                and 1 <= len(early_fir) <= WORD_COUNT)
            for n, item in enumerate(early_fir):
                offset = SOURCE - 0x08000000 + 2 * n
                expected = dict(index=n, address=DESTINATION + 2 * n, width=2,
                    value=int.from_bytes(self._image[offset:offset+2], 'little'), pc=STORE_PC)
                valid(_matches(item, expected) and set(item) == set(expected))
            keys.add('early_fir_writes')
        early_med = self._receipt.get('early_med_writes') if type(self._receipt) is dict else None
        if early_med is not None:
            expected = [dict(pc=0x080D8FE6, width=2, value=0x13C), dict(pc=0x080D8FF0, width=2, value=0x93C)]
            valid(early_fir is not None and len(early_fir) == 16 and type(early_med) is list
                and 1 <= len(early_med) <= 2 and early_med == expected[:len(early_med)])
            keys.add('early_med_writes')
        early_operation = self._receipt.get('early_operation') if type(self._receipt) is dict else None
        if early_operation is not None:
            valid(early_med is not None and len(early_med) == 2
                and _matches(early_operation, dict(issued=True, completed=True, sequence_pending=False,
                    operation_board_store_validated=True, operation_global_store_observed=True,
                    configuration_read_verified=True, configuration_board_store_validated=True,
                    configuration_global_store_observed=True, known_mask=1, unknown_mask=0xFFFE)))
            keys.add('early_operation')
        early_notification = self._receipt.get('early_notification') if type(self._receipt) is dict else None
        if early_notification is not None:
            valid(early_operation is not None and early_notification ==
                dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86))
            keys.add('early_notification')
        early_keytone = self._receipt.get('early_keytone') if type(self._receipt) is dict else None
        if early_keytone is not None:
            from .virtual_keytone_start import IDLE_PC, REQUEST_PC, POLL_PC, SLEEP_CALL, SLEEP_RETURN
            expected = [('idle', IDLE_PC), ('pre', REQUEST_PC), ('store', REQUEST_PC),
                ('poll', POLL_PC), ('sleep', SLEEP_CALL), ('wake', SLEEP_RETURN), ('reply', POLL_PC)]
            valid(early_notification is not None and type(early_keytone) is list
                and 1 <= len(early_keytone) <= len(expected))
            valid(type(early_keytone[0]) is dict and _uint(self._receipt.get('device_tick'), 0xFFFFFFFFFFFFFFFF))
            frame = early_keytone[0].get('frame')
            valid(_sha(frame))
            last_tick, last_count = self._receipt['device_tick'], 0
            for row, (stage, pc) in zip(early_keytone, expected):
                valid(_matches(row, dict(stage=stage, pc=pc, frame=frame))
                    and _uint(row.get('device_tick'), 0xFFFFFFFFFFFFFFFF)
                    and last_tick <= row['device_tick'] <= self._clock()
                    and _uint(row.get('kernel_clock')) and _uint(row.get('write_count'))
                    and row['write_count'] >= last_count)
                last_tick, last_count = row['device_tick'], row['write_count']
            if len(early_keytone) >= 2:
                valid(early_keytone[0]['write_count'] == early_keytone[1]['write_count'])
            if len(early_keytone) >= 3:
                valid(early_keytone[2]['write_count'] == early_keytone[1]['write_count'] + 1)
            if len(early_keytone) >= 6:
                sleep, wake = early_keytone[4:6]
                valid(wake['device_tick'] > sleep['device_tick']
                    and 2 <= ((wake['kernel_clock'] - sleep['kernel_clock']) & 0xFFFFFFFF) < 0x80000000)
            cursor = self._receipt.get('early_keytone_write_cursor')
            valid(_uint(cursor) and cursor >= last_count and (len(early_keytone) != len(expected) or cursor == last_count))
            keys.update(('early_keytone', 'early_keytone_write_cursor'))
        valid(self.enabled and self._completed and self._step is None and self._last_pc==PATH[-1]
            and type(self._receipt)is dict and set(self._receipt)==keys|({'repeated_reads'}if repeated is not None else set())
            and all(_sha(self._receipt.get(k))for k in IDENTITIES|{'source_analog_history_sha256'})
            and type(self._receipt.get('cycle_serial'))is int and self._receipt['cycle_serial']>=2
            and _uint(self._receipt.get('device_tick'),0xFFFFFFFFFFFFFFFF)and self._receipt['device_tick']<=self._clock()
            and _uint(self._receipt.get('entry_cpsr'))and self._receipt['entry_cpsr']&0x0FFFFFFF==0x33
            and _sha(self._parents)and type(self._entry)is tuple and len(self._entry)==15 and all(_uint(v)for v in self._entry)
            and self._entry[0:2]==(0x80000300,0x80500200)and self._entry[4:7]==(0x45B74,0x45B64,0)
            and self._entry[13]==FRAME_SP)
        try:ids,sources=self._sources(fresh=False)
        except Trap as exc:raise ValueError('Native13 confinement lost its original source')from exc
        serial = sources['stop']['cycle_serial']
        first_stop = sources['stop'].get('native_call_stop')
        valid(ids=={k:self._receipt[k]for k in IDENTITIES}
            and self._receipt['cycle_serial']==serial
            and self._frame_valid(self._frame, require_item=serial >= 4 and first_stop['tag'] != WIRED_TAG))
        if repeated is not None:
            valid(type(repeated)is list and len(repeated)>0)
            try:
                if serial in (2, 3):
                    record = checked_analog_record(sources['analog']['captured_voice_dac_route_request'])
                    baseline = list(record['proof']['register_queue'])
                else:
                    baseline = list(struct.unpack('<10I',bytes.fromhex(first_stop['register_queue_before_hex'])))
            except (Trap, ValueError, KeyError, struct.error) as exc:
                raise ValueError('Repeated read lost its native queue baseline') from exc
            last=self._receipt['device_tick'];last_cursor=baseline[0]
            last_serial = self._receipt['cycle_serial']
            # The execution path checks only its latest closed read. The full
            # append-only history is checked at explicit archive boundaries.
            for row in repeated if full_history else repeated[-1:]:
                valid(type(row)is dict and set(row) in (REPEAT_KEYS, REPEAT_KEYS | {'source'}))
                if 'source' in row:
                    source = row['source']
                    valid((serial in (2, 3) or first_stop is not None and first_stop['tag'] == WIRED_TAG) and type(source) is dict
                        and set(source) == IDENTITIES | {'cycle_serial'}
                        and all(_sha(source.get(key)) for key in IDENTITIES)
                        and type(source.get('cycle_serial')) is int
                        and source['cycle_serial'] > self._receipt['cycle_serial']
                        and (not full_history or last_serial <= source['cycle_serial'] <= last_serial + 1)
                        and source['voice_analog_request_sha256'] == self._receipt['voice_analog_request_sha256'])
                    try:
                        current = self._source(stop_request_sha256=source['stop_request_sha256'])
                        identities, current = self._sources(fresh=False, sources=current)
                        current_stop = current['stop']
                        valid(current_stop['native_call_stop']['tag'] == WIRED_TAG
                            and source == dict(cycle_serial=current_stop['cycle_serial'], **identities))
                        baseline = list(struct.unpack('<10I', bytes.fromhex(
                            current_stop['native_call_stop']['register_queue_before_hex'])))
                    except (Trap, ValueError, KeyError, struct.error) as exc:
                        raise ValueError('Repeated read lost its own native stop source') from exc
                    last_serial = source['cycle_serial']
                else:
                    valid(last_serial == self._receipt['cycle_serial'])
                entry=row['entry_registers'];frame=row['frame_hex']
                valid(type(entry)is list and len(entry)==15 and all(_uint(v)for v in entry)
                    and entry[:2]==[0x80000300,0x80500200]and entry[4:7]==[0x45B74,0x45B64,0]
                    and entry[13]==FRAME_SP and type(frame)is str and len(frame)==0x90
                    and all(c in'0123456789abcdef'for c in frame)and self._frame_valid(bytes.fromhex(frame),require_item=False)
                    and all(_sha(row[k])for k in('source_history_sha256','source_analog_history_sha256'))
                    and self._observed_queue(row['register_queue'],baseline)and row['register_queue'][0]>=last_cursor
                    and _uint(row['device_tick'],0xFFFFFFFFFFFFFFFF)and last<row['device_tick']<=self._clock()
                    and _uint(row['entry_cpsr'])and row['entry_cpsr']&0x0FFFFFFF==0x33
                    and type(row['last_pc'])is int and row['last_pc']==PATH[-1]and row['completed']is True)
                last=row['device_tick'];last_cursor=row['register_queue'][0]
