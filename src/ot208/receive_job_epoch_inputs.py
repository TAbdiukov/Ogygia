"""Candidate deliberate zero underflow for the observed second native job.

This module is not connected to Machine. Its explicit default-off entry point
currently supports only the first three immediate triplets of descriptor2.
"""
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS
from .dsp_runtime_request_epoch import validated_output_batch
from .native_receive_job_cancellation import digest
from .receive_cold_job_context import request_pair
from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs, channel_for
from .virtual_receive_underflow import READ_PCS, READ_OFFSETS

POLICY_LABEL='DELIBERATE VIRTUAL zero-underflow first9 for observed job2; no physical RF/DSP result'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 virtual receive-job2 underflow: '+detail)


def initial_geometry(owner):
    """Validate the first read's retained native clock/FIFO receipt.

    The live consumer proves its callback rows and fresh timing request before
    recording these values. A different persisted boot can reach that same
    consumer at a different absolute frame and FIFO cursor.
    """
    context,tick=owner._input_context,owner._input_first_tick
    _guard(type(context) is dict and type(tick) is int and tick>=0
        and context.get('first_device_tick')==tick,
        'the actual first-read clock receipt is missing')
    frame,validation,producer,consumer=(context.get(k) for k in
        ('tdma_frame','validation_count','fifo_producer','fifo_consumer'))
    _guard(all(type(n) is int for n in(frame,validation,producer,consumer))
        and frame==tick//32//5000 and validation==frame+1
        and 0<consumer<producer<=0xFFFFFFFF and producer-consumer==3,
        'the retained first-read timing epoch or native three-row FIFO changed')
    return frame,producer,consumer


def deferred_geometry(owner):
    """The native FIFO consumes the three retained marker/delimiter rows."""
    frame,producer,consumer=initial_geometry(owner)
    _guard(producer<=0xFFFFFFFF-3,
        'a wrapped first-deferred FIFO needs its own native evidence')
    return frame+1,producer+3,consumer+3


class _GuardView:
    """Pure guard helpers see actual new-job counters, without fake old history."""
    def __init__(self,owner):self.owner=owner
    @property
    def _image(self):return self.owner._image
    @property
    def _read(self):return self.owner._read
    @property
    def _serial(self):return self.owner._input_serial
    @property
    def _stage(self):return self.owner._input_stage
    @property
    def _triplet(self):return self.owner._input_triplet
    _ordinary=VirtualReceiveJobUnderflowInputs._ordinary
    _words_at=VirtualReceiveJobUnderflowInputs._words_at
    _code=VirtualReceiveJobUnderflowInputs._code
    _gain_proof=VirtualReceiveJobUnderflowInputs._gain_proof


def _request(owner):
    serial=owner._input_serial;global_serial=owner.global_output_base+serial
    query=owner.request_snapshot_for(global_serial)
    record,pre,commit=(query.get(k) for k in('request','native_pre_store','native_commit'))
    slot=(serial-1)%4
    _guard(query.get('enabled') is True and query.get('request_count')==query.get('pending_request_count')==4
        and isinstance(record,dict) and isinstance(pre,dict) and isinstance(commit,dict)
        and record.get('logical_serial')==global_serial and record.get('job_logical_serial')==serial
        and record.get('job_serial')==2 and record.get('native_job',{}).get('address')==0x44590
        and record.get('slot')==slot and record.get('command')==3 and record.get('width')==2
        and record.get('state')=='pending; DSP execution unsupported'
        and pre.get('request_sha256')==commit.get('request_sha256')==digest(record)
        and commit.get('pre_store_sha256')==digest(pre) and commit.get('pc')==0x080EE050
        and type(commit.get('device_tick')) is int and commit['device_tick']<owner._clock(),
        'the next new-job word requires its own actual accepted command and next-PC commit')
    words=record.get('bsi_data_words');port=0x80220068+0x10*slot
    _guard(isinstance(words,dict) and not(port in words and str(port) in words), 'captured gain code is missing or ambiguous')
    code=words.get(port,words.get(str(port)))
    _guard(type(code) is int and 0<=code<=0xFFFFFFFF, 'captured new-job gain code is unknown')
    return record,code


def _native(view,owner,address,width,pc,sp,expected_gain):
    serial,stage=owner._input_serial,owner._input_stage;slot=serial-1
    _guard(type(address) is int and type(width) is int and width==2 and type(pc) is int
        and pc==READ_PCS[stage] and address==0x500000A0+32*slot+READ_OFFSETS[stage]
        and type(sp) is int and not sp&3 and 0x40000000<=sp<sp+0x80<=0x4000A000,
        'only the exact next native first-pass halfword and frame are admitted')
    expected={0:0x500000A0+32*slot,1:0xBB544,2:0x500000A0 if stage==0 else 0,
              3:READ_OFFSETS[stage],4:slot,5:3,13:sp,15:pc}
    if stage==2:expected[6]=0
    _guard(all(type(owner._regs(n)) is int and owner._regs(n)==value for n,value in expected.items()),
        'native read operands or dependency on the preceding test word changed')
    for offset,value in((0x14,0xB9F28),(0x18,0xB9EE8),(0x2C,0x400018D1)):
        _guard(view._words_at(sp+offset,1)==(value,), 'native immediate caller frame changed')
    _guard(view._ordinary(0xBB544,12)==struct.pack('<HHII',0,2,5000,256)
        and view._ordinary(0xBB5FC,4)==bytes(range(4)) and view._ordinary(0xBB5F2,1)==b'\x04'
        and view._ordinary(0xB9F20,8)==struct.pack('<2I',0x0819A761,0x080EF275)
        and view._words_at(0xB9F3C,1)==(0x080EE571,), 'native batch/filler/converter or unsupported audio state changed')
    channels=struct.unpack('<4H',view._ordinary(0xBB5F4,8));gains=struct.unpack('<4h',view._ordinary(0xBB600,8))
    _guard(channels==tuple(channel_for(n) for n in range(1,5)) and gains[slot]==expected_gain
        and view._ordinary(0xBB61C,4)==struct.pack('<Hh',channels[3],gains[3]),
        'new current channel/gain or its native copied deferred parameters changed')
    if owner._input_batch is not None:
        _guard(channels==owner._input_batch['channels'] and gains==owner._input_batch['gains'], 'new batch parameters changed mid-pass')
    queue=view._words_at(0x45850,25)
    _guard(view._ordinary(0x44588,1)==view._ordinary(0x6ACBC,1)==b'\x01'
        and view._words_at(0x444CC,11)==(*JOB_CALLBACKS,548,164,164,163,548,164,163,0)
        and view._words_at(0x44590,11)==(*JOB_CALLBACKS,548,2740,8,0,548,8,0,0)
        and queue[:7]==(0,0,0,0,0x44590,172,163) and queue[23:25]==(164+slot,163)
        and queue[7+163%16]==0x444CC and all(queue[7+n%16]==0x44590 for n in range(164,172))
        and view._words_at(0xBB620,2)==(172,168)
        and view._words_at(0x6AE5C,2)==(0x44590,0x1583D0), 'new native job/FIFO is not this first committed batch')
    _guard(view._ordinary(0x458B4+6*((163+slot)%4),6)==struct.pack('<3H',0,0,2),
        'the actual preceding native callback has not published its result')
    producer,consumer=view._words_at(0xB9E3C,2)
    def row(index):return view._words_at(0xB9E44+8*(index%16),2)
    _guard(producer>consumer>0 and producer-consumer==3 and row(consumer-1)==(0x08183581,6)
        and tuple(row(consumer+n) for n in range(3))==((0x08197419,0),(0,0),(0x08183655,3)),
        'actual immediate callback/marker/delimiter/deferred FIFO changed')
    view._code()
    return channels,gains,producer,consumer


def _checked_initial_input(owner,address,width,*,pc,sp,timing_snapshot,marker_snapshot,enabled=False,r2=None):
    if type(enabled) is not bool:raise ValueError('New-job underflow selection must be explicit boolean')
    if not enabled or not owner.enabled or pc not in READ_PCS:return None
    _guard(owner.job_serial==2 and owner.job_address==0x44590 and owner.global_output_base==164
        and owner._invalid is None and 1<=owner._input_serial<=3 and 0<=owner._input_stage<=2
        and owner._input_words==3*(owner._input_serial-1)+owner._input_stage and owner._input_words<9,
        'only the first separate nine-word new-job test pass is currently supported')
    view=_GuardView(owner);record,gain_code=_request(owner)
    gain,table_digest=view._gain_proof(gain_code)
    channels,gains,producer,consumer=_native(view,owner,address,width,pc,sp,gain)
    timing,marker=timing_snapshot(),marker_snapshot();events=timing.get('timed_events',{})
    now=owner._clock();total=events.get('total_qbits');counter=timing.get('counter');validation=events.get('validation_count')
    request=events.get('dsp_interrupt_request',{});counts=request.get('event_counts',{})
    _guard(type(now) is int and type(total) is int and total==now//32 and timing.get('last_instruction')==now
        and type(counter) is int and total%5000==counter and 3382<=counter<4941
        and type(validation) is int and validation==total//5000+1
        and events.get('enabled')==0x3007 and request.get('enabled') is True and request.get('asserted') is False
        and request.get('pulse_end_qbit') is None and request.get('programmed_position')==request.get('active_position')==2
        and counts.get('asserted')==counts.get('withdrawn')==43,
        'actual first new-job timing request/withdrawal and current callback epoch are required')
    frame=total//5000;request_pair(timing,frame)
    observation=VirtualReceiveJobUnderflowInputs._marker_observation(view,marker)
    _guard(observation['marker_count']==42, 'the first new pass lost its actual retained marker and fresh pending request')
    initial=owner.initial_output_snapshot()
    if owner._input_context is None:
        _guard(owner._input_words==0 and owner._input_serial==1 and owner._input_stage==0, 'missing first new-input context cannot be reconstructed')
        owner.validate_state()
        old,cancel=owner._original_receive(),owner._cancel();records=owner._original_requests()['requests']
        validated_output_batch(initial,original_request_history_sha256=digest(records),
            last_original_request_sha256=digest(records[-1]),cancellation_snapshot=cancel)
        latest=old.get('latest_input',{})
        _guard(old.get('issued_test_words')==480 and old.get('next_logical_serial')==165 and old.get('next_word_index')==0
            and latest.get('logical_serial')==164 and latest.get('stage')==2 and latest.get('value')==0
            and old.get('native_job_state',{}).get('following_output_epoch_sha256')==digest(initial),
            'the original final triplet must have actually completed under its separate owner')
        context=dict(policy=POLICY_LABEL,
            initial_output_batch_sha256=digest(initial),original_completed_receive_sha256=digest(old),
            original_request_history_sha256=digest(records),native_cancellation_sha256=digest(cancel),
            native_job_generation=1,first_device_tick=now,tdma_frame=frame,validation_count=validation,fifo_producer=producer,fifo_consumer=consumer,
            native_marker_observation=observation)
    else:
        context=owner._input_context
        _guard(context.get('initial_output_batch_sha256')==digest(initial) and context.get('tdma_frame')==frame
            and context.get('validation_count')==validation and context.get('fifo_producer')==producer
            and context.get('fifo_consumer')==consumer and context.get('native_marker_observation')==observation,
            'one initial new-job pass changed its actual captured source/FIFO/timing/marker context')
    if owner._input_stage:
        _guard(owner._input_triplet['request_sha256']==digest(record) and owner._input_triplet['frame_sp']==sp,
            'one new triplet changed its own captured request/frame')
    return dict(record=record,gain=gain,table_digest=table_digest,channels=channels,gains=gains,context=context,now=now)


def preflight_first_input(owner,*,pc,sp,timing_snapshot,marker_snapshot):
    """Read-only selection guard; no input context, word or age is committed."""
    _guard(owner._input_words==0 and owner._input_serial==1 and owner._input_stage==0
        and owner._input_context is None, 'prospective input selection requires its actually unissued first consumer')
    return _checked_initial_input(owner,0x500000B0,2,pc=pc,sp=sp,timing_snapshot=timing_snapshot,
        marker_snapshot=marker_snapshot,enabled=True)


def read_initial_input(owner,address,width,*,pc,sp,timing_snapshot,marker_snapshot,enabled=False,r2=None):
    checked=_checked_initial_input(owner,address,width,pc=pc,sp=sp,timing_snapshot=timing_snapshot,
        marker_snapshot=marker_snapshot,enabled=enabled,r2=r2)
    if checked is None:return None
    record,gain,table_digest,channels,gains,context,now=(checked[k] for k in
        ('record','gain','table_digest','channels','gains','context','now'))
    if not owner._input_stage:
        owner._input_triplet=dict(request_sha256=digest(record),frame_sp=sp,gain_table_digest=table_digest)
        if owner._input_serial==1:owner._input_batch=dict(number=1,channels=channels,gains=gains)
    owner._input_context=context
    owner._input_latest=dict(job_serial=2,job_logical_serial=owner._input_serial,global_request_serial=164+owner._input_serial,
        stage=owner._input_stage,address=address,pc=pc,value=0,channel=channel_for(owner._input_serial),gain=gain,
        device_tick=now,classification='DELIBERATE VIRTUAL test word; physical samples and companion meanings UNKNOWN')
    if owner._input_first_tick is None:owner._input_first_tick=now
    owner._input_last_tick=now;owner._input_words+=1;owner._input_stage+=1
    if owner._input_stage==3:owner._input_stage=0;owner._input_serial+=1
    return 0


def validate_initial_inputs(owner):
    """Check the stored finite first pass, never derive a missing receipt."""
    words,serial,stage=owner._input_words,owner._input_serial,owner._input_stage
    if type(words) is int and 3285<words<=3288:
        from .receive_job_epoch_deferred import validate_retained_first9
        from .receive_job_epoch_empty_credit import validate_empty_credit_inputs
        validate_retained_first9(owner)
        validate_empty_credit_inputs(owner)
        return
    if type(words) is int and words>1644:
        from .receive_job_epoch_deferred import validate_retained_first9
        from .receive_job_epoch_pipeline import validate_pipeline_inputs
        validate_retained_first9(owner)
        validate_pipeline_inputs(owner)
        return
    if type(words) is int and words>1641:
        from .receive_job_epoch_deferred import validate_retained_first9
        from .receive_job_epoch_credit import validate_credit_inputs
        validate_retained_first9(owner)
        validate_credit_inputs(owner)
        return
    if type(words) is int and words>12:
        from .receive_job_epoch_deferred import validate_retained_first9
        from .receive_job_epoch_pipeline import validate_pipeline_inputs
        validate_retained_first9(owner)
        validate_pipeline_inputs(owner)
        return
    if type(words) is int and words>9:
        from .receive_job_epoch_deferred import validate_deferred_inputs,validate_retained_first9
        validate_retained_first9(owner)
        validate_deferred_inputs(owner)
        return
    _guard(all(type(value) is int for value in(words,serial,stage)) and 0<=words<=9
        and serial==1+words//3 and stage==words%3, 'new first-pass budget or word order changed')
    if words==0:
        _guard(all(value is None for value in(owner._input_context,owner._input_batch,owner._input_triplet,
            owner._input_latest,owner._input_first_tick,owner._input_last_tick)), 'unissued first pass has fabricated input receipts')
        return
    context,batch,triplet,latest=owner._input_context,owner._input_batch,owner._input_triplet,owner._input_latest
    _guard(all(type(value) is dict for value in(context,batch,triplet,latest)), 'missing actual first-input/triplet records')
    frame,_,_=initial_geometry(owner)
    initial=owner.initial_output_snapshot();old=owner._original_receive();original=owner._original_requests()['requests']
    _guard(context.get('policy')==POLICY_LABEL and context.get('initial_output_batch_sha256')==digest(initial)
        and context.get('original_completed_receive_sha256')==digest(old)
        and context.get('original_request_history_sha256')==digest(original)
        and context.get('native_cancellation_sha256')==digest(owner._cancel())
        and context.get('native_job_generation')==1
        and context.get('native_marker_observation',{}).get('marker_count')==42
        and type(owner._input_first_tick) is int and type(owner._input_last_tick) is int
        and context.get('first_device_tick')==owner._input_first_tick
        and owner._input_last_tick//32//5000==frame
        and owner._commits[3]['device_tick']<owner._input_first_tick<=owner._input_last_tick<=owner._clock()
        and batch.get('number')==1 and batch.get('channels')==tuple(channel_for(n) for n in range(1,5)),
        'stored new input lost its actual output/old-drain/FIFO/timing source')
    last_serial=serial if stage else serial-1;last_stage=stage-1 if stage else 2
    request=owner.request_snapshot_for(164+last_serial)['request']
    words=request['bsi_data_words'];port=0x80220068+0x10*(last_serial-1)
    gain,table_digest=_GuardView(owner)._gain_proof(words.get(port,words.get(str(port))),logical_serial=last_serial)
    _guard(latest.get('job_serial')==2 and latest.get('job_logical_serial')==last_serial
        and latest.get('global_request_serial')==164+last_serial and latest.get('stage')==last_stage
        and latest.get('value')==0 and latest.get('address')==0x500000A0+32*(last_serial-1)+READ_OFFSETS[last_stage]
        and latest.get('pc')==READ_PCS[last_stage] and latest.get('device_tick')==owner._input_last_tick
        and latest.get('channel')==channel_for(last_serial) and latest.get('gain')==gain
        and triplet.get('gain_table_digest')==table_digest and triplet.get('request_sha256')==digest(request),
        'stored last virtual word lost its own committed new-job command or native consumer')
