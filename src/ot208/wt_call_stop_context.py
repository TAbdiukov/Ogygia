"""Actual MED stops with an independently active native voice route.

This qualifies one fresh virtual WT convention, not HLE caller authorization.
The previous Wood packet has been freed; only its sealed history is retained.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .virtual_wt_stop_service import FRAME_SP,_digest
from .program_pending_tone import KEY, wired_replacement
from .audio_off_pending_tone import completed
from .voice_dac_route_requests import checked_analog_record
from .voice_dac_standalone import KEY as STANDALONE_VOICE
from .variant import UNLOCKED_IMAGE_SHA256

TAG='native-med-stop-string-after-voice-route-v1'
FIELD='native_call_stop'
WIRED_TAG='native-med-stop-with-standalone-voice-v1'
SP,ILM=0x27FEC,0x28078
WINDOWS=((0x081ED158,0x60),(0x081B5238,0x310),(0x0810BE30,0xD0),(0x081B5E24,0xA0))
LINEAGE_KEYS={'previous_stop_request_sha256','previous_start_request_sha256','previous_start_wait_sha256',
    'previous_start_reply_sha256','program_request_sha256','program_notification_sha256',
    'program_tone_source_sha256','voice_analog_request_sha256','original_ff_source_sha256'}


def guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 call-origin native WT stop: '+detail)


def matches(row,expected):
    return type(row)is dict and all(type(row.get(k))is type(v)and row[k]==v for k,v in expected.items())


def _sha(value):return type(value)is str and len(value)==64 and all(c in '0123456789abcdef'for c in value)


def _code(owner,live):
    hashes=[]
    for address,size in WINDOWS:
        raw=owner._image[address-0x08000000:address-0x08000000+size]
        guard(not live or owner._ordinary(address,size)==raw,'native MED dispatch/stop handler code changed')
        hashes.append(sha256(raw).hexdigest())
    return hashes


def _program_source(program):
    request=program.get('captured_native_request')if type(program)is dict else None
    return request.get(KEY)if type(request)is dict else None


def ready_for_followup(row,*,validate=False):
    """Read owned records cheaply; full source validation is explicit at saves."""
    p,t,s,o,a=(getattr(row,k)for k in('program','tone','stop','off','shutdown'))
    request=p._request
    seal=request.get(KEY)if type(request)is dict else None
    if seal is None:return False
    guard(type(seal)is dict and s._native_state2 is True and s._end_store is True
        and s._event==s._completed==s._stage==7 and s._vbi_stop is None
        and all(v is True for v in(o._issued,o._completed,o._board_store,o._global_store))
        and o._request_hash==_digest(s._request)
        and p.cycle_serial==row.serial+1 and p._phase=='complete'and p._notification is not None
        and t.cycle_serial==row.serial and all(type(v)is dict for v in
            (t._idle,t._request,t._accepted_request,t._request_commit,t._initial_poll,t._sleep_call,t._sleep_return,t._reply))
        and t._accepted_request==t._request and t._idle.get(KEY)==seal
        and seal.get('stop_request_sha256')==_digest(s._request)
        and t._reply.get('request_write_ordinal')==t._request.get('write_ordinal')
        and all(v is False for v in(a._issued,a._nonzero_done,a._low2_issued,a._low2_done,a._board_store,a._global_store))
        and getattr(o._stop,'__self__',None)is s and getattr(p._wt,'__self__',None)is s
        and getattr(t._wt,'__self__',None)is s and getattr(t._program,'__self__',None)is p,
        'the earlier retained-tone epoch did not actually complete its own stop/off/program/start')
    if validate:
        from .program_pending_tone import VOICE_TAG, _source_record
        stop=s.snapshot()
        source = _source_record(stop, s._image, seal.get('tag') == VOICE_TAG)
        guard(source is not None
            and seal.get('native_tone_sha256')==_digest(source)
            and seal.get('completed_off_sha256')==_digest(o.snapshot())
            and seal.get('unissued_shutdown_sha256')==_digest(a.snapshot()),
            'the retained native tone/off/unissued-shutdown source seal changed')
    return True


def _lineage(owner,*,fresh):
    program=owner._programming();seal=_program_source(program)
    stop,start=owner._previous_stops[-1](),owner._previous_starts[-1]()
    analog=owner._analog()
    common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
    guard(type(seal)is dict and all(matches(s,common)for s in(stop,start,program,analog))
        and matches(analog,dict(documented_rw_control_mask=0x1F))and completed(stop,owner._image)
        and matches(stop,dict(cycle_serial=owner.cycle_serial-1,native_state2_observed=True,
            issued_notifications=7,completed_native_tick_events=7,event_stage=7))
        and stop.get('captured_pending_vbi839')is None
        and seal.get('stop_request_sha256')==_digest(stop.get('request'))
        and seal.get('native_tone_sha256')==_digest(stop.get('pending_native_tone_on'))
        and matches(program,dict(cycle_serial=owner.cycle_serial,phase='complete',completed=True))
        and matches(start,dict(cycle_serial=owner.cycle_serial-1,issued_idle_inputs=1,issued_start_replies=1,
            issued_test_inputs=2,recorded_native_requests=1,initial_authored_polls=1))
        and start.get('idle_input',{}).get(KEY)==seal
        and start.get('accepted_native_store')==start.get('request')
        and all(type(start.get(k))is dict for k in('request','native_sleep_call','native_sleep_return','start_reply'))
        and start['start_reply'].get('request_write_ordinal')==start['request'].get('write_ordinal'),
        'the genuine prior Wood/tone/start lineage is missing')
    record=checked_analog_record(analog.get('captured_voice_dac_route_request'));p=record['proof']
    guard(type(analog.get('mcu_voice_dac_route_requests'))is int and analog['mcu_voice_dac_route_requests']==1
        and all(p.get(k)==value for k,value in(
            ('tone_request_sha256',_digest(start['request'])),
            ('native_sleep_call_sha256',_digest(start['native_sleep_call'])),
            ('program_request_sha256',_digest(program['captured_native_request'])),
            ('program_notification_sha256',_digest(program.get('captured_notification'))),
            ('program_source_sha256',_digest(seal)),('stop_request_sha256',_digest(stop['request'])),
            ('off_history_sha256',seal.get('completed_off_sha256')),
            ('shutdown_history_sha256',seal.get('unissued_shutdown_sha256'))))
        and p['source_analog_history_sha256']==seal.get('source_analog_history_sha256')
        and matches(analog.get('partial_control_word'),dict(known_mask=0x1F,unknown_mask=0xFFE0)),
        'the original native13 output lost its actual request/wait/program/stop source')
    if fresh:
        guard(matches(analog,dict(authored_configuration_word=0x13))
            and matches(analog.get('partial_control_word'),dict(representative=0x13)),
            'the fresh request does not retain the actual known low5 command13')
        before=deepcopy(analog)
        for key in('mcu_voice_dac_route_requests','captured_voice_dac_route_request'):before.pop(key)
        before.update(authored_configuration_word=0xFF,
            partial_control_word=dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
        guard(_digest(before)==p['source_analog_history_sha256'],
            'the original FF source cannot be rebased from changed authority data')
    return dict(previous_stop_request_sha256=_digest(stop['request']),
        previous_start_request_sha256=_digest(start['request']),
        previous_start_wait_sha256=_digest(start['native_sleep_call']),
        previous_start_reply_sha256=_digest(start['start_reply']),
        program_request_sha256=_digest(program['captured_native_request']),
        program_notification_sha256=_digest(program.get('captured_notification')),
        program_tone_source_sha256=_digest(seal),voice_analog_request_sha256=_digest(record),
        original_ff_source_sha256=p['source_analog_history_sha256'])


def proof(owner):
    return owner._pre.get(FIELD)if type(owner._pre)is dict else None


def _wired_queues(owner, origin, program, dequeue):
    a, q = origin['am_queue'], origin['register_queue']
    if owner.cycle_serial == 4:
        guard(a[:4] == (0x12, 0, 8, 8) and a[-2:] == (0x08184E05, 0)
            and matches(dequeue, dict(producer=7, consumer_after=7,
                callback=0x08184AF9, argument=0x20040, commit_pc=0x080D977C))
            and a[16:18] == (dequeue['callback'], dequeue['argument']),
            'the original consumed standalone VoiceOn and preceding MIDI slot changed')
        return a, q

    from .program_pending_tone import VOICE_TAG, _source_record
    previous = owner._previous_stops[-1]()
    source = _source_record(previous, owner._image, True)
    seal = _program_source(program)
    baseline = program.get('native_queue_baseline')
    guard(source is not None and type(seal) is dict and type(baseline) is dict
        and matches(seal, dict(tag=VOICE_TAG, cycle_serial=owner.cycle_serial))
        and seal['native_tone_sha256'] == _digest(source)
        and seal['stop_request_sha256'] == _digest(previous['request'])
        and matches(dequeue, dict(cycle_serial=owner.cycle_serial,
            callback=0x08184AF9, argument=0x20040, commit_pc=0x080D977C))
        and type(dequeue.get('consumer_after')) is int,
        'the subsequent stop lost its own continuously completed standalone-voice programming')
    a, q = baseline.get('am_words'), baseline.get('register_queue_words')
    guard(type(a) is list and len(a) == 20 and type(q) is list and len(q) == 10
        and all(type(word) is int and 0 <= word <= 0xFFFFFFFF for word in (*a, *q)),
        'the prior playback queue baselines are missing or malformed')
    a, q = a.copy(), q.copy()
    consumer = dequeue['consumer_after']
    guard(a[:4] == [2, 0, consumer - 1, consumer - 1]
        and q[0] == q[1] + 1 and q[2+2*(q[1]&3):4+2*(q[1]&3)] == [0x80500208, 0x13]
        and seal['am_before_hex'] == struct.pack('<20I', *a).hex()
        and seal['register_queue_before_hex'] == struct.pack('<10I', *q).hex(),
        'the prior playback lost its native queue baselines')
    index = 4 + 2 * ((consumer - 1) & 7)
    a[index:index+2] = [0x08184AF9, 0x20040]
    a[:4] = [0x12, 0, consumer, consumer]
    index = 2 + 2 * (q[0] & 3)
    q[index:index+2] = [0x80500208, 0x13]
    q[0] = q[1] = q[0] + 1
    return a, q


def _wired_packet(owner, *, live):
    if live:
        ilm = owner._ordinary(ILM, 16)
        local = int.from_bytes(ilm[8:12], 'little')
        guard(0 < local <= 0x100000-6 and not local & 3, 'invalid native stop packet allocation')
        para, frame = owner._ordinary(local, 6), owner._ordinary(SP, 0x90)
    else:
        retained = proof(owner).get('native_packet')
        guard(type(retained) is dict and set(retained) == {'ilm', 'parameter', 'frame'},
            'retained stop-by-string packet is missing')
        try:
            ilm, para, frame = (bytes.fromhex(retained[key]) for key in ('ilm', 'parameter', 'frame'))
        except (ValueError, TypeError) as exc:
            raise Trap('Unsupported OT208 wired stop packet encoding') from exc
    from .wt_cycle_object import _string_packet_shape
    guard(_string_packet_shape(ilm, para, frame),
        'the native wired stop-by-string packet or frame changed')
    return dict(ilm=ilm.hex(), parameter=para.hex(), frame=frame.hex())


def _wired_play_packet(owner, *, live, menu):
    """Check the MED play message that replaces an already playing editor tone."""
    if live:
        ilm = owner._ordinary(ILM, 16)
        local = int.from_bytes(ilm[8:12], 'little')
        guard(0 < local <= 0x100000-36 and not local & 3, 'invalid native play parameter allocation')
        para, frame = owner._ordinary(local, 36), owner._ordinary(FRAME_SP, 0x98)
    else:
        retained = proof(owner).get('native_play_packet')
        guard(type(retained) is dict and set(retained) == {'ilm', 'parameter', 'frame'},
            'retained play packet is missing')
        try:
            ilm, para, frame = (bytes.fromhex(retained[key]) for key in ('ilm', 'parameter', 'frame'))
        except (ValueError, TypeError) as exc:
            raise Trap('Unsupported OT208 wired play packet encoding') from exc
        local = int.from_bytes(ilm[8:12], 'little')
    if menu:
        from .wt_cycle_object import _replacement_shape
        guard(_replacement_shape(ilm, para, frame),
              'the native menu play packet or its dispatch frame changed')
        return dict(ilm=ilm.hex(), parameter=para.hex(), frame=frame.hex())
    guard(len(ilm) == 16 and len(para) == 36 and len(frame) == 0x98
        and ilm[:8] == bytes.fromhex('252441007a150100') and ilm[12:] == bytes(4)
        and 0 < local <= 0x100000-36 and not local & 3
        and para == struct.pack('<9I', 0x240001, 0xBD00, 0x082929AC, 0x84, 0x11, 0, 0, 0x7FF02, 0xFF2C0400)
        and frame[0x94:] == ilm[:4]
        and all(struct.unpack_from('<I', frame, offset)[0] == word for offset, word in
            ((0x10, ILM), (0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x54, local),
             (0x5C, ILM), (0x64, 0x081B6761), (0x7C, 0x081B54A7), (0x84, 0x081ED1B7), (0x8C, 0x081ED385))),
        'the native wired play packet or its dispatch frame changed')
    return dict(ilm=ilm.hex(), parameter=para.hex(), frame=frame.hex())


def _wired_play_queues(owner, source, program, dequeue):
    from .wt_cycle_object import descriptor

    player = descriptor(owner)
    a, q = source['am_queue'], source['register_queue']
    guard(type(player) is dict and owner.cycle_serial == 6
        and matches(program, dict(cycle_serial=6, phase='complete', completed=True))
        and matches(dequeue, dict(cycle_serial=6, producer=11, consumer_before=10, consumer_after=11,
            callback=0x08184AF9, argument=0x20040, commit_pc=0x080D977C))
        and a[:4] == (0x12, 0, 12, 12) and a[8:12] == (0x08184AF9, 0x20040, 0x08184E05, 0)
        and q[:2] == (14, 14) and q[4:6] == (0x80500208, 0x13)
        and type(source.get('device_tick')) is int and type(dequeue.get('device_tick')) is int
        and source['device_tick'] > dequeue['device_tick'],
        'the replacing play lost its independently completed VoiceOn or registered editor tone')
    return a, q


def _menu_play_queues(owner, source, program, dequeue, analog):
    """The menu's ordinary MIDI program, followed by one actual VoiceOn."""
    from .wt_cycle_object import descriptor, legacy_wood_program

    player = descriptor(owner)
    serial = owner.cycle_serial
    baseline = program.get('native_queue_baseline')
    guard((type(player) is dict or legacy_wood_program(owner) is not None)
        and type(baseline) is dict and matches(program, dict(cycle_serial=serial, phase='complete', completed=True))
        and matches(dequeue, dict(cycle_serial=serial, callback=0x08184AF9, argument=0x20040,
            commit_pc=0x080D977C)), 'menu replacement lost its completed native playback')
    cursor = baseline.get('am_cursor')
    am, queue = baseline.get('am_words'), baseline.get('register_queue_words')
    guard(type(cursor) is int and 0 <= cursor < 0xFFFFFFFE
        and matches(dequeue, dict(producer=cursor+1, consumer_before=cursor, consumer_after=cursor+1))
        and type(am) is list and len(am) == 20 and am[:4] == [0, 0, cursor, cursor]
        and type(queue) is list and len(queue) == 10 and 0 < queue[0] < 0xFFFFFFFE
        and queue[1] == queue[0]-1 and queue[2+2*(queue[1]&3):4+2*(queue[1]&3)] == [0x80500208, 0],
        'menu replacement lost its native AM and queued-zero baseline')
    start = owner._previous_starts[-1]()
    outputs = analog.get('captured_keytone_cycle_outputs')
    ff = outputs[-1] if type(outputs) is list and outputs else None
    ff_proof = ff.get('proof') if type(ff) is dict else None
    guard(matches(ff, dict(address=0x80500208,width=2,value=0xFF,pc=0x080D8EAA))
        and matches(ff_proof, dict(cycle_serial=serial-1,
            keytone_request_sha256=_digest(start.get('request'))))
        and type(dequeue.get('device_tick')) is int and type(ff_proof.get('device_tick')) is int
        and dequeue['device_tick'] < ff_proof['device_tick'] < source['device_tick'],
        'menu replacement must retain its actual prior start and FF before VoiceOn')
    am, queue = am.copy(), queue.copy()
    am[:4] = [0x12, 0, cursor+2, cursor+2]
    for index, words in ((cursor, [0x08184AF9,0x20040]), (cursor+1, [0x08184E05,0])):
        slot = 4 + 2*(index&7)
        am[slot:slot+2] = words
    producer = queue[0]
    queue[:2] = [producer+2, producer+2]
    for index, word in ((producer, 0xFF), (producer+1, 0x13)):
        slot = 2 + 2*(index&3)
        queue[slot:slot+2] = [0x80500208, word]
    return am, queue


def _wired_receipt(owner, am, queue, *, live, frame_sp):
    from .wt_early_sos_stop import early_followup
    if owner.cycle_serial == 4 and frame_sp == SP:
        early = early_followup(owner, 4, live=live)
        if early is not None:
            guard(early['am_before_hex'] == am.hex() and early['register_queue_before_hex'] == queue.hex(),
                  'the early SOS stop lost its actual queue baseline')
            return early
    analog = owner._analog()
    record = checked_analog_record(analog.get('captured_voice_dac_route_request'))
    source = record['proof']
    program = owner._programming()
    dequeue = program.get('captured_am_dequeue')
    ordinary_menu = _program_source(program) is None and owner.cycle_serial >= 7
    previous_menu_count = None
    if owner.cycle_serial > 4 and not ordinary_menu:
        previous = owner._previous_stops[-1]()
        if wired_replacement(previous):
            count = previous[FIELD].get('completed_analog_shutdowns')
            if count == 1 or owner.cycle_serial >= 8:
                previous_menu_count = count
    menu = ordinary_menu or type(previous_menu_count) is int
    play = frame_sp == FRAME_SP and (owner.cycle_serial in (4, 6) or menu) and (
        owner._ordinary(ILM+4, 2) == b'\x7A\x15' if live else 'native_play_packet' in proof(owner))
    original_play = play and owner.cycle_serial == 4
    packet = play_packet = None
    if play:
        play_packet = _wired_play_packet(owner, live=live, menu=menu or original_play)
        if original_play:
            a, q = _wired_queues(owner, source, program, dequeue)
        elif ordinary_menu:
            a, q = _menu_play_queues(owner, source, program, dequeue, analog)
            guard(tuple(a) == tuple(source['am_queue']) and tuple(q) == tuple(source['register_queue']),
                  'the owned VoiceOn receipt differs from the native replacement queues')
        elif menu:
            a, q = _wired_queues(owner, source, program, dequeue)
        else:
            a, q = _wired_play_queues(owner, source, program, dequeue)
    else:
        a, q = _wired_queues(owner, source, program, dequeue)
    drained = False
    if frame_sp == SP and not play:
        guard(owner.cycle_serial >= 6, 'no earlier standalone voice stop-by-string was established')
        packet = _wired_packet(owner, live=live)
        drained = wired_replacement(owner._previous_stops[-1]())
        if not drained:
            q = list(q)
            slot = 2 + 2 * (q[0] & 3)
            q[slot:slot+2] = [0x80500208, 0x13]
            q[0] += 1
    expected_queue = struct.pack('<10I', *q)
    if play and previous_menu_count == 1 and queue != expected_queue:
        # Another pass through the prompt can consume one more identical
        # 13 command while retaining the same VoiceOn and AM cursor.
        next_queue = list(q)
        slot = 2 + 2 * (q[0] & 3)
        next_queue[slot:slot+2] = [0x80500208, 0x13]
        next_queue[0] = next_queue[1] = (q[0]+1)&0xFFFFFFFF
        expected_queue = struct.pack('<10I', *next_queue)
    guard(STANDALONE_VOICE in source
        and matches(analog, dict(mcu_voice_dac_route_requests=1, documented_rw_control_mask=0x1F))
        and matches(analog.get('partial_control_word'), dict(known_mask=0x1F, unknown_mask=0xFFE0))
        and am == struct.pack('<20I', *a)
        and queue == expected_queue,
        'the drained native standalone-voice and playback queue changed')
    if live:
        guard(matches(analog, dict(authored_configuration_word=0x13))
            and matches(analog['partial_control_word'], dict(representative=0x13))
            and owner._ordinary(0x45B74, 8) == (bytes.fromhex('0001000000000000') if drained else bytes(8))
            and (packet is not None or play or owner._ordinary(0x127D8, 24) == struct.pack('<6I',
                0x240001, 0, 0x082929AC, 0x84, 0x11, 0)),
            'the fresh MIDI stop lacks its active VoiceOn and authored queued13')
    receipt = dict(tag=WIRED_TAG, frame_sp=frame_sp,
        voice_analog_request_sha256=_digest(record),
        playback_dequeue_sha256=_digest(dequeue),
        am_before_hex=am.hex(), register_queue_before_hex=queue.hex())
    if packet is not None:
        receipt['native_packet'] = packet
    if play_packet is not None:
        receipt['native_play_packet'] = play_packet
        if original_play or menu:
            count = 1 if original_play else owner.cycle_serial-3 if ordinary_menu else previous_menu_count
            guard(not live or analog.get('mcu_shutdown_cycle_low2_clears') == count,
                  'menu playback cannot spend another analog shutdown while retaining VoiceOn')
            receipt['completed_analog_shutdowns'] = count
    receipt['evidence_sha256'] = _digest(receipt)
    return receipt


def admission(owner,*,prospective=False):
    """Read live producer data only before the actual STRB/commit pair."""
    if owner._pre is not None and FIELD not in owner._pre and not prospective:return None
    frame_sp = owner._regs(13)
    if (frame_sp in (FRAME_SP, SP)
            and owner._ordinary(0x45BAC, 4) == b'\x12\0\0\0'):
        analog = owner._analog().get('captured_voice_dac_route_request')
        if type(analog) is dict and STANDALONE_VOICE in analog.get('proof', {}):
            return _wired_receipt(owner, owner._ordinary(0x45BAC, 80),
                owner._ordinary(0x45B7C, 40), live=True, frame_sp=frame_sp)
    if frame_sp!=SP or _program_source(owner._programming())is None:return None
    # The original shutdown branch and its receipt shape stay unchanged.
    if owner._ordinary(0x96A38,8)==bytes.fromhex('0000000000010000')and owner._ordinary(0x712C6,4)==bytes(4):return None
    lineage=_lineage(owner,fresh=True)
    packet=owner._ordinary(ILM,16);local=int.from_bytes(packet[8:12],'little')
    guard(packet[:6]==bytes.fromhex('252441007c15')and packet[12:16]==bytes(4)
        and type(local)is int and 0<local<local+6<=0x100000 and not local&3,
        'the registered MED caller lacks its actual native stop-by-string packet')
    para=owner._ordinary(local,6)
    guard(para[0]==1 and para[2:4]==b'\x06\0'and para[4]==0,
        'the owned six-byte native stop parameter has changed semantic fields')
    frame=owner._ordinary(SP,0x90)
    guard(all(struct.unpack_from('<I',frame,offset)[0]==value for offset,value in
        ((8,ILM),(0x24,0x081B5EA9),(0x4C,0x0810BEC9),(0x64,0x0810BE55),
         (0x7C,0x081ED1B7),(0x84,0x081ED385)))and frame[0x8C:0x90]==packet[:4],
        'the current MED stop handler/dispatcher frame differs from its owned packet')
    am,queue=owner._ordinary(0x45BAC,80),owner._ordinary(0x45B7C,40)
    a,q=struct.unpack('<20I',am),struct.unpack('<10I',queue)
    source=checked_analog_record(owner._analog()['captured_voice_dac_route_request'])['proof']
    expected=list(source['register_queue']);expected[2+2*(expected[0]&3):4+2*(expected[0]&3)]=[0x80500208,0x13]
    expected[0]=(expected[0]+1)&0xFFFFFFFF
    guard(am==struct.pack('<20I',*source['am_queue'])and a[0]==0x12 and a[2]==a[3]
        and q==tuple(expected)and owner._ordinary(0x45B74,8)==bytes(8),
        'the actual retained tone or next pending native13 queue changed')
    row=dict(tag=TAG,**lineage,packet_address=ILM,packet_hex=packet.hex(),local_parameter_address=local,
        local_parameter_hex=para.hex(),frame_sp=SP,native_frame_hex=frame.hex(),am_before_hex=am.hex(),
        register_queue_before_hex=queue.hex(),native_code_sha256=_code(owner,True))
    row['evidence_sha256']=_digest(row)
    return row


def seal(owner):
    row=admission(owner,prospective=True)
    if row is None:return
    if proof(owner)is None:owner._pre[FIELD]=row
    else:guard(proof(owner)==row,'actual pre/store/commit producer data changed')


def validate(owner):
    row=proof(owner)
    if row is None:
        guard(not(type(owner._pre)is dict and type(owner._am_before)is bytes
            and owner._am_before[:4]==struct.pack('<I',0x12)),
            'the retained-tone stop lost its actual call-origin admission')
        return
    if matches(row, dict(tag=WIRED_TAG)):
        registers = owner._pre.get('registers')
        from .wt_cycle_object import object_address
        guard(type(registers) is tuple and len(registers) == 16
            and registers[4] == object_address(owner) and registers[13] in (FRAME_SP, SP)
            and row == _wired_receipt(owner, owner._am_before, owner._register_queue_before,
                live=False, frame_sp=registers[13])
            and (owner._request is None or owner._request.get('native_call_stop_sha256') == _digest(row)),
            'the retained native MIDI stop lost its independent VoiceOn receipt')
        return
    keys=LINEAGE_KEYS|{'tag','packet_address','packet_hex','local_parameter_address','local_parameter_hex',
        'frame_sp','native_frame_hex','am_before_hex','register_queue_before_hex','native_code_sha256','evidence_sha256'}
    guard(type(row)is dict and set(row)==keys and matches(row,dict(tag=TAG,packet_address=ILM,frame_sp=SP))
        and all(_sha(row.get(k))for k in LINEAGE_KEYS)and row['native_code_sha256']==_code(owner,False)
        and all(row[k]==v for k,v in _lineage(owner,fresh=False).items())
        and type(owner._pre.get('registers'))is tuple and owner._pre['registers'][13]==SP
        and _sha(row.get('evidence_sha256'))and row['evidence_sha256']==_digest({k:v for k,v in row.items()if k!='evidence_sha256'})
        and (owner._request is None or owner._request.get('native_call_stop_sha256')==_digest(row)),
        'the retained native call-stop receipt lost its original source')
    for key,size in(('packet_hex',16),('local_parameter_hex',6),('native_frame_hex',0x90),
        ('am_before_hex',80),('register_queue_before_hex',40)):
        value=row.get(key)
        guard(type(value)is str and len(value)==size*2 and all(c in '0123456789abcdef'for c in value),
            'the retained call-stop bytes have changed type or extent')
    packet,para,frame=(bytes.fromhex(row[k])for k in('packet_hex','local_parameter_hex','native_frame_hex'))
    guard(packet[:6]==bytes.fromhex('252441007c15')and packet[12:16]==bytes(4)
        and type(row['local_parameter_address'])is int and 0<row['local_parameter_address']<0x100000-6
        and not row['local_parameter_address']&3
        and int.from_bytes(packet[8:12],'little')==row['local_parameter_address']
        and para[0]==1 and para[2:4]==b'\x06\0'and para[4]==0
        and all(struct.unpack_from('<I',frame,offset)[0]==value for offset,value in
            ((8,ILM),(0x24,0x081B5EA9),(0x4C,0x0810BEC9),(0x64,0x0810BE55),
             (0x7C,0x081ED1B7),(0x84,0x081ED385)))and frame[0x8C:0x90]==packet[:4]
        and type(owner._am_before)is bytes and owner._am_before.hex()==row['am_before_hex']
        and type(owner._register_queue_before)is bytes and owner._register_queue_before.hex()==row['register_queue_before_hex'],
        'the retained packet/frame/native queue no longer matches its original admission')
    source=checked_analog_record(owner._analog()['captured_voice_dac_route_request'])['proof']
    expected=list(source['register_queue']);expected[2+2*(expected[0]&3):4+2*(expected[0]&3)]=[0x80500208,0x13]
    expected[0]=(expected[0]+1)&0xFFFFFFFF
    guard(row['am_before_hex']==struct.pack('<20I',*source['am_queue']).hex()
        and row['register_queue_before_hex']==struct.pack('<10I',*expected).hex(),
        'the stored call-stop source differs from its actual retained tone/pending13 geometry')


def current(owner):
    if owner._pre is None:return admission(owner)
    row=proof(owner)
    if row is not None:validate(owner)
    return row


def previous_tone_stop(owner,stop):
    row=current(owner)
    if matches(row, dict(tag=WIRED_TAG)) and matches(stop.get(FIELD), dict(tag=WIRED_TAG)):
        request = stop.get('request')
        return (matches(stop, dict(native_state2_observed=True)) and type(request) is dict
            and request.get('native_call_stop_sha256') == _digest(stop[FIELD])
            and stop[FIELD]['voice_analog_request_sha256'] == row['voice_analog_request_sha256'])
    return row is not None and completed(stop,owner._image)and matches(stop,
        dict(cycle_serial=owner.cycle_serial-1,native_state2_observed=True))and row['previous_stop_request_sha256']==_digest(stop.get('request'))
