"""Read-only join of the real pending Wood packet to its native state10.

The existing receive policy owns its finite words, epochs, gains and FIFO.
This receipt supplies no audio response, engine status or timing event.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .receive_pending_audio_off import _fields, _int, _prefix
from .receive_pending_first_tone import (TAG as PENDING_TAG, SOURCE_KEYS,
    SOURCE_TAG, _typed_equal, _retained_sources, validate_pending_first_tone)
from .cold_first_tone_request import validate as validate_descriptor
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_keytone_start import CODE_WINDOWS
from .virtual_receive_job_underflow import AUDIO_ACTIVE_CODE_WINDOWS, AUDIO_ACTIVE_COPIES
from .analog_audio_power_request import CODE_WINDOWS as QUEUE_WINDOWS

TAG='job2-active-first-wood-tone-v1'
FLAGS=struct.pack('<HHII',0,0x1002,5000,256)
QUEUE=(0x10,0,3,3,0x08184AF9,0x20040,0x080D97F5,0,0x08184AF9,0x20040)
KEYS={'tag','job_serial','logical_serial','first_serial','captured_device_tick','first_sp',
    'source','source_sha256','pending_triplet','pending_latest','native_code_sha256'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 active first-tone receive join: '+detail)


def _code(view,live):
    hashes=[]
    for target,source,size in [*((a,a,n)for a,n in AUDIO_ACTIVE_CODE_WINDOWS),
            *AUDIO_ACTIVE_COPIES,*((a,a,n)for a,n in CODE_WINDOWS)]:
        data=view._image[source-0x08000000:source-0x08000000+size]
        _guard(len(data)==size and (not live or view._ordinary(target,size)==data),
            'native START return, flag, copied callback or first-wait code changed')
        hashes.append(sha256(data).hexdigest())
    return hashes


def _queue_code(view,live):
    hashes=[]
    for address,size in (*QUEUE_WINDOWS,(0x081840B6,0x132)):
        data=view._image[address-0x08000000:address-0x08000000+size]
        _guard(len(data)==size and (not live or view._ordinary(address,size)==data),
            'the native zero dequeue/flag-clear or queued FF producer code changed')
        hashes.append(sha256(data).hexdigest())
    return hashes


def _queued_zero(source):
    zero,ff=source.get('queued_zero'),source.get('queued_ff')
    _guard(_fields(zero,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        mcu_zero_requests=1,pending_power_request=True,representative=0,known_mask=0x1F,
        unknown_mask=0xFFE0,sequence_pending=False))
        and _fields(ff,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            mcu_ff_requests=0,pending_power_request=False,sequence_pending=False))
        and ff.get('captured_request')is None,
        'only the actual zero output and still-unissued third FF permit the pending3/2 queue')
    record=zero.get('captured_request');tone=source['keytone_start']
    _guard(_fields(record,dict(address=0x80500208,width=2,value=0,pc=0x080D8EAA))
        and type(record.get('proof'))is dict
        and record['proof'].get('keytone_request_sha256')==digest(tone['request'])
        and record['proof'].get('keytone_sleep_call_sha256')==digest(tone['native_sleep_call'])
        and type(record['proof'].get('keytone_request_write_ordinal'))is int
        and record['proof']['keytone_request_write_ordinal']==tone['request']['write_ordinal'],
        'the captured zero belongs to another request or actual first Sleep2 call')


def _tone(source):
    tone=source.get('keytone_start')
    _guard(_fields(tone,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        issued_idle_inputs=1,issued_start_replies=0,issued_test_inputs=1,
        recorded_native_requests=1,initial_authored_polls=1,sequence_pending=False))
        and tone.get('native_sleep_return') is None and tone.get('start_reply') is None
        and tone.get('invalidating_native_write') is None,
        'the new real request/poll/Sleep2 call must precede any return or reply')
    idle,request,poll,call=(tone.get(k)for k in('idle_input','request','initial_authored_poll','native_sleep_call'))
    _guard(_fields(idle,dict(address=0x5800041C,width=2,value=0,pc=0x081880E6))
        and _fields(request,dict(source='continuously-observed-new-native-store',address=0x5800041C,
            width=2,value=1,pc=0x08188108))
        and _fields(poll,dict(pc=0x08188112,value=1)) and _fields(call,dict(pc=0x08188136))
        and all(_int(row.get('device_tick'),1) and _int(row.get('kernel_clock'),0,0xFFFFFFFF)
            for row in(idle,request,poll,call))
        and idle['device_tick']<request['device_tick']<poll['device_tick']<call['device_tick']
        and idle['kernel_clock']==request['kernel_clock']==poll['kernel_clock']==call['kernel_clock']
        and _int(idle.get('write_baseline'),1) and _int(request.get('write_ordinal'),1)
        and request['write_ordinal']==idle['write_baseline']+1
        and _int(tone.get('observed_absolute_writes'),request['write_ordinal'])
        and type(request.get('frame_sha256')) is str and len(request['frame_sha256'])==64
        and call.get('frame_sha256')==request['frame_sha256']
        and type(request.get('predecessor_history_sha256'))is str
        and len(request['predecessor_history_sha256'])==64,
        'fresh idle/store/poll/wait chronology or preserved frame changed')
    registers=call.get('registers')
    _guard(type(registers) in(tuple,list) and len(registers)==15
        and all(type(n)is int and 0<=n<=0xFFFFFFFF for n in registers)
        and all(registers[n]==v for n,v in {0:2,4:0x2BD,5:0,6:0x08247F90,7:0,
            11:0x280A4,13:0x27FA4}.items()), 'actual first native Sleep2 caller/register receipt changed')
    return tone


def _sources(view,source,pending):
    _guard(type(source)is dict and set(source) in(SOURCE_KEYS|{'keytone_start'},
        SOURCE_KEYS|{'keytone_start','queued_zero','queued_ff'}) and source.get('tag')==SOURCE_TAG,
        'actual completed programming and pending first-wait source is missing')
    _guard(all(type(source.get(k))is dict for k in('stop','fir','med','operation','vbi')),
        'actual programming source owners must remain typed snapshots')
    _guard(type(source['stop'].get('service'))is dict and type(source['stop'].get('pre'))is dict,
        'the retained first-stop source must remain its actual captured record')
    validate_pending_first_tone(view,pending)
    old=pending['source'];_retained_sources(view,old)
    _guard(_typed_equal(source['fir'],old['fir'])
        and _typed_equal({k:v for k,v in source['med'].items()if k not in
            ('shared_configuration_word','shared_pending_operation_word')},
            {k:v for k,v in old['med'].items()if k not in
            ('shared_configuration_word','shared_pending_operation_word')})
        and _typed_equal(_prefix(source['stop']),_prefix(old['stop']))
        and source.get('pending_parent_validation')is None,
        'the pending enqueue cannot be rebased onto another programming/stop history')
    descriptor=old['fir']['cold_first_tone_request']
    for name in('fir','med','operation','vbi'):
        row=source[name]
        _guard(_fields(row,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False))
            and _typed_equal(row.get('cold_first_tone_request'),descriptor),
            'all completed programming owners must retain the same admitted descriptor')
        validate_descriptor(view,row['cold_first_tone_request'],source['stop']['service'])
    operation,vbi=source['operation'],source['vbi']
    _guard(_fields(source['med'],dict(completed=True,mcu_configuration_reads=2,mcu_configuration_writes=2,
        shared_configuration_word=0x900,shared_pending_operation_word=1)),
        'the completed current MED latches changed before the active admission')
    _guard(_fields(operation,dict(issued=True,completed=True,known_mask=1,unknown_mask=0xFFFE,
        representative=1,operation_board_store_validated=True,operation_global_store_observed=True,
        configuration_read_verified=True,configuration_board_store_validated=True,
        configuration_global_store_observed=True))
        and _typed_equal(operation.get('operation_partial_word'),dict(representative=1,known_mask=1,unknown_mask=0xFFFE))
        and _fields(vbi,dict(mcu_notification_requests=1,pending_notification=True)),
        'actual OP/CFG dual-store and second838 histories must be complete, with upper15 unknown')
    notification=vbi.get('captured_request')
    _guard(_fields(notification,dict(address=0x80320004,width=2,value=0x838,pc=0x08184B86))
        and type(notification.get('proof'))is dict
        and _typed_equal(notification['proof'].get('cold_first_tone_request'),descriptor)
        and type(notification['proof'].get('retained_mcu_playback_control'))is int
        and notification['proof']['retained_mcu_playback_control']==3,
        'the actual second838 must retain its original same-descriptor request')
    _tone(source)
    if 'queued_zero'in source:_queued_zero(source)


def capture_active_first_tone(view,source):
    owner=view.owner;previous=view._triplet
    _guard(type(previous)is dict and owner.job_serial==2 and type(owner.job_serial)is int,
        'the same ordered job2 receive history is required')
    old=previous.get('active_audio_proof',{}).get('first_tone_proof')
    if old is None:
        pending=previous.get('pending_audio_proof');latest=owner._input_latest
        _guard(type(pending)is dict and pending.get('tag')==PENDING_TAG
            and view._stage==0 and (view._serial-1)%4==3
            and previous.get('coexisting_audio_request')is True
            and previous.get('coexisting_active_audio_state')is False
            and latest.get('job_logical_serial')==view._serial-1 and latest.get('stage')==2,
            'the first active callback requires its completed immediately preceding pending packet')
        origin=dict(first_serial=view._serial,pending_triplet=deepcopy(previous),pending_latest=deepcopy(latest))
    else:
        validate_active_first_tone(view,old)
        origin={k:deepcopy(old[k])for k in('first_serial','pending_triplet','pending_latest')}
    pending=origin['pending_triplet']['pending_audio_proof'];_sources(view,source,pending)
    descriptor=source['fir']['cold_first_tone_request'];handle=descriptor['handle_address']
    normal=view._serial>=origin['first_serial']+4
    if normal:
        _guard(type(old)is dict,'a normal callback cannot reconstruct its first omitted epoch')
        if view._serial==origin['first_serial']+4 and view._stage==0:
            latest=owner._input_latest
            _guard(old.get('logical_serial')==origin['first_serial']+3
                and previous.get('audio_marker_omitted')is True
                and latest.get('job_logical_serial')==origin['first_serial']+3
                and latest.get('stage')==2,
                'the normal phase requires the actually completed first omitted epoch')
            normal_origin=dict(completed_omitted_proof=deepcopy(old),completed_omitted_latest=deepcopy(latest),
                completed_request_sha256=previous['request_sha256'],native_queue_code_sha256=_queue_code(view,True))
        else:
            normal_origin=deepcopy(old.get('normal_origin'))
            _guard(type(normal_origin)is dict,'a later normal word lost its actual first normal admission')
    expected_flags=bytes(8)if normal else bytes.fromhex('0001000000000000')
    expected_queue=(3,2,0x80500208,0xFF,0x80500208,0,0x80500208,0xFF)if normal else(2,1,0x80500208,0xFF,0x80500208,0,0,0)
    _guard(_int(view._serial,origin['first_serial'],origin['first_serial']+7)
        and type(owner._input_words)is int and owner._input_words==3*(view._serial-1)+view._stage
        and len(owner._requests)==origin['first_serial']+(8 if normal else 4)
        and ('queued_zero'in source)is normal
        and view._ordinary(0xBB544,12)==FLAGS
        and view._ordinary(0x45BAC,40)==struct.pack('<10I',*QUEUE)
        and view._ordinary(0x45B74,8)==expected_flags
        and view._ordinary(0x45B7C,32)==struct.pack('<8I',*expected_queue)
        and view._ordinary(0xBB4C0,1)==b'\x01'
        and view._ordinary(0x6B624,4)==struct.pack('<I',handle)
        and view._ordinary(handle,4)==b'\x03\0\x01\x64'
        and view._ordinary(descriptor['med_request_address'],36)==struct.pack('<9I',*descriptor['request_words'])
        and _typed_equal(source['stop'].get('authored_control'),[1,0xFFFF]),
        'the actual consumed START/OFF/START packet, player, flags or pending authored1 changed')
    slot=(view._serial-1)%4;sp=0x40005C38 if slot==3 else 0x40005C1C
    _guard(view._regs(13)==sp-(0x14 if slot==3 and view._stage else 0), 'native first-active receive frame changed')
    proof=dict(tag=TAG,job_serial=2,logical_serial=view._serial,first_sp=sp,
        captured_device_tick=owner._clock(),source=deepcopy(source),source_sha256=digest(source),
        native_code_sha256=_code(view,True),**origin)
    if normal:proof['normal_origin']=normal_origin
    if view._stage:
        proof['captured_device_tick']=old['captured_device_tick']
        _guard(_typed_equal(proof,old),'one triplet changed its actual first-active source')
    validate_active_first_tone(view,proof)
    return proof


def validate_active_first_tone(view,proof):
    _guard(type(proof)is dict and set(proof) in(KEYS,KEYS|{'normal_origin'}) and proof.get('tag')==TAG
        and type(proof.get('job_serial'))is int and proof['job_serial']==2
        and _int(proof.get('first_serial'),8,2736) and proof['first_serial']%4==0
        and _int(proof.get('logical_serial'),proof['first_serial'],proof['first_serial']+7)
        and _int(proof.get('captured_device_tick'),1,view.owner._clock())
        and type(proof.get('first_sp'))is int
        and proof['first_sp']==(0x40005C38 if proof['logical_serial']%4==0 else 0x40005C1C),
        'stored first-active shape, serial, frame or capture age changed')
    prior,latest=proof['pending_triplet'],proof['pending_latest']
    _guard(type(prior)is dict and type(latest)is dict and prior.get('coexisting_audio_request')is True
        and prior.get('coexisting_active_audio_state')is False
        and type(prior.get('pending_audio_proof'))is dict
        and latest.get('job_logical_serial')==proof['first_serial']-1 and latest.get('stage')==2
        and latest.get('coexisting_pending_mcu_audio_request')is True,
        'stored active source lost its actual completed pending publication')
    _sources(view,proof['source'],prior['pending_audio_proof'])
    normal=proof['logical_serial']>=proof['first_serial']+4
    _guard(('normal_origin'in proof)is normal and ('queued_zero'in proof['source'])is normal,
        'the actual normal queue phase cannot be dropped or transplanted to the omitted epoch')
    if normal:
        origin=proof['normal_origin']
        _guard(type(origin)is dict and set(origin)=={'completed_omitted_proof','completed_omitted_latest',
            'completed_request_sha256','native_queue_code_sha256'},'stored normal admission shape changed')
        old,completed=origin['completed_omitted_proof'],origin['completed_omitted_latest']
        _guard(type(old)is dict and set(old)==KEYS and old.get('first_serial')==proof['first_serial']
            and old.get('logical_serial')==proof['first_serial']+3,
            'normal ancestry must be one closed first omitted receipt, never recursive history')
        validate_active_first_tone(view,old)
        _guard(old['first_serial']==proof['first_serial'] and old['logical_serial']==proof['first_serial']+3
            and 'normal_origin'not in old and type(completed)is dict
            and completed.get('job_logical_serial')==old['logical_serial'] and completed.get('stage')==2
            and completed.get('coexisting_mcu_audio_state10')is True
            and completed.get('native_marker_omitted_in_transition')is True
            and _int(completed.get('device_tick'),old['captured_device_tick'],proof['captured_device_tick']-1)
            and origin['completed_request_sha256']==digest(view.owner._requests[old['logical_serial']-1])
            and origin['native_queue_code_sha256']==_queue_code(view,False),
            'normal scheduling lost its actual complete omitted epoch, request or queue producer')
    _guard(proof['source_sha256']==digest(proof['source'])
        and proof['native_code_sha256']==_code(view,False)
        and latest['device_tick']<proof['source']['keytone_start']['native_sleep_call']['device_tick']
            <proof['captured_device_tick'], 'stored pending programming/wait source or native code changed')
    callback=getattr(view.owner,'_audio_program',None)
    _guard(callable(callback),'actual first-tone host source binding is missing')
    current=callback();tone=current.get('keytone_start')if type(current)is dict else None
    _guard(type(tone)is dict and all(_typed_equal(tone.get(k),proof['source']['keytone_start'].get(k))
        for k in('idle_input','request','initial_authored_poll','native_sleep_call'))
        and _typed_equal(current.get('operation'),proof['source']['operation'])
        and _typed_equal(current.get('vbi'),proof['source']['vbi']),
        'actual immutable operation/838/new request/wait histories changed after capture')
    if normal:
        _guard(_typed_equal(current.get('queued_zero'),proof['source']['queued_zero']),
            'the real preceding zero publication was lost or replaced')
