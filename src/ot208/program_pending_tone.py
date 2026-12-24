"""First-store provenance while an independent tone or voice route remains."""
import struct

from phoneemu.errors import Trap
from .audio_off_pending_tone import completed
from .audio_programming_cycle import _digest, _matches
from .variant import UNLOCKED_IMAGE_SHA256

KEY = 'pending_native_tone_source'
TAG = 'native-programming-with-pending-tone-v1'
VOICE_TAG = 'native-programming-with-standalone-voice-v1'


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 pending-tone programming: ' + detail)


def standalone_voice(stop):
    from .wt_call_stop_context import WIRED_TAG
    return _matches(stop.get('native_call_stop'), dict(tag=WIRED_TAG))


def retained_audio(stop):
    return stop.get('pending_native_tone_on') is not None or standalone_voice(stop)


def wired_replacement(stop):
    return standalone_voice(stop) and 'native_play_packet' in stop['native_call_stop']


def shutdown_count(serial, *, standalone, stop):
    # The original wired setup follows the first published shutdown and its
    # two register outputs. Retained VoiceOn leaves that ledger untouched.
    if standalone:
        if wired_replacement(stop):
            return stop['native_call_stop'].get('completed_analog_shutdowns', 3)
        return 1
    return serial - 3


def _source_record(stop, image, voice):
    if not voice:
        return stop.get('pending_native_tone_on') if completed(stop, image) else None
    receipt = stop.get('native_call_stop')
    request = stop.get('request')
    if (standalone_voice(stop) and _matches(stop, dict(captured_pending_vbi839=None))
            and type(stop.get('cycle_serial')) is int and stop['cycle_serial'] >= 4
            and type(request) is dict and request.get('native_call_stop_sha256') == _digest(receipt)
            and receipt.get('evidence_sha256') == _digest({k: v for k, v in receipt.items() if k != 'evidence_sha256'})):
        return receipt
    return None


def captured_prefix(owner):
    steps=(('read',0x080D8FDE,0x93C),('write',0x080D8FE6,0x13C),
        ('read',0x080D8FE8,0x13C),('write',0x080D8FF0,0x93C))
    _guard(type(owner._med_records)is list and len(owner._med_records)<=4,
        'native MED prefix has an invalid extent')
    for row,(direction,pc,value) in zip(owner._med_records,steps):
        expected=dict(direction=direction,address=0x80400024,width=2,value=value,pc=pc)
        _guard(type(row)is dict and set(row)==set(expected) and _matches(row,expected),
            'the captured native93C/13C configuration prefix changed')
    _guard(type(owner._queue_stores)is list and len(owner._queue_stores)<=3,
        'native enqueue prefix has an invalid extent')
    cursor=owner._native_am_cursor
    if owner._queue_stores:
        _guard(type(cursor)is int and owner._request is not None and len(owner._med_records)==4,
            'enqueue stores precede the owned first-FIR/MED request')
    stamp={'device_tick','kernel_clock','sherif_write_count'}
    for index,row in enumerate(owner._queue_stores):
        slot=0x45BAC+16+8*(cursor&7)
        address,value,pc=((slot,0x08184AF9,0x080D9F86),(slot+4,0x20040,0x080D9F88),
            (0x45BB4,cursor+1,0x080D9F8E))[index]
        expected=dict(address=address,width=4,value=value,pc=pc,frame_sp=0x27F6C)
        _guard(type(row)is dict and set(row)==set(expected)|stamp|{'frame_sha256'}
            and _matches(row,expected) and all(type(row.get(k))is int for k in stamp)
            and type(row.get('frame_sha256'))is str and len(row['frame_sha256'])==64,
            'the actual function/argument/producer store prefix changed')
    enqueue=owner._enqueue
    if enqueue is not None:
        expected=dict(source='continuously-observed-native-programming-enqueue',cycle_serial=owner.cycle_serial,
            callback=0x08184AF9,argument=0x20040,queue_function=owner._native_am_slot,
            queue_argument=owner._native_am_slot+4,producer_before=cursor,producer_after=cursor+1,
            consumer_before=cursor,commit_pc=0x080D9F90,request_sha256=_digest(owner._request),stores=owner._queue_stores)
        _guard(type(enqueue)is dict and set(enqueue)==set(expected)|stamp and _matches(enqueue,expected)
            and len(owner._queue_stores)==3 and all(type(enqueue.get(k))is int for k in stamp),
            'the real native enqueue commit lost its three owned stores')
    store,dequeue=owner._dequeue_store,owner._dequeue
    if store is not None:
        _guard(enqueue is not None,'a consumer store has no owned enqueue')
        expected=dict(address=0x45BB8,width=4,value=cursor+1,pc=0x080D977A,
            frame_sp=0x40005C3C,enqueue_sha256=_digest(enqueue))
        _guard(type(store)is dict and set(store)==set(expected)|stamp|{'frame_sha256'}
            and _matches(store,expected) and all(type(store.get(k))is int for k in stamp)
            and type(store.get('frame_sha256'))is str and len(store['frame_sha256'])==64,
            'the real native consumer store lost its owned enqueue')
    if dequeue is not None:
        _guard(store is not None,'a consumed callback has no observed consumer store')
        expected=dict(source='continuously-observed-native-programming-dequeue',cycle_serial=owner.cycle_serial,
            callback=0x08184AF9,argument=0x20040,producer=cursor+1,consumer_before=cursor,consumer_after=cursor+1,
            commit_pc=0x080D977C,enqueue_sha256=_digest(enqueue),store=store)
        _guard(type(dequeue)is dict and set(dequeue)==set(expected)|stamp and _matches(dequeue,expected)
            and all(type(dequeue.get(k))is int for k in stamp),
            'the real consumed callback commit lost its producer/store identity')


def source(owner, *, stop=None):
    if stop is None:
        from .virtual_wt_stop_cycle import live_stop_snapshot
        stop = live_stop_snapshot(owner._wt)
    if not retained_audio(stop):
        _guard(owner._request is None or KEY not in owner._request,
            'ordinary programming imported a pending-tone receipt')
        return None
    serial = owner.cycle_serial - 1
    voice = standalone_voice(stop)
    live_source = _source_record(stop, owner._fir._image, voice)
    from .wt_cycle_object import stop_byte as captured_stop_byte
    stop_byte = captured_stop_byte(stop)
    word = 0x13 if voice else 0xFF
    off, shutdown, analog = owner._off(), owner._shutdown(), owner._analog()
    common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
    _guard(live_source is not None
        and _matches(stop, common | dict(cycle_serial=serial, issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
        and _matches(stop.get('invalidating_stop_write'), dict(address=stop_byte, width=1, value=0, pc=0x080E8F50))
        and _matches(off, common | dict(cycle_serial=serial, issued=True, completed=True,
            known_mask=3, unknown_mask=0xFFFC, board_store_validated=True, global_store_observed=True,
            stop_request_sha256=_digest(stop['request']))),
        'native completed MIDI-off/tone/request and fresh open evidence changed')
    _guard(_matches(shutdown, common | dict(cycle_serial=serial, source_analog_history_sha256=None,
        known_mask=0, unknown_mask=0xFFFF, representative=None, stop_request_sha256=None,
        native_register_queue_sha256=None))
        and _matches(shutdown.get('nonzero_read'), dict(issued=False, completed=False, proof=None))
        and _matches(shutdown.get('low2_clear'), dict(issued=False, completed=False,
            board_store_validated=False, global_store_observed=False)),
        'the skipped analog shutdown cannot acquire fabricated read/clear history')
    _guard(_matches(analog, common | dict(authored_configuration_word=word, documented_rw_control_mask=0x1F))
        and _matches(analog.get('partial_control_word'), dict(representative=word & 0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        and _digest(analog) == stop['request'].get('parents', {}).get('analog'),
        'the retained source control or its eleven unknown upper bits changed')
    ledger, outputs = analog.get('captured_shutdown_cycle_low2'), analog.get('captured_keytone_cycle_outputs')
    earlier = shutdown_count(serial, standalone=voice, stop=stop)
    _guard(type(ledger) is list and len(ledger) == earlier
        and type(analog.get('mcu_shutdown_cycle_low2_clears')) is int
        and analog['mcu_shutdown_cycle_low2_clears'] == len(ledger)
        and all(_matches(row, dict(cycle_serial=n, address=0x80500208, width=2, value=0x1C,
            pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
            for n, row in enumerate(ledger, 3))
        and type(outputs) is list and len(outputs) == 2*earlier
        and type(analog.get('mcu_keytone_cycle_outputs')) is int
        and analog['mcu_keytone_cycle_outputs'] == len(outputs)
        and all(_matches(row, dict(address=0x80500208, width=2, value=0 if n%2 == 0 else 0xFF, pc=0x080D8EAA))
            and _matches(row.get('proof'), dict(cycle_serial=n//2+3)) for n, row in enumerate(outputs)),
        'all earlier analog shutdown and zero/FF histories must remain separate and unchanged')
    am = owner._native_am_before
    queue = owner._native_register_queue_before
    if owner._request is None:
        am, queue = owner._ordinary(0x45BAC, 80), owner._ordinary(0x45B7C, 40)
    _guard(type(am) is bytes and len(am) == 80 and type(queue) is bytes and len(queue) == 40,
        'actual first-FIR queue baseline is missing')
    cursor = stop.get('am_cursor_before')
    _guard(type(cursor) is int and struct.unpack_from('<4I', am) == (2, 0, cursor+1, cursor+1)
        and _matches(stop.get('native_shutdown_dequeue'), dict(cycle_serial=serial, cursor=cursor+1)),
        'the independently active tone or real consumed MIDI-off token changed')
    words = struct.unpack('<10I', queue)
    if voice:
        expected = list(struct.unpack('<10I', bytes.fromhex(live_source['register_queue_before_hex'])))
        slot = 2 + 2 * (expected[0] & 3)
        expected[slot:slot+2] = [0x80500208, 0x13]
        expected[0] += 1
        _guard(words == tuple(expected) and live_source['voice_analog_request_sha256']
            == _digest(analog.get('captured_voice_dac_route_request')),
            'the queued13 belongs to the unchanged standalone voice route')
    else:
        _guard(words[0] == words[1] and 0 < words[0] < 0xFFFFFFFF
            and all(words[2+2*n] == 0x80500208 and words[3+2*n] in (0, 0xFF) for n in range(4))
            and words[3+2*((words[1]-1)&3)] == 0xFF,
            'this new program requires the genuine drained analog queue ending in FF')
    proof = dict(tag=VOICE_TAG if voice else TAG, cycle_serial=owner.cycle_serial, stop_request_sha256=_digest(stop['request']),
        native_tone_sha256=_digest(live_source), completed_off_sha256=_digest(off),
        unissued_shutdown_sha256=_digest(shutdown), source_analog_history_sha256=_digest(analog),
        am_before_hex=am.hex(), register_queue_before_hex=queue.hex())
    if owner._request is not None:
        _guard(owner._request.get(KEY) == proof
            and all(type(owner._request[KEY].get(k)) is type(v) for k, v in proof.items()),
            'the first accepted FIR source receipt was dropped or changed')
    captured_prefix(owner)
    return proof


def validate(owner):
    """Validate the retained first-store seal without rereading its expired MED."""
    if owner._request is None:
        return
    baseline=owner._native_am_before
    branch=(type(baseline)is bytes and len(baseline)==80 and baseline[:2]==b'\x02\0')
    if not branch and KEY not in owner._request:
        return
    proof=owner._request.get(KEY);stop,off,shutdown=owner._wt(),owner._off(),owner._shutdown()
    voice = standalone_voice(stop)
    live_source = _source_record(stop, owner._fir._image, voice)
    keys={'tag','cycle_serial','stop_request_sha256','native_tone_sha256','completed_off_sha256',
        'unissued_shutdown_sha256','source_analog_history_sha256','am_before_hex','register_queue_before_hex'}
    _guard(branch and type(proof)is dict and set(proof)==keys
        and _matches(proof,dict(tag=VOICE_TAG if voice else TAG,cycle_serial=owner.cycle_serial))
        and live_source is not None
        and proof['stop_request_sha256']==_digest(stop.get('request'))
        and proof['native_tone_sha256']==_digest(live_source)
        and proof['completed_off_sha256']==_digest(off)
        and proof['unissued_shutdown_sha256']==_digest(shutdown)
        and proof['source_analog_history_sha256']==owner._source_analog_hash
        ==owner._request.get('source_analog_history_sha256')==stop.get('request',{}).get('parents',{}).get('analog')
        and proof['am_before_hex']==baseline.hex()
        and type(owner._native_register_queue_before)is bytes and len(owner._native_register_queue_before)==40
        and proof['register_queue_before_hex']==owner._native_register_queue_before.hex()
        and all(type(proof[k])is str and len(proof[k])==64 and all(c in '0123456789abcdef' for c in proof[k])
            for k in keys if k.endswith('_sha256')),
        'the retained actual first-FIR source seal is missing or changed')
    captured_prefix(owner)
    if owner._phase!='complete':source(owner)
