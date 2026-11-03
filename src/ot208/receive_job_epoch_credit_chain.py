"""Append-only CPU receipt for the observed next native job2 credit call.

The real add/clamp instructions perform every ordinary-memory write. This
observer supplies no sample, timing credit, DSP status, IRQ or completion.
"""
from copy import copy,deepcopy
import hashlib
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS,BPI_CREDIT_GAP,BPI_GAP_WINDOWS
from .native_receive_job_cancellation import digest
from .receive_job_epoch_credit_observer import ENTRY,STORE,COMMIT,CLAMP,EXIT,RETURN,PCS
from .receive_job_epoch_empty_credit import BOUNDARY,validate_empty_credit_inputs
from .receive_job_epoch_after_credit import returned_credit

KEY='native_credit_releases'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 native job2 credit chain: '+detail)


def _progress(owner):
    return dict(words=owner._input_words,serial=owner._input_serial,stage=owner._input_stage,
        latest=deepcopy(owner._input_latest),triplet=deepcopy(owner._input_triplet),
        job={k:deepcopy(v) for k,v in owner._input_last_job.items() if k!=KEY},
        batch=deepcopy(owner._input_batch))


def _gap(owner,bpi=None):
    sample=owner._requests[BOUNDARY-1]
    rows=owner._bpi_store_rows(sample['bpi_data_words'])+[dict(address=a,width=w,value=v) for a,w,v in BPI_CREDIT_GAP]
    bpi=owner._bpi() if bpi is None else bpi
    _guard(type(bpi) is dict and all(type(bpi.get(k)) is int and bpi[k]==v for k,v in
        dict(data_writes=6306,control_writes=15,event_enable_writes=33,opaque_enable_writes=11,
            pin_drive_configuration=7,immediate_output=0).items()) and bpi.get('active_slots')=={},
        'the actual second native BPI gap must precede the credit caller')
    owner._bpi_recent_suffix(bpi,rows)
    return dict({k:bpi[k] for k in('data_writes','control_writes','event_enable_writes','opaque_enable_writes',
        'pin_drive_configuration','immediate_output')},active_slots={},recent_writes=deepcopy(rows))


def _source(owner,bpi=None):
    validate_empty_credit_inputs(owner);first=returned_credit(owner)
    _guard(owner._input_words==3*BOUNDARY and owner._input_serial==BOUNDARY+1 and owner._input_stage==0
        and len(owner._requests)==len(owner._commits)==BOUNDARY and owner._pending_commit is None,
        'the full actual second empty result must precede this native credit call')
    gap=_gap(owner,bpi)
    return dict(first_native_credit_sha256=digest(first),owned_request_history_sha256=digest(owner._requests),
        owned_pre_store_history_sha256=digest(owner._pre_stores),owned_commit_history_sha256=digest(owner._commits),
        initial_input_context_sha256=digest(owner._input_context),native_old_job_end_sha256=digest(owner._native_end),
        predecessor_history_sha256=digest(owner._parents),empty_input_progress_sha256=digest(_progress(owner)),
        bpi_gap_history_sha256=digest(gap))


def _signed(word):return word-(1<<32) if word&0x80000000 else word


def observe_credit_instruction(owner,pc):
    if not owner.enabled or not owner._input_enabled or pc not in PCS:return False
    job=owner._input_last_job
    if not isinstance(job,dict) or owner._input_words<3*BOUNDARY:return False
    rows=job.get(KEY,())
    _guard(type(rows) is tuple and len(rows)<=1, 'only the observed next native credit receipt is supported')
    receipt=rows[-1] if rows else None
    if receipt is not None and receipt.get('returned') is not None:return False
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
        words=struct.unpack('<11I',owner._ordinary(0x44590,44));queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
        end=164+BOUNDARY
        _guard(regs[0]==4 and regs[1]==words[3] and regs[14]==RETURN+1 and regs[4]==0x6ACA0
            and owner._ordinary(0x6ACA0+0x1BC,4)==struct.pack('<I',0x44590)
            and words==(*JOB_CALLBACKS,548,2740,BOUNDARY,BOUNDARY,BOUNDARY,0,0,0)
            and queue[:7]==(0,0,0,0,0x44590,end,end) and queue[23:25]==(end,end)
            and owner._ordinary(0xBB620,8)==struct.pack('<2I',end,end),
            'actual registry, caller, wrap argument and fully consumed second interval changed')
        if receipt is not None:
            _guard(receipt['pre']['registers']==regs and receipt['pre']['frame_sha256']==frame
                and receipt['pre']['source']==source, 'paused native credit entry changed');return False
        pre=dict(pc=ENTRY,registers=regs,frame_sp=sp,frame_sha256=frame,device_tick=now,source=source,
            old_limit=words[7],target=words[4],requested_increment=regs[1],native_job_words=list(words),
            native_queue_words=list(queue),empty_input_progress=_progress(owner),bpi_gap=_gap(owner))
        job[KEY]=(*rows,dict(classification='CONFIRMED native CPU credit add/clamp; no DSP completion',
            pre=pre,store=None,commit=None,clamp=None,exit=None,returned=None))
        return True
    pre=receipt['pre'];summed=(pre['old_limit']+pre['requested_increment'])&0xFFFFFFFF
    _guard(pre['source']==source and sp==pre['frame_sp'] and frame==pre['frame_sha256']
        and regs[3:15]==pre['registers'][3:15] and regs[0]==0x44590 and regs[2]==summed,
        'one native leaf changed its source, caller frame or arithmetic operand')
    if pc==STORE:
        _guard(regs[1]==pre['requested_increment'] and owner._ordinary(0x445AC,4)==struct.pack('<I',pre['old_limit']),
            'pre-store requires the actual old native limit and observed increment')
        if receipt['store'] is not None:
            _guard(receipt['store']['registers']==regs, 'paused native store changed');return False
        receipt['store']=dict(pc=STORE,address=0x445AC,width=4,value=regs[2],registers=regs,
            device_tick=now,pre_sha256=digest(pre));return True
    if pc==COMMIT:
        _guard(isinstance(receipt['store'],dict) and regs[1]==pre['requested_increment']
            and owner._ordinary(0x445AC,4)==struct.pack('<I',summed), 'new limit has no actual store and next-PC value')
        if receipt['commit'] is not None:return False
        receipt['commit']=dict(pc=COMMIT,value=summed,device_tick=now,store_sha256=digest(receipt['store']));return True
    _guard(isinstance(receipt['commit'],dict) and regs[1]==pre['target'],
        'native target load and actual store commit are required')
    clamped=_signed(summed)>_signed(pre['target']);expected=pre['target'] if clamped else summed
    if pc==CLAMP:
        _guard(clamped and owner._ordinary(0x445AC,4)==struct.pack('<I',summed), 'unexpected native clamp store')
        if receipt['clamp'] is not None:return False
        receipt['clamp']=dict(pc=CLAMP,address=0x445AC,width=4,value=pre['target'],device_tick=now);return True
    _guard(owner._ordinary(0x445AC,4)==struct.pack('<I',expected) and (receipt['clamp'] is not None)==clamped,
        'actual add/clamp stores did not establish the returned ordinary limit')
    if pc==EXIT:
        if receipt['exit'] is not None:return False
        receipt['exit']=dict(pc=EXIT,value=expected,registers=regs,device_tick=now,
            commit_sha256=digest(receipt['commit']));return True
    _guard(pc==RETURN and isinstance(receipt['exit'],dict) and now>receipt['exit']['device_tick'],
        'credit return must execute the native BX to its original caller')
    receipt['returned']=dict(pc=RETURN,value=expected,registers=regs,device_tick=now,exit_sha256=digest(receipt['exit']))
    return True


def validate_credit_chain(owner):
    job=owner._input_last_job
    if not isinstance(job,dict) or KEY not in job:
        if owner._input_words==3*BOUNDARY:
            _guard(owner._ordinary(0x445AC,4)==struct.pack('<I',BOUNDARY),
                'a later RAM limit cannot reconstruct a missing native credit descriptor')
        return
    rows=job[KEY]
    _guard(type(rows) is tuple and len(rows)==1 and type(rows[0]) is dict, 'missing append-only native credit receipt')
    state=rows[0];pre=state.get('pre')
    _guard(type(pre) is dict and pre.get('pc')==ENTRY and pre.get('old_limit')==BOUNDARY
        and pre.get('target')==2740 and pre.get('requested_increment')==548
        and type(pre.get('bpi_gap')) is dict,
        'stored next credit lost its observed original entry/argument')
    p=pre.get('empty_input_progress')
    _guard(type(p) is dict and all(type(p.get(k)) is dict for k in('latest','triplet','job','batch')),
        'missing actual empty-input predecessor')
    _guard(type(owner._input_words) is int and owner._input_words>=3*BOUNDARY
        and type(owner._input_last_tick) is int and type(p['latest'].get('device_tick')) is int
        and owner._input_last_tick>=p['latest']['device_tick'],
        'current spent-input budget and chronology cannot precede the sealed empty predecessor')
    _guard(job.get('native_credit_release')==p['job'].get('native_credit_release'),
        'the original live first-credit receipt changed after the actual next entry')
    view=copy(owner)
    for field,key in(('_input_words','words'),('_input_serial','serial'),('_input_stage','stage'),
        ('_input_latest','latest'),('_input_triplet','triplet'),('_input_last_job','job'),('_input_batch','batch')):
        setattr(view,field,p.get(key))
    view._input_last_tick=p['latest'].get('device_tick')
    view._requests=owner._requests[:BOUNDARY];view._pre_stores=owner._pre_stores[:BOUNDARY]
    view._commits=owner._commits[:BOUNDARY];view._pending_commit=None
    _guard(pre.get('source')==_source(view,pre.get('bpi_gap')) and type(pre.get('registers')) is list
        and len(pre['registers'])==16 and pre['registers'][:2]==[4,548] and pre['registers'][4]==0x6ACA0
        and pre['registers'][13]==pre.get('frame_sp') and pre['registers'][14:]==[RETURN+1,ENTRY]
        and type(pre.get('frame_sp')) is int and not pre['frame_sp']&3
        and 0x40000000<=pre['frame_sp']<pre['frame_sp']+0x80<=0x4000A000
        and type(pre.get('frame_sha256')) is str and len(pre['frame_sha256'])==64
        and all(c in '0123456789abcdef' for c in pre['frame_sha256'])
        and pre.get('native_job_words')==list((*JOB_CALLBACKS,548,2740,BOUNDARY,BOUNDARY,BOUNDARY,0,0,0))
        and type(pre.get('native_queue_words')) is list and len(pre['native_queue_words'])==25
        and pre['native_queue_words'][:7]==[0,0,0,0,0x44590,1260,1260]
        and pre['native_queue_words'][23:]==[1260,1260]
        and type(pre.get('device_tick')) is int and p['latest']['device_tick']<pre['device_tick']<=owner._clock(),
        'stored next credit changed its actual frame, source, native queues or chronology')
    summed=(pre['old_limit']+pre['requested_increment'])&0xFFFFFFFF
    store,commit,exit,returned=(state.get(k) for k in('store','commit','exit','returned'))
    _guard(state.get('clamp') is None, 'an unobserved clamp branch remains strict')
    if store is not None:
        _guard(type(store) is dict and store.get('pc')==STORE and store.get('address')==0x445AC
            and store.get('width')==4 and store.get('value')==summed and store.get('pre_sha256')==digest(pre)
            and type(store.get('device_tick')) is int and pre['device_tick']<store['device_tick']<=owner._clock(),
            'stored next credit lost its actual pre-store witness')
    if commit is not None:
        _guard(type(commit) is dict and type(store) is dict and commit.get('pc')==COMMIT
            and commit.get('value')==summed and commit.get('store_sha256')==digest(store)
            and type(commit.get('device_tick')) is int and store['device_tick']<commit['device_tick']<=owner._clock(),
            'stored next credit has no actual next-PC commit')
    if exit is not None:
        _guard(type(exit) is dict and type(commit) is dict and exit.get('pc')==EXIT and exit.get('value')==summed
            and exit.get('commit_sha256')==digest(commit) and type(exit.get('device_tick')) is int
            and commit['device_tick']<exit['device_tick']<=owner._clock(), 'stored native exit lost its actual store commit')
    if returned is not None:
        _guard(type(returned) is dict and type(exit) is dict and returned.get('pc')==RETURN and returned.get('value')==summed
            and returned.get('exit_sha256')==digest(exit) and type(returned.get('device_tick')) is int
            and exit['device_tick']<returned['device_tick']<=owner._clock(), 'new limit lacks its original native return')
    for record,pc,r1 in((store,STORE,548),(exit,EXIT,2740),(returned,RETURN,2740)):
        if record is None:continue
        regs=record.get('registers')
        _guard(type(regs) is list and len(regs)==16 and regs[:3]==[0x44590,r1,summed]
            and regs[3:15]==pre['registers'][3:15] and regs[15]==pc,
            'a native credit stage lost its original caller and arithmetic registers')
    for address,size in((*BPI_GAP_WINDOWS,(ENTRY,0x20),(0x0819BA3C,0x24))):owner._code(address,size)
