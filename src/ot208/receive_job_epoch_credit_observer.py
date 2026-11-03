"""Actual CPU pre/store/commit/return receipt for job2's first credit call.

The original add/clamp instructions alone write the native limit. This observer
never changes ordinary memory, input credit, device status or a DSP request.
"""
from copy import deepcopy
import hashlib
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS,BPI_CREDIT_GAP,BPI_GAP_WINDOWS
from .native_receive_job_cancellation import digest
from .receive_job_epoch_credit import validate_credit_inputs
from .receive_job_epoch_deferred import validate_retained_first9
from .receive_job_epoch_pipeline import first_deferred,gain_for

ENTRY,STORE,COMMIT,CLAMP,EXIT,RETURN=0x0819A740,0x0819A74E,0x0819A750,0x0819A756,0x0819A758,0x0819BA4E
PCS=(ENTRY,STORE,COMMIT,CLAMP,EXIT,RETURN)
KEY='native_credit_release'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 native job2 credit release: '+detail)


def _progress(owner):
    return dict(latest=deepcopy(owner._input_latest),triplet=deepcopy(owner._input_triplet),
        job={k:deepcopy(v) for k,v in owner._input_last_job.items() if k!=KEY})


def _gap(owner,bpi_proof=None):
    rows=owner._bpi_store_rows(owner._requests[547]['bpi_data_words'])+[
        dict(address=a,width=w,value=v) for a,w,v in BPI_CREDIT_GAP]
    bpi=owner._bpi() if bpi_proof is None else bpi_proof
    _guard(isinstance(bpi,dict) and all(type(bpi.get(k)) is int and bpi[k]==v
        for k,v in dict(data_writes=3565,control_writes=12,event_enable_writes=27,
            opaque_enable_writes=9,pin_drive_configuration=7,immediate_output=0).items())
        and bpi.get('active_slots')=={}, 'the actual BPI gap outputs must precede this native credit caller')
    owner._bpi_recent_suffix(bpi,rows)
    return dict({k:bpi[k] for k in('data_writes','control_writes','event_enable_writes','opaque_enable_writes',
        'pin_drive_configuration','immediate_output')},active_slots={},recent_writes=deepcopy(rows))


def _source(owner,bpi_proof=None):
    validate_credit_inputs(owner);validate_retained_first9(owner)
    original,cancel,old=owner._original_requests(),owner._cancel(),owner._original_receive()
    _guard(owner._input_words==1644 and owner._input_serial==549 and owner._input_stage==0
        and len(owner._requests)==len(owner._commits)==548 and owner._pending_commit is None
        and original.get('request_count')==original.get('pending_request_count')==164
        and digest(original['requests'])==owner._parents['original_request_history_sha256']
        and digest(cancel)==owner._parents['native_cancellation_sha256']
        and old.get('issued_test_words')==480 and digest(old)==owner._input_context['original_completed_receive_sha256'],
        'actual empty input and immutable original/new request histories are required')
    gap=_gap(owner,bpi_proof)
    return dict(original_request_history_sha256=digest(original['requests']),native_cancellation_sha256=digest(cancel),
        original_completed_receive_sha256=digest(old),owned_request_history_sha256=digest(owner._requests[:548]),
        owned_commit_history_sha256=digest(owner._commits[:548]),initial_output_sha256=digest(owner.initial_output_snapshot()),
        initial_input_context_sha256=digest(owner._input_context),native_old_job_end_sha256=digest(owner._native_end),
        first_deferred_sha256=digest(first_deferred(owner)),empty_input_progress_sha256=digest(_progress(owner)),
        bpi_gap_history_sha256=digest(gap))


def _signed(word):return word-(1<<32) if word&0x80000000 else word


def observe_credit_instruction(owner,pc):
    if not owner.enabled or not owner._input_enabled or pc not in PCS:return False
    job=owner._input_last_job
    if not isinstance(job,dict) or owner._input_words<1644:return False
    receipt=job.get(KEY)
    if isinstance(receipt,dict) and receipt.get('returned') is not None:return False
    if pc!=ENTRY and receipt is None:return False
    _guard(owner._invalid is None, 'an invalidated epoch cannot manufacture a credit receipt')
    if pc==ENTRY and receipt is None:owner.validate_state()
    source=_source(owner)
    for address,size in((*BPI_GAP_WINDOWS,(ENTRY,0x20),(0x0819BA3C,0x24))):owner._code(address,size)
    regs=[owner._regs(n) for n in range(16)];sp=regs[13];now=owner._clock()
    _guard(regs[15]==pc and type(now) is int and now>=owner._input_last_tick and type(sp) is int
        and not sp&3 and 0x40000000<=sp<sp+0x80<=0x4000A000,
        'actual native credit PC/frame/device chronology changed')
    frame=hashlib.sha256(owner._ordinary(sp,0x80)).hexdigest()
    if pc==ENTRY:
        words=struct.unpack('<11I',owner._ordinary(0x44590,44))
        queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
        _guard(regs[0]==4 and regs[1]==words[3] and regs[14]==RETURN+1 and regs[4]==0x6ACA0
            and owner._ordinary(0x6ACA0+0x1BC,4)==struct.pack('<I',0x44590)
            and words==(*JOB_CALLBACKS,548,2740,548,548,548,0,0,0)
            and queue[:7]==(0,0,0,0,0x44590,712,712) and queue[23:25]==(712,712)
            and owner._ordinary(0xBB620,8)==struct.pack('<2I',712,712),
            'the actual registry/caller/job wrap argument and fully consumed first credit must match')
        if receipt is not None:
            _guard(receipt['pre']['registers']==regs and receipt['pre']['frame_sha256']==frame
                and receipt['pre']['source']==source, 'paused native credit entry changed')
            return False
        pre=dict(pc=ENTRY,registers=regs,frame_sp=sp,frame_sha256=frame,device_tick=now,source=source,
            old_limit=words[7],target=words[4],requested_increment=regs[1],native_job_words=list(words),
            native_queue_words=list(queue),empty_input_progress=_progress(owner),bpi_gap=_gap(owner))
        job[KEY]=dict(classification='CONFIRMED native CPU credit add/clamp; no DSP completion',pre=pre,
            store=None,commit=None,clamp=None,exit=None,returned=None)
        return True
    pre=receipt['pre'];summed=(pre['old_limit']+pre['requested_increment'])&0xFFFFFFFF
    _guard(pre['source']==source and sp==pre['frame_sp'] and frame==pre['frame_sha256']
        and regs[3:15]==pre['registers'][3:15] and regs[0]==0x44590 and regs[2]==summed,
        'one native leaf changed its actual source, caller frame or arithmetic operand')
    if pc==STORE:
        _guard(regs[1]==pre['requested_increment'] and owner._ordinary(0x445AC,4)==struct.pack('<I',pre['old_limit']),
            'pre-store requires the actual old native limit and observed increment')
        record=dict(pc=STORE,address=0x445AC,width=4,value=regs[2],registers=regs,device_tick=now,pre_sha256=digest(pre))
        if receipt['store'] is not None:
            _guard(receipt['store']['registers']==regs, 'paused native credit store changed');return False
        receipt['store']=record;return True
    if pc==COMMIT:
        _guard(isinstance(receipt['store'],dict) and regs[1]==pre['requested_increment']
            and owner._ordinary(0x445AC,4)==struct.pack('<I',summed),
            'new native limit has no actual store and next-PC value')
        if receipt['commit'] is not None:return False
        receipt['commit']=dict(pc=COMMIT,value=summed,device_tick=now,store_sha256=digest(receipt['store']))
        return True
    _guard(isinstance(receipt['commit'],dict) and regs[1]==pre['target'],
        'native target load and actual credit-store commit are required')
    clamped=_signed(summed)>_signed(pre['target']);expected=pre['target'] if clamped else summed
    if pc==CLAMP:
        _guard(clamped and owner._ordinary(0x445AC,4)==struct.pack('<I',summed),
            'clamp store must follow the actual signed comparison and first store')
        if receipt['clamp'] is not None:return False
        receipt['clamp']=dict(pc=CLAMP,address=0x445AC,width=4,value=pre['target'],device_tick=now)
        return True
    _guard(owner._ordinary(0x445AC,4)==struct.pack('<I',expected)
        and (receipt['clamp'] is not None)==clamped,
        'actual native add/clamp stores did not establish the returned ordinary limit')
    if pc==EXIT:
        if receipt['exit'] is not None:return False
        receipt['exit']=dict(pc=EXIT,value=expected,registers=regs,device_tick=now,commit_sha256=digest(receipt['commit']))
        return True
    _guard(pc==RETURN and isinstance(receipt['exit'],dict) and now>receipt['exit']['device_tick'],
        'credit return must execute the native BX to its original caller')
    receipt['returned']=dict(pc=RETURN,value=expected,registers=regs,device_tick=now,exit_sha256=digest(receipt['exit']))
    return True


def validate_credit_release(owner):
    job=owner._input_last_job
    if not isinstance(job,dict) or job.get(KEY) is None:
        if owner._input_words==1644:
            _guard(owner._ordinary(0x445AC,4)==struct.pack('<I',548),
                'a changed native limit cannot reconstruct a missing credit receipt')
        return
    state=job[KEY]
    if isinstance(state,dict) and state.get('returned') is not None:
        from .receive_job_epoch_after_credit import returned_credit
        returned_credit(owner)
        return
    _guard(type(state) is dict, 'stored credit must be a native receipt object')
    pre=state.get('pre')
    _guard(type(state) is dict and type(pre) is dict and pre.get('pc')==ENTRY
        and pre.get('old_limit')==548 and pre.get('target')==2740
        and pre.get('requested_increment')==548 and type(pre.get('registers')) is list
        and len(pre['registers'])==16 and pre['registers'][0]==4 and pre['registers'][1]==pre['requested_increment']
        and pre['registers'][4]==0x6ACA0 and pre['registers'][13]==pre.get('frame_sp')
        and pre['registers'][14]==RETURN+1 and pre['registers'][15]==ENTRY
        and type(pre.get('frame_sha256')) is str and len(pre['frame_sha256'])==64
        and all(c in '0123456789abcdef' for c in pre['frame_sha256'])
        and pre.get('native_job_words')==list((*JOB_CALLBACKS,548,2740,548,548,548,0,0,0))
        and type(pre.get('native_queue_words')) is list and len(pre['native_queue_words'])==25
        and pre['native_queue_words'][:7]==[0,0,0,0,0x44590,712,712]
        and pre['native_queue_words'][23:25]==[712,712] and type(pre.get('bpi_gap')) is dict
        and type(pre.get('device_tick')) is int and owner._input_last_tick<=pre['device_tick']<=owner._clock()
        and pre.get('source')==_source(owner,pre.get('bpi_gap')) and pre.get('empty_input_progress')==_progress(owner),
        'stored credit has no actual original native entry/source')
    summed=(pre['old_limit']+pre['requested_increment'])&0xFFFFFFFF;store=state.get('store');commit=state.get('commit')
    if store is not None:
        _guard(type(store) is dict and store.get('pc')==STORE and store.get('address')==0x445AC
            and store.get('width')==4 and store.get('value')==summed and store.get('pre_sha256')==digest(pre)
            and type(store.get('registers')) is list and len(store['registers'])==16
            and store['registers'][0:3]==[0x44590,pre['requested_increment'],summed]
            and store['registers'][3:15]==pre['registers'][3:15] and store['registers'][15]==STORE
            and type(store.get('device_tick')) is int and pre['device_tick']<store['device_tick']<=owner._clock(),
            'stored credit store is incomplete')
    if commit is not None:
        _guard(type(commit) is dict and isinstance(store,dict) and commit.get('pc')==COMMIT
            and commit.get('value')==summed and commit.get('store_sha256')==digest(store)
            and type(commit.get('device_tick')) is int and store['device_tick']<commit['device_tick']<=owner._clock(),
            'stored credit has no actual next-PC commit')
    clamped=_signed(summed)>_signed(pre['target']);expected=pre['target'] if clamped else summed
    _guard(state.get('clamp') is None if not clamped else isinstance(state.get('clamp'),dict),
        'stored clamp branch disagrees with native arithmetic')
    exit=state.get('exit');returned=state.get('returned')
    if exit is not None:
        _guard(type(exit) is dict and isinstance(commit,dict) and exit.get('pc')==EXIT and exit.get('value')==expected
            and exit.get('commit_sha256')==digest(commit) and type(exit.get('device_tick')) is int
            and type(exit.get('registers')) is list and len(exit['registers'])==16
            and exit['registers'][0:3]==[0x44590,pre['target'],summed]
            and exit['registers'][3:15]==pre['registers'][3:15] and exit['registers'][15]==EXIT
            and commit['device_tick']<exit['device_tick']<=owner._clock(), 'stored native exit lost its add/clamp commit')
    if returned is not None:
        _guard(type(returned) is dict and isinstance(exit,dict) and returned.get('pc')==RETURN
            and returned.get('value')==expected and returned.get('exit_sha256')==digest(exit)
            and type(returned.get('registers')) is list and len(returned['registers'])==16
            and returned['registers'][0:3]==[0x44590,pre['target'],summed]
            and returned['registers'][3:15]==pre['registers'][3:15] and returned['registers'][15]==RETURN
            and type(returned.get('device_tick')) is int and exit['device_tick']<returned['device_tick']<=owner._clock(),
            'stored new native limit has no actual return to the original caller')
