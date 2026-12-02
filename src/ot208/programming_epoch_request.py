"""Owned MED packets for the evidenced original-order programming jobs.

Each previous programming snapshot is sealed by its actual stop request.
Only a live FIR/MED owner reads the new allocation. Later consumers use the
owned bytes and the retained request identities.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .cold_first_tone_request import FRAME, COLD_WORDS, REQUEST_MASKS, WINDOWS, _frame
from .dsp_upsample_fir_copy import SOURCE, DESTINATION, STORE_PC, CALLER_RETURN
from .program_pending_tone import wired_replacement
from .virtual_wt_stop_service import _digest
from . import programming_cycle_request as previous_request


KEY = 'initial_order_epoch_request'
TAG = 'native-initial-order-programming5-request-v1'
EXPECTED = (*COLD_WORDS[:7], 0x00000002, COLD_WORDS[8])
KEYS = {'tag', 'cycle_serial', 'handle_address', 'med_request_address', 'request_words',
    'frame_sp', 'frame_words', 'ilm_address', 'ilm_words', 'source_stop_request_sha256',
    'previous_programming_sha256', 'previous_program_request_sha256', 'native_open_write',
    'source_history_sha256', 'native_code_sha256', 'first_fir_store', 'entry_registers', 'evidence_sha256'}


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 original-order programming request: ' + detail)


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _matches(row, expected):
    return type(row) is dict and all(type(row.get(k)) is type(v) and row[k] == v for k, v in expected.items())


def _exact(row, expected):
    return _matches(row, expected) and set(row) == set(expected)


def _tag(serial):
    return f'native-initial-order-programming{serial}-request-v1'


def initial_order(owner):
    from .native_audio_programming_epoch import NativeAudioProgrammingEpoch
    if type(owner) is not NativeAudioProgrammingEpoch:
        return False
    stop = owner._wt()
    request = stop.get('request') if type(stop) is dict else None
    address = request.get('address') if type(request) is dict else None
    if request is None or type(address) is int and address == 0x12749:
        return False
    player(owner)
    return True


def player(owner):
    return _player(owner._wt(), owner.cycle_serial)


def _player(stop, serial):
    request = stop.get('request') if type(stop) is dict else None
    address = request.get('address') if type(request) is dict else None
    _guard(type(serial) is int and serial >= 5
        and _matches(request, dict(source='continuously-observed-native-stop-cycle', cycle_serial=serial - 1,
        width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
        and type(address) is int and 0 < address - 1 < address + 0x33 <= 0x100000 and not (address - 1) & 3,
        'the player lacks its actual preceding stop producer')
    return address - 1


def _previous(owner):
    rows = owner._previous()
    vbi = rows.get('vbi') if type(rows) is dict else None
    serial = owner.cycle_serial - 1
    old = vbi[-1] if type(vbi) in (tuple, list) and len(vbi) == serial else None
    request = old.get('captured_native_request') if type(old) is dict else None
    first_followup = serial == 4
    keys = previous_request.KEYS if first_followup else KEYS
    validate_words = previous_request._words if first_followup else _words
    proof_key = 'initial_followup_request' if first_followup else KEY
    prior_tag = previous_request.TAG if first_followup else _tag(serial)
    proof = request.get(proof_key) if type(request) is dict else None
    _guard(_matches(old, dict(cycle_serial=serial, phase='complete', completed=True, sequence_pending=False))
        and type(proof) is dict and set(proof) == keys
        and _matches(proof, dict(tag=prior_tag, cycle_serial=serial, handle_address=player(owner)))
        and validate_words(proof.get('request_words'))
        and _sha(proof.get('evidence_sha256'))
        and proof['evidence_sha256'] == _digest({k: v for k, v in proof.items() if k != 'evidence_sha256'})
        and proof.get('source_history_sha256') == request.get('predecessor_history_sha256')
        and proof.get('source_history_sha256') == old.get('predecessor_history_sha256'),
        'the previous programming owner lost its complete owned request')
    med = old.get('med')
    _guard(type(old.get('observed_absolute_writes')) is int and type(med) is dict
        and type(med.get('shared_configuration_word')) is int,
        'the previous programming snapshot lost its actual live derived fields')
    # The getter already returns detached snapshots. Only copy the two maps
    # whose derived fields need normalization for the historical hash.
    stop = owner._wt()
    tone = stop.get('pending_native_tone_on')
    admission = tone.get('admission') if isinstance(tone, dict) else None
    pending_tone = (_matches(admission, dict(configuration_word=0x93C))
        and stop['request'].get('pending_tone_on_admission_sha256') == _digest(admission))
    shared_configuration_at_stop = 0x93C if wired_replacement(stop) or pending_tone else 0x900
    view = dict(old, med=dict(med, shared_configuration_word=shared_configuration_at_stop))
    del view['observed_absolute_writes']
    parents = stop['request'].get('parents')
    _guard(type(parents) is dict and parents.get('programming') == _digest(view),
        'the actual preceding stop does not seal this programming history')
    return old, view


def _code(owner, live):
    result = []
    for address, size in WINDOWS:
        data = owner._fir._image[address - 0x08000000:address - 0x08000000 + size]
        _guard(len(data) == size and (not live or owner._ordinary(address, size) == data),
            'native MED allocation/parser/open code changed')
        result.append(sha256(data).hexdigest())
    if live:
        for address,size in ((0x0810B7E0,0x50),(0x081B6814,4),
                             (0x0810B710,0x24),(0x081B5238,0x30)):
            _guard(owner._ordinary(address,size)==owner._fir._image[address-0x08000000:address-0x08000000+size],
                'native identifier producer or MED context literal changed')
    return result


def _words(words):
    if type(words) is not list or len(words)!=9 or any(type(v) is not int or not 0<=v<=0xFFFFFFFF for v in words):
        return False
    # The U16 identifier is ordinary caller data, not a DSP operation selector.
    # It must match the actual native MED context during ownership below; its
    # complete bits remain owned in request_words and the evidence digest.
    expected=list(EXPECTED)
    expected[7]|=words[7]&0xFFFF0000
    return all(v&mask==wanted&mask for v,mask,wanted in zip(words,REQUEST_MASKS,expected))


def _request_words(words, stop):
    if not wired_replacement(stop):
        return _words(words)
    retained = stop['native_call_stop']['native_play_packet']
    return (type(words) is list and len(words) == 9
        and all(type(word) is int and 0 <= word <= 0xFFFFFFFF for word in words)
        and type(retained) is dict and struct.pack('<9I', *words).hex() == retained.get('parameter'))


def _play_ilm(words, packet):
    # 0810B726 writes the U16 message ID. The dispatch at 081B523A reads
    # that same halfword. Preserve the following two padding bytes verbatim.
    return (type(words) is list and len(words) == 4
        and all(type(word) is int and 0 <= word <= 0xFFFFFFFF for word in words)
        and words[0] == 0x00412425 and words[1] & 0xFFFF == 0x157A
        and words[2:] == [packet, 0])


def _live_identifier(owner, packet):
    image=owner._fir._image
    pointer=struct.unpack_from('<I',image,0x1B6814)[0]
    context=owner._u32(pointer)
    _guard(type(context) is int and not context&3 and 0<context<context+0x3A<=0x100000,
        'native MED context pointer is outside aligned ordinary RAM')
    identifier=struct.unpack('<H',owner._ordinary(context+0x18,2))[0]
    _guard(owner._ordinary(packet+0x1E,2)==struct.pack('<H',identifier)
        and owner._ordinary(context+4,1)==b'\x25'
        and owner._ordinary(context+0x17,1)==owner._ordinary(packet+0x1C,1)
        and owner._ordinary(context+0x38,2)==struct.pack('<H',owner._ordinary(packet+0x10,1)[0]),
        'owned packet identifier/format/style differs from the actual native MED context')
    return identifier


def validate_descriptor(image, stop, proof):
    """Validate owned ABI/image/request data without a producer or live RAM."""
    serial = proof.get('cycle_serial') if type(proof) is dict else None
    handle = _player(stop, serial)
    packet = proof.get('med_request_address') if type(proof) is dict else None
    ilm = proof.get('ilm_address') if type(proof) is dict else None
    value = int.from_bytes(image[SOURCE - 0x08000000:SOURCE - 0x08000000 + 2], 'little')
    entry = proof.get('entry_registers') if type(proof) is dict else None
    expected = {0: 15, 1: SOURCE + 2, 2: DESTINATION, 3: value, 4: 64, 5: 2,
        13: FRAME, 14: CALLER_RETURN, 15: STORE_PC}
    _guard(type(proof) is dict and set(proof) == KEYS
        and _matches(proof, dict(tag=_tag(serial), cycle_serial=serial, handle_address=handle, frame_sp=FRAME))
        and type(packet) is int and not packet & 3 and 0 < packet < packet + 36 <= 0x100000 and packet != handle
        and type(ilm) is int and not ilm & 3 and 0 < ilm < ilm + 16 <= 0x100000
        and _request_words(proof.get('request_words'), stop)
        and type(proof.get('frame_words')) is list and proof['frame_words'] == _frame(handle, packet, ilm)
        and all(type(v) is int for v in proof['frame_words'])
        and _play_ilm(proof.get('ilm_words'), packet)
        and proof.get('source_stop_request_sha256') == _digest(stop['request'])
        and type(stop['request'].get('parents')) is dict
        and _sha(proof.get('previous_programming_sha256'))
        and proof['previous_programming_sha256'] == stop['request']['parents'].get('programming')
        and _sha(proof.get('previous_program_request_sha256'))
        and _exact(proof.get('native_open_write'), dict(address=handle + 1, width=1, value=0, pc=0x080E8F50))
        and _sha(proof.get('source_history_sha256')) and proof.get('native_code_sha256')
            == [sha256(image[a-0x08000000:a-0x08000000+n]).hexdigest() for a,n in WINDOWS]
        and _exact(proof.get('first_fir_store'), dict(address=DESTINATION, width=2, value=value, pc=STORE_PC, sp=FRAME))
        and type(entry) is list and len(entry) == 16 and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
        and all(entry[n] == v for n, v in expected.items()),
        'owned fifth request ABI/frame/entry/native-store source changed')
    _guard(_sha(proof.get('evidence_sha256'))
        and proof['evidence_sha256'] == _digest({k: v for k, v in proof.items() if k != 'evidence_sha256'}),
        'owned complete fifth-request evidence digest changed')
    return packet


def validate(owner, proof):
    _guard(initial_order(owner), 'a different programming owner cannot import this request')
    _guard(_matches(proof, dict(cycle_serial=owner.cycle_serial)), 'descriptor belongs to a different request')
    packet = validate_descriptor(owner._fir._image, owner._wt(), proof)
    old, view = _previous(owner)
    _guard(proof['previous_programming_sha256'] == _digest(view)
        and proof['previous_program_request_sha256'] == _digest(old['captured_native_request']),
        'the fifth descriptor lost its actual previous programming owner')
    return packet


def live_player(owner):
    handle = player(owner)
    _guard(owner._u32(0x6B624) == handle and owner._ordinary(handle, 4) == b'\x03\0\x01\x64'
        and owner._ordinary(handle + 8, 0x20) == struct.pack('<8I',
            0, 0, 0x7FFFFFFF, 0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
        and owner._u32(0x1C54C + 8) == 0x082929EE
        and owner._ordinary(0x1C54C + 0x234, 64) == bytes(64),
        'actual registered Wood player, parser, callbacks or null channels changed')
    return handle


def from_request(owner):
    request = owner._request
    proof = request.get(KEY) if type(request) is dict else None
    if proof is None:
        _guard(not initial_order(owner) or request is None,
            'an issued original-order fifth request lost its owned packet')
        return 0x127D8, None
    packet = validate(owner, proof)
    _guard(proof['source_history_sha256'] == request.get('predecessor_history_sha256')
        and proof['source_history_sha256'] == owner._parents_hash,
        'the fifth descriptor is detached from its actual first-store source')
    return packet, proof


def live_context(owner):
    handle = player(owner)
    _previous(owner)
    if owner._request is None:
        packet, ilm = owner._u32(FRAME + 0xA4), owner._u32(FRAME + 0xAC)
        _guard(type(packet) is int and not packet & 3 and 0 < packet < packet + 36 <= 0x100000 and packet != handle
            and type(ilm) is int and not ilm & 3 and 0 < ilm < ilm + 16 <= 0x100000,
            'native MED packet/ILM ownership is outside bounded aligned RAM')
        valid = _request_words(list(struct.unpack('<9I', owner._ordinary(packet, 36))), owner._wt())
    else:
        packet, proof = from_request(owner)
        ilm = proof['ilm_address']
        valid = owner._ordinary(packet, 36) == struct.pack('<9I', *proof['request_words'])
    ilm_words = list(struct.unpack('<4I', owner._ordinary(ilm, 16)))
    words = _frame(handle, packet, ilm)
    _guard(valid and owner._ordinary(FRAME + 0x14, 28) == struct.pack('<7I', *words[:7])
        and owner._ordinary(FRAME + 0x8C, 20) == struct.pack('<5I', *words[7:12])
        and owner._u32(FRAME + 0xA4) == packet and owner._u32(FRAME + 0xAC) == ilm
        and owner._u32(FRAME + 0xB4) == 0x081B67BB
        and _play_ilm(ilm_words, packet)
        and (owner._request is None or ilm_words == proof['ilm_words']),
        'native MED no longer owns the full play request and saved caller')
    _live_identifier(owner, packet)
    return ilm_words, _code(owner, True)


def capture(owner, *, address, width, value, pc, sp, predecessor_history_sha256):
    _guard(initial_order(owner) and owner._request is None and not owner._fir._writes
        and owner._parents_hash is None and owner._regs(15) == STORE_PC and owner._regs(13) == FRAME,
        'only the actual first fifth-FIR store can seal this request')
    ilm_words, code_hashes = live_context(owner)
    packet, ilm = owner._u32(FRAME + 0xA4), owner._u32(FRAME + 0xAC)
    old, view = _previous(owner)
    serial = owner.cycle_serial
    proof = dict(tag=_tag(serial), cycle_serial=serial, handle_address=player(owner), med_request_address=packet,
        request_words=list(struct.unpack('<9I', owner._ordinary(packet, 36))), frame_sp=FRAME,
        frame_words=_frame(player(owner), packet, ilm), ilm_address=ilm, ilm_words=ilm_words,
        source_stop_request_sha256=_digest(owner._wt()['request']), previous_programming_sha256=_digest(view),
        previous_program_request_sha256=_digest(old['captured_native_request']),
        native_open_write=deepcopy(owner._wt().get('invalidating_stop_write')),
        source_history_sha256=predecessor_history_sha256, native_code_sha256=code_hashes,
        first_fir_store=dict(address=address, width=width, value=value, pc=pc, sp=sp),
        entry_registers=[owner._regs(n) for n in range(16)])
    proof['evidence_sha256'] = _digest(proof)
    validate(owner, proof)
    return proof


def validate_retained(owner):
    if owner._request is None:
        _guard(not owner._fir._writes and owner._parents_hash is None,
            'unissued programming imported first-store source or FIR history')
        return
    _, proof = from_request(owner)
    if proof is None:
        return
    _guard(_matches(owner._request, dict(source='continuously-observed-native-programming-store', cycle_serial=owner.cycle_serial,
        address=DESTINATION, width=2, value=int.from_bytes(owner._fir._source[:2], 'little'), pc=STORE_PC, frame_sp=FRAME))
        and type(owner._fir._writes) is list and 1 <= len(owner._fir._writes) <= 16
        and all(_exact(row, dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(owner._fir._source[2 * n:2 * n + 2], 'little'), pc=STORE_PC))
            for n, row in enumerate(owner._fir._writes))
        and (not owner._med_records or len(owner._fir._writes) == 16)
        and (not owner._operation._issued and owner._notification is None or len(owner._med_records) == 4)
        and (owner._notification is None or owner._operation._completed),
        'the owned fifth request lost its actual ordered FIR/MED/OP history')
    _guard(all(_sha(owner._request.get(k)) for k in ('frame_sha256','predecessor_history_sha256',
            'source_analog_history_sha256','third_stop_history_sha256'))
        and owner._request['source_analog_history_sha256']==owner._source_analog_hash
        and owner._request['third_stop_history_sha256']==owner._third_stop_hash
        and all(type(owner._request.get(k)) is int and owner._request[k]>=0 for k in
            ('device_tick','kernel_clock','sherif_write_count'))
        and owner._request['sherif_write_count']>0,
        'the owned fifth producer lost its original clock, cursor or source hashes')
    cursor,slot=owner._native_am_cursor,owner._native_am_slot
    stop = owner._wt()
    from .program_pending_tone import retained_audio, standalone_voice
    retained_voice = standalone_voice(stop)
    pending_tone = retained_audio(stop) and not retained_voice
    _guard(type(cursor) is int and 0<=cursor<0xFFFFFFFF and type(slot) is int
        and slot==0x45BAC+16+8*(cursor&7)
        and _matches(stop.get('native_shutdown_dequeue'),dict(cycle_serial=owner.cycle_serial-1,cursor=cursor))
        and type(owner._native_am_before) is bytes and len(owner._native_am_before)==80
        and owner._native_am_before[:16]==struct.pack('<4I',2 if retained_voice or pending_tone else 0,0,cursor,cursor)
        and type(owner._native_register_queue_before) is bytes and len(owner._native_register_queue_before)==40,
        'the fifth request lost its actual captured queue baseline or consumed stop token')
    queue=struct.unpack('<10I',owner._native_register_queue_before)
    allowed_outputs = (0, 0xFF, 0x13) if retained_voice else (0, 0xFF)
    _guard((queue[0]-queue[1])&0xFFFFFFFF==(0 if pending_tone else 1)
        and all(queue[2+2*n]==0x80500208 and queue[3+2*n] in allowed_outputs for n in range(4))
        and queue[3+2*((queue[0]-1)&3)]==(0x13 if retained_voice else 0xFF if pending_tone else 0),
        'the recorded producer baseline lost its actual queued analog output')
    if owner._enqueue is not None:
        _guard(owner._enqueue.get('request_sha256')==_digest(owner._request),
            'the real programming enqueue lost the complete owned request')
    if owner._dequeue is not None:
        _guard(owner._enqueue is not None and owner._dequeue.get('enqueue_sha256')==_digest(owner._enqueue),
            'the real programming dequeue lost its owned producer')
    if owner._notification is not None:
        p=owner._notification.get('proof')
        _guard(type(p) is dict and owner._enqueue is not None and owner._dequeue is not None
            and p.get('request_sha256')==_digest(owner._request)
            and p.get('enqueue_sha256')==_digest(owner._enqueue)
            and p.get('dequeue_sha256')==_digest(owner._dequeue),
            'the native838 publication lost its complete actual request/queue ownership')
