"""Seal the third native Wood request after the initial-cleanup second stop.

Only observed MCU request/packet/output provenance is recorded. No inputs,
status, callback execution, IRQ or ordinary-memory writes are supplied.
"""
from copy import deepcopy
from hashlib import sha256
import struct
from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .cold_first_tone_request import (FRAME,WORDS,COLD_WORDS,REQUEST_MASKS,
    _frame,_hashes,request_matches as legacy_request_matches)
from .dsp_upsample_fir_copy import SOURCE,DESTINATION,STORE_PC,WORD_COUNT,CALLER_RETURN
from .variant import UNLOCKED_IMAGE_SHA256
from .opaque_second_analog_audio_power_read import _source_history as _analog_history

TAG='initial-order-third-wood-med-request-v1'
# The third actual native local_para retains the same ABI, with identifier3.
EXPECTED=(*COLD_WORDS[:7],0x00030002,COLD_WORDS[8])
KEYS={'tag','handle_address','med_request_address','request_words','frame_sp','frame_words',
    'ilm_address','ilm_words','source_stop_request_sha256','native_open_write',
    'source_history_sha256','native_code_sha256','first_fir_store','entry_registers','evidence_sha256'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 third native tone request: '+detail)


def _sha(value):
    return type(value)is str and len(value)==64 and all(c in '0123456789abcdef'for c in value)


def _exact(actual,expected):
    return(type(actual)is dict and set(actual)==set(expected)
        and all(type(actual[k])is type(v)and actual[k]==v for k,v in expected.items()))


def _words(words):
    return(type(words)is list and len(words)==9 and all(type(v)is int and 0<=v<=0xFFFFFFFF
        and v&mask==expected&mask for v,mask,expected in zip(words,REQUEST_MASKS,EXPECTED)))


def initial_order(analog):
    return type(analog)is dict and 'captured_third_queued_ff'in analog


def handle_from_stop(wt):
    request=wt.get('request')if type(wt)is dict else None
    stop=request.get('address')if type(request)is dict else None
    _guard(type(stop)is int and 0<stop-1<stop-1+0x34<=0x100000 and not(stop-1)&3
        and request.get('source')=='continuously-observed-second-native-store'
        and all(type(request.get(k))is int and request[k]==v for k,v in
            dict(width=1,value=1,pc=0x080E90CE,frame_sp=0x27FE4).items()),
        'actual retained second-stop address/entry is missing')
    return stop-1


def request_matches(owner,address,proof):
    if proof is None:return legacy_request_matches(owner,address,None)
    return(_words(proof.get('request_words'))
        and owner._ordinary(address,36)==struct.pack('<9I',*proof['request_words']))


def validate(owner,proof,wt):
    handle=handle_from_stop(wt)
    request=proof.get('med_request_address')if type(proof)is dict else None
    ilm=proof.get('ilm_address')if type(proof)is dict else None
    entry=proof.get('entry_registers')if type(proof)is dict else None
    image=getattr(owner,'_image',None)
    if image is None:image=owner._copy._image
    value=int.from_bytes(image[SOURCE-0x08000000:SOURCE-0x08000000+2],'little')
    expected_regs={0:15,1:SOURCE+2,2:DESTINATION,3:value,4:64,5:2,13:FRAME,14:CALLER_RETURN,15:STORE_PC}
    _guard(type(proof)is dict and set(proof)==KEYS and proof.get('tag')==TAG
        and type(proof.get('handle_address'))is int and proof['handle_address']==handle
        and type(request)is int and not request&3 and 0<request<request+36<=0x100000 and request!=handle
        and type(ilm)is int and not ilm&3 and 0<ilm<ilm+16<=0x100000
        and type(proof.get('frame_sp'))is int and proof['frame_sp']==FRAME
        and _words(proof.get('request_words'))
        and type(proof.get('frame_words'))is list and proof['frame_words']==_frame(handle,request,ilm)
        and all(type(v)is int for v in proof['frame_words'])
        and type(proof.get('ilm_words'))is list and proof['ilm_words']==[0x00412425,0x0001157A,request,0]
        and all(type(v)is int for v in proof['ilm_words'])
        and _sha(proof.get('source_stop_request_sha256'))and proof['source_stop_request_sha256']==digest(wt['request'])
        and _exact(proof.get('native_open_write'),dict(address=handle+1,width=1,value=0,pc=0x080E8F50))
        and _sha(proof.get('source_history_sha256'))
        and type(proof.get('native_code_sha256'))is list and proof['native_code_sha256']==_hashes(owner,False)
        and _exact(proof.get('first_fir_store'),dict(address=DESTINATION,width=2,value=value,pc=STORE_PC,sp=FRAME))
        and type(entry)is list and len(entry)==16 and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in entry)
        and all(entry[k]==v for k,v in expected_regs.items()),
        'sealed third MED/ILM/ABI/first-store/source fields changed')
    _guard(_sha(proof.get('evidence_sha256'))
        and proof['evidence_sha256']==digest({k:v for k,v in proof.items()if k!='evidence_sha256'}),
        'the immutable third-request evidence digest changed')
    return request


def _source_history(owner):
    return digest((owner._first(),owner._second(),owner._analog(),owner._low2(),owner._wt(),owner._afe()))


def capture(owner,wt,*,address,width,value,pc,sp):
    _guard(initial_order(owner._analog())and owner._parents is None and not owner._copy._writes
        and type(sp)is int and sp==FRAME and owner._regs(13)==FRAME and owner._regs(15)==STORE_PC,
        'only the actual first third-FIR store may seal this fresh request')
    handle=handle_from_stop(wt);request=int.from_bytes(owner._ordinary(FRAME+0xA4,4),'little')
    ilm=int.from_bytes(owner._ordinary(FRAME+0xAC,4),'little')
    _guard(type(request)is int and not request&3 and 0<request<request+36<=0x100000,
        'saved MED request is outside bounded aligned ordinary memory')
    proof=dict(tag=TAG,handle_address=handle,med_request_address=request,
        request_words=list(struct.unpack('<9I',owner._ordinary(request,36))),frame_sp=FRAME,
        frame_words=_frame(handle,request,ilm),ilm_address=ilm,ilm_words=[0x00412425,0x0001157A,request,0],
        source_stop_request_sha256=digest(wt['request']),native_open_write=deepcopy(wt.get('invalidating_stop_write')),
        source_history_sha256=_source_history(owner),native_code_sha256=_hashes(owner,True),
        first_fir_store=dict(address=address,width=width,value=value,pc=pc,sp=sp),
        entry_registers=[owner._regs(n)for n in range(16)])
    proof['evidence_sha256']=digest(proof);validate(owner,proof,wt)
    _guard(owner._ordinary(0x6B624,4)==struct.pack('<I',handle)
        and owner._ordinary(FRAME+0x14,28)==struct.pack('<7I',*proof['frame_words'][:7])
        and owner._ordinary(FRAME+0x8C,20)==struct.pack('<5I',*proof['frame_words'][7:12])
        and owner._ordinary(FRAME+0xB4,4)==struct.pack('<I',0x081B67BB)
        and request_matches(owner,request,proof)
        and owner._ordinary(ilm,16)==struct.pack('<4I',*proof['ilm_words']),
        'actual registered player/suspended MED caller does not own this complete request')
    return deepcopy(proof)


def from_fir(owner,wt,fir):
    _guard(type(fir)is dict,'actual third FIR snapshot is missing')
    proof=fir.get('initial_followup_request')
    if proof is None:return 0x127D8,None
    request=validate(owner,proof,wt)
    _guard(fir.get('predecessor_history_sha256')==proof['source_history_sha256'],
        'third copy does not bind the captured complete source history')
    return request,proof


def _prefix(owner):
    image=owner._copy._image;source=image[SOURCE-0x08000000:SOURCE-0x08000000+32]
    writes=owner._copy._writes
    return(type(writes)is list and len(writes)<=WORD_COUNT and all(_exact(row,
        dict(index=n,address=DESTINATION+2*n,width=2,value=int.from_bytes(source[2*n:2*n+2],'little'),pc=STORE_PC))
        for n,row in enumerate(writes)))


def legacy_without_initial_followup(owner):
    if not _prefix(owner):return False
    if not owner._copy._writes:return owner._parents is None
    wt,second,analog=owner._wt(),owner._second(),owner._analog()
    return(_sha(owner._parents)and handle_from_stop(wt)==0x12748
        and type(second.get('pending_analog_ff_before_cleanup'))is dict
        and analog.get('mcu_pending_ff_restart_requests')==1
        and type(analog.get('mcu_pending_ff_restart_requests'))is int
        and not initial_order(analog))


def validate_retained(owner):
    proof=getattr(owner,'_initial_followup_request',None)
    if proof is None:
        _guard(legacy_without_initial_followup(owner),'issued initial-order third FIR cannot omit its captured descriptor')
        return
    validate(owner,proof,owner._wt())
    _guard(_prefix(owner)and bool(owner._copy._writes)
        and owner._parents==proof['source_history_sha256'],
        'descriptor has no actual source-derived first store or retained complete source digest')


def validate_cleanup(proof,analog,low2,wt,afe):
    """Fresh current source before its next queued zero is actually published."""
    def matches(actual,expected):
        return type(actual)is dict and all(k in actual and type(actual[k])is type(v)and actual[k]==v for k,v in expected.items())
    common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
    for state,expected in((analog,dict(mcu_power_requests=1,pending_analog_power_request=True,
            authored_configuration_word=28,documented_rw_control_mask=31,mcu_second_shutdown_low2_clears=1)),
        (low2,dict(issued=True,completed=True,board_store_validated=True,global_store_observed=True,
            address=0x80500208,read_pc=0x081842AC,store_pc=0x081842BC,clobber_gate=0x081842C4,
            known_mask=31,unknown_mask=0xFFE0,representative=28)),
        (wt,dict(recorded_native_stop_requests=1,issued_notifications=7,completed_native_tick_events=7,
            event_stage=7,native_state2_observed=True,next_deadline=None)),
        (afe,dict(mcu_start_requests=1,pending_engine_request=True,mcu_configuration_reads=1,
            mcu_configuration_reasserts=1,shared_operation_bus_word=1))):
        _guard(matches(state,dict(common,**expected)),'actual second-stop/initial-order cleanup source changed')
    partial=dict(address=0x80500208,width=2,value=28,pc=0x081842BC,source_known_value=31,known_mask=31,unknown_mask=0xFFE0)
    _guard(_exact(analog.get('captured_second_shutdown_low2_clear'),partial)
        and _exact(analog.get('partial_control_word'),dict(representative=28,known_mask=31,unknown_mask=0xFFE0)),
        'actual second partial publication or unknown upper11 changed')
    # Detached inverse of the one exact captured append, only to compare its
    # already sealed pre-publication source hash. The live owner is untouched.
    before=deepcopy(analog)
    del before['mcu_second_shutdown_low2_clears'];del before['captured_second_shutdown_low2_clear']
    before.update(authored_configuration_word=255,partial_control_word=dict(representative=31,known_mask=31,unknown_mask=0xFFE0))
    _analog_history(before,True)
    request=wt.get('request');handle=handle_from_stop(wt)
    _guard(type(request.get('parents'))is dict and request['parents'].get('analog')==digest(before)
        and _exact(wt.get('invalidating_stop_write'),proof['native_open_write'])
        and _exact(proof['native_open_write'],dict(address=handle+1,width=1,value=0,pc=0x080E8F50))
        and _exact(wt.get('captured_native_stop_clear'),dict(address=handle+1,width=1,value=0,pc=0x0813D390))
        and _exact(wt.get('captured_native_control3'),dict(address=0x5800041C,width=2,value=3,pc=0x080DCCA8))
        and _exact(wt.get('captured_pending_vbi839'),dict(address=0x80320004,width=2,value=0x839,pc=0x080D9844)),
        'fresh native open or preserved second-stop/analog source join changed')
    events=wt.get('virtual_inputs');tick=request.get('commit_device_tick')
    _guard(type(tick)is int and type(events)is list and len(events)==7,'actual second seven-event history is absent')
    for n,event in enumerate(events,1):
        _guard(type(event)is dict and set(event)=={'ordinal','logical_source','mailbox','notification','control','device_tick'}
            and matches(event,dict(ordinal=n,logical_source=31,mailbox=0x58000008,notification=19,control=0 if n==7 else 2))
            and type(event['device_tick'])is int and event['device_tick']>tick,
            'spent stop event values or chronology changed')
        tick=event['device_tick']
