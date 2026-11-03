"""Observed first548 empty deferred callback of job2; explicit virtual zeros.

An exhausted native issue limit creates no fresh timing request. This helper
uses the actually retained previous DTIRQ pair and later empty callback frame.
It does not release native credit or answer/complete a DSP request.
"""
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS
from .native_receive_job_cancellation import digest
from .receive_cold_job_context import request_pair
from .receive_job_epoch_deferred import _View
from .receive_job_epoch_pipeline import request,gain_for,first_deferred
from .virtual_deferred_receive_underflow import READS
from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs
from .receive_job_epoch_first_empty_context import SOURCE,source_for_read,geometry,retained_geometry

PCS=tuple(row[1] for row in READS)


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 job2 first native credit callback: '+detail)


def read_credit_input(owner,address,width,*,pc,sp,timing_snapshot,marker_snapshot,enabled=False,r2=None):
    if type(enabled) is not bool:raise ValueError('Job2 credit underflow selection must be explicit boolean')
    if not enabled or not owner.enabled or pc not in PCS:return None
    stage=owner._input_stage
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and owner._input_serial==548 and type(stage) is int and 0<=stage<=2
        and owner._input_words==1641+stage and len(owner._requests)==len(owner._commits)==548
        and owner._pending_commit is None, 'only the genuinely observed first548 empty branch is supported')
    _guard(type(address) is int and type(width) is int and width==2 and (address,pc)==READS[stage][:2],
        'only the exact next empty deferred H16 read is admitted')
    if not stage:owner.validate_state()
    record,code=request(owner,548);gain,table=gain_for(owner,548,code);view=_View(owner)
    first_sp,channels,gains,pending,active,omitted=view._context(pc,sp,548,3,gain,empty_boundary=True)
    _guard(pending is active is omitted is False, 'unobserved empty audio/marker branches remain strict')
    queue=view._words_at(0x45850,25)
    _guard(view._words_at(0x44590,11)==(*JOB_CALLBACKS,548,2740,548,547,548,0,547,0)
        and view._ordinary(0x44588,1)==view._ordinary(0x6ACBC,1)==b'\1'
        and queue[:7]==(0,0,0,0,0x44590,712,711) and queue[23:25]==(711,711)
        and queue[7+711%16]==0x44590 and view._words_at(0xBB620,2)==(712,712)
        and view._words_at(0x6AE5C,2)==(0x44590,0x1583D0)
        and view._ordinary(0x458B4+6*(710%4),6)==struct.pack('<3H',0,0,2)
        and view._ordinary(0xBB57C,2)==struct.pack('<H',0x3006),
        'actual exhausted own credit and empty native result/MCU FIFOs changed')
    previous=owner._input_batch
    _guard(previous.get('number')==137 and previous.get('channels')==channels
        and previous.get('gains')==gains and channels==(882,883,884,885) and gains==(164,164,164,164),
        'first empty callback must retain its actual previous immediate batch parameters')
    source=source_for_read(owner) if not stage else owner._input_last_job.get(SOURCE)
    frame,expected_validation,requests,producer,consumer,prior_frame=geometry(owner,source)
    timing,marker=timing_snapshot(),marker_snapshot();events=timing.get('timed_events',{})
    dtirq=events.get('dsp_interrupt_request',{});counts=dtirq.get('event_counts',{})
    now=owner._clock();total=events.get('total_qbits');validation=events.get('validation_count')
    _guard(type(now) is int and type(total) is int and timing.get('last_instruction')==now
        and total==now//32 and total%5000==timing.get('counter') and 3382<=total%5000<4941
        and total//5000==frame and validation==expected_validation and events.get('enabled')==0x3006
        and dtirq.get('enabled') is False and dtirq.get('asserted') is False and dtirq.get('pulse_end_qbit') is None
        and dtirq.get('programmed_position')==dtirq.get('active_position')==2
        and counts.get('asserted')==counts.get('withdrawn')==requests
        and previous.get('epoch')==(prior_frame,prior_frame+1,requests),
        'empty scheduling must retain the real prior DTIRQ pair and next frame without minting timing credit')
    request_pair(timing,prior_frame)
    epoch=(frame,expected_validation,requests)
    observation=VirtualReceiveJobUnderflowInputs._marker_observation(view,marker)
    old_marker=previous['native_marker_observation']
    _guard(observation['marker_count']==old_marker['marker_count']+1==179
        and observation['request_serial']>old_marker['request_serial']
        and observation['accepted_barrier']>=old_marker['owner_write_count']
        and view._words_at(0xB9E3C,2)==(producer,consumer),
        'native marker consumption/fresh token or empty callback FIFO is missing')
    job=dict(job_serial=2,issued=548,consumed=547,issue_limit=548,issue_index=0,consume_index=547,
        pending_job_producer=712,pending_job_consumer=711,result_fifo_producer=711,result_fifo_consumer=711,
        native_old_job_end_sha256=digest(owner._native_end),source_initial_context_sha256=digest(owner._input_context),
        tdma_frame=frame,validation_count=expected_validation,dtirq_requests=requests,native_marker_observation=observation,
        fifo_producer=producer,fifo_consumer=consumer,source_request_sha256=digest(record),
        first_deferred_receipt=first_deferred(owner),empty_credit_boundary=True,credit_limit=548)
    if source is not None:job[SOURCE]=source
    if stage:
        _guard(owner._input_last_job==job and owner._input_triplet.get('request_sha256')==digest(record)
            and owner._input_triplet.get('gain_table_digest')==table,
            'one empty deferred triplet changed its actual source/request/timing')
    else:
        owner._input_triplet=dict(first_sp=first_sp,request_sha256=digest(record),gain_table_digest=table,
            epoch=epoch,native_marker_observation=observation,current_channels=channels,current_gains=gains,
            current_output_count=548,coexisting_audio_request=False,coexisting_active_audio_state=False,
            audio_marker_omitted=False,empty_boundary=True)
        owner._input_last_job=job
    owner._input_latest=dict(job_serial=2,job_logical_serial=548,global_request_serial=712,stage=stage,
        address=address,pc=pc,value=0,channel=885,gain=gain,device_tick=now,
        classification='DELIBERATE VIRTUAL test word; physical samples and companion meanings UNKNOWN')
    owner._input_last_tick=now;owner._input_words+=1;owner._input_stage+=1
    if owner._input_stage==3:owner._input_stage=0;owner._input_serial+=1
    return 0


def validate_credit_inputs(owner):
    words,serial,stage=owner._input_words,owner._input_serial,owner._input_stage
    _guard(all(type(n) is int for n in(words,serial,stage)) and 1641<words<=1644
        and serial==1+words//3 and stage==words%3, 'empty credit input budget/order changed')
    record,code=request(owner,548,for_input=False);gain,table=gain_for(owner,548,code)
    job,triplet,latest=owner._input_last_job,owner._input_triplet,owner._input_latest;last_stage=(words-1642)%3
    frame,validation,requests,producer,consumer,_=retained_geometry(owner,job)
    _guard(all(type(v) is dict for v in(job,triplet,latest))
        and job.get('first_deferred_receipt')==first_deferred(owner)
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and job.get('source_request_sha256')==triplet.get('request_sha256')==digest(record)
        and all(type(job.get(k)) is type(v) and job[k]==v for k,v in dict(job_serial=2,issued=548,consumed=547,
            issue_limit=548,issue_index=0,consume_index=547,pending_job_producer=712,pending_job_consumer=711,
            result_fifo_producer=711,result_fifo_consumer=711,tdma_frame=frame,validation_count=validation,
            dtirq_requests=requests,fifo_producer=producer,fifo_consumer=consumer,empty_credit_boundary=True,credit_limit=548).items())
        and job.get('native_marker_observation',{}).get('marker_count')==179
        and triplet.get('epoch')==(frame,validation,requests) and triplet.get('empty_boundary') is True
        and triplet.get('gain_table_digest')==table and triplet.get('current_output_count')==548
        and triplet.get('current_channels')==(882,883,884,885) and triplet.get('current_gains')==(164,164,164,164)
        and latest.get('job_serial')==2 and latest.get('job_logical_serial')==548
        and latest.get('global_request_serial')==712 and latest.get('stage')==last_stage
        and (latest.get('address'),latest.get('pc'))==READS[last_stage][:2]
        and latest.get('value')==0 and latest.get('channel')==885 and latest.get('gain')==gain
        and latest.get('device_tick')==owner._input_last_tick and type(owner._input_last_tick) is int
        and owner._input_last_tick//32//5000==frame and owner._input_last_tick<=owner._clock(),
        'stored first empty credit input lost its actual historical command, frame, gain or retained timing source')
