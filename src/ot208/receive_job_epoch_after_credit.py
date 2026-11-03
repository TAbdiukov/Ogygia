"""Fresh CPU outputs after the observed first native job2 credit return.

No replacement input, ACK, status or completion is supplied. Historical credit
and BPI receipts stay independent of the currently advancing native arrays.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS,JOB_WINDOWS,BPI_CREDIT_GAP,BPI_GAP_WINDOWS
from .native_receive_job_cancellation import digest
from .receive_job_epoch_pipeline import gain_for

KEY='native_credit_release'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 job2 output after native credit: '+detail)


def returned_credit(owner):
    """Validate the actual immutable first credit receipt, without rebasing it."""
    state=owner._input_last_job.get(KEY) if isinstance(owner._input_last_job,dict) else None
    _guard(type(state) is dict and type(state.get('pre')) is dict and type(state.get('returned')) is dict,
        'a new CPU batch requires the actual complete native credit return')
    pre=state['pre'];source=pre.get('source');p=pre.get('empty_input_progress')
    _guard(type(source) is dict and type(p) is dict and pre.get('pc')==0x0819A740
        and pre.get('old_limit')==548 and pre.get('target')==2740 and pre.get('requested_increment')==548
        and pre.get('native_job_words')==list((*JOB_CALLBACKS,548,2740,548,548,548,0,0,0))
        and type(pre.get('native_queue_words')) is list and len(pre['native_queue_words'])==25
        and pre['native_queue_words'][:7]==[0,0,0,0,0x44590,712,712] and pre['native_queue_words'][23:]==[712,712]
        and type(pre.get('registers')) is list and len(pre['registers'])==16
        and pre['registers'][0:2]==[4,548] and pre['registers'][4]==0x6ACA0
        and pre['registers'][13]==pre.get('frame_sp') and pre['registers'][14:]==[0x0819BA4F,0x0819A740]
        and type(pre.get('frame_sp')) is int and not pre['frame_sp']&3
        and 0x40000000<=pre['frame_sp']<pre['frame_sp']+0x80<=0x4000A000
        and type(pre.get('frame_sha256')) is str and len(pre['frame_sha256'])==64,
        'stored returned credit lost its original native dispatch/frame/limit')
    old,cancel,received=owner._original_requests(),owner._cancel(),owner._original_receive()
    _guard(old.get('request_count')==old.get('pending_request_count')==164
        and source.get('original_request_history_sha256')==digest(old['requests'])==owner._parents['original_request_history_sha256']
        and source.get('native_cancellation_sha256')==digest(cancel)==owner._parents['native_cancellation_sha256']
        and received.get('issued_test_words')==480 and source.get('original_completed_receive_sha256')==digest(received)
        and source.get('owned_request_history_sha256')==digest(owner._requests[:548])
        and source.get('owned_commit_history_sha256')==digest(owner._commits[:548])
        and source.get('initial_output_sha256')==digest(owner.initial_output_snapshot())
        and source.get('initial_input_context_sha256')==digest(owner._input_context)
        and source.get('native_old_job_end_sha256')==digest(owner._native_end)
        and source.get('empty_input_progress_sha256')==digest(p),
        'the recorded credit cannot adopt a later request/input/clock history')
    sample=owner._requests[547];words=sample['bsi_data_words'];port=0x80220098
    code=words.get(port,words.get(str(port)));gain,table=gain_for(owner,548,code)
    latest,triplet,job=(p.get(k) for k in('latest','triplet','job'))
    from .receive_job_epoch_first_empty_context import retained_geometry
    frame,validation,requests,_,_,_=retained_geometry(owner,job)
    _guard(all(type(v) is dict for v in(latest,triplet,job)) and latest.get('job_serial')==2
        and latest.get('job_logical_serial')==548 and latest.get('global_request_serial')==712
        and latest.get('stage')==2 and latest.get('value')==0 and latest.get('channel')==885 and latest.get('gain')==gain
        and latest.get('address')==0x50000118 and latest.get('pc')==0x0818367A
        and type(latest.get('device_tick')) is int and latest['device_tick']//32//5000==frame
        and type(pre.get('device_tick')) is int and latest['device_tick']<pre['device_tick']<=owner._clock()
        and triplet.get('request_sha256')==job.get('source_request_sha256')==digest(sample)
        and triplet.get('gain_table_digest')==table and triplet.get('epoch')==(frame,validation,requests)
        and triplet.get('empty_boundary') is True and triplet.get('current_output_count')==548
        and triplet.get('current_channels')==(882,883,884,885) and triplet.get('current_gains')==(164,164,164,164)
        and job.get('empty_credit_boundary') is True and job.get('credit_limit')==548
        and job.get('issued')==548 and job.get('consumed')==547 and job.get('issue_limit')==548
        and job.get('result_fifo_producer')==job.get('result_fifo_consumer')==711
        and job.get('native_old_job_end_sha256')==digest(owner._native_end)
        and job.get('source_initial_context_sha256')==digest(owner._input_context)
        and source.get('first_deferred_sha256')==digest(job.get('first_deferred_receipt'))
        and job.get('first_deferred_receipt')==owner._input_last_job.get('first_deferred_receipt'),
        'the actual empty548 input cannot be reconstructed from a later native limit')
    rows=owner._bpi_store_rows(sample['bpi_data_words'])+[dict(address=a,width=w,value=v) for a,w,v in BPI_CREDIT_GAP]
    gap=pre.get('bpi_gap')
    _guard(type(gap) is dict and gap.get('recent_writes')==rows and gap.get('active_slots')=={}
        and all(type(gap.get(k)) is int and gap[k]==v for k,v in dict(data_writes=3565,control_writes=12,
            event_enable_writes=27,opaque_enable_writes=9,pin_drive_configuration=7,immediate_output=0).items())
        and source.get('bpi_gap_history_sha256')==digest(gap), 'recorded native BPI gap is incomplete or changed')
    store,commit,exit,returned=(state.get(k) for k in('store','commit','exit','returned'))
    _guard(all(type(v) is dict for v in(store,commit,exit,returned)) and state.get('clamp') is None
        and all(type(v.get('device_tick')) is int for v in(store,commit,exit,returned))
        and store.get('pc')==0x0819A74E and store.get('address')==0x445AC and store.get('width')==4
        and store.get('value')==1096 and store.get('pre_sha256')==digest(pre)
        and commit.get('pc')==0x0819A750 and commit.get('value')==1096 and commit.get('store_sha256')==digest(store)
        and exit.get('pc')==0x0819A758 and exit.get('value')==1096 and exit.get('commit_sha256')==digest(commit)
        and returned.get('pc')==0x0819BA4E and returned.get('value')==1096 and returned.get('exit_sha256')==digest(exit)
        and pre['device_tick']<store['device_tick']<commit['device_tick']<exit['device_tick']<returned['device_tick']<=owner._clock(),
        'the actual ordinary1096 limit needs every observed native arithmetic/store/return stage')
    for record,pc,r1 in((store,0x0819A74E,548),(exit,0x0819A758,2740),(returned,0x0819BA4E,2740)):
        regs=record.get('registers')
        _guard(type(regs) is list and len(regs)==16 and regs[:3]==[0x44590,r1,1096]
            and regs[3:15]==pre['registers'][3:15] and regs[15]==pc,
            'a native credit stage lost its original caller and arithmetic registers')
    return state


def sources(owner):
    index=owner._pending_commit if owner._pending_commit is not None else len(owner._requests)
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and 548<=index<552 and owner._input_words==1644 and owner._input_serial==549 and owner._input_stage==0,
        'only the actual first fresh four CPU outputs after this returned credit are supported')
    returned_credit(owner)
    return owner._original_requests(),owner._cancel(),owner._original_receive(),owner._parents


def job_proof(owner,serial,producer):
    sources(owner);index=serial-164;state=returned_credit(owner)
    for address,size in((*JOB_WINDOWS,*BPI_GAP_WINDOWS,(0x0819A740,0x20))):owner._code(address,size)
    words=struct.unpack('<11I',owner._ordinary(0x44590,44));queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
    _guard(state['returned']['device_tick']<owner._clock()
        and words==(*JOB_CALLBACKS,548,2740,552,548,state['returned']['value'],4,0,0)
        and queue[:7]==(0,0,0,0,0x44590,716,712) and queue[23:25]==(712,712)
        and all(queue[7+n%16]==0x44590 for n in range(712,716)) and producer==716
        and owner._ordinary(0x6AE5C,8)==struct.pack('<2I',0x44590,0x1583D0)
        and owner._ordinary(0x44588,1)==owner._ordinary(0x6ACBC,1)==b'\1',
        'first new CPU producer/result/limit does not follow the actual returned native credit')
    return dict(address=0x44590,job_serial=2,job_logical_serial=index+1,issued=552,consumed=548,
        issue_limit=state['returned']['value'],issue_index=4,consume_index=0,pending_job_producer=716,
        pending_job_consumer=712,result_fifo_producer=712,result_fifo_consumer=712,scheduling_retired=False,
        predecessor_history_sha256=digest(owner._parents),native_credit_release_sha256=digest(state),
        own_published_test_words=1644,source_empty_input_sha256=digest(state['pre']['empty_input_progress']),
        classification='CONFIRMED fresh CPU output after actual native credit return; DSP request remains pending')


def bpi_prefix(owner,bpi,words,serial,job):
    state=returned_credit(owner);index=serial-164;previous=owner._requests[-1];cursor=previous['bpi_prefix_proof']
    first=index==548;gap=state['pre']['bpi_gap'];added=1 if first else 0
    _guard(548<=index<1096 and cursor.get('logical_serial')==serial
        and all(type(bpi.get(k)) is int and bpi[k]==gap[k] for k in('control_writes','event_enable_writes',
            'opaque_enable_writes','pin_drive_configuration','immediate_output'))
        and bpi.get('active_slots')=={} and bpi.get('data_writes')==cursor['data_writes']+5+added,
        'fresh native BPI prefix cannot reset its absolute cursor or invent another gap')
    current=owner._bpi_store_rows(words)
    owner._bpi_recent_suffix(bpi,(gap['recent_writes'] if first else [])+current)
    _guard(first or cursor.get('native_credit_release_sha256')==digest(state),
        'each following output must retain the same actually returned credit')
    return dict(cursor,logical_serial=serial+1,previous_data_writes=cursor['data_writes'],data_writes=bpi['data_writes'],
        intervening_data_writes=added,accounted_intervening_data_writes=1,gap_after_logical_serial=712,
        native_gap_history_sha256=digest(gap['recent_writes']+current) if first else cursor['native_gap_history_sha256'],
        native_credit_release_sha256=digest(state),predecessor_request_sha256=digest(previous),
        job_logical_serial=index+1,scope='actual native returned-credit BPI gap and fresh prefix; absolute cursor retained')


def validate_output(owner,index,record):
    state=returned_credit(owner);native=record.get('native_job');proof=record.get('bpi_prefix_proof')
    _guard(548<=index<552 and type(native) is dict and type(proof) is dict
        and native.get('native_credit_release_sha256')==proof.get('native_credit_release_sha256')==digest(state)
        and native.get('own_published_test_words')==1644
        and native.get('source_empty_input_sha256')==digest(state['pre']['empty_input_progress'])
        and state['returned']['device_tick']<record.get('accepted_device_tick',-1)
        and all(native.get(k)==v for k,v in dict(issued=552,consumed=548,issue_limit=1096,issue_index=4,
            consume_index=0,pending_job_producer=716,pending_job_consumer=712,result_fifo_producer=712,
            result_fifo_consumer=712).items())
        and proof.get('accounted_intervening_data_writes')==1 and proof.get('gap_after_logical_serial')==712
        and proof.get('intervening_data_writes')==(1 if index==548 else 0),
        'stored output lost its actual returned credit, empty input or absolute native BPI gap')
