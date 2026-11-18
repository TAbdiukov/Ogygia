"""Retain standalone VoiceOn ancestry without inventing a MIDI epoch."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_wt_stop_service import _digest
from . import voice_limiter_standalone
from .voice_afe_requests import CODE_START, CODE_SIZE

TAG='native-standalone-voice-dac-route-v1'
KEY='standalone_voice_source'
SOURCE_KEYS={'voice','limiter'}
KEYS={'tag','voice_request_sha256','limiter_source_sha256','limiter_ancestry_sha256','evidence_sha256'}
PORT,VAPDN,ROUTE_PC=0x80500208,0x8050010C,0x0818425E
STORE_PC,FRAME_SP=0x080D8EAA,0x40005C14


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 standalone voice-DAC route: '+detail)


def _uint(v,maximum=0xFFFFFFFF):return type(v)is int and 0<=v<=maximum


def _sha(v):return type(v)is str and len(v)==64 and all(c in'0123456789abcdef'for c in v)


def _matches(row,expected):
    return type(row)is dict and all(type(row.get(k))is type(v)and row[k]==v for k,v in expected.items())


def identities(image,sources):
    """Check detached owned records; no live frame or current MIDI owner query."""
    _guard(type(sources)is dict and set(sources)==SOURCE_KEYS,'standalone source must contain only actual voice and limiter records')
    voice,limiter=sources['voice'],sources['limiter']
    _guard(_matches(voice,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,mcu_voice_requests=1,
        pending_voice_operation_request=True,authored_operation_word=1))
        and type(voice.get('captured_requests'))is list and len(voice['captured_requests'])==1,
        'actual first VAFEON1 record is absent')
    request=voice['captured_requests'][0]
    _guard(type(request)is dict and set(request)=={'address','width','value','pc','sp','device_tick','registers',
        'prior_authored_word','native_code_sha256'}
        and _matches(request,dict(address=0x80400000,width=2,value=1,pc=0x080D91A2,prior_authored_word=0))
        and _uint(request.get('device_tick'),0xFFFFFFFFFFFFFFFF)
        and type(request.get('registers'))is tuple and len(request['registers'])==16
        and all(_uint(v)for v in request['registers'])and request['registers'][:3]==(1,1,0x80400000)
        and request['registers'][15]==0x080D91A2 and _uint(request.get('sp'))
        and request['sp']==request['registers'][13]and not request['sp']&3
        and(0<request['sp']<=0x100000-24 or 0x40000000<=request['sp']<=0x4000A000-24)
        and request.get('native_code_sha256')==sha256(image[CODE_START-0x08000000:CODE_START-0x08000000+CODE_SIZE]).hexdigest(),
        'typed native voice store/code/frame source changed')
    _guard(_matches(limiter,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,issued=True,completed=True,
        sequence_pending=False,board_store_validated=True,global_store_observed=True,published=True,
        known_mask=1,unknown_mask=0xFFFE,representative=1,address=0x580003B6,read_pc=0x080D91A6,
        store_pc=0x080D91AA,clobber_gate=0x08184E56)),
        'standalone limiter must have its actual dual-store and clobber completion')
    source=limiter.get('captured_source')
    _guard(type(source)is dict and set(source)=={'voice_request_sha256',KEY,'frame_sp','frame_sha256','native_code_sha256'}
        and source['voice_request_sha256']==_digest(request)and source['frame_sp']==request['sp']
        and source['native_code_sha256']==[sha256(image[a-0x08000000:a-0x08000000+n]).hexdigest()
            for a,n in((0x080D918C,0x34),(0x08184E04,0x58))],
        'limiter lost its distinct standalone source or acquired a MIDI parent')
    voice_limiter_standalone.validate(image,request,source[KEY])
    am=source[KEY]['am_queue_words'];consumer=am[3]
    slot=4+2*((consumer-1)&7)
    # The pinned dispatcher loads the callback/argument, increments R2, then
    # BLXes the callback. VoiceOn pushes R0..R4/LR; D918C preserves R3/R4.
    # Rebuild only this already sealed frame, never a missing request/history.
    _guard(request['registers'][4]==0x45BAC,'VoiceOn lost its native AM queue register')
    expected=(am[slot+1],am[slot],consumer,request['registers'][3],request['registers'][4],
              (voice_limiter_standalone.WINDOW[0]+0x3E)|1)
    _guard(source['frame_sha256']==sha256(struct.pack('<6I',*expected)).hexdigest(),
        'standalone VoiceOn saved callback frame changed')
    proof=dict(tag=TAG,voice_request_sha256=_digest(request),limiter_source_sha256=_digest(source),
        limiter_ancestry_sha256=_digest(source[KEY]))
    proof['evidence_sha256']=_digest(proof)
    return proof,request,source[KEY]


def validate_identity(image,sources,proof):
    actual,request,ancestry=identities(image,sources)
    _guard(type(proof)is dict and set(proof)==KEYS and proof==actual,'retained standalone voice/limiter identity changed')
    return request,ancestry


def capture_route(owner,sources,regs,stamp,authority):
    proof,request,ancestry=identities(owner._image,sources)
    _guard(stamp['device_tick']>request['device_tick'],'route precedes its actual voice request')
    _guard(_matches(authority,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        authored_configuration_word=0xFF,documented_rw_control_mask=0x1F))
        and _matches(authority.get('partial_control_word'),dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
        and 'captured_voice_dac_route_request'not in authority,
        'actual retained analog FF/known low5 ancestry is absent')
    queue=tuple(struct.unpack('<10I',owner._ordinary(0x45B7C,40)))
    am=tuple(struct.unpack('<20I',owner._ordinary(0x45BAC,80)))
    expected_am=list(ancestry['am_queue_words']);expected_am[0]=0x12
    _guard(owner._ordinary(0x45B74,8)==bytes(8)and am==tuple(expected_am),
        'current native AM12h must retain the consumed standalone VoiceOn queue')
    _guard(regs[:8]==(0,PORT,0x45B24,0x80500100,0x45BA4,0x24,0,0)
        and regs[13:16]==(0x40007964,0x081840D3,ROUTE_PC)
        and type(owner.backing.get(VAPDN))is int and owner.backing[VAPDN]==0
        and type(owner.backing.get(0x80500204))is int and owner.backing[0x80500204]==0x1240
        and queue[0]==queue[1]+1 and queue[2+2*(queue[1]&3):4+2*(queue[1]&3)]==(PORT,0x13),
        'actual VAPDN24 selection or independently queued13 item changed')
    frame=tuple(struct.unpack('<20I',owner._ordinary(regs[13],80)));tcb=owner._u32(0x40006594)
    _guard(frame[6:9]==(PORT,0x13,0x45B74)and frame[13]==0x080E9673
        and _uint(tcb)and 0<tcb<tcb+0x84<=0x100000 and not tcb&3
        and owner._ordinary(tcb+12,12)==b'KSATL1AUDIO\0'
        and owner._u32(tcb+0x24)==regs[10]and owner._u32(tcb+0x5C)==0x081D79C9
        and owner._u32(tcb+0x80)==tcb,'actual registered L1AUDIO producer/local item/frame changed')
    data=dict(standalone_voice_source=proof,**stamp,source_analog_history_sha256=_digest(authority),
        registers=regs,native_frame=frame,current_tcb=tcb,register_queue=queue,am_queue=am,
        prior_authored_vapdn=0,code_sha256=owner._code())
    record=dict(address=VAPDN,width=2,value=0x24,pc=ROUTE_PC,proof=data)
    # All guards finish before either passive owner or the shared latch changes.
    owner.backing[VAPDN]=0x24;owner._route=record
    return True


def validate_route(owner):
    """Historical validation keeps the full captured data, never expired RAM."""
    record=owner._route
    _guard(type(record)is dict and set(record)=={'address','width','value','pc','proof'}
        and _matches(record,dict(address=VAPDN,width=2,value=0x24,pc=ROUTE_PC)),
        'standalone24 receipt is malformed')
    p=record['proof']
    keys={KEY,'device_tick','kernel_clock','source_analog_history_sha256','registers','native_frame',
        'current_tcb','register_queue','am_queue','prior_authored_vapdn','code_sha256'}
    _guard(type(p)is dict and set(p)==keys,'standalone24 proof contains missing or invented parents')
    request,ancestry=validate_identity(owner._image,owner._source(),p[KEY])
    regs,frame,q,am=p['registers'],p['native_frame'],p['register_queue'],p['am_queue']
    expected_am=list(ancestry['am_queue_words']);expected_am[0]=0x12
    _guard(_uint(p['device_tick'],0xFFFFFFFFFFFFFFFF)and request['device_tick']<p['device_tick']<=owner._clock()
        and _uint(p['kernel_clock'])and type(regs)is tuple and len(regs)==16 and all(_uint(v)for v in regs)
        and regs[:8]==(0,PORT,0x45B24,0x80500100,0x45BA4,0x24,0,0)
        and regs[13:16]==(0x40007964,0x081840D3,ROUTE_PC)
        and type(frame)is tuple and len(frame)==20 and all(_uint(v)for v in frame)
        and frame[6:9]==(PORT,0x13,0x45B74)and frame[13]==0x080E9673
        and _uint(p['current_tcb'])and 0<p['current_tcb']<=0x100000-0x84 and not p['current_tcb']&3
        and type(q)is tuple and len(q)==10 and all(_uint(v)for v in q)and q[0]==q[1]+1
        and q[2+2*(q[1]&3):4+2*(q[1]&3)]==(PORT,0x13)
        and type(am)is tuple and all(_uint(v)for v in am)and am==tuple(expected_am)
        and type(p['prior_authored_vapdn'])is int and p['prior_authored_vapdn']==0
        and _sha(p['source_analog_history_sha256'])and p['code_sha256']==owner._code(False),
        'retained standalone24 native output/source/frame changed')
    current=owner._analog()
    if owner._analog_request is None:
        _guard(p['source_analog_history_sha256']==_digest(current),
            'unpublished standalone13 lost its unchanged actual analog source')
        return
    record=checked_analog_record(owner._analog_request);q=record['proof']
    expected_queue=list(p['register_queue']);expected_queue[1]=expected_queue[0]
    _guard(q[KEY]==p[KEY]and q['route_request_sha256']==_digest(owner._route)
        and q['source_analog_history_sha256']==p['source_analog_history_sha256']
        and q['register_queue']==tuple(expected_queue)and q['am_queue']==am
        and q['code_sha256']==owner._code(False)and p['device_tick']<=q['device_tick']<=owner._clock()
        and current.get('captured_voice_dac_route_request')==record
        and _matches(current.get('partial_control_word'),dict(known_mask=0x1F,unknown_mask=0xFFE0)),
        'standalone13 lost its actual route/consumed queue/publication prefix')


def checked_analog_record(request):
    """Typed authority-side output shape; the owner joins actual source hashes."""
    _guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and _matches(request,dict(address=PORT,width=2,value=0x13,pc=STORE_PC)),
        'only the actual standalone queued H16 output13 may be published')
    p=request['proof'];keys={KEY,'device_tick','kernel_clock','route_request_sha256','source_analog_history_sha256',
        'registers','native_frame','register_queue','am_queue','code_sha256'}
    _guard(type(p)is dict and set(p)==keys,'standalone13 proof acquired missing or invented MIDI fields')
    identity=p[KEY]
    _guard(type(identity)is dict and set(identity)==KEYS and identity.get('tag')==TAG
        and all(_sha(identity.get(k))for k in KEYS-{'tag'})
        and identity['evidence_sha256']==_digest({k:v for k,v in identity.items()if k!='evidence_sha256'}),
        'standalone13 source tag or closed identity hashes changed')
    regs,frame,queue,am=(p[k]for k in('registers','native_frame','register_queue','am_queue'))
    _guard(all(_sha(p.get(k))for k in('route_request_sha256','source_analog_history_sha256'))
        and _uint(p.get('device_tick'),0xFFFFFFFFFFFFFFFF)and _uint(p.get('kernel_clock'))
        and type(regs)is tuple and len(regs)==16 and all(_uint(v)for v in regs)
        and regs[:2]==(0x13,PORT)and regs[3:7]==(FRAME_SP,0x45B24,0x45B64,0)
        and regs[13:16]==(FRAME_SP,0x080D9785,STORE_PC)
        and type(frame)is tuple and len(frame)==18 and all(_uint(v)for v in frame)
        and frame[4:10]==(PORT,0x13,0x45BAC,1,0x580002A4,0x080D9785)and frame[17]==0x40003255
        and type(queue)is tuple and len(queue)==10 and all(_uint(v)for v in queue)
        and queue[0]==queue[1]and queue[0]>0
        and queue[2+2*((queue[1]-1)&3):4+2*((queue[1]-1)&3)]==(PORT,0x13)
        and type(am)is tuple and len(am)==20 and all(_uint(v)for v in am)
        and am[:2]==(0x12,0)and am[2]==am[3]
        and type(p['code_sha256'])is list and len(p['code_sha256'])==5 and all(_sha(v)for v in p['code_sha256']),
        'standalone13 lost its actual copied writer/frame/queue/width')
    return deepcopy(request)


def capture_analog(owner,sources,regs,stamp,authority):
    from .voice_dac_route_requests import checked_analog_publication
    _guard(owner._route is not None and owner._analog_request is None,'standalone13 lacks its actual first24 route')
    owner.validate_state();p=owner._route['proof']
    identity,request,ancestry=identities(owner._image,sources)
    queue=tuple(struct.unpack('<10I',owner._ordinary(0x45B7C,40)))
    am=tuple(struct.unpack('<20I',owner._ordinary(0x45BAC,80)))
    expected=list(p['register_queue']);expected[1]=expected[0]
    _guard(identity==p[KEY]and stamp['device_tick']>=p['device_tick']and queue==tuple(expected)
        and am==p['am_queue']and owner._ordinary(0x45B74,8)==bytes(8)
        and type(owner.backing.get(VAPDN))is int and owner.backing[VAPDN]==0x24,
        'actual standalone13 source/queue/frame chronology changed')
    frame=tuple(struct.unpack('<18I',owner._ordinary(FRAME_SP,0x48)))
    proof=dict(standalone_voice_source=identity,**stamp,route_request_sha256=_digest(owner._route),
        source_analog_history_sha256=_digest(authority),registers=regs,native_frame=frame,
        register_queue=queue,am_queue=am,code_sha256=owner._code())
    record=dict(address=PORT,width=2,value=0x13,pc=STORE_PC,proof=proof)
    checked_analog_publication(authority,owner.backing.get(PORT),record)
    _guard(owner._record(request=record)is True,'actual standalone13 was not accepted by its dedicated partial authority')
    owner._analog_request=record
    return True
