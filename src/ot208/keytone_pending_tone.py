"""Closure for the actual fresh MIDI start alongside an independent tone."""
from copy import deepcopy
import struct

from phoneemu.errors import Trap
from .program_pending_tone import KEY, TAG, VOICE_TAG, standalone_voice, shutdown_count, _source_record
from .virtual_wt_stop_service import _digest
from .variant import UNLOCKED_IMAGE_SHA256


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 start with retained native tone: '+detail)


def _matches(state,expected):
    return type(state)is dict and all(type(state.get(k))is type(v) and state[k]==v for k,v in expected.items())


def analog_source(owner,analog,program):
    """Join a captured native13 output to its unchanged, historical FF source."""
    request=program.get('captured_native_request')if type(program)is dict else None
    if type(request)is not dict or KEY not in request:return analog,None
    if _matches(request[KEY], dict(tag=VOICE_TAG)):
        # This route already established 13 before MIDI programming began.
        return analog, None
    fields={'mcu_voice_dac_route_requests','captured_voice_dac_route_request'}
    if not any(k in analog for k in fields):return analog,None
    from .voice_dac_route_requests import checked_analog_record
    _guard(fields.issubset(analog) and _matches(analog,dict(mcu_voice_dac_route_requests=1,
        authored_configuration_word=0x13)) and _matches(analog.get('partial_control_word'),
        dict(representative=0x13,known_mask=0x1F,unknown_mask=0xFFE0)),
        'the native13 authority lost its real publication or upper-bit uncertainty')
    record=checked_analog_record(analog['captured_voice_dac_route_request']);p=record['proof']
    request=program.get('captured_native_request');seal=request.get(KEY)if type(request)is dict else None
    _guard(type(seal)is dict and owner._request is not None and owner._sleep_call is not None
        and owner._accepted_request==owner._request and owner._request_commit is not None
        and owner._invalidated is None and all(p.get(k)==v for k,v in(
            ('tone_request_sha256',_digest(owner._request)),
            ('native_sleep_call_sha256',_digest(owner._sleep_call)),
            ('program_request_sha256',_digest(request)),
            ('program_notification_sha256',_digest(program.get('captured_notification'))),
            ('program_source_sha256',_digest(seal)),
            ('stop_request_sha256',seal.get('stop_request_sha256')),
            ('off_history_sha256',seal.get('completed_off_sha256')),
            ('shutdown_history_sha256',seal.get('unissued_shutdown_sha256'))))
        and owner._sleep_call['device_tick']<p['device_tick']<=owner._clock_state()[0],
        'the native13 output belongs to another programming request or first native wait')
    baseline=deepcopy(analog)
    for k in fields:baseline.pop(k)
    baseline.update(authored_configuration_word=0xFF,
        partial_control_word=dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
    _guard(_digest(baseline)==p['source_analog_history_sha256']==seal.get('source_analog_history_sha256'),
        'the native13 output cannot rebase the sealed pre-output FF authority')
    queue=program.get('native_queue_baseline',{}).get('register_queue_words')
    _guard(type(queue)is list and len(queue)==10 and all(type(v)is int for v in queue),
        'the real native13 output lost its original register queue')
    expected=list(queue);expected[2+2*(queue[0]&3):4+2*(queue[0]&3)]=[0x80500208,0x13]
    expected[0]=expected[1]=(queue[0]+1)&0xFFFFFFFF
    _guard(p['register_queue']==tuple(expected),
        'the native13 output is not the next actual wrapped queue item')
    return baseline,record


def closure(owner,*,program=None,analog=None,stop=None,shutdown=None):
    program=owner._program() if program is None else program
    request=program.get('captured_native_request') if type(program)is dict else None
    proof=request.get(KEY) if type(request)is dict else None
    baseline=program.get('native_queue_baseline') if type(program)is dict else None
    idle=getattr(owner,'_idle',None)  # The program proof is also reused by the output-only owner.
    if proof is None:
        _guard(not(type(baseline)is dict and type(baseline.get('am_words'))is list
            and baseline['am_words'][:1]==[2]) and (idle is None or KEY not in idle),
            'the retained-tone program/start lost its actual first-store seal')
        return None
    keys={'tag','cycle_serial','stop_request_sha256','native_tone_sha256','completed_off_sha256',
        'unissued_shutdown_sha256','source_analog_history_sha256','am_before_hex','register_queue_before_hex'}
    stop=owner._wt() if stop is None else stop
    voice = standalone_voice(stop)
    word = 0x13 if voice else 0xFF
    _guard(type(proof)is dict and set(proof)==keys
        and _matches(proof,dict(tag=VOICE_TAG if voice else TAG,cycle_serial=owner.cycle_serial+1))
        and all(type(proof[k])is str and len(proof[k])==64 and all(c in '0123456789abcdef' for c in proof[k])
            for k in keys if k.endswith('_sha256')),
        'the first-FIR source seal has changed fields or identities')
    analog=owner._analog() if analog is None else analog
    analog,_=analog_source(owner,analog,program)
    shutdown=owner._shutdown() if shutdown is None else shutdown
    common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
    live_source = _source_record(stop, owner._image, voice)
    from .wt_cycle_object import stop_byte as captured_stop_byte
    stop_byte = captured_stop_byte(stop)
    _guard(live_source is not None
        and _matches(stop,common|dict(cycle_serial=owner.cycle_serial,recorded_native_stop_requests=1,
            issued_notifications=7,completed_native_tick_events=7,event_stage=7,native_state2_observed=True))
        and _matches(stop.get('invalidating_stop_write'),dict(address=stop_byte,width=1,value=0,pc=0x080E8F50))
        and proof['stop_request_sha256']==_digest(stop.get('request'))
        and proof['native_tone_sha256']==_digest(live_source),
        'the real stopped-player/ToneOn/own-off completion history changed')
    _guard(_matches(shutdown,common|dict(cycle_serial=owner.cycle_serial,representative=None,known_mask=0,
        unknown_mask=0xFFFF,source_analog_history_sha256=None,stop_request_sha256=None,native_register_queue_sha256=None))
        and _matches(shutdown.get('nonzero_read'),dict(issued=False,completed=False,proof=None))
        and _matches(shutdown.get('low2_clear'),dict(issued=False,completed=False,
            board_store_validated=False,global_store_observed=False))
        and proof['unissued_shutdown_sha256']==_digest(shutdown),
        'an unexecuted analog shutdown cannot be substituted for the active tone')
    earlier = shutdown_count(owner.cycle_serial, standalone=voice, stop=stop)
    _guard(_matches(analog,common|dict(authored_configuration_word=word,documented_rw_control_mask=0x1F,
        mcu_shutdown_cycle_low2_clears=earlier,mcu_keytone_cycle_outputs=2*earlier))
        and _matches(analog.get('partial_control_word'),dict(representative=word&0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
        and proof['source_analog_history_sha256']==_digest(analog)==program.get('source_analog_history_sha256')
        ==request.get('source_analog_history_sha256')==stop.get('request',{}).get('parents',{}).get('analog'),
        'the retained FF authority, earlier outputs or upper-bit uncertainty changed')
    _guard(type(baseline)is dict and type(baseline.get('am_words'))is list and len(baseline['am_words'])==20
        and type(baseline.get('register_queue_words'))is list and len(baseline['register_queue_words'])==10
        and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in(*baseline['am_words'],*baseline['register_queue_words']))
        and proof['am_before_hex']==struct.pack('<20I',*baseline['am_words']).hex()
        and proof['register_queue_before_hex']==struct.pack('<10I',*baseline['register_queue_words']).hex(),
        'the sealed first-FIR AM/register queue baselines changed')
    am,queue=baseline['am_words'],baseline['register_queue_words']
    _guard(type(baseline.get('am_cursor'))is int and am[:4]==[2,0,baseline['am_cursor'],baseline['am_cursor']]
        and baseline['am_cursor']==stop.get('am_cursor_before',-2)+1
        and type(baseline.get('queue_function'))is int
        and baseline['queue_function']==0x45BAC+16+8*(baseline['am_cursor']&7),
        'the program lost the retained audio source and its AM cursor')
    if voice:
        _guard(queue[0] == queue[1]+1 and queue[2+2*(queue[1]&3):4+2*(queue[1]&3)] == [0x80500208, 0x13]
            and live_source['voice_analog_request_sha256'] == _digest(analog.get('captured_voice_dac_route_request')),
            'the retained voice lost its actual pending13 item')
    else:
        _guard(queue[0]==queue[1] and queue[0]>0
            and all(queue[2+2*n]==0x80500208 and queue[3+2*n]in(0,0xFF) for n in range(4))
            and queue[3+2*((queue[0]-1)&3)]==0xFF,
            'the program lost its actual drained FF queue')
    if idle is not None:
        _guard(idle.get(KEY)==proof and _digest(idle.get(KEY))==_digest(proof),
            'the actual idle admission lost its unchanged programming-source seal')
    return deepcopy(proof)


def validate(owner):
    if owner._idle is None:return
    program=owner._program();request=program.get('captured_native_request') if type(program)is dict else None
    proof=request.get(KEY) if type(request)is dict else None
    baseline=program.get('native_queue_baseline') if type(program)is dict else None
    retained=(type(baseline)is dict and type(baseline.get('am_words'))is list and baseline['am_words'][:1]==[2])
    if not retained and proof is None and KEY not in owner._idle:return
    _guard(type(proof)is dict and owner._idle.get(KEY)==proof
        and _digest(owner._idle.get(KEY))==_digest(proof),
        'the retained idle admission lost its original first-FIR source')
    if owner._reply is None:closure(owner,program=program)
