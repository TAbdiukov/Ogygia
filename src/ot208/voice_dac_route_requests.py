"""Passive native voice-DAC route requests; no power/status/ADC replies."""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .program_pending_tone import KEY
from .analog_audio_power_request import PORT,STORE_PC,FRAME_SP,CODE_WINDOWS
from .voice_afe_requests import CODE_START as VOICE_CODE,CODE_SIZE as VOICE_SIZE
from .audio_off_pending_tone import completed as completed_tone
from . import voice_dac_standalone as standalone

VAPDN,ROUTE_PC=0x8050010C,0x0818425E
WINDOWS=((0x08183E08,0x5AC),(0x080E965E,0x1A),*CODE_WINDOWS)
SOURCE_KEYS={'tone','program','stop','off','shutdown','voice','limiter'}
IDENTITY_KEYS={'tone_request_sha256','native_sleep_call_sha256','program_request_sha256',
    'program_notification_sha256','program_source_sha256','stop_request_sha256',
    'off_history_sha256','shutdown_history_sha256','voice_request_sha256','limiter_source_sha256'}
STAMP_KEYS={'device_tick','kernel_clock'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 voice-DAC route request: '+detail)


def _digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _uint(value,maximum=0xFFFFFFFF):return type(value)is int and 0<=value<=maximum


def _sha(value):return type(value)is str and len(value)==64 and all(c in '0123456789abcdef'for c in value)


def _matches(state,expected):
    return type(state)is dict and all(type(state.get(k))is type(v) and state[k]==v for k,v in expected.items())


def checked_analog_publication(current,word,request):
    """Authority-side append: preserve every old record and unknown upper11."""
    _guard(_matches(current,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        authored_configuration_word=0xFF,documented_rw_control_mask=0x1F))
        and _matches(current.get('partial_control_word'),dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
        and type(word)is int and word==0xFF and 'captured_voice_dac_route_request'not in current,
        'the original FF authority/prefix is missing or this output is already published')
    record=checked_analog_record(request)
    _guard(record['proof']['source_analog_history_sha256']==_digest(current),
        'the actual queued13 store lost its unchanged pre-output analog source')
    return record


def checked_analog_record(request):
    """Validate the retained output itself, without rebasing a later authority."""
    _guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and _matches(request,dict(address=PORT,width=2,value=0x13,pc=STORE_PC)),
        'only the actual queued H16 command13 output may be published')
    if type(request.get('proof'))is dict and standalone.KEY in request['proof']:
        return standalone.checked_analog_record(request)
    p=request.get('proof');keys=IDENTITY_KEYS|STAMP_KEYS|{'route_request_sha256','source_analog_history_sha256',
        'registers','native_frame','register_queue','am_queue','code_sha256'}
    _guard(type(p)is dict and set(p)==keys and all(_sha(p.get(k))for k in IDENTITY_KEYS|
        {'route_request_sha256','source_analog_history_sha256'})
        and _uint(p.get('device_tick'),0xFFFFFFFFFFFFFFFF) and _uint(p.get('kernel_clock'))
        and type(p.get('registers'))is tuple and len(p['registers'])==16 and all(_uint(v)for v in p['registers'])
        and p['registers'][0:2]==(0x13,PORT) and p['registers'][3:7]==(FRAME_SP,0x45B24,0x45B64,0)
        and p['registers'][13:16]==(FRAME_SP,0x080D9785,STORE_PC)
        and type(p.get('native_frame'))is tuple and len(p['native_frame'])==18
        and all(_uint(v)for v in p['native_frame'])
        and p['native_frame'][4:10]==(PORT,0x13,0x45BAC,1,0x580002A4,0x080D9785)
        and p['native_frame'][17]==0x40003255
        and type(p.get('register_queue'))is tuple and len(p['register_queue'])==10
        and all(_uint(v)for v in p['register_queue'])
        and p['register_queue'][0]==p['register_queue'][1]and p['register_queue'][0]>0
        and p['register_queue'][2+2*((p['register_queue'][1]-1)&3):4+2*((p['register_queue'][1]-1)&3)]==(PORT,0x13)
        and type(p.get('am_queue'))is tuple and len(p['am_queue'])==20 and all(_uint(v)for v in p['am_queue'])
        and p['am_queue'][0:2]==(0x12,0) and p['am_queue'][2]==p['am_queue'][3]
        and type(p.get('code_sha256'))is list and len(p['code_sha256'])==len(WINDOWS)
        and all(_sha(v)for v in p['code_sha256']),
        'queued command13 lacks its typed native route/request/wait/frame provenance')
    return deepcopy(request)


class VoiceDACRouteRequests:
    def __init__(self,image,backing_dict,*,memory_read,registers,source_snapshot,
                 analog_power_snapshot,record_analog_request,device_clock,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Voice-DAC route capture requires the verified external unlocked image')
        if type(enabled)is not bool or type(backing_dict)is not dict or any(not callable(c)for c in
            (memory_read,registers,source_snapshot,analog_power_snapshot,record_analog_request,device_clock)):
            raise ValueError('Voice-DAC route capture requires boolean capability, backing and native source callbacks')
        self._image,self.backing,self.enabled=image,backing_dict,enabled
        self._read,self._regs,self._source=memory_read,registers,source_snapshot
        self._analog,self._record,self._clock=analog_power_snapshot,record_analog_request,device_clock
        self._route=self._analog_request=None

    @property
    def sequence_pending(self):return False

    def _ordinary(self,address,size):
        _guard(_uint(address) and type(size)is int and size>0 and any(a<=address<address+size<=b
            for a,b in((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'proof sources must be bounded ordinary bytes')
        data=self._read(address,size)
        _guard(isinstance(data,(bytes,bytearray,memoryview))and len(data)==size,'incomplete native proof bytes')
        return bytes(data)

    def _u32(self,address):return int.from_bytes(self._ordinary(address,4),'little')

    def _code(self,live=True):
        result=[]
        for address,size in WINDOWS:
            raw=self._image[address-0x08000000:address-0x08000000+size]
            _guard(not live or self._ordinary(address,size)==raw,'native route/queue code changed')
            result.append(sha256(raw).hexdigest())
        return result

    def _identities(self,*,fresh,sources=None):
        s=self._source()if sources is None else sources
        _guard(type(s)is dict and set(s)==SOURCE_KEYS and all(type(v)is dict for v in s.values()),
            'the source getter lost its uniquely owned native audio epoch')
        tone,program,stop,off,shutdown,voice,limiter=(s[k]for k in('tone','program','stop','off','shutdown','voice','limiter'))
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        request,sleep=tone.get('request'),tone.get('native_sleep_call')
        serial=tone.get('cycle_serial')
        _guard(type(serial)is int and serial>=4 and _matches(tone,common|dict(issued_idle_inputs=1,
            recorded_native_requests=1,initial_authored_polls=1))
            and _matches(request,dict(source='continuously-observed-keytone-cycle-store',cycle_serial=serial,
                address=0x5800041C,width=2,value=1,pc=0x08188108))
            and tone.get('accepted_native_store')==request and type(tone.get('native_request_pre'))is dict
            and _matches(tone.get('native_request_commit'),dict(pc=0x0818810A))
            and _matches(sleep,dict(pc=0x08188136))
            and type(request.get('device_tick'))is int and type(sleep.get('device_tick'))is int
            and request['device_tick']<sleep['device_tick']
            and type(sleep.get('registers'))is tuple and len(sleep['registers'])==15
            and all(_uint(v)for v in sleep['registers'])and sleep['registers'][0]==2,
            'the fresh real MCU1/initialpoll/firstSleep2 prefix is absent')
        if fresh:
            _guard(tone.get('native_sleep_return')is None and tone.get('start_reply')is None
                and tone.get('invalidating_native_write')is None and tone.get('issued_start_replies')==0,
                'these route outputs belong only inside the actual first pending native wait')
        p=program.get('captured_native_request');n=program.get('captured_notification')
        seal=p.get(KEY)if type(p)is dict else None
        fir,med,op=(program.get(k)for k in('fir','med','operation'))
        accesses=[dict(direction=d,address=0x80400024,width=2,value=v,pc=pc)for d,pc,v in
            (('read',0x080D8FDE,0x93C),('write',0x080D8FE6,0x13C),
                ('read',0x080D8FE8,0x13C),('write',0x080D8FF0,0x93C))]
        _guard(completed_tone(stop,self._image)
            and _matches(fir,common|dict(captured_halfwords=16,mcu_copy_stores_complete=True))
            and _matches(med,common|dict(completed=True,mcu_configuration_reads=2,mcu_configuration_writes=2))
            and med.get('captured_accesses')==accesses
            and all(_matches(row,expected)and set(row)==set(expected)for row,expected in zip(med['captured_accesses'],accesses))
            and _matches(op,common|dict(issued=True,completed=True,known_mask=1,unknown_mask=0xFFFE,
                operation_board_store_validated=True,operation_global_store_observed=True,
                configuration_read_verified=True,configuration_board_store_validated=True,configuration_global_store_observed=True)),
            'the native ToneOn/FIR/configuration/opaque operation prefix is incomplete')
        historical_med=dict(med,shared_configuration_word=0x93C)
        notification_proof=n.get('proof')if type(n)is dict else None
        _guard(type(notification_proof)is dict and all(notification_proof.get(k)==_digest(value)for k,value in
            (('request_sha256',p),('enqueue_sha256',program.get('captured_am_enqueue')),
             ('dequeue_sha256',program.get('captured_am_dequeue')),('fir_sha256',fir),
             ('med_sha256',historical_med),('operation_sha256',op))),
            'the completed notification lost its immutable actual programming prefixes')
        _guard(_matches(program,common|dict(cycle_serial=serial+1,phase='complete',completed=True))
            and type(p)is dict and type(seal)is dict and tone.get('idle_input',{}).get(KEY)==seal
            and _matches(n,dict(address=0x80320004,width=2,value=0x838,pc=0x08184B86))
            and n.get('proof',{}).get('request_sha256')==_digest(p)
            and _matches(stop,common|dict(cycle_serial=serial,issued_notifications=7,
                completed_native_tick_events=7,native_state2_observed=True))
            and stop.get('captured_pending_vbi839')is None and type(stop.get('pending_native_tone_on'))is dict
            and _matches(off,common|dict(cycle_serial=serial,completed=True,issued=True,known_mask=3,unknown_mask=0xFFFC,
                board_store_validated=True,global_store_observed=True,stop_request_sha256=_digest(stop.get('request'))))
            and _matches(shutdown,common|dict(cycle_serial=serial,representative=None,known_mask=0,unknown_mask=0xFFFF))
            and _matches(shutdown.get('nonzero_read'),dict(issued=False,completed=False))
            and _matches(shutdown.get('low2_clear'),dict(issued=False,completed=False))
            and seal.get('completed_off_sha256')==_digest(off)
            and seal.get('native_tone_sha256')==_digest(stop['pending_native_tone_on'])
            and seal.get('stop_request_sha256')==_digest(stop.get('request'))
            and seal.get('unissued_shutdown_sha256')==_digest(shutdown)
            and seal.get('source_analog_history_sha256')==program.get('source_analog_history_sha256')
            ==p.get('source_analog_history_sha256'),
            'the actual retained-tone program/own off/unissued shutdown provenance changed')
        records=voice.get('captured_requests');v=records[0]if type(records)is list and records else None
        _guard(voice.get('enabled')is True and voice.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256
            and _matches(v,dict(address=0x80400000,width=2,value=1,pc=0x080D91A2,prior_authored_word=0))
            and v.get('native_code_sha256')==sha256(self._image[VOICE_CODE-0x08000000:VOICE_CODE-0x08000000+VOICE_SIZE]).hexdigest()
            and _matches(limiter,common|dict(issued=True,completed=True,published=True,known_mask=1,unknown_mask=0xFFFE,
                board_store_validated=True,global_store_observed=True))
            and _matches(limiter.get('captured_source'),dict(voice_request_sha256=_digest(v),
                stop_request_sha256=_digest(stop.get('request')))),
            'the actual VAFEON/unknown-preserving limiter source is absent or changed')
        result=dict(tone_request_sha256=_digest(request),native_sleep_call_sha256=_digest(sleep),
            program_request_sha256=_digest(p),program_notification_sha256=_digest(n),program_source_sha256=_digest(seal),
            stop_request_sha256=_digest(stop['request']),off_history_sha256=_digest(off),shutdown_history_sha256=_digest(shutdown),
            voice_request_sha256=_digest(v),limiter_source_sha256=_digest(limiter['captured_source']))
        return result,s

    def _stamp(self):
        tick=self._clock();kernel=self._u32(0x40005ED8)
        _guard(_uint(tick,0xFFFFFFFFFFFFFFFF),'actual device clock is unavailable')
        return dict(device_tick=tick,kernel_clock=kernel)

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.enabled:return False
        route=type(address)is int and address==VAPDN and type(value)is int and value==0x24
        analog=type(address)is int and address==PORT and type(value)is int and value==0x13
        if not route and not analog:return False  # No source snapshots on unrelated traffic.
        if self._route is not None and self._analog_request is not None:
            # These are R/W command latches. A same-word CPU reassert neither
            # replaces the original setup receipts nor creates input credit.
            _guard(type(width)is int and width==2 and type(pc)is int,
                'voice-DAC control reassert requires a native halfword output')
            self.validate_state()
            _guard(type(self.backing.get(address))is int and self.backing[address]==value,
                'voice-DAC reassert cannot replace a different current route')
            if analog:
                current=self._analog()
                _guard(_matches(current,dict(authored_configuration_word=0x13))
                    and _matches(current.get('partial_control_word'),dict(representative=0x13,
                        known_mask=0x1F,unknown_mask=0xFFE0)),
                    'native13 reassert must preserve its current known low5/unknown upper11')
            return True
        _guard(all(type(v)is int for v in(address,width,value,pc))and width==2
            and pc==(ROUTE_PC if route else STORE_PC),'only the actual native H16 route request is supported')
        _guard((self._route is None if route else self._route is not None and self._analog_request is None),
            'a route output is repeated or lacks its actual preceding VAPDN request')
        regs=tuple(self._regs(n)for n in range(16))
        _guard(all(_uint(v)for v in regs)and regs[15]==pc and (sp is None or type(sp)is int and sp==regs[13]),
            'bus operands disagree with the actual native CPU')
        sources=self._source()
        if type(sources)is dict and set(sources)==standalone.SOURCE_KEYS:
            if route:
                _guard(self._route is None and self._analog_request is None,'standalone route24 already has an actual owner')
                return standalone.capture_route(self,sources,regs,self._stamp(),self._analog())
            return standalone.capture_analog(self,sources,regs,self._stamp(),self._analog())
        ids,sources=self._identities(fresh=True,sources=sources);stamp=self._stamp();authority=self._analog()
        _guard(_matches(authority,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,authored_configuration_word=0xFF))
            and _matches(authority.get('partial_control_word'),dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
            and _digest(authority)==sources['program']['captured_native_request'][KEY]['source_analog_history_sha256']
            and stamp['device_tick']>sources['tone']['native_sleep_call']['device_tick'],
            'the actual pending wait and retained FF source are required')
        queue=tuple(struct.unpack('<10I',self._ordinary(0x45B7C,40)))
        am=tuple(struct.unpack('<20I',self._ordinary(0x45BAC,80)))
        _guard(self._ordinary(0x45B74,8)==bytes(8)and am[:2]==(0x12,0)and am[2]==am[3],
            'native route flags or independently active tone/playback state changed')
        if route:
            _guard(regs[:8]==(0,PORT,0x45B24,0x80500100,0x45BA4,0x24,0,0)
                and regs[13:16]==(0x40007964,0x081840D3,ROUTE_PC)
                and type(self.backing.get(VAPDN))is int and self.backing[VAPDN]==0
                and self.backing.get(0x80500204)==0x1240
                and queue[0]==queue[1]+1 and queue[2+2*(queue[1]&3):4+2*(queue[1]&3)]==(PORT,0x13),
                'actual voice-DAC selection, VAPDN operands or queued13 producer changed')
            frame=tuple(struct.unpack('<20I',self._ordinary(regs[13],80)))
            tcb=self._u32(0x40006594)
            _guard(frame[6:9]==(PORT,0x13,0x45B74)and frame[13]==0x080E9673
                and _uint(tcb)and 0<tcb<tcb+0x84<=0x100000 and not tcb&3
                and self._ordinary(tcb+12,12)==b'KSATL1AUDIO\0'
                and self._u32(tcb+0x24)==regs[10]and self._u32(tcb+0x5C)==0x081D79C9
                and self._u32(tcb+0x80)==tcb,'actual registered L1AUDIO producer/local item/frame changed')
            proof=dict(**ids,**stamp,source_analog_history_sha256=_digest(authority),registers=regs,native_frame=frame,
                current_tcb=tcb,register_queue=queue,am_queue=am,prior_authored_vapdn=0,code_sha256=self._code())
            self.backing[VAPDN]=0x24
            self._route=dict(address=address,width=width,value=value,pc=pc,proof=proof)
            return True
        old=self._route['proof'];expected=list(old['register_queue']);expected[1]=expected[0]
        _guard(stamp['device_tick']>=old['device_tick']and ids=={k:old[k]for k in IDENTITY_KEYS}
            and queue==tuple(expected)and am==old['am_queue']
            and regs[:2]==(0x13,PORT)and regs[3:7]==(FRAME_SP,0x45B24,0x45B64,0)
            and regs[13:16]==(FRAME_SP,0x080D9785,STORE_PC),
            'queued13 consumer/source or copied native write operands changed')
        frame=tuple(struct.unpack('<18I',self._ordinary(FRAME_SP,0x48)))
        _guard(frame[4:10]==(PORT,0x13,0x45BAC,1,0x580002A4,0x080D9785)and frame[17]==0x40003255,
            'actual consumed13 local item/copied dispatcher return changed')
        proof=dict(**ids,**stamp,route_request_sha256=_digest(self._route),source_analog_history_sha256=_digest(authority),
            registers=regs,native_frame=frame,register_queue=queue,am_queue=am,code_sha256=self._code())
        record=dict(address=address,width=width,value=value,pc=pc,proof=proof)
        checked_analog_publication(authority,self.backing.get(PORT),record)
        _guard(self._record(request=record)is True,'the dedicated partial authority did not accept this actual output')
        self._analog_request=record
        return True

    def read_override(self,address,width,*,pc=None,sp=None,r2=None):
        if (self._route is not None and address==VAPDN)or(self._analog_request is not None and address==PORT):
            _guard(False,'physical voice/audio analog readback remains unknown after the request')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='MCU voice-DAC route24/queued13 requests only; physical power/ADC/audio UNKNOWN',
            mcu_vapdn_requests=int(self._route is not None),mcu_analog_requests=int(self._analog_request is not None),
            captured_route=deepcopy(self._route),captured_analog_request=deepcopy(self._analog_request),
            known_mask=0x1F if self._analog_request is not None else 0,
            unknown_mask=0xFFE0 if self._analog_request is not None else 0xFFFF,
            representative=0x13 if self._analog_request is not None else None,sequence_pending=False,
            effects='actual CPU outputs only; no status, IRQ, DSP input, samples or completion')

    def validate_state(self):
        def valid(ok):
            if not ok:raise ValueError('Invalid OT208 voice-DAC route request history')
        valid(type(self.enabled)is bool and type(self.backing)is dict and type(self._image)is bytes
            and len(self._image)==0x400000 and sha256(self._image).hexdigest()==UNLOCKED_IMAGE_SHA256)
        if self._route is None:
            valid(self._analog_request is None);return
        if type(self._route)is dict and type(self._route.get('proof'))is dict and standalone.KEY in self._route['proof']:
            valid(self.enabled)
            try:standalone.validate_route(self)
            except Trap as exc:raise ValueError('Invalid standalone voice-DAC route history')from exc
            return
        valid(self.enabled and type(self._route)is dict and set(self._route)=={'address','width','value','pc','proof'}
            and _matches(self._route,dict(address=VAPDN,width=2,value=0x24,pc=ROUTE_PC)))
        p=self._route['proof'];keys=IDENTITY_KEYS|STAMP_KEYS|{'source_analog_history_sha256','registers','native_frame',
            'current_tcb','register_queue','am_queue','prior_authored_vapdn','code_sha256'}
        valid(type(p)is dict and set(p)==keys and all(_sha(p.get(k))for k in IDENTITY_KEYS|{'source_analog_history_sha256'})
            and _uint(p.get('device_tick'),0xFFFFFFFFFFFFFFFF)and _uint(p.get('kernel_clock'))
            and type(p.get('registers'))is tuple and len(p['registers'])==16 and all(_uint(v)for v in p['registers'])
            and p['registers'][:8]==(0,PORT,0x45B24,0x80500100,0x45BA4,0x24,0,0)
            and p['registers'][13:16]==(0x40007964,0x081840D3,ROUTE_PC)
            and type(p.get('native_frame'))is tuple and len(p['native_frame'])==20
            and all(_uint(v)for v in p['native_frame'])and p['native_frame'][6:9]==(PORT,0x13,0x45B74)
            and p['native_frame'][13]==0x080E9673 and _uint(p.get('current_tcb'))and 0<p['current_tcb']<0x100000
                and p['current_tcb']+0x84<=0x100000 and not p['current_tcb']&3
                and type(p.get('register_queue'))is tuple and len(p['register_queue'])==10
            and all(_uint(v)for v in p['register_queue'])and p['register_queue'][0]==p['register_queue'][1]+1
            and p['register_queue'][2+2*(p['register_queue'][1]&3):4+2*(p['register_queue'][1]&3)]==(PORT,0x13)
            and type(p.get('am_queue'))is tuple and len(p['am_queue'])==20 and all(_uint(v)for v in p['am_queue'])
            and p['am_queue'][:2]==(0x12,0)and p['am_queue'][2]==p['am_queue'][3]
            and type(p.get('prior_authored_vapdn'))is int and p['prior_authored_vapdn']==0
            and p.get('code_sha256')==self._code(False))
        try:ids,_=self._identities(fresh=False)
        except Trap as exc:raise ValueError('Voice-DAC route lost its original native epoch')from exc
        valid(ids=={k:p[k]for k in IDENTITY_KEYS}and p['device_tick']<=self._clock())
        if self._analog_request is not None:
            current=self._analog()
            try:record=checked_analog_record(self._analog_request)
            except Trap as exc:raise ValueError('Voice-DAC route lost its actual queued13 publication')from exc
            q=record['proof'];expected=list(p['register_queue']);expected[1]=expected[0]
            valid(q['route_request_sha256']==_digest(self._route)and q['source_analog_history_sha256']==p['source_analog_history_sha256']
                and all(q[k]==p[k]for k in IDENTITY_KEYS)and q['register_queue']==tuple(expected)
                and q['am_queue']==p['am_queue']and q['code_sha256']==self._code(False)
                and p['device_tick']<=q['device_tick']<=self._clock()
                and current.get('captured_voice_dac_route_request')==record
                and _matches(current.get('partial_control_word'),dict(known_mask=0x1F,unknown_mask=0xFFE0)))
