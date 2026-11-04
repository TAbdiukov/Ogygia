"""Retain standalone VoiceOn ancestry without inventing a MIDI epoch."""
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


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 standalone voice-DAC route: '+detail)


def _uint(v,maximum=0xFFFFFFFF):return type(v)is int and 0<=v<=maximum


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
    expected=(0,0x08184E05,4,4,0x45BAC,0x080D977F)
    _guard(source['frame_sha256']==sha256(struct.pack('<6I',*expected)).hexdigest(),
        'standalone VoiceOn saved callback frame changed')
    voice_limiter_standalone.validate(image,request,source[KEY])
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
        and type(p['source_analog_history_sha256'])is str and len(p['source_analog_history_sha256'])==64
        and all(c in'0123456789abcdef'for c in p['source_analog_history_sha256'])
        and p['code_sha256']==owner._code(False)and owner._analog_request is None
        and p['source_analog_history_sha256']==_digest(owner._analog()),
        'retained standalone24 native output/source/frame changed')
