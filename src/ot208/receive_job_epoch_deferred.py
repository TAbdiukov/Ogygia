"""First actual job2 deferred triplet, separately guarded from its first nine.

This finite helper supplies deliberately virtual zero words, not RF samples or
DSP completion. Its caller must explicitly select the existing job2 policy.
"""
from copy import deepcopy
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS
from .native_receive_job_cancellation import digest
from .receive_cold_job_context import request_pair
from .receive_job_epoch_inputs import _GuardView,POLICY_LABEL,initial_geometry,deferred_geometry
from .virtual_deferred_receive_underflow import READS
from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs,channel_for
from .virtual_receive_underflow import READ_PCS,READ_OFFSETS

PCS=tuple(row[1] for row in READS)


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 job2 first deferred underflow: '+detail)


class _View(_GuardView):
    @property
    def _regs(self):return self.owner._regs
    @property
    def _batch(self):return self.owner._input_batch
    _context=VirtualReceiveJobUnderflowInputs._context

    def _audio_active_proof(self):
        if self._ordinary(0x45BAC,40)==struct.pack('<10I',
                0x10,0,3,3,0x08184AF9,0x20040,0x080D97F5,0,0x08184AF9,0x20040):
            from .receive_active_first_tone import capture_active_first_tone
            callback=getattr(self.owner,'_audio_program',None)
            _guard(callable(callback),'active first tone requires its actual programming/wait source')
            source=callback()
            tone=source.get('keytone_start')if isinstance(source,dict)else None
            if isinstance(tone,dict) and tone.get('start_reply')is not None:
                from .receive_replied_first_tone import capture_replied
                return capture_replied(self,source)
            return capture_active_first_tone(self,source)
        return VirtualReceiveJobUnderflowInputs._audio_active_proof(self)

    def _audio_pending_off_proof(self):
        from .receive_pending_audio_off import capture_pending_off
        callback = getattr(self.owner, '_audio_stop', None)
        _guard(callable(callback), 'queued first WT off requires its actual optional source binding')
        return capture_pending_off(self, callback())

    def _audio_stopped_proof(self):
        from .receive_stopped_audio import capture_stopped
        callback = getattr(self.owner, '_audio_stop', None)
        _guard(callable(callback), 'native stopped transition requires its actual first-WT source binding')
        return capture_stopped(self, callback())

    def _audio_followup_pending_proof(self):
        from .receive_pending_first_tone import capture_pending_first_tone
        callback=getattr(self.owner,'_audio_program',None)
        _guard(callable(callback),'new pending first tone requires its real programming source binding')
        return capture_pending_first_tone(self,callback())

    @property
    def _afe_start(self):
        provider=getattr(self.owner._original_receive,'__self__',None)
        return getattr(provider,'_afe_start',None)

    @property
    def _vbi_notification(self):
        provider=getattr(self.owner._original_receive,'__self__',None)
        return getattr(provider,'_vbi_notification',None)


def _request(owner,serial):
    query=owner.request_snapshot_for(164+serial)
    request,pre,commit=(query.get(k) for k in('request','native_pre_store','native_commit'))
    _guard(query.get('enabled') is True and query.get('request_count')==query.get('pending_request_count')==len(owner._requests)
        and 8<=len(owner._requests)<=2740
        and isinstance(request,dict) and isinstance(pre,dict) and isinstance(commit,dict)
        and request.get('job_serial')==2 and request.get('job_logical_serial')==serial
        and request.get('logical_serial')==164+serial and request.get('slot')==(serial-1)%4
        and request.get('state')=='pending; DSP execution unsupported'
        and pre.get('request_sha256')==commit.get('request_sha256')==digest(request)
        and commit.get('pre_store_sha256')==digest(pre) and commit.get('pc')==0x080EE050
        and type(commit.get('device_tick')) is int and commit['device_tick']<owner._clock(),
        'each deferred/current parameter requires its own actual accepted MCU command and commit')
    words=request.get('bsi_data_words');port=0x80220068+0x10*((serial-1)%4)
    _guard(isinstance(words,dict) and not(port in words and str(port) in words), 'historical gain code is ambiguous')
    code=words.get(port,words.get(str(port)))
    _guard(type(code) is int and 0<=code<=0xFFFFFFFF, 'historical native gain code is missing')
    return request,code


def validate_retained_first9(owner):
    """Verify the actual captured first-pass receipt after later words advance.

    This reads the immutable callback source. It never changes a live counter,
    creates a past timestamp, or substitutes an earlier owner state.
    """
    end=owner._native_end;context=owner._input_context
    _guard(type(end) is dict and type(context) is dict and type(end.get('source')) is dict,
        'later input needs the actual retained first-nine source receipt')
    frame,_,_=initial_geometry(owner)
    source=end['source'];latest=source.get('own_first9_latest_virtual_input');triplet=source.get('own_first9_triplet')
    _guard(type(latest) is dict and type(triplet) is dict and source.get('own_published_test_words')==9
        and context.get('policy')==POLICY_LABEL and context.get('native_job_generation')==1
        and context.get('initial_output_batch_sha256')==digest(owner.initial_output_snapshot())
        and context.get('original_completed_receive_sha256')==source.get('original_completed_receive_sha256')
        and context.get('original_request_history_sha256')==source.get('original_request_history_sha256')
        and context.get('native_cancellation_sha256')==source.get('native_cancellation_sha256')
        and context.get('native_marker_observation',{}).get('marker_count')==42
        and context.get('first_device_tick')==owner._input_first_tick,
        'retained first-pass source cannot be reconstructed or rebased to deferred time')
    record,code=_request(owner,3)
    from .receive_job_epoch_pipeline import gain_for
    gain,table=gain_for(owner,3,code)
    _guard(latest.get('job_serial')==2 and latest.get('job_logical_serial')==3
        and latest.get('global_request_serial')==167 and latest.get('stage')==2 and latest.get('value')==0
        and latest.get('address')==0x500000A0+64+READ_OFFSETS[2] and latest.get('pc')==READ_PCS[2]
        and latest.get('channel')==2 and latest.get('gain')==gain
        and triplet.get('request_sha256')==digest(record) and triplet.get('gain_table_digest')==table
        and type(triplet.get('frame_sp')) is int and not triplet['frame_sp']&3
        and 0x40000000<=triplet['frame_sp']<triplet['frame_sp']+0x80<=0x4000A000
        and type(latest.get('device_tick')) is int and owner._commits[3]['device_tick']<owner._input_first_tick
        and latest['device_tick']//32//5000==frame
        and owner._input_first_tick<=latest['device_tick']<end['entry']['device_tick']<=owner._input_last_tick,
        'retained last immediate word lost its actual own request, native table, frame or chronology')
    return deepcopy(latest),deepcopy(triplet)


def _job(owner,view):
    queue=view._words_at(0x45850,25)
    _guard(view._words_at(0x44590,11)==(*JOB_CALLBACKS,548,2740,12,3,548,12,3,0)
        and view._ordinary(0x44588,1)==view._ordinary(0x6ACBC,1)==b'\1'
        and queue[:7]==(0,0,0,0,0x44590,176,167) and queue[23:25]==(167,167)
        and all(queue[7+n%16]==0x44590 for n in range(167,176))
        and view._words_at(0xBB620,2)==(176,172)
        and view._words_at(0x6AE5C,2)==(0x44590,0x1583D0)
        and view._ordinary(0x458B4+6*(166%4),6)==struct.pack('<3H',0,0,2),
        'own consumed3 and the actual next queued native batch must precede deferred result4')
    return dict(job_serial=2,issued=12,consumed=3,issue_limit=548,issue_index=12,consume_index=3,
        pending_job_producer=176,pending_job_consumer=167,result_fifo_producer=167,result_fifo_consumer=167,
        native_old_job_end_sha256=digest(owner._native_end))


def read_deferred_input(owner,address,width,*,pc,sp,timing_snapshot,marker_snapshot,enabled=False,r2=None):
    if type(enabled) is not bool:raise ValueError('Job2 deferred selection must be explicit boolean')
    if not enabled or not owner.enabled or pc not in PCS:return None
    stage=owner._input_stage
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and owner._input_serial==4 and type(stage) is int and 0<=stage<=2
        and owner._input_words==9+stage and len(owner._requests)==len(owner._commits)==8
        and owner._pending_commit is None and owner._native_end is not None
        and isinstance(owner._native_end.get('returned'),dict),
        'only the observed first deferred triplet after actual native old-job cleanup is admitted')
    _guard(type(address) is int and type(width) is int and width==2
        and (address,pc)==READS[stage][:2], 'only the exact next deferred H16 consumer is supported')
    if stage==0:
        owner.validate_state()  # Once per triplet: the actual retained sources, not a mutable cache.
    view=_View(owner);request,code=_request(owner,4);gain,table=view._gain_proof(code)
    first_sp,channels,gains,pending,active,omitted=view._context(pc,sp,8,3,gain)
    _guard(pending is active is omitted is False, 'new audio-flag/marker branches require independent evidence')
    current_gains=[]
    for serial in range(5,9):
        _,current_code=_request(owner,serial)
        current_gains.append(view._gain_proof(current_code,logical_serial=serial)[0])
    _guard(gains==tuple(current_gains), 'current new gains cannot borrow the older deferred parameter receipt')
    job=_job(owner,view)
    timing,marker=timing_snapshot(),marker_snapshot();events=timing.get('timed_events',{})
    now=owner._clock();total=events.get('total_qbits');counter=timing.get('counter')
    request_event=events.get('dsp_interrupt_request',{});counts=request_event.get('event_counts',{})
    frame=total//5000 if type(total) is int else None;validation=events.get('validation_count')
    expected_frame,expected_producer,expected_consumer=deferred_geometry(owner)
    _guard(type(now) is int and type(total) is int and total==now//32 and timing.get('last_instruction')==now
        and total%5000==counter and 3382<=counter<4941
        and frame==expected_frame and validation==frame+1
        and events.get('enabled')==0x3007 and request_event.get('enabled') is True
        and request_event.get('asserted') is False and request_event.get('pulse_end_qbit') is None
        and request_event.get('programmed_position')==request_event.get('active_position')==2
        and counts.get('asserted')==counts.get('withdrawn')==44
        and owner._native_end['returned']['device_tick']<now,
        'the real next DTIRQ request/withdrawal, original clock and later callback epoch are required')
    request_pair(timing,frame)
    observation=VirtualReceiveJobUnderflowInputs._marker_observation(view,marker)
    _guard(observation['marker_count']==owner._input_context['native_marker_observation']['marker_count']+1==43,
        'deferred result requires actual consumption of the prior marker plus a fresh native token')
    fifo=view._words_at(0xB9E3C,2)
    _guard(fifo==(expected_producer,expected_consumer), 'the actual later deferred callback FIFO changed')
    job.update(tdma_frame=frame,validation_count=validation,dtirq_requests=44,
        native_marker_observation=observation,fifo_producer=fifo[0],fifo_consumer=fifo[1],
        source_request_sha256=digest(request),source_initial_context_sha256=digest(owner._input_context),
        current_output_history_sha256=digest((owner._requests,owner._pre_stores,owner._commits)))
    if stage:
        _guard(owner._input_last_job==job and owner._input_triplet.get('request_sha256')==digest(request)
            and owner._input_triplet.get('gain_table_digest')==table,
            'one deferred triplet changed its actual request, source, frame or timing')
    else:
        owner._input_triplet=dict(first_sp=first_sp,request_sha256=digest(request),gain_table_digest=table,
            coexisting_audio_request=False,coexisting_active_audio_state=False,audio_marker_omitted=False)
        owner._input_last_job=job
    owner._input_latest=dict(job_serial=2,job_logical_serial=4,global_request_serial=168,
        stage=stage,address=address,pc=pc,value=0,channel=channel_for(4),gain=gain,device_tick=now,
        classification='DELIBERATE VIRTUAL test word; physical samples and companion meanings UNKNOWN')
    owner._input_last_tick=now;owner._input_words+=1;owner._input_stage+=1
    if owner._input_stage==3:owner._input_stage=0;owner._input_serial+=1
    return 0


def validate_deferred_inputs(owner):
    """Validate only the captured first deferred pass; later words remain strict."""
    words,stage,serial=owner._input_words,owner._input_stage,owner._input_serial
    _guard(all(type(n) is int for n in(words,stage,serial)) and 9<words<=12
        and serial==1+words//3 and stage==words%3, 'deferred budget/order changed')
    request,code=_request(owner,4);gain,table=_View(owner)._gain_proof(code)
    job,triplet,latest=owner._input_last_job,owner._input_triplet,owner._input_latest
    frame,producer,consumer=deferred_geometry(owner)
    last_stage=(words-10)%3
    _guard(type(job) is dict and type(triplet) is dict and type(latest) is dict
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and job.get('current_output_history_sha256')==digest((owner._requests,owner._pre_stores,owner._commits))
        and job.get('source_request_sha256')==triplet.get('request_sha256')==digest(request)
        and all(job.get(k)==v for k,v in dict(job_serial=2,issued=12,consumed=3,issue_limit=548,
            issue_index=12,consume_index=3,pending_job_producer=176,pending_job_consumer=167,
            result_fifo_producer=167,result_fifo_consumer=167,tdma_frame=frame,validation_count=frame+1,
            dtirq_requests=44,fifo_producer=producer,fifo_consumer=consumer).items())
        and job.get('native_marker_observation',{}).get('marker_count')==43
        and triplet.get('gain_table_digest')==table and type(triplet.get('first_sp')) is int
        and triplet['first_sp']==0x40005C38
        and latest.get('job_serial')==2 and latest.get('job_logical_serial')==4
        and latest.get('global_request_serial')==168 and latest.get('stage')==last_stage
        and (latest.get('address'),latest.get('pc'))==READS[last_stage][:2]
        and latest.get('value')==0 and latest.get('channel')==3 and latest.get('gain')==gain
        and latest.get('device_tick')==owner._input_last_tick
        and owner._input_last_tick//32//5000==frame
        and owner._native_end['returned']['device_tick']<owner._input_last_tick<=owner._clock(),
        'stored deferred word lost its own request, old cleanup, saved parameters or real FIFO/timing source')
