"""Native VAFE1 ancestry without inventing a MIDI-stop request or dequeue."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_wt_stop_service import _digest

TAG='native-standalone-vafeon1-limiter-v1'
CLOSED_TAG='native-standalone-vafeon1-after-closed-stop-v1'
WINDOW=(0x080D9740,0x50)
KEYS={'tag','voice_request_sha256','unissued_stop_source','am_queue_words','native_code_sha256','evidence_sha256'}
CLOSED_KEYS=(KEYS-{'unissued_stop_source'})|{'closed_stop_reference'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 standalone voice limiter source: '+detail)


def _sha(value):
    return type(value)is str and len(value)==64 and all(c in'0123456789abcdef'for c in value)


def _unissued(state):
    return(type(state)is dict and state.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256
        and type(state.get('enabled'))is bool and state.get('native_stop_unissued')is True
        and all(type(state.get(k))is int and state[k]==0 for k in
            ('recorded_native_stop_requests','issued_notifications','completed_native_tick_events','event_stage'))
        and state.get('native_state2_observed')is False and state.get('sequence_pending')is False
        and all(k in state and state[k]is None for k in('request','invalidating_stop_write',
            'captured_native_stop_clear','captured_native_control3','captured_pending_vbi839','next_deadline',
            'native_shutdown_enqueue','native_shutdown_dequeue','native_shutdown_dequeue_store',
            'am_cursor_before','shutdown_slot'))
        and all(type(state.get(k))is list and state[k]==[] for k in('virtual_inputs','native_shutdown_stores'))
        and 'pending_native_tone_on'not in state and 'native_call_stop'not in state)


def _am(words):
    if not(type(words)is list and len(words)==20 and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in words)
        and words[0:2]==[0x10,0]and words[2]==words[3]and words[2]>0):return False
    slot=4+2*((words[3]-1)&7)
    return words[slot:slot+2]==[0x08184E05,0]


def _queue_follows_closed_stop(words,cursor):
    slot=4+2*((cursor-1)&7)
    route_slot=4+2*(cursor&7)
    return (words[3]==((cursor+2)&0xFFFFFFFF) and words[slot:slot+2]==[0x080D97F5,0]
        and words[route_slot:route_slot+2]==[0x08184AF9,0x20040])


def closed_stop_reference(stop,request,*,require_reopen=True):
    """Identify a retired stop; its input budget never owns the later VoiceOn."""
    if not (type(stop)is dict and stop.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256
            and stop.get('enabled')is True and stop.get('native_state2_observed')is True
            and stop.get('sequence_pending')is False and stop.get('next_deadline')is None
            and 'pending_native_tone_on' not in stop
            and all(type(stop.get(k))is int and stop[k]==v for k,v in
                dict(recorded_native_stop_requests=1,issued_notifications=7,completed_native_tick_events=7,event_stage=7).items())):
        return None
    original=stop.get('request');dequeue=stop.get('native_shutdown_dequeue');enqueue=stop.get('native_shutdown_enqueue')
    if not (type(original)is dict and type(dequeue)is dict and type(enqueue)is dict
            and original.get('source')=='continuously-observed-native-stop-cycle'
            and type(original.get('address'))is int
            and (not require_reopen or stop.get('invalidating_stop_write')==
                 dict(address=original['address'],width=1,value=0,pc=0x080E8F50))
            and type(dequeue.get('cursor'))is int and 0<dequeue['cursor']<=0xFFFFFFFF
            and type(dequeue.get('device_tick'))is int and type(request.get('device_tick'))is int
            and 0<=dequeue['device_tick']<request['device_tick']
            and enqueue.get('request_sha256')==_digest(original)
            and dequeue.get('enqueue_sha256')==_digest(enqueue)):
        return None
    return dict(request_sha256=enqueue['request_sha256'],dequeue_sha256=_digest(dequeue),
        cursor=dequeue['cursor'],device_tick=dequeue['device_tick'])


def validate(image,request,proof):
    address,size=WINDOW;code=image[address-0x08000000:address-0x08000000+size]
    _guard(type(proof)is dict and _am(proof.get('am_queue_words'))
        and _sha(proof.get('voice_request_sha256'))and proof['voice_request_sha256']==_digest(request)
        and _sha(proof.get('native_code_sha256'))and proof['native_code_sha256']==sha256(code).hexdigest()
        and _sha(proof.get('evidence_sha256'))
        and proof['evidence_sha256']==_digest({k:v for k,v in proof.items()if k!='evidence_sha256'}),
        'retained VAFE1/current-callback evidence changed')
    if proof.get('tag')==CLOSED_TAG:
        source=proof.get('closed_stop_reference')
        _guard(set(proof)==CLOSED_KEYS and type(source)is dict
            and set(source)=={'request_sha256','dequeue_sha256','cursor','device_tick'}
            and _sha(source['request_sha256']) and _sha(source['dequeue_sha256'])
            and type(source['cursor'])is int and 0<source['cursor']<=0xFFFFFFFF
            and type(source['device_tick'])is int and 0<=source['device_tick']<request['device_tick']
            and _queue_follows_closed_stop(proof['am_queue_words'],source['cursor']),
            'retained closed stop and independent route/VoiceOn queue evidence changed')
    else:
        _guard(set(proof)==KEYS and proof.get('tag')==TAG and _unissued(proof.get('unissued_stop_source')),
            'retained unissued-stop evidence changed')


def capture(owner,request,stop,*,closed=None):
    _guard(closed is not None or _unissued(stop),
        'a native stop pre/store/request/input history already exists or was not checked')
    address,size=WINDOW
    _guard(owner._ordinary(address,size)==owner._image[address-0x08000000:address-0x08000000+size],
        'native queue callback load/consumer-advance/BLX chain changed')
    words=list(struct.unpack('<20I',owner._ordinary(0x45BAC,80)))
    _guard(_am(words),'actual consumed standalone VoiceOn callback/currentAM16 is absent')
    proof=dict(voice_request_sha256=_digest(request),
        am_queue_words=words,native_code_sha256=sha256(owner._image[address-0x08000000:address-0x08000000+size]).hexdigest())
    if closed is None:
        proof.update(tag=TAG,unissued_stop_source=deepcopy(stop))
    else:
        proof.update(tag=CLOSED_TAG,closed_stop_reference=closed)
    proof['evidence_sha256']=_digest(proof);validate(owner._image,request,proof)
    return proof


def live(owner,proof):
    address,size=WINDOW
    _guard(owner._ordinary(address,size)==owner._image[address-0x08000000:address-0x08000000+size]
        and owner._ordinary(0x45BAC,80)==struct.pack('<20I',*proof['am_queue_words']),
        'standalone native queue/callback changed while unknown lanes were live')
