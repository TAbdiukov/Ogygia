"""Observed second empty receive interval of job2; three virtual zero words.

The exhausted native limit creates no timing request or further output credit.
The original CPU must publish the result and execute any later credit store.
"""
from copy import copy,deepcopy
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS
from .native_receive_job_cancellation import digest
from .receive_cold_job_context import request_pair
from .receive_job_epoch_audio import capture_active,validate_active,validate_transition
from .receive_job_epoch_deferred import _View
from .receive_job_epoch_pipeline import request,gain_for,validate_pipeline_inputs
from .receive_job_epoch_resume import credit,normal_limit
from .virtual_deferred_receive_underflow import READS
from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs,channel_for

BOUNDARY=1096
PCS=tuple(row[1] for row in READS)
SOURCE='exhausted_interval_source'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 job2 later empty-credit callback: '+detail)


def _progress(owner):
    return dict(words=owner._input_words,serial=owner._input_serial,stage=owner._input_stage,
        latest=deepcopy(owner._input_latest),triplet=deepcopy(owner._input_triplet),
        job=deepcopy(owner._input_last_job),batch=deepcopy(owner._input_batch))


def _validate_source(owner,source):
    _guard(type(source) is dict and source.get('words')==3*(BOUNDARY-1)
        and source.get('serial')==BOUNDARY and source.get('stage')==0
        and all(type(source.get(k)) is dict for k in('latest','triplet','job','batch')),
        'the actual complete immediately preceding interval must be retained')
    view=copy(owner)
    for field,key in(('_input_words','words'),('_input_serial','serial'),('_input_stage','stage'),
        ('_input_latest','latest'),('_input_triplet','triplet'),('_input_last_job','job'),('_input_batch','batch')):
        setattr(view,field,source[key])
    view._input_last_tick=source['latest'].get('device_tick')
    validate_pipeline_inputs(view)
    _guard(source['latest'].get('job_logical_serial')==BOUNDARY-1
        and source['latest'].get('stage')==2 and source['latest'].get('value')==0
        and source['triplet'].get('coexisting_active_audio_state') is True
        and source['triplet'].get('audio_marker_omitted') is False
        and source['triplet'].get('empty_boundary',False) is False,
        'an empty active interval needs its real completed normal predecessor')
    return source


def _native(owner,view,pc,sp,gain):
    stage=owner._input_stage
    _guard(type(sp) is int and not sp&3 and 0x40000000<=sp<sp+0x80<=0x4000A000,
        'native deferred frame must be bounded ordinary SRAM')
    first=sp if not stage else owner._input_triplet['first_sp']
    _guard(sp==first-(0x14 if stage else 0), 'native deferred stack allocation changed')
    expected={0:0x50000100,1:0x60 if not stage else 0,3:(0x10,0x16,0x18)[stage],13:sp,15:pc}
    if stage:expected[2]=1
    if stage==2:expected[5]=0
    _guard(all(type(owner._regs(n)) is int and owner._regs(n)==value for n,value in expected.items())
        and view._words_at(first+0x10,1)==(0x400018D1,),
        'actual deferred operands, prior-word dependency or native return changed')
    _guard(view._ordinary(0xBB544,12)==struct.pack('<HHII',0,0x1000,5000,256)
        and view._ordinary(0xBB5F2,1)==b'\0' and view._ordinary(0xBB5FC,4)==bytes(range(4))
        and view._words_at(0xB9F20,2)==(0x0819A761,0x080EF275)
        and view._words_at(0xB9F3C,1)==(0x080EE571,),
        'actual empty active flag, batch shape, filler or converter changed')
    channels=struct.unpack('<4H',view._ordinary(0xBB5F4,8))
    gains=struct.unpack('<4h',view._ordinary(0xBB600,8))
    batch=owner._input_batch
    expected_channels=tuple(channel_for(n) for n in range(BOUNDARY-3,BOUNDARY+1))
    expected_gains=[]
    for serial in range(BOUNDARY-3,BOUNDARY+1):
        record,code=request(owner,serial)
        expected_gains.append(gain_for(owner,serial,code)[0])
    _guard(type(batch) is dict and batch.get('number')==BOUNDARY//4
        and channels==batch.get('channels')==expected_channels
        and gains==batch.get('gains')==tuple(expected_gains) and gains[-1]==gain
        and view._ordinary(0xBB61C,4)==struct.pack('<Hh',channels[-1],gains[-1]),
        'the saved deferred parameters require their own four actual accepted commands')
    end=164+BOUNDARY
    queue=view._words_at(0x45850,25)
    _guard(view._words_at(0x44590,11)==(*JOB_CALLBACKS,548,2740,BOUNDARY,BOUNDARY-1,BOUNDARY,0,547,0)
        and view._ordinary(0x44588,1)==view._ordinary(0x6ACBC,1)==b'\1'
        and queue[:7]==(0,0,0,0,0x44590,end,end-1) and queue[23:25]==(end-1,end-1)
        and queue[7+(end-1)%16]==0x44590 and view._words_at(0xBB620,2)==(end,end)
        and view._words_at(0x6AE5C,2)==(0x44590,0x1583D0)
        and view._ordinary(0x458B4+6*((end-2)%4),6)==struct.pack('<3H',0,0,2)
        and view._ordinary(0xBB57C,2)==struct.pack('<H',0x3006),
        'the actual exhausted native job, pending/result/MCU queues or disabled shadow changed')
    producer,consumer=view._words_at(0xB9E3C,2)
    row=lambda index:view._words_at(0xB9E44+8*(index%16),2)
    _guard(0<consumer<producer and producer-consumer==1
        and row(consumer-1)==(0x08183655,3) and row(consumer)==(0,0),
        'only the actual empty deferred callback/delimiter ring is supported')
    view._code(empty_boundary=True)
    return first,channels,gains,producer,consumer


def read_empty_credit_input(owner,address,width,*,pc,sp,timing_snapshot,marker_snapshot,enabled=False,r2=None):
    if type(enabled) is not bool:raise ValueError('Later empty-credit selection must be explicit boolean')
    if not enabled or not owner.enabled or pc not in PCS:return None
    stage=owner._input_stage
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and owner._input_serial==normal_limit(owner)==BOUNDARY and type(stage) is int and 0<=stage<=2
        and owner._input_words==3*(BOUNDARY-1)+stage
        and len(owner._requests)==len(owner._commits)==BOUNDARY and owner._pending_commit is None,
        'only the observed exhausted1096 interval of this finite job is supported')
    _guard(type(address) is int and type(width) is int and width==2 and (address,pc)==READS[stage][:2],
        'only the exact next empty deferred H16 read is admitted')
    if not stage:owner.validate_state()
    state=credit(owner)
    _guard(type(state) is dict and state['returned']['value']==BOUNDARY,
        'RAM1096 alone cannot replace the actual earlier native credit receipt')
    source=_progress(owner) if not stage else owner._input_last_job[SOURCE]
    if not stage:_validate_source(owner,source)
    view=_View(owner);record,code=request(owner,BOUNDARY);gain,table=gain_for(owner,BOUNDARY,code)
    first,channels,gains,producer,consumer=_native(owner,view,pc,sp,gain)
    active=capture_active(owner,view,True,False)
    timing,marker=timing_snapshot(),marker_snapshot();events=timing.get('timed_events',{})
    dtirq=events.get('dsp_interrupt_request',{});counts=dtirq.get('event_counts',{})
    now=owner._clock();total=events.get('total_qbits');previous=source['batch'];old_epoch=previous['epoch']
    _guard(type(now) is int and type(total) is int and timing.get('last_instruction')==now
        and total==now//32 and total%5000==timing.get('counter') and 3382<=total%5000<4941
        and total//5000==old_epoch[0]+1 and events.get('validation_count')==old_epoch[1]+1
        and events.get('enabled')==0x3006 and dtirq.get('enabled') is False
        and dtirq.get('asserted') is False and dtirq.get('pulse_end_qbit') is None
        and dtirq.get('programmed_position')==dtirq.get('active_position')==2
        and counts.get('asserted')==counts.get('withdrawn')==old_epoch[2],
        'empty scheduling must retain the real prior pair in the next frame without new timing credit')
    request_pair(timing,old_epoch[0])
    epoch=(total//5000,events['validation_count'],old_epoch[2])
    observation=VirtualReceiveJobUnderflowInputs._marker_observation(view,marker)
    old_marker=previous['native_marker_observation']
    _guard(observation['marker_count']==old_marker['marker_count']+1
        and observation['request_serial']>old_marker['request_serial']
        and observation['accepted_barrier']>=old_marker['owner_write_count'],
        'actual prior marker consumption and the later native producer token are required')
    job=dict(job_serial=2,issued=BOUNDARY,consumed=BOUNDARY-1,issue_limit=BOUNDARY,issue_index=0,consume_index=547,
        pending_job_producer=164+BOUNDARY,pending_job_consumer=163+BOUNDARY,
        result_fifo_producer=163+BOUNDARY,result_fifo_consumer=163+BOUNDARY,
        native_old_job_end_sha256=digest(owner._native_end),source_initial_context_sha256=digest(owner._input_context),
        source_request_sha256=digest(record),tdma_frame=epoch[0],validation_count=epoch[1],dtirq_requests=epoch[2],
        native_marker_observation=observation,fifo_producer=producer,fifo_consumer=consumer,
        empty_credit_boundary=True,credit_limit=BOUNDARY,native_credit_release=state,
        first_deferred_receipt=source['job']['first_deferred_receipt'],
        exhausted_interval_source=source)
    if stage:
        _guard(owner._input_last_job==job and owner._input_triplet.get('request_sha256')==digest(record)
            and owner._input_triplet.get('gain_table_digest')==table,
            'one empty triplet changed its actual source/request/timing')
    else:
        owner._input_last_job=job
        owner._input_triplet=dict(first_sp=first,request_sha256=digest(record),gain_table_digest=table,
            epoch=epoch,native_marker_observation=observation,current_channels=channels,current_gains=gains,
            current_output_count=BOUNDARY,coexisting_audio_request=False,coexisting_active_audio_state=True,
            active_audio_proof=active,audio_marker_omitted=False,empty_boundary=True,
            audio_transition=deepcopy(source['triplet']['audio_transition']))
    owner._input_latest=dict(job_serial=2,job_logical_serial=BOUNDARY,global_request_serial=164+BOUNDARY,
        stage=stage,address=address,pc=pc,value=0,channel=channels[-1],gain=gain,device_tick=now,
        empty_scheduling_boundary=True,coexisting_mcu_audio_state10=True,
        native_marker_omitted_in_transition=False,
        classification='DELIBERATE VIRTUAL test word; physical samples and companion meanings UNKNOWN')
    owner._input_last_tick=now;owner._input_words+=1;owner._input_stage+=1
    if owner._input_stage==3:owner._input_stage=0;owner._input_serial+=1
    return 0


def validate_empty_credit_inputs(owner):
    words,serial,stage=owner._input_words,owner._input_serial,owner._input_stage
    _guard(all(type(n) is int for n in(words,serial,stage)) and 3*(BOUNDARY-1)<words<=3*BOUNDARY
        and serial==1+words//3 and stage==words%3, 'later empty-credit input budget/order changed')
    job,triplet,latest=owner._input_last_job,owner._input_triplet,owner._input_latest
    _guard(all(type(v) is dict for v in(job,triplet,latest)), 'missing actual later empty-input receipt')
    source=_validate_source(owner,job.get(SOURCE));prior=source['batch'];old_epoch=prior['epoch']
    record,code=request(owner,BOUNDARY,for_input=False);gain,table=gain_for(owner,BOUNDARY,code)
    last_stage=(words-3*(BOUNDARY-1)-1)%3;epoch=(old_epoch[0]+1,old_epoch[1]+1,old_epoch[2])
    _guard(job.get('native_credit_release')==source['job']['native_credit_release']
        and job.get('first_deferred_receipt')==source['job']['first_deferred_receipt']
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and job.get('source_request_sha256')==triplet.get('request_sha256')==digest(record)
        and all(type(job.get(k)) is type(v) and job[k]==v for k,v in dict(job_serial=2,issued=BOUNDARY,
            consumed=BOUNDARY-1,issue_limit=BOUNDARY,issue_index=0,consume_index=547,
            pending_job_producer=164+BOUNDARY,pending_job_consumer=163+BOUNDARY,
            result_fifo_producer=163+BOUNDARY,result_fifo_consumer=163+BOUNDARY,
            tdma_frame=epoch[0],validation_count=epoch[1],dtirq_requests=epoch[2],
            empty_credit_boundary=True,credit_limit=BOUNDARY).items())
        and type(job.get('fifo_consumer')) is int and job['fifo_consumer']>0
        and job.get('fifo_producer')==job['fifo_consumer']+1
        and triplet.get('epoch')==epoch and triplet.get('empty_boundary') is True
        and triplet.get('gain_table_digest')==table and triplet.get('current_output_count')==BOUNDARY
        and triplet.get('current_channels')==prior['channels'] and triplet.get('current_gains')==prior['gains']
        and triplet.get('coexisting_audio_request') is False and triplet.get('coexisting_active_audio_state') is True
        and triplet.get('audio_marker_omitted') is False
        and triplet.get('audio_transition')==source['triplet']['audio_transition']
        and latest.get('job_serial')==2 and latest.get('job_logical_serial')==BOUNDARY
        and latest.get('global_request_serial')==164+BOUNDARY and latest.get('stage')==last_stage
        and (latest.get('address'),latest.get('pc'))==READS[last_stage][:2]
        and latest.get('value')==0 and latest.get('channel')==prior['channels'][-1] and latest.get('gain')==gain
        and latest.get('device_tick')==owner._input_last_tick and type(owner._input_last_tick) is int
        and owner._input_last_tick//32//5000==epoch[0] and owner._input_last_tick<=owner._clock(),
        'stored later empty input lost its actual historical command, credit, frame, gain or timing source')
    observation=job.get('native_marker_observation');old=prior['native_marker_observation']
    _guard(type(observation) is dict and triplet.get('native_marker_observation')==observation
        and observation.get('marker_count')==old['marker_count']+1
        and observation.get('request_serial',0)>old['request_serial']
        and observation.get('accepted_barrier',-1)>=old['owner_write_count'],
        'stored later empty callback lost its actual prior consumption and fresh marker producer')
    validate_active(owner,triplet.get('active_audio_proof'),True)
    validate_transition(owner,triplet.get('audio_transition'),triplet,latest,True)
