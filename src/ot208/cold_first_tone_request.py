"""Seal the actual first cold Wood MED request at its first native FIR store."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .wt_stop_object import LEGACY_OBJECT, followup_object

TAG='cold-first-wood-med-request-v1'
FRAME=0x27F94
FIXED_REQUEST, FIXED_ILM = 0x127D8, 0x28078
WORDS=(0x240001,0,0x082929AC,0x84,0x11,0)
COLD_WORDS=(*WORDS,0,0x20002,0x2C0401)
# The native36-byte local_para has U8/U16/U32 alignment padding. The
# producer0810B7E0 stores declared fields only; retain every padding byte in
# the receipt, but do not treat allocator residue as a field value.
REQUEST_MASKS=(0xFFFF00FF,0x000000FF,0xFFFFFFFF,0xFFFFFFFF,0x000000FF,
    0xFFFFFFFF,0xFFFFFFFF,0xFFFF00FF,0x00FFFFFF)
WINDOWS=((0x081B6280,0x60),(0x081B6304,0x88),(0x081B671C,0xA8),
    (0x08188068,0x30),(0x080E8F38,0x34),(0x0816CC50,0x40))
KEYS={'tag','handle_address','med_request_address','request_words','frame_sp',
    'frame_words','ilm_address','ilm_words','source_stop_request_sha256','native_code_sha256','evidence_sha256'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 cold first-tone request: '+detail)


def _hashes(owner,live):
    image=getattr(owner,'_image',None)
    if image is None:image=owner._copy._image
    hashes=[]
    for address,size in WINDOWS:
        code=image[address-0x08000000:address-0x08000000+size]
        _guard(len(code)==size and (not live or owner._ordinary(address,size)==code),
            'actual native MED allocation/parser/new-open caller code changed')
        hashes.append(sha256(code).hexdigest())
    return hashes


def _frame(handle,request,ilm):
    return [0x1C54C,3,0x0816CC6D,0x6B5F4,handle,0x0813D2F9,0x0813D36D,
        0x082929AC,2,0x84,0x11,0x081B62D3,request,ilm,0x081B67BB]


def _play_ilm(words, packet):
    # 0810B726 writes the U16 message ID. The dispatch at 081B523A reads
    # that same halfword. Preserve the following two padding bytes verbatim.
    return (type(words) is list and len(words) == 4
        and all(type(word) is int and 0 <= word <= 0xFFFFFFFF for word in words)
        and words[0] == 0x00412425 and words[1] & 0xFFFF == 0x157A
        and words[2:] == [packet, 0])


def _request_words_valid(words):
    return (type(words)is list and len(words)==len(COLD_WORDS)
        and all(type(word)is int and 0<=word<=0xFFFFFFFF
            and word&mask==expected&mask
            for word,mask,expected in zip(words,REQUEST_MASKS,COLD_WORDS)))


def request_matches(owner,address,proof):
    """Compare owned live data to its sealed bytes, leaving legacy24 unchanged."""
    if proof is None:
        return owner._ordinary(address,24)==struct.pack('<6I',*WORDS)
    words=proof.get('request_words')if type(proof)is dict else None
    return (_request_words_valid(words)
        and owner._ordinary(address,36)==struct.pack('<9I',*words))


def validate(owner,proof,wt):
    handle=followup_object(wt,live=False)
    if handle == LEGACY_OBJECT:
        if proof is None:
            return FIXED_REQUEST
        _guard(type(proof) is dict and proof.get('med_request_address') == FIXED_REQUEST
            and proof.get('ilm_address') == FIXED_ILM,
            'the fixed-allocation descriptor must retain its own packet and ILM')
    _guard(type(proof) is dict and set(proof)==KEYS and proof.get('tag')==TAG
        and type(proof.get('handle_address')) is int and proof['handle_address']==handle
        and type(proof.get('med_request_address')) is int
        and 0<proof['med_request_address']<proof['med_request_address']+36<=0x100000
        and not proof['med_request_address']&3 and proof['med_request_address']!=handle
        and type(proof.get('frame_sp')) is int and proof['frame_sp']==FRAME
        and _request_words_valid(proof.get('request_words'))
        and type(proof.get('ilm_address'))is int and not proof['ilm_address']&3
        and 0<proof['ilm_address']<proof['ilm_address']+16<=0x100000
        and _play_ilm(proof.get('ilm_words'),proof['med_request_address'])
        and proof.get('frame_words')==_frame(handle,proof['med_request_address'],proof['ilm_address'])
        and all(type(n)is int for n in proof['frame_words'])
        and proof.get('source_stop_request_sha256')==digest(wt['request'])
        and proof.get('native_code_sha256')==_hashes(owner,False),
        'the sealed first-stop/MED pointer, tuple, caller or code receipt changed')
    unsigned={k:v for k,v in proof.items()if k!='evidence_sha256'}
    _guard(proof.get('evidence_sha256')==digest(unsigned),'sealed native request evidence digest changed')
    return proof['med_request_address']


def capture(owner,wt):
    handle=followup_object(wt)
    request=int.from_bytes(owner._ordinary(FRAME+0xA4,4),'little')
    ilm=int.from_bytes(owner._ordinary(FRAME+0xAC,4),'little')
    fixed_allocation = handle == LEGACY_OBJECT
    if fixed_allocation and (request, ilm) != (FIXED_REQUEST, FIXED_ILM):
        return None
    _guard(owner._parents is None and not owner._copy._writes
        and owner._regs(13)==FRAME and owner._regs(15)==0x080D97C4,
        'only the actual first FIR store may seal a new cold descriptor')
    _guard(0<request<=0x100000-36 and not request&3 and 0<ilm<=0x100000-16 and not ilm&3,
        'the saved MED request or ILM is outside aligned ordinary memory')
    words = list(struct.unpack('<9I', owner._ordinary(request, 36)))
    ilm_words = list(struct.unpack('<4I', owner._ordinary(ilm, 16)))
    frame_words = _frame(handle, request, ilm)
    complete = (_request_words_valid(words) and _play_ilm(ilm_words, request)
        and owner._ordinary(FRAME+0x14,28) == struct.pack('<7I', *frame_words[:7])
        and owner._ordinary(FRAME+0x8C,20) == struct.pack('<5I', *frame_words[7:12])
        and owner._ordinary(FRAME+0xB4,4) == struct.pack('<I', 0x081B67BB))
    if fixed_allocation and not complete:
        # The older prefix remains usable by its original consumers. Only a
        # complete packet and frame can give the receive join a sealed source.
        return None
    _guard(complete, 'the actual suspended MED caller does not point to this complete Wood request')
    proof=dict(tag=TAG,handle_address=handle,med_request_address=request,request_words=words,
        frame_sp=FRAME,frame_words=frame_words,ilm_address=ilm,ilm_words=ilm_words,
        source_stop_request_sha256=digest(wt['request']),
        native_code_sha256=_hashes(owner,True))
    proof['evidence_sha256']=digest(proof)
    validate(owner,proof,wt)
    return deepcopy(proof)


def from_fir(owner,wt,fir):
    _guard(type(fir)is dict,'the original second FIR source is missing')
    followup_object(wt)
    proof=fir.get('cold_first_tone_request')
    return validate(owner,proof,wt)


def source_snapshot(machine):
    """Detached real output owners for subsequent read-only receive joins."""
    from .receive_pending_audio_off import source_snapshot as stopped_source
    names=('dsp_second_upsample_fir_copy','afe_med_configuration_cycle',
        'opaque_afe_audio_operation_reassert','vbi_second_audio_notification')
    owners=[getattr(machine,name,None)for name in names]
    if machine.virtual_wt_stop_service is None or any(owner is None for owner in owners):return None
    result=dict(tag='actual-first-tone-program-source-v1',stop=stopped_source(machine.virtual_wt_stop_service),
        pending_parent_validation=None,
        **{name:owner.snapshot()for name,owner in zip(('fir','med','operation','vbi'),owners)})
    if (result['fir'].get('mcu_copy_stores_complete') is True
            and result['med'].get('completed') is True and result['operation'].get('issued') is False
            and result['vbi'].get('mcu_notification_requests') == 0):
        # This is the live pending phase, before later analog/operation history
        # legitimately appends. Recompute the original private parent digests;
        # retaining an earlier receipt never runs these live checks retroactively.
        pending_ff=result['fir'].get('pending_analog_ff_before_cleanup') is not None
        fir_parent,_=owners[0]._metadata(pending_ff)
        med_parent,_=owners[1]._metadata(0,pending_ff)
        result['pending_parent_validation']=dict(fir_parent_sha256=fir_parent,med_parent_sha256=med_parent)
    if (result['operation'].get('completed') is True
            and result['vbi'].get('mcu_notification_requests') == 1):
        tone=machine.virtual_keytone_start
        if tone is not None:
            state=tone.snapshot()
            if state.get('request') is not None and state.get('invalidating_native_write') is None:
                if state.get('start_reply') is None:
                    # Pending input still requires current source ownership.
                    tone._predecessors(after_request=True)
                    tone._history(1)
            # A completed reply retains sealed receipts, not ownership of
            # later shared MED configuration or a new virtual input token.
            tone.validate_retained_reply()
            result['keytone_start']=state
            zero=getattr(machine,'analog_queued_zero_request',None)
            if zero is not None and zero.snapshot().get('mcu_zero_requests')==1:
                result['queued_zero']=zero.snapshot()
                ff=getattr(machine,'analog_third_queued_ff_request',None)
                result['queued_ff']=ff.snapshot()if ff is not None else None
    return result
