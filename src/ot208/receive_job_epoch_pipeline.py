"""Finite normal pipeline of the observed second native receive job.

The ordinary job/queue algorithm uses own-relative cursors. Absolute164 is used
only when joining the older commands to the shared native FIFOs. The first
credit boundary, audio-state branches and later jobs remain diagnostic.
"""
from copy import deepcopy
import hashlib
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS,JOB_WINDOWS
from .native_receive_job_cancellation import digest
from .receive_cold_job_context import request_pair
from .receive_job_epoch_deferred import _View,validate_deferred_inputs,validate_retained_first9
from .receive_job_epoch_inputs import deferred_geometry
from .virtual_deferred_receive_underflow import READS as DEFERRED
from .virtual_receive_underflow import READ_PCS,READ_OFFSETS
from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs,channel_for
from .receive_job_epoch_resume import normal_limit,credit,resumed_first_epoch,limit_for_serial,preserve_credit_history
from .receive_job_epoch_audio import capture_pending,validate_pending,capture_active,validate_active,transition,validate_transition,omitted_marker_join
from .receive_pending_audio_off import FLAGS as PENDING_OFF_FLAGS,validate_pending_off
from .receive_stopped_audio import validate_stopped,stopped_marker_join

MAX_OUTPUTS,MAX_TRIPLET=548,547
PCS=(*READ_PCS,*(row[1] for row in DEFERRED))


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 job2 normal receive pipeline: '+detail)


from types import MethodType
from .dsp_runtime_request_epoch import (
    DSPRuntimeRequestEpoch as _RequestEpoch,
    _CANONICAL_REQUEST_SNAPSHOT_FOR as _CANONICAL_QUERY)


def _request_guard_query(owner, global_serial):
    """Borrow only for synchronous read-only guards; public snapshots detach.

    Subclasses and custom query callbacks keep the ordinary detached route.
    No record or successful validation is cached. Consumers must not retain or
    mutate these references; captured progress keeps its original deep copies.
    """
    query = owner.request_snapshot_for
    if (type(owner) is not _RequestEpoch
            or type(query) is not MethodType
            or getattr(query, '__self__', None) is not owner
            or getattr(query, '__func__', None) is not _CANONICAL_QUERY):
        return query(global_serial)
    if type(global_serial) is not int or global_serial <= 0:
        raise ValueError('Actual global request serial must be positive')
    index = global_serial - owner.global_output_base - 1
    return dict(owner._metadata(), requested_global_serial=global_serial,
        request=owner._requests[index] if 0 <= index < len(owner._requests) else None,
        native_pre_store=owner._pre_stores[index] if 0 <= index < len(owner._pre_stores) else None,
        native_commit=owner._commits[index] if 0 <= index < len(owner._commits) else None)


def request(owner,serial,*,for_input=True):
    count=len(owner._requests);query=_request_guard_query(owner,164+serial)
    record,pre,commit=(query.get(k) for k in('request','native_pre_store','native_commit'))
    slot=(serial-1)%4
    cap=normal_limit(owner) if for_input else 2740
    _guard(query.get('enabled') is True and type(count) is int and 8<=count<=cap
        and query.get('request_count')==query.get('pending_request_count')==count
        and (not for_input or count%4==0 and len(owner._commits)==count and owner._pending_commit is None)
        and isinstance(record,dict) and isinstance(pre,dict) and isinstance(commit,dict)
        and all(type(record.get(k)) is int and record[k]==v for k,v in dict(job_serial=2,
            job_logical_serial=serial,logical_serial=164+serial,slot=slot,command=3,width=2,
            address=0x5000008A+4*slot,pc=0x080EE04E,queue_producer=164+4*((serial-1)//4+1),
            queue_consumer=164+serial).items())
        and record.get('state')=='pending; DSP execution unsupported'
        and pre.get('request_sha256')==commit.get('request_sha256')==digest(record)
        and commit.get('pre_store_sha256')==digest(pre) and commit.get('pc')==0x080EE050
        and type(commit.get('device_tick')) is int and commit['device_tick']<owner._clock(),
        'each sample needs its own accepted native command and real next-PC commit')
    if for_input and serial>548:
        state=credit(owner,serial)
        _guard(state is not None and record.get('native_job',{}).get('native_credit_release_sha256')==digest(state),
            'each resumed input needs its own actual credit-bound accepted command')
    words=record.get('bsi_data_words');port=0x80220068+0x10*slot
    _guard(type(words) is dict and not(port in words and str(port) in words), 'gain code is absent or ambiguous')
    code=words.get(port,words.get(str(port)))
    _guard(type(code) is int and 0<=code<=0xFFFFFFFF, 'gain code is not an actual known MCU word')
    return record,code


def gain_for(owner,serial,code):
    """Read-only native table proof, independent of a live triplet's stage."""
    channel=channel_for(serial);band=2 if channel<=124 or channel>=975 else 3;row=1 if code&0x1000 else 0
    address=0x08236F20+0x18*(band-2)+12*row
    base=int.from_bytes(owner._ordinary(address+4,4),'little')
    adjustment=struct.unpack('<h',owner._ordinary(address+8,2))[0];quotient=(code>>7)&0x1F
    _guard(base==(0x1005 if row else 5) and adjustment==(140 if band==2 else 148)+160*row
        and code==(base|(quotient<<7)) and 2<=quotient<=(8 if row else 21),
        'native quantization row/code changed')
    table=owner._ordinary(0x4065C+0x34*band,0x34)
    entries=[struct.unpack_from('<hb',table,4*n) for n in range(13)]
    _guard(entries[-1][0]==-1 and all(0<=entries[n][0]<entries[n+1][0] for n in range(11)),
        'native gain correction table is malformed')
    correction=next(value for limit,value in entries if limit<0 or limit>=channel)
    return 24*quotient-adjustment+12-correction,hashlib.sha256(table).hexdigest()


def first_deferred(owner,*,capture=False):
    if owner._input_words==12:
        _guard(capture and owner._input_serial==5 and owner._input_stage==0,
            'only the actual first following consumer can retain the completed first deferred receipt')
        owner.validate_state();validate_deferred_inputs(owner)
        return dict(job=deepcopy(owner._input_last_job),latest=deepcopy(owner._input_latest),
            triplet=deepcopy(owner._input_triplet),batch=deepcopy(owner._input_batch),
            device_tick=owner._input_last_tick)
    current=owner._input_last_job
    _guard(type(current) is dict and type(current.get('first_deferred_receipt')) is dict,
        'a missing completed first-deferred receipt cannot be reconstructed')
    receipt=current['first_deferred_receipt'];job=receipt.get('job');latest=receipt.get('latest')
    triplet=receipt.get('triplet');batch=receipt.get('batch')
    frame,producer,consumer=deferred_geometry(owner)
    record,code=request(owner,4,for_input=False);gain,table=gain_for(owner,4,code)
    _guard(all(type(value) is dict for value in(job,latest,triplet,batch))
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and job.get('source_request_sha256')==triplet.get('request_sha256')==digest(record)
        and job.get('current_output_history_sha256')==digest((owner._requests[:8],owner._pre_stores[:8],owner._commits[:8]))
        and all(job.get(k)==v for k,v in dict(job_serial=2,issued=12,consumed=3,issue_limit=548,
            issue_index=12,consume_index=3,pending_job_producer=176,pending_job_consumer=167,
            result_fifo_producer=167,result_fifo_consumer=167).items())
        and job.get('tdma_frame')==frame and job.get('validation_count')==frame+1 and job.get('dtirq_requests')==44
        and job.get('native_marker_observation',{}).get('marker_count')==43
        and job.get('fifo_producer')==producer and job.get('fifo_consumer')==consumer
        and triplet.get('gain_table_digest')==table and triplet.get('first_sp')==0x40005C38
        and latest.get('job_logical_serial')==4 and latest.get('global_request_serial')==168
        and latest.get('stage')==2 and latest.get('value')==0 and latest.get('channel')==3 and latest.get('gain')==gain
        and (latest.get('address'),latest.get('pc'))==DEFERRED[2][:2]
        and batch.get('number')==1 and batch.get('channels')==tuple(channel_for(n) for n in range(1,5))
        and latest.get('device_tick')==receipt.get('device_tick')
        and type(receipt.get('device_tick')) is int and receipt['device_tick']//32//5000==frame
        and owner._native_end['returned']['device_tick']<receipt['device_tick']<=owner._input_last_tick,
        'the retained actual first-deferred result lost its request, native gain, source or chronology')
    return receipt


def job_state(owner,*,result_serial,for_output=False,producer=None):
    for address,size in JOB_WINDOWS:owner._code(address,size)
    words=struct.unpack('<11I',owner._ordinary(0x44590,44))
    queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
    issued,consumed,limit,issue_index,consume_index=words[5:10]
    count=len(owner._requests);base=owner.global_output_base;result=queue[23]-base
    cap=normal_limit(owner)
    _guard(words[:5]==(*JOB_CALLBACKS,548,2740) and words[10]==0
        and owner._ordinary(0x44588,1)==owner._ordinary(0x6ACBC,1)==b'\1'
        and owner._ordinary(0x6AE5C,8)==struct.pack('<2I',0x44590,0x1583D0)
        and queue[:5]==(0,0,0,0,0x44590) and queue[5]==base+issued
        and queue[6]==queue[24]==base+consumed
        and 0<=consumed<=result<=issued<=cap and 1<=issued-consumed<=16
        and limit==cap and issue_index==issued%548 and consume_index==consumed%548
        and all(queue[7+n%16]==0x44590 for n in range(base+consumed,base+issued)),
        'current own job counters and shared pending/result FIFOs disagree')
    mcu=struct.unpack('<2I',owner._ordinary(0xBB620,8))
    if for_output:
        _guard(producer==mcu[0]==base+issued and mcu[1]==base+count+1
            and consumed<=result<=result_serial<issued and result-consumed<=4,
            'fresh output has no actual own producer credit/result context')
    else:
        _guard(5<=result_serial<cap and result==result_serial-1
            and consumed<=result<count<=issued and result-consumed<4
            and mcu==(base+issued,base+count) and 0<=issued-count<=4
            and owner._ordinary(0x458B4+6*((base+result-1)%4),6)==struct.pack('<3H',0,0,2),
            'the next own input has no committed request or native result FIFO space')
    return dict(job_serial=2,issued=issued,consumed=consumed,issue_limit=limit,issue_index=issue_index,
        consume_index=consume_index,pending_job_producer=queue[5],pending_job_consumer=queue[6],
        result_fifo_producer=queue[23],result_fifo_consumer=queue[24],
        native_old_job_end_sha256=digest(owner._native_end),source_initial_context_sha256=digest(owner._input_context))


def _epoch(owner,timing,marker,slot,batch,first,active=False,omitted=False):
    events=timing.get('timed_events',{});dtirq=events.get('dsp_interrupt_request',{});counts=dtirq.get('event_counts',{})
    now=owner._clock();total=events.get('total_qbits');counter=timing.get('counter');validation=events.get('validation_count')
    _guard(type(now) is int and type(total) is int and timing.get('last_instruction')==now
        and total==now//32 and total%5000==counter and 3382<=counter<4941
        and type(validation) is int and validation==total//5000+1 and events.get('enabled')==0x3007
        and dtirq.get('enabled') is True and dtirq.get('asserted') is False and dtirq.get('pulse_end_qbit') is None
        and dtirq.get('programmed_position')==dtirq.get('active_position')==2
        and type(counts.get('withdrawn')) is int and counts.get('asserted')==counts['withdrawn']>=44,
        'actual current callback clock and digital DTIRQ request/withdrawal are required')
    frame=total//5000;request_pair(timing,frame);epoch=(frame,validation,counts['withdrawn'])
    observation=VirtualReceiveJobUnderflowInputs._marker_observation(_View(owner),marker)
    if owner._input_stage:
        _guard(epoch==owner._input_triplet['epoch'] and observation==owner._input_triplet['native_marker_observation'],
            'one triplet changed its real timing/marker epoch')
    elif slot==3:
        if active and not omitted and omitted_marker_join(owner,epoch,observation):return now,epoch,observation
        if not active and not omitted and stopped_marker_join(owner,observation):
            prior=owner._input_batch
            _guard(epoch[0]>prior['epoch'][0] and epoch[2]>prior['epoch'][2],
                'stopped omission still requires a later actual timing request/withdrawal')
            return now,epoch,observation
        prior=owner._input_batch
        _guard(prior.get('number')==batch and epoch[0]>prior['epoch'][0] and epoch[2]>prior['epoch'][2]
            and observation['marker_count']==prior['native_marker_observation']['marker_count']+1
            and observation['request_serial']>prior['native_marker_observation']['request_serial']
            and observation['accepted_barrier']>=prior['native_marker_observation']['owner_write_count'],
            'a deferred callback needs its actual later timing request and consumed/fresh marker')
    elif slot==0:
        if resumed_first_epoch(owner,epoch,observation):return now,epoch,observation
        previous=first['job'] if owner._input_words==12 else owner._input_last_job
        expected=(previous['tdma_frame'],previous['validation_count'],previous['dtirq_requests'])
        _guard(epoch==expected and observation==previous['native_marker_observation']
            and owner._input_latest.get('job_logical_serial')==owner._input_serial-1
            and owner._input_latest.get('stage')==2,
            'next immediate batch must follow its actual immediately preceding deferred result')
    else:
        _guard(owner._input_batch.get('number')==batch and epoch==owner._input_batch.get('epoch')
            and observation==owner._input_batch.get('native_marker_observation'),
            'three immediate callbacks must retain their actual shared native epoch')
    return now,epoch,observation


def read_pipeline_input(owner,address,width,*,pc,sp,timing_snapshot,marker_snapshot,enabled=False,r2=None):
    if type(enabled) is not bool:raise ValueError('Job2 pipeline selection must be explicit boolean')
    if not enabled or not owner.enabled or pc not in PCS:return None
    serial,stage=owner._input_serial,owner._input_stage;batch,slot=divmod(serial-1,4);batch+=1
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and type(serial) is int and 5<=serial<normal_limit(owner) and type(stage) is int and 0<=stage<=2
        and owner._input_words==3*(serial-1)+stage and len(owner._requests)%4==0
        and owner._native_end is not None and isinstance(owner._native_end.get('returned'),dict),
        'only fresh requests of this finite observed job before its first credit boundary are supported')
    pcs=READ_PCS if slot<3 else tuple(row[1] for row in DEFERRED)
    _guard(type(address) is int and type(width) is int and width==2 and pc==pcs[stage]
        and address==0x500000A0+32*slot+READ_OFFSETS[stage], 'next actual H16 read order changed')
    first=first_deferred(owner,capture=owner._input_words==12)
    record,code=request(owner,serial);gain,table=gain_for(owner,serial,code);view=_View(owner)
    first_sp,channels,gains,pending,active,omitted=view._context(pc,sp,len(owner._requests),slot,gain)
    pending_off = (view._audio_pending_off_proof()
        if view._ordinary(0xBB544,12)==PENDING_OFF_FLAGS else None)
    stopped = (view._audio_stopped_proof() if not active and not pending
        and (omitted or owner._input_triplet.get('stopped_audio_proof') is not None) else None)
    audio_proof=capture_pending(owner,pending)
    active_proof=capture_active(owner,view,active,omitted)
    if stage:
        _guard(owner._input_triplet.get('request_sha256')==digest(record)
            and owner._input_triplet.get('gain_table_digest')==table
            and owner._input_triplet.get('current_channels')==channels
            and owner._input_triplet.get('current_gains')==gains,
            'one triplet changed its command or current native parameter arrays')
    else:
        actual=[];count=len(owner._requests)
        for current_serial in range(count-3,count+1):
            _,current_code=request(owner,current_serial);actual.append(gain_for(owner,current_serial,current_code)[0])
        _guard(gains==tuple(actual), 'current gains must come from their own fresh captured command batch')
    job=job_state(owner,result_serial=serial)
    now,epoch,observation=_epoch(owner,timing_snapshot(),marker_snapshot(),slot,batch,first,active,omitted)
    audio_transition=None if stopped is not None else transition(owner,active,omitted,epoch,observation)
    fifo=view._words_at(0xB9E3C,2)
    job.update(tdma_frame=epoch[0],validation_count=epoch[1],dtirq_requests=epoch[2],
        native_marker_observation=observation,fifo_producer=fifo[0],fifo_consumer=fifo[1],
        source_request_sha256=digest(record),first_deferred_receipt=first)
    if pending:job['pending_audio_proof']=audio_proof
    if active:job.update(active_audio_proof=active_proof,audio_transition=audio_transition)
    if pending_off is not None:job['pending_audio_off_proof']=pending_off
    if stopped is not None:job['stopped_audio_proof']=stopped
    state=credit(owner)
    preserve_credit_history(owner,job)
    if state is not None and serial>1096:job['native_credit_release_sha256']=digest(state)
    if stage:
        _guard(owner._input_last_job==job, 'one triplet changed its native job/FIFO source')
    else:
        owner._input_triplet=dict(first_sp=first_sp,request_sha256=digest(record),gain_table_digest=table,
            epoch=epoch,native_marker_observation=observation,current_channels=channels,current_gains=gains,
            current_output_count=len(owner._requests),
            coexisting_audio_request=pending,coexisting_active_audio_state=active,audio_marker_omitted=omitted)
        if pending:owner._input_triplet['pending_audio_proof']=audio_proof
        if active:owner._input_triplet.update(active_audio_proof=active_proof,audio_transition=audio_transition)
        if pending_off is not None:owner._input_triplet['pending_audio_off_proof']=pending_off
        if stopped is not None:owner._input_triplet['stopped_audio_proof']=stopped
        if slot==0:owner._input_batch=dict(number=batch,channels=channels,gains=gains,epoch=epoch,native_marker_observation=observation)
        owner._input_last_job=job
    owner._input_latest=dict(job_serial=2,job_logical_serial=serial,global_request_serial=164+serial,
        stage=stage,address=address,pc=pc,value=0,channel=channel_for(serial),gain=gain,device_tick=now,
        classification='DELIBERATE VIRTUAL test word; physical samples and companion meanings UNKNOWN')
    if pending:owner._input_latest['coexisting_pending_mcu_audio_request']=True
    if active:owner._input_latest.update(coexisting_mcu_audio_state10=True,native_marker_omitted_in_transition=omitted)
    if pending_off is not None:owner._input_latest['coexisting_pending_native_audio_off']=True
    if stopped is not None:owner._input_latest['coexisting_native_stopped_audio']=True
    owner._input_last_tick=now;owner._input_words+=1;owner._input_stage+=1
    if owner._input_stage==3:owner._input_stage=0;owner._input_serial+=1
    return 0


def validate_pipeline_inputs(owner):
    words,serial,stage=owner._input_words,owner._input_serial,owner._input_stage
    _guard(all(type(n) is int for n in(words,serial,stage)) and words>12,
        'finite pipeline budget or input order changed')
    last_serial=serial if stage else serial-1
    cap=limit_for_serial(owner,last_serial)
    _guard(words<=3*(cap-1)
        and serial==1+words//3 and stage==words%3, 'finite pipeline budget or input order changed')
    first_deferred(owner);latest=owner._input_latest;triplet=owner._input_triplet;job=owner._input_last_job
    last_stage=stage-1 if stage else 2;slot=(last_serial-1)%4
    record,code=request(owner,last_serial,for_input=False);gain,table=gain_for(owner,last_serial,code)
    count=triplet.get('current_output_count') if isinstance(triplet,dict) else None
    batch=(last_serial-1)//4+1;issued=job.get('issued') if isinstance(job,dict) else None
    consumed=job.get('consumed') if isinstance(job,dict) else None
    _guard(all(type(value) is dict for value in(latest,triplet,job))
        and latest.get('job_serial')==2 and latest.get('job_logical_serial')==last_serial
        and latest.get('global_request_serial')==164+last_serial and latest.get('stage')==last_stage
        and latest.get('value')==0 and latest.get('channel')==channel_for(last_serial) and latest.get('gain')==gain
        and latest.get('address')==0x500000A0+32*slot+READ_OFFSETS[last_stage]
        and latest.get('pc')==(READ_PCS if slot<3 else tuple(row[1] for row in DEFERRED))[last_stage]
        and latest.get('device_tick')==owner._input_last_tick and type(owner._input_last_tick) is int
        and first_deferred(owner)['device_tick']<owner._input_last_tick<=owner._clock()
        and triplet.get('request_sha256')==job.get('source_request_sha256')==digest(record)
        and triplet.get('gain_table_digest')==table
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and triplet.get('epoch')==(job.get('tdma_frame'),job.get('validation_count'),job.get('dtirq_requests'))
        and triplet.get('native_marker_observation')==job.get('native_marker_observation')
        and owner._input_batch.get('number')==(last_serial-1)//4+1,
        'stored pipeline progress lost its actual command, first-deferred source, gain, epoch or last input')
    pending=triplet.get('coexisting_audio_request',False)
    validate_pending(owner,triplet.get('pending_audio_proof'),pending)
    _guard(job.get('pending_audio_proof')==triplet.get('pending_audio_proof')
        and latest.get('coexisting_pending_mcu_audio_request',False) is pending,
        'stored last input changed its actual pending audio classification')
    active=triplet.get('coexisting_active_audio_state',False)
    validate_active(owner,triplet.get('active_audio_proof'),active)
    _guard(job.get('active_audio_proof')==triplet.get('active_audio_proof')
        and job.get('audio_transition')==triplet.get('audio_transition')
        and latest.get('coexisting_mcu_audio_state10',False) is active,
        'stored active input changed its actual CPU audio provenance')
    validate_transition(owner,triplet.get('audio_transition'),triplet,latest,active)
    off=triplet.get('pending_audio_off_proof')
    _guard(job.get('pending_audio_off_proof')==off
        and latest.get('coexisting_pending_native_audio_off',False) is (off is not None),
        'stored queued-off input changed its actual source classification')
    if off is not None:
        _guard(type(off) is dict and active is True and pending is False and triplet.get('audio_marker_omitted') is False
            and off.get('logical_serial')==last_serial
            and off.get('first_sp')==triplet.get('first_sp')
            and type(off.get('captured_device_tick')) is int
            and off['captured_device_tick']<=latest['device_tick'],
            'queued-off source cannot be borrowed by another logical input/caller')
        validate_pending_off(_View(owner),off)
    stopped=triplet.get('stopped_audio_proof')
    _guard(job.get('stopped_audio_proof')==stopped
        and latest.get('coexisting_native_stopped_audio',False) is (stopped is not None),
        'stored stopped input changed its actual source classification')
    if stopped is not None:
        _guard(type(stopped) is dict and active is pending is False
            and stopped.get('logical_serial')==last_serial
            and stopped.get('first_sp')==triplet.get('first_sp')
            and stopped.get('marker_omitted') is triplet.get('audio_marker_omitted')
            and type(stopped.get('captured_device_tick')) is int
            and stopped['captured_device_tick']<=latest['device_tick'],
            'native stopped source cannot be borrowed by another input or caller')
        validate_stopped(_View(owner),stopped)
    _guard(type(count) is int and count%4==0 and 8<=count<=len(owner._commits)
        and count in((4*batch,) if slot<3 else (4*batch,4*(batch+1)))
        and type(issued) is int and count<=issued<=cap and 0<=issued-count<=4
        and type(consumed) is int and 0<=consumed<=last_serial-1< count and last_serial-1-consumed<4
        and issued-consumed<=16 and job.get('issue_limit')==cap
        and job.get('issue_index')==issued%548 and job.get('consume_index')==consumed%548
        and job.get('pending_job_producer')==164+issued
        and job.get('pending_job_consumer')==job.get('result_fifo_consumer')==164+consumed
        and job.get('result_fifo_producer')==164+last_serial-1
        and type(triplet.get('first_sp')) is int and not triplet['first_sp']&3
        and 0x40000000<=triplet['first_sp']<triplet['first_sp']+0x80<=0x4000A000
        and type(job.get('tdma_frame')) is int and job['tdma_frame']==owner._input_last_tick//32//5000
        and job.get('validation_count')==job['tdma_frame']+1
        and type(job.get('dtirq_requests')) is int and job['dtirq_requests']>=44,
        'stored native queue credit, sampled batch, frame or input timing changed')
    if last_serial>548:
        expected=digest(credit(owner,last_serial))
        _guard(record.get('native_job',{}).get('native_credit_release_sha256')==expected
            and (last_serial<=1096 or job.get('native_credit_release_sha256')==expected),
            'stored input lost its own matched actual returned credit')
    for captured_count,channels,gains in((count,triplet.get('current_channels'),triplet.get('current_gains')),
            (4*batch,owner._input_batch.get('channels'),owner._input_batch.get('gains'))):
        expected_channels=tuple(channel_for(n) for n in range(captured_count-3,captured_count+1))
        expected_gains=[]
        for sampled in range(captured_count-3,captured_count+1):
            _,raw=request(owner,sampled,for_input=False);expected_gains.append(gain_for(owner,sampled,raw)[0])
        _guard(channels==expected_channels and gains==tuple(expected_gains),
            'stored current or saved deferred parameters lost their own actual command batch')
    marker=job['native_marker_observation'];batch_epoch=owner._input_batch.get('epoch')
    _guard(type(marker) is dict and all(type(marker.get(k)) is int and marker[k]>=0
        for k in('marker_count','request_serial','owner_write_count','accepted_barrier','superseded'))
        and marker['marker_count']>=43 and marker['owner_write_count']>marker['accepted_barrier']
        and type(batch_epoch) is tuple and len(batch_epoch)==3,
        'stored actual marker observation or batch epoch is missing')
    if slot<3:
        _guard(batch_epoch==triplet['epoch'] and owner._input_batch.get('native_marker_observation')==marker,
            'stored immediate batch changed its shared actual epoch')
    else:
        normal=triplet.get('audio_transition',{}).get('normal_after_omission') if active else None
        joined_gap=(isinstance(normal,dict) and normal.get('first_normal_serial')==last_serial
            and normal.get('first_normal_epoch')==triplet['epoch']
            and normal.get('native_marker_observation')==marker
            and marker['marker_count']==owner._input_batch['native_marker_observation']['marker_count'])
        if stopped is not None and not stopped['marker_omitted']:
            normal=stopped['normal_after_omission']
            joined_gap=(normal['first_normal_serial']==last_serial
                and normal['native_marker_observation']==marker
                and marker['marker_count']==owner._input_batch['native_marker_observation']['marker_count'])
        pending_proof=triplet.get('pending_audio_proof')
        if pending and isinstance(pending_proof,dict) and pending_proof.get('tag')=='job2-pending-first-wood-tone-v1':
            joined_gap=(pending_proof['first_serial']==last_serial
                and pending_proof['first_marker_observation']==marker
                and marker['marker_count']==owner._input_batch['native_marker_observation']['marker_count'])
        _guard(batch_epoch[0]<triplet['epoch'][0] and batch_epoch[2]<triplet['epoch'][2]
            and (marker['marker_count']==owner._input_batch['native_marker_observation']['marker_count']+1 or joined_gap),
            'stored deferred input lost its later native timing/marker epoch')


def _progress(owner):
    job={k:deepcopy(v) for k,v in owner._input_last_job.items() if k not in
        ('first_deferred_receipt','native_credit_release','native_credit_releases','exhausted_interval_source')}
    result=dict(issued_test_words=owner._input_words,next_job_logical_serial=owner._input_serial,
        next_word_index=owner._input_stage,latest_virtual_input=deepcopy(owner._input_latest),
        native_triplet=deepcopy(owner._input_triplet),native_job=job,
        completed_first_deferred_sha256=digest(first_deferred(owner)))
    state=credit(owner)
    if state is not None:result['native_credit_release_sha256']=digest(state)
    return result


def pipeline_sources(owner):
    index=owner._pending_commit if owner._pending_commit is not None else len(owner._requests)
    batch_base=4*(index//4)
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and 8<=index<normal_limit(owner) and owner._input_words==3*(batch_base-1)
        and owner._input_serial==batch_base and owner._input_stage==0,
        'each following MCU batch requires its actual three immediate result publications')
    validate_pipeline_inputs(owner)
    from .receive_job_epoch_end import validate_native_end
    validate_native_end(owner)
    if credit(owner) is not None:
        from .receive_job_epoch_after_credit import returned_credit
        returned_credit(owner)
        if credit(owner)['pre']['old_limit']>548:
            from .receive_job_epoch_credit_chain import validate_credit_chain
            validate_credit_chain(owner)
    original,cancel,old=owner._original_requests(),owner._cancel(),owner._original_receive();parents=owner._parents
    _guard(original.get('request_count')==original.get('pending_request_count')==164
        and digest(original['requests'])==parents['original_request_history_sha256']
        and digest(cancel)==parents['native_cancellation_sha256']
        and old.get('issued_test_words')==480 and digest(old)==owner._input_context['original_completed_receive_sha256']
        and parents.get('source_old_input_words')==477 and parents.get('source_old_next_logical_serial')==164,
        'the new per-request pipeline cannot rebase or consume its original immutable parents')
    return original,cancel,old,parents


def pipeline_job_proof(owner,serial,producer):
    _,_,_,parents=pipeline_sources(owner);index=serial-owner.global_output_base;batch_base=4*(index//4)
    state=job_state(owner,result_serial=index,for_output=True,producer=producer)
    _guard(state['issued']==batch_base+4 and state['result_fifo_producer']==164+batch_base-1,
        'the actual following CPU outputs must follow exactly their preceding native publications')
    previous=owner._job_state
    _guard(type(previous) is dict and all(state[k]>=previous[k] for k in('issued','consumed','issue_limit',
        'pending_job_producer','pending_job_consumer','result_fifo_producer','result_fifo_consumer')),
        'new native job/FIFO progress regressed or restarted')
    state.update(address=0x44590,job_serial=2,job_logical_serial=index+1,scheduling_retired=False,
        predecessor_history_sha256=digest(parents),own_first_input_context_sha256=digest(owner._input_context),
        own_published_test_words=owner._input_words,input_progress=_progress(owner),
        classification='CONFIRMED fresh native CPU output after deliberate test inputs; DSP request remains pending')
    released=credit(owner)
    if released is not None:state['native_credit_release_sha256']=digest(released)
    return state


def validate_pipeline_output(owner,index,record,pre):
    batch_base=4*(index//4);native=record.get('native_job',{});progress=native.get('input_progress')
    cap=limit_for_serial(owner,index+1)
    _guard(type(progress) is dict and 8<=index<cap
        and native.get('own_first_input_context_sha256')==digest(owner._input_context)
        and native.get('native_old_job_end_sha256')==digest(owner._native_end)
        and native.get('own_published_test_words')==progress.get('issued_test_words')==3*(batch_base-1)
        and progress.get('next_job_logical_serial')==batch_base and progress.get('next_word_index')==0
        and progress.get('completed_first_deferred_sha256')==digest(first_deferred(owner))
        and native.get('issued')==batch_base+4 and native.get('issue_limit')==(548 if index<548 else cap)
        and native.get('issue_index')==native['issued']%548
        and type(native.get('consumed')) is int and 0<=native['consumed']<=batch_base-1
        and native.get('consume_index')==native['consumed']%548
        and native.get('pending_job_producer')==164+native['issued']
        and native.get('pending_job_consumer')==native.get('result_fifo_consumer')==164+native['consumed']
        and native.get('result_fifo_producer')==164+batch_base-1,
        'stored following output lost its actual finite native producer/result or input-progress receipt')
    if index>=552:
        released=credit(owner,index+1)
        _guard(released is not None and native.get('native_credit_release_sha256')
            ==progress.get('native_credit_release_sha256')==digest(released),
            'stored resumed output lost its actual native credit binding')
    latest,triplet,job=(progress.get(k) for k in('latest_virtual_input','native_triplet','native_job'))
    last_serial=batch_base-1;sample,code=request(owner,last_serial,for_input=False);gain,table=gain_for(owner,last_serial,code)
    _guard(all(type(row) is dict for row in(latest,triplet,job))
        and latest.get('job_serial')==2 and latest.get('job_logical_serial')==last_serial
        and latest.get('global_request_serial')==164+last_serial and latest.get('stage')==2 and latest.get('value')==0
        and latest.get('channel')==channel_for(last_serial) and latest.get('gain')==gain
        and latest.get('address')==0x500000A0+64+READ_OFFSETS[2] and latest.get('pc')==READ_PCS[2]
        and type(latest.get('device_tick')) is int and latest['device_tick']<=pre['device_tick']
        and triplet.get('request_sha256')==job.get('source_request_sha256')==digest(sample)
        and triplet.get('gain_table_digest')==table
        and triplet.get('epoch')==(job.get('tdma_frame'),job.get('validation_count'),job.get('dtirq_requests'))
        and triplet.get('native_marker_observation')==job.get('native_marker_observation')
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and job.get('result_fifo_producer')==164+last_serial-1
        and type(job.get('consumed')) is int and job['consumed']<=native['consumed'],
        'stored following output has no actual earlier native result/source/request/table/clock receipt')
    pending=triplet.get('coexisting_audio_request',False)
    validate_pending(owner,triplet.get('pending_audio_proof'),pending)
    _guard(job.get('pending_audio_proof')==triplet.get('pending_audio_proof')
        and latest.get('coexisting_pending_mcu_audio_request',False) is pending,
        'stored MCU output lost the earlier actual pending-audio input classification')
    active=triplet.get('coexisting_active_audio_state',False)
    validate_active(owner,triplet.get('active_audio_proof'),active)
    _guard(job.get('active_audio_proof')==triplet.get('active_audio_proof')
        and job.get('audio_transition')==triplet.get('audio_transition')
        and latest.get('coexisting_mcu_audio_state10',False) is active,
        'stored CPU output lost its actual active-audio input classification')
    validate_transition(owner,triplet.get('audio_transition'),triplet,latest,active)
