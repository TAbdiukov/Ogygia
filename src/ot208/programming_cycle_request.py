"""Owned initial-order request for the existing finite programming cycle4."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .cold_first_tone_request import FRAME, COLD_WORDS, REQUEST_MASKS, WINDOWS, _frame, _play_ilm
from .dsp_upsample_fir_copy import SOURCE, DESTINATION, STORE_PC, CALLER_RETURN


TAG = 'initial-order-audio-programming4-request-v1'
EXPECTED = (*COLD_WORDS[:7], 0x00040002, COLD_WORDS[8])
KEYS = {'tag','cycle_serial','handle_address','med_request_address','request_words','frame_sp',
    'frame_words','ilm_address','ilm_words','source_stop_request_sha256','native_open_write',
    'source_history_sha256','native_code_sha256','first_fir_store','entry_registers','evidence_sha256'}


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 programming4 owned request: ' + detail)


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _exact(row, expected):
    return type(row) is dict and set(row) == set(expected) and all(
        type(row[k]) is type(v) and row[k] == v for k,v in expected.items())


def _words(words):
    return type(words) is list and len(words) == 9 and all(type(v) is int and 0 <= v <= 0xFFFFFFFF
        and v & mask == expected & mask for v,mask,expected in zip(words,REQUEST_MASKS,EXPECTED))


def _initial_fir(owner, previous):
    # Later general epochs have their own descriptors and ancestry. A retained
    # third-FIR receipt must never impose cycle4's packet on those owners.
    from .audio_programming_cycle import NativeAudioProgrammingCycle
    if type(owner) is not NativeAudioProgrammingCycle:
        return None
    if previous is None:
        previous = owner._previous()
    fir = previous.get('fir') if type(previous) is dict else None
    if (type(fir) in (tuple, list) and len(fir) == 3 and type(fir[2]) is dict
            and fir[2].get('initial_followup_request') is not None):
        return fir[2]


def initial_order(owner, *, previous=None):
    return _initial_fir(owner, previous) is not None


def handle(owner, *, previous=None, wt=None):
    if wt is None:
        wt = owner._wt()
    request = wt.get('request') if type(wt) is dict else None
    address = request.get('address') if type(request) is dict else None
    _guard(type(address) is int and 0 < address-1 < address-1+0x34 <= 0x100000 and not (address-1)&3
        and all(type(request.get(k)) is type(v) and request[k] == v for k,v in
            dict(source='continuously-observed-third-native-store',width=1,value=1,pc=0x080E90CE,frame_sp=0x27FE4).items()),
        'the actual retained third-stop player is absent or malformed')
    prior_fir = _initial_fir(owner, previous)
    if prior_fir is not None:
        ancestor=prior_fir['initial_followup_request']
        _guard(type(ancestor) is dict and type(ancestor.get('handle_address')) is int
            and ancestor['handle_address']==address-1 and _sha(ancestor.get('evidence_sha256'))
            and ancestor['evidence_sha256']==digest({k:v for k,v in ancestor.items() if k!='evidence_sha256'})
            and _sha(ancestor.get('source_history_sha256'))
            and prior_fir.get('predecessor_history_sha256')==ancestor['source_history_sha256'],
            'current player differs from the retained actual third-programming ancestry')
    return address-1


def _hashes(owner, live):
    result=[]
    for address,size in WINDOWS:
        code=owner._fir._image[address-0x08000000:address-0x08000000+size]
        _guard(len(code)==size and (not live or owner._ordinary(address,size)==code),
            'actual MED request/parser/new-open code changed')
        result.append(sha256(code).hexdigest())
    return result


def validate_descriptor(image, stop, proof):
    """Validate owned bytes without a live MED allocation or producer object."""
    source=stop.get('request') if type(stop) is dict else None
    address=source.get('address') if type(source) is dict else None
    _guard(type(address) is int and 0<address-1<address-1+0x34<=0x100000 and not (address-1)&3
        and all(type(source.get(k)) is type(v) and source[k]==v for k,v in dict(
            source='continuously-observed-third-native-store',width=1,value=1,pc=0x080E90CE,frame_sp=0x27FE4).items()),
        'owned descriptor has no actual retained third-stop player')
    player=address-1
    request=proof.get('med_request_address') if type(proof) is dict else None
    ilm=proof.get('ilm_address') if type(proof) is dict else None
    entry=proof.get('entry_registers') if type(proof) is dict else None
    value=int.from_bytes(image[SOURCE-0x08000000:SOURCE-0x08000000+2],'little')
    expected={0:15,1:SOURCE+2,2:DESTINATION,3:value,4:64,5:2,13:FRAME,14:CALLER_RETURN,15:STORE_PC}
    _guard(type(proof) is dict and set(proof)==KEYS and proof.get('tag')==TAG
        and type(proof.get('cycle_serial')) is int and proof['cycle_serial']==4
        and type(proof.get('handle_address')) is int and proof['handle_address']==player
        and type(request) is int and not request&3 and 0<request<request+36<=0x100000 and request!=player
        and type(ilm) is int and not ilm&3 and 0<ilm<ilm+16<=0x100000
        and type(proof.get('frame_sp')) is int and proof['frame_sp']==FRAME and _words(proof.get('request_words'))
        and type(proof.get('frame_words')) is list and proof['frame_words']==_frame(player,request,ilm)
        and all(type(v) is int for v in proof['frame_words'])
        and _play_ilm(proof.get('ilm_words'), request)
        and _sha(proof.get('source_stop_request_sha256'))
        and proof['source_stop_request_sha256']==digest(source)
        and _exact(proof.get('native_open_write'),dict(address=player+1,width=1,value=0,pc=0x080E8F50))
        and _sha(proof.get('source_history_sha256')) and type(proof.get('native_code_sha256')) is list
        and proof['native_code_sha256']==[sha256(image[a-0x08000000:a-0x08000000+n]).hexdigest() for a,n in WINDOWS]
        and _exact(proof.get('first_fir_store'),dict(address=DESTINATION,width=2,value=value,pc=STORE_PC,sp=FRAME))
        and type(entry) is list and len(entry)==16 and all(type(v) is int and 0<=v<=0xFFFFFFFF for v in entry)
        and all(entry[k]==v for k,v in expected.items()),
        'owned fourth request ABI/entry/frame/source/code changed')
    _guard(_sha(proof.get('evidence_sha256'))
        and proof['evidence_sha256']==digest({k:v for k,v in proof.items() if k!='evidence_sha256'}),
        'owned fourth-request evidence digest changed')
    return request


def validate(owner, proof):
    player=handle(owner)
    request=validate_descriptor(owner._fir._image,owner._wt(),proof)
    _guard(proof['handle_address']==player,'owned descriptor differs from the producer ancestry')
    return request


def request_matches(owner, address, proof):
    return (_words(proof.get('request_words')) and owner._ordinary(address,36)==struct.pack('<9I',*proof['request_words']))


def live_med_context(owner):
    """Inspect the actual owned MED lifetime, without publishing a receipt."""
    player=handle(owner)
    proof = None
    if owner._request is None:
        request,ilm=owner._u32(FRAME+0xA4),owner._u32(FRAME+0xAC)
        _guard(type(request) is int and not request&3 and 0<request<request+36<=0x100000 and request!=player
            and type(ilm) is int and not ilm&3 and 0<ilm<ilm+16<=0x100000,
            'live MED request/ILM pointers are not bounded aligned owned data')
        valid=_words(list(struct.unpack('<9I',owner._ordinary(request,36))))
    else:
        request,proof=from_request(owner)
        ilm=proof['ilm_address'];valid=request_matches(owner,request,proof)
    words=_frame(player,request,ilm)
    ilm_words = list(struct.unpack('<4I', owner._ordinary(ilm, 16)))
    _guard(valid and owner._ordinary(FRAME+0x14,28)==struct.pack('<7I',*words[:7])
        and owner._ordinary(FRAME+0x8C,20)==struct.pack('<5I',*words[7:12])
        and owner._u32(FRAME+0xA4)==request and owner._u32(FRAME+0xAC)==ilm
        and owner._u32(FRAME+0xB4)==0x081B67BB
        and _play_ilm(ilm_words, request)
        and (proof is None or ilm_words == proof['ilm_words']),
        'live MED no longer owns the actual complete cycle4 packet/ILM')


def capture(owner, *, address,width,value,pc,sp,predecessor_history_sha256):
    _guard(initial_order(owner) and owner._request is None and owner._parents_hash is None and not owner._fir._writes
        and type(sp) is int and sp==FRAME and owner._regs(13)==FRAME and owner._regs(15)==STORE_PC,
        'only the actual first cycle4 FIR store can seal its original-order request')
    player=handle(owner);request=owner._u32(FRAME+0xA4);ilm=owner._u32(FRAME+0xAC)
    _guard(type(request) is int and not request&3 and 0<request<request+36<=0x100000
        and type(ilm) is int and not ilm&3 and 0<ilm<ilm+16<=0x100000,
        'actual saved local_para or ILM is outside aligned ordinary RAM')
    proof=dict(tag=TAG,cycle_serial=4,handle_address=player,med_request_address=request,
        request_words=list(struct.unpack('<9I',owner._ordinary(request,36))),frame_sp=FRAME,
        frame_words=_frame(player,request,ilm),ilm_address=ilm,
        ilm_words=list(struct.unpack('<4I', owner._ordinary(ilm, 16))),
        source_stop_request_sha256=digest(owner._wt()['request']),native_open_write=deepcopy(owner._wt().get('invalidating_stop_write')),
        source_history_sha256=predecessor_history_sha256,native_code_sha256=_hashes(owner,True),
        first_fir_store=dict(address=address,width=width,value=value,pc=pc,sp=sp),
        entry_registers=[owner._regs(n) for n in range(16)])
    proof['evidence_sha256']=digest(proof);validate(owner,proof)
    _guard(owner._ordinary(0x6B624,4)==struct.pack('<I',player)
        and owner._ordinary(FRAME+0x14,28)==struct.pack('<7I',*proof['frame_words'][:7])
        and owner._ordinary(FRAME+0x8C,20)==struct.pack('<5I',*proof['frame_words'][7:12])
        and owner._ordinary(FRAME+0xB4,4)==struct.pack('<I',0x081B67BB)
        and owner._ordinary(ilm,16)==struct.pack('<4I',*proof['ilm_words']) and request_matches(owner,request,proof),
        'actual MED frame/ILM does not own the complete fourth packet')
    return deepcopy(proof)


def from_request(owner):
    request=owner._request
    proof=request.get('initial_followup_request') if type(request) is dict else None
    if proof is None:
        _guard(not initial_order(owner) or request is None,
            'issued original-order cycle4 lost its owned packet proof')
        return 0x127D8,None
    _guard(initial_order(owner),'a different programming owner cannot adopt cycle4 original-order proof')
    address=validate(owner,proof)
    _guard(proof['source_history_sha256']==request.get('predecessor_history_sha256'),
        'fourth producer no longer binds its captured complete source')
    return address,proof


def legacy_without_initial_followup(owner):
    if owner._request is None:
        return not owner._fir._writes and owner._parents_hash is None
    return not initial_order(owner) and 'initial_followup_request' not in owner._request


def validate_retained(owner):
    if owner._request is None:
        _guard(not owner._fir._writes,'FIR output lacks its captured fourth native request')
        return
    _,proof=from_request(owner)
    if proof is None:
        return
    request=owner._request
    value=int.from_bytes(owner._fir._source[:2],'little')
    expected=dict(source='continuously-observed-fourth-first-FIR-store',cycle_serial=4,
        address=DESTINATION,width=2,value=value,pc=STORE_PC,frame_sp=FRAME)
    _guard(all(type(request.get(k)) is type(v) and request[k]==v for k,v in expected.items())
        and all(_sha(request.get(k)) for k in ('frame_sha256','predecessor_history_sha256',
            'source_analog_history_sha256','third_stop_history_sha256'))
        and all(type(request.get(k)) is int and request[k]>=0 for k in
            ('device_tick','kernel_clock','sherif_write_count')) and request['sherif_write_count']>0
        and owner._parents_hash==request['predecessor_history_sha256']
        and owner._source_analog_hash==request['source_analog_history_sha256']
        and owner._third_stop_hash==request['third_stop_history_sha256'],
        'owned cycle4 descriptor lost its actual producer fields and sealed source hashes')
    writes=owner._fir._writes
    _guard(type(writes) is list and 1<=len(writes)<=16 and all(_exact(row,
        dict(index=n,address=DESTINATION+2*n,width=2,
            value=int.from_bytes(owner._fir._source[2*n:2*n+2],'little'),pc=STORE_PC))
        for n,row in enumerate(writes))
        and (not owner._med_records or len(writes)==16)
        and (not owner._operation._issued and owner._notification is None or len(owner._med_records)==4)
        and (owner._notification is None or owner._operation._completed is True),
        'owned cycle4 output history is truncated, changed or out of order')
