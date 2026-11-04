"""Ordinary active receive provenance after the real first Wood start reply.

This is not an HLE caller-authorization rule. The existing finite virtual RF
owner supplies its words; this proof records actual software/output history.
It never grants another tone reply or treats a freed MED buffer as still owned.
"""
from copy import deepcopy
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .receive_pending_audio_off import _fields,_int,_prefix
from .receive_pending_first_tone import SOURCE_KEYS,SOURCE_TAG,_typed_equal
from .receive_active_first_tone import validate_active_first_tone,_code,_queue_code,FLAGS,QUEUE
from .variant import UNLOCKED_IMAGE_SHA256

TAG='job2-first-wood-after-native-start-reply-v1'
KEYS={'tag','job_serial','logical_serial','first_serial','captured_device_tick','first_sp',
    'source','source_sha256','native_code_sha256','pre_reply_proof','pre_reply_latest','pre_reply_request_sha256'}
IMMUTABLE_TONE=('idle_input','request','initial_authored_poll','native_sleep_call')


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 first-tone replied receive provenance: '+detail)


def _med_prefix(row):
    return {k:v for k,v in row.items()if k not in('shared_configuration_word','shared_pending_operation_word')}


def _source(view,source,pre):
    validate_active_first_tone(view,pre)
    _guard(type(source)is dict and set(source)==SOURCE_KEYS|{'keytone_start','queued_zero','queued_ff'}
        and source.get('tag')==SOURCE_TAG
        and all(type(source.get(k))is dict for k in('stop','fir','med','operation','vbi','keytone_start')),
        'the real completed first program/request and queued output owners are required')
    old=pre['source']
    _guard(type(source['stop'].get('service'))is dict and type(source['stop'].get('pre'))is dict,
        'the original first-stop source must remain its actual captured record')
    _guard(_typed_equal(source['fir'],old['fir']) and _typed_equal(_med_prefix(source['med']),_med_prefix(old['med']))
        and _typed_equal(source['operation'],old['operation']) and _typed_equal(source['vbi'],old['vbi'])
        and _typed_equal(_prefix(source['stop']),_prefix(old['stop']))
        and source.get('pending_parent_validation')is None
        and _typed_equal(source.get('queued_zero'),old.get('queued_zero')),
        'a completed reply cannot replace its actual pre-reply program/stop/zero histories')
    tone=source['keytone_start'];prior=old['keytone_start']
    _guard(_fields(tone,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        issued_idle_inputs=1,issued_start_replies=1,issued_test_inputs=2,recorded_native_requests=1,
        initial_authored_polls=1,sequence_pending=False)) and tone.get('invalidating_native_write')is None
        and all(_typed_equal(tone.get(k),prior.get(k))for k in IMMUTABLE_TONE)
        and _typed_equal(source['stop'].get('authored_control'),[1,0xFFFF]),
        'the original0/2 budget and actual new request/poll/wait must remain intact')
    call,returned,reply=(tone.get(k)for k in('native_sleep_call','native_sleep_return','start_reply'))
    _guard(_fields(returned,dict(pc=0x0818813A))
        and _fields(reply,dict(address=0x5800041C,width=2,value=2,pc=0x08188112,iteration=1))
        and _int(returned.get('device_tick'),call['device_tick']+1,view.owner._clock())
        and _int(reply.get('device_tick'),returned['device_tick']+1,view.owner._clock())
        and _int(returned.get('kernel_clock'),0,0xFFFFFFFF)
        and type(reply.get('kernel_clock'))is int and reply['kernel_clock']==returned['kernel_clock']
        and 2<=(returned['kernel_clock']-call['kernel_clock'])&0xFFFFFFFF<0x80000000
        and returned.get('frame_sha256')==call['frame_sha256']==tone['request']['frame_sha256']
        and type(reply.get('request_write_ordinal'))is int
        and reply['request_write_ordinal']==tone['request']['write_ordinal'],
        'one real expired Sleep2 return and its original single reply are required')
    registers=returned.get('registers')
    _guard(type(registers)in(tuple,list) and len(registers)==15
        and all(type(n)is int and 0<=n<=0xFFFFFFFF for n in registers)
        and all(registers[n]==v for n,v in {4:0x2BD,5:0,6:0x08247F90,7:0,11:0x280A4,13:0x27FA4}.items()),
        'the actual return-register and saved-frame receipt changed')
    ff=source['queued_ff'];record=ff.get('captured_request')if type(ff)is dict else None
    _guard(_fields(ff,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        mcu_ff_requests=1,pending_power_request=True,representative=0x1F,known_mask=0x1F,
        unknown_mask=0xFFE0,authored_bus_word=0xFF,sequence_pending=False))
        and _fields(record,dict(address=0x80500208,width=2,value=0xFF,pc=0x080D8EAA))
        and type(record.get('proof'))is dict
        and record['proof'].get('keytone_request_sha256')==digest(tone['request'])
        and record['proof'].get('keytone_sleep_call_sha256')==digest(call)
        and record['proof'].get('second_zero_request_sha256')==digest(source['queued_zero']['captured_request']),
        'the actual thirdFF must retain its zero/request/Sleep-call identity and unknown upper11')


def capture_replied(view,source):
    owner=view.owner;previous=view._triplet
    _guard(type(previous)is dict and type(previous.get('active_audio_proof'))is dict,
        'the complete existing active receive history must precede the reply phase')
    active=previous['active_audio_proof'];old=active.get('first_tone_replied_proof')
    if old is None:
        pre=active.get('first_tone_proof');latest=owner._input_latest
        _guard(type(pre)is dict and 'normal_origin'in pre and view._stage==0 and (view._serial-1)%4==3
            and pre.get('logical_serial')==view._serial-1==pre.get('first_serial',0)+7
            and previous.get('audio_marker_omitted')is False
            and latest.get('job_logical_serial')==view._serial-1 and latest.get('stage')==2,
            'the first replied callback requires its actually completed pre-reply normal epoch')
        origin=dict(first_serial=view._serial,pre_reply_proof=deepcopy(pre),pre_reply_latest=deepcopy(latest),
            pre_reply_request_sha256=previous['request_sha256'])
    else:
        validate_replied(view,old)
        origin={k:deepcopy(old[k])for k in('first_serial','pre_reply_proof','pre_reply_latest','pre_reply_request_sha256')}
    _source(view,source,origin['pre_reply_proof'])
    descriptor=source['fir']['cold_first_tone_request'];handle=descriptor['handle_address']
    # The native MED dispatcher has released its ILM/localpara. The descriptor
    # remains evidence of the admitted source, not ownership of those bytes.
    parameter=int.from_bytes(view._ordinary(handle+0x1C,4),'little')
    player=source['stop']['pre']['registers'][5]
    _guard(_int(parameter,4,0x100000-12) and not parameter&3
        and view._ordinary(parameter,12)==struct.pack('<3I',descriptor['request_words'][2],descriptor['request_words'][3],1)
        and view._ordinary(handle+0x14,4)==struct.pack('<I',player)
        and view._ordinary(handle,4)==b'\x03\0\x01\x64'
        and view._ordinary(0x6B624,4)==struct.pack('<I',handle),
        'the still-playing native object and its current Wood asset changed')
    serial=view._serial;slot=(serial-1)%4;sp=0x40005C38 if slot==3 else 0x40005C1C
    _guard(type(owner.job_serial)is int and owner.job_serial==2 and _int(serial,origin['first_serial'],2739)
        and type(owner._input_words)is int and owner._input_words==3*(serial-1)+view._stage
        and len(owner._requests)==min(2740,4*((serial-1)//4+1+(slot==3)))
        and view._ordinary(0xBB544,12)==FLAGS and view._ordinary(0x45BAC,40)==struct.pack('<10I',*QUEUE)
        and view._ordinary(0x45B74,8)==bytes(8) and view._ordinary(0xBB4C0,1)==b'\x01'
        and view._ordinary(0x45B7C,32)==struct.pack('<8I',3,3,0x80500208,0xFF,0x80500208,0,0x80500208,0xFF)
        and view._regs(13)==sp-(0x14 if slot==3 and view._stage else 0),
        'actual active packet, consumed FF queue, ordered RF request or native frame changed')
    proof=dict(tag=TAG,job_serial=2,logical_serial=serial,first_sp=sp,captured_device_tick=owner._clock(),
        source=deepcopy(source),source_sha256=digest(source),native_code_sha256=(_code(view,True),_queue_code(view,True)),**origin)
    if view._stage:
        proof['captured_device_tick']=old['captured_device_tick']
        _guard(_typed_equal(proof,old),'one replied triplet changed its actually admitted source')
    validate_replied(view,proof)
    return proof


def validate_replied(view,proof):
    _guard(type(proof)is dict and set(proof)==KEYS and proof.get('tag')==TAG
        and type(proof.get('job_serial'))is int and proof['job_serial']==2
        and _int(proof.get('first_serial'),12,2736) and proof['first_serial']%4==0
        and _int(proof.get('logical_serial'),proof['first_serial'],2739)
        and _int(proof.get('captured_device_tick'),1,view.owner._clock())
        and type(proof.get('first_sp'))is int
        and proof['first_sp']==(0x40005C38 if proof['logical_serial']%4==0 else 0x40005C1C),
        'stored post-reply receive shape, age or logical identity changed')
    pre,latest=proof['pre_reply_proof'],proof['pre_reply_latest']
    _guard(type(pre)is dict and pre.get('logical_serial')==proof['first_serial']-1
        and pre.get('first_serial')==proof['first_serial']-8 and 'normal_origin'in pre
        and type(latest)is dict and latest.get('job_logical_serial')==pre['logical_serial']
        and latest.get('stage')==2 and latest.get('value')==0 and latest.get('coexisting_mcu_audio_state10')is True
        and latest.get('native_marker_omitted_in_transition')is False
        and _int(latest.get('device_tick'),pre['captured_device_tick'],proof['captured_device_tick']-1)
        and proof['pre_reply_request_sha256']==digest(view.owner._requests[pre['logical_serial']-1]),
        'the completed real pre-reply receive publication cannot be reconstructed')
    _source(view,proof['source'],pre)
    _guard(proof['source_sha256']==digest(proof['source'])
        and _typed_equal(proof['native_code_sha256'],(_code(view,False),_queue_code(view,False)))
        and proof['source']['keytone_start']['start_reply']['device_tick']<proof['captured_device_tick'],
        'stored reply/source/code provenance changed or predates the actual reply')
    callback=getattr(view.owner,'_audio_program',None)
    _guard(callable(callback),'actual first-tone output history binding is missing')
    current=callback();source=proof['source']
    _guard(type(current)is dict and _typed_equal(current.get('fir'),source['fir'])
        and _typed_equal(_med_prefix(current['med']),_med_prefix(source['med']))
        and _typed_equal(current.get('operation'),source['operation']) and _typed_equal(current.get('vbi'),source['vbi'])
        and _typed_equal(_prefix(current['stop']),_prefix(source['stop']))
        and _typed_equal(current.get('queued_zero'),source['queued_zero']) and _typed_equal(current.get('queued_ff'),source['queued_ff'])
        and all(_typed_equal(current['keytone_start'].get(k),source['keytone_start'].get(k))
            for k in(*IMMUTABLE_TONE,'native_sleep_return','start_reply')),
        'actual immutable program, FF and original reply history changed after capture')
