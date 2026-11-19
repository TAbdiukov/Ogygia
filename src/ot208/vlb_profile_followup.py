"""One opaque OR8 proof per actually completed later profile copy."""
from copy import deepcopy
from hashlib import sha256

from . import vlb_profile_set as base
from .dsp_audio_copy_ledger import receipt_sha256, _selection
from .dsp_audio_profile_copy import _row, _sources, _task, PROFILE_WINDOWS, ROW_KEYS
from .dsp_runtime_audio_copy import DESTINATIONS
from .opaque_vlb_set import ADDRESS, READ_PC, STORE_PC, FOLLOWING_PCS, KNOWN_MASK, _guard

KEYS = (base.KEYS-{'legacy_sha256'}) | {'predecessor_sha256','copy_ordinal','copy_receipt_sha256'}
COPY_KEYS = {'classification','ordinal','predecessor_sha256','receipt_sha256','native_selection',
    'source_indices','sources','destinations','frame_sp','native_frame_sha256','captured_sha256_le16',
    'writes','expected_writes','complete','accepted_stores'}


def _sha(value):
    return type(value)is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)


def _metadata(p,ordinal):
    try:
        selection = p['native_selection']
        if not(type(p)is dict and set(p)==COPY_KEYS and type(p['ordinal'])is int and p['ordinal']==ordinal
            and _sha(p['predecessor_sha256']) and _sha(p['receipt_sha256'])
            and type(p['classification'])is str and type(selection) is int and selection in (0, 1, 2)
            and type(p['source_indices'])is list and p['source_indices']==[selection, selection]
            and all(type(v)is int for v in p['source_indices'])
            and type(p['sources'])is list and p['sources']==list(_sources(selection))
            and all(type(v)is int for v in p['sources'])
            and type(p['destinations'])is list and p['destinations']==list(DESTINATIONS)
            and all(type(v)is int for v in p['destinations'])
            and base._uint(p['frame_sp']) and not p['frame_sp']&3 and _sha(p['native_frame_sha256'])
            and type(p['writes'])is int and 1<=p['writes']<=90
            and type(p['expected_writes'])is int and p['expected_writes']==90
            and type(p['complete'])is bool and p['complete']==(p['writes']==90)
            and type(p['accepted_stores'])is list and len(p['accepted_stores'])==p['writes']
            and type(p['captured_sha256_le16'])is list and len(p['captured_sha256_le16'])==2
            and all(_sha(v)for v in p['captured_sha256_le16'])):return False
        buffers=[bytearray(),bytearray()]
        for n,row in enumerate(p['accepted_stores']):
            stage,index=divmod(n,45);value=row.get('value')if type(row)is dict else None
            if not(base._uint(value,0xFFFF) and set(row)==ROW_KEYS and all(type(v)is int for v in row.values())
                and row==_row(stage,index,value,p['frame_sp'],selection)):return False
            buffers[stage].extend(value.to_bytes(2,'little'))
        return all(len(b)!=90 or sha256(b).hexdigest()==p['captured_sha256_le16'][n]
                   for n,b in enumerate(buffers))
    except (KeyError,TypeError,IndexError):return False


def _current(owner,source=None):
    _guard(callable(owner._current_copies),'followup OR8 requires its explicit current-copy source')
    source=owner._current_copies()if source is None else source
    _guard(type(source)is dict and type(source.get('subsequent_profile_copies'))is list
        and bool(source['subsequent_profile_copies']),'followup OR8 has no actual subsequent coefficient receipt')
    records=source['subsequent_profile_copies']
    _guard(all(_metadata(p,n+3) and (n==len(records)-1 or p['complete'])for n,p in enumerate(records))
        and source.get('current_profile_copy')==records[-1]
        and type(source.get('current_total_writes'))is int
        and source['current_total_writes']==180+sum(p['writes']for p in records),
        'followup OR8 current coefficient metadata is malformed/interleaved')
    historical=dict(source,current_total_writes=180)
    _guard(base._copy(owner,historical)
        and source['profile_copy']==owner._profile_set['copy']['profile_copy'],
        'followup OR8 lost the unchanged first coefficient profile')
    return records


def read(owner,address,width,*,pc,sp,r2):
    if owner._current_copies is None:return None
    if owner._known(ADDRESS)==0xFFFF:return None
    source=owner._current_copies()
    if type(source)is dict and 'subsequent_profile_copies'not in source:return None
    _guard(callable(owner._record_followup),'followup OR8 requires its distinct request publisher')
    try:base.validate(owner)
    except ValueError as exc:
        _guard(False,'followup OR8 lost its retained original/request history: '+str(exc))
    original=owner._profile_set
    _guard(original['step']is None and original['board_store']and original['global_store'],
        'followup OR8 cannot precede the original completed profile set')
    records=_current(owner,source);sets=owner._profile_sets
    n=0 if sets is None else len(sets)
    _guard((sets is None or sets[-1]['step']is None)and len(records)==n+1
        and records[-1]['complete'] and records[-1]['ordinal']==n+3,
        'same, skipped, partial or unobserved copy token cannot supply another OR8 read')
    _guard(all(type(v)is int for v in(address,width,pc,sp,r2))
        and (address,width,pc,r2)==(ADDRESS,2,READ_PC,ADDRESS)
        and not sp&3 and 0<sp<sp+0x50<=0x100000,'followup OR8 read/frame operands changed')
    regs=tuple(owner._registers(i)for i in range(16));frame=owner._ordinary(sp,0x50);copy=records[-1]
    _guard(all(base._uint(v)for v in regs)and regs[2]==ADDRESS and regs[13]==sp and regs[15]==READ_PC
        and _selection(frame)==copy['native_selection'] and copy['frame_sp']==sp
        and copy['native_frame_sha256']==sha256(frame).hexdigest()
        and owner._ordinary(0x8330,4)==(0x62374).to_bytes(4,'little')
        and owner._ordinary(0x45BA8,1)==b'\1'and owner._ordinary(0x45C00,1)==b'\0'
        and copy['captured_sha256_le16']==[sha256(owner._ordinary(a,90)).hexdigest()for a in copy['sources']],
        'followup OR8 actual profile source/frame differs from its owned copy')
    afe=owner._afe()
    _guard(base._iir(afe,3+n,2+n)and owner._known(ADDRESS)==KNOWN_MASK,
        'followup OR8 exact prior AFE requests/sets/unknown bit3 changed')
    hashes=[]
    for a,size in PROFILE_WINDOWS:
        owner._unchanged(a,size);hashes.append(sha256(owner._image[a-0x08000000:a-0x08000000+size]).hexdigest())
    tcb=int.from_bytes(owner._ordinary(0x40006594,4),'little')
    _guard(0<tcb<tcb+0x60<=0x100000 and not tcb&3,'followup OR8 TCB is outside ordinary RAM')
    data=owner._ordinary(tcb,0x60)
    task=dict(tcb=tcb,header=data[0xC:0x18],stack_base=int.from_bytes(data[0x24:0x28],'little'),
        stack_size=int.from_bytes(data[0x30:0x34],'little'),entry=int.from_bytes(data[0x5C:0x60],'little'))
    _guard(_task(task,sp),'followup OR8 no longer belongs to the actual MED task')
    previous=original if sets is None else sets[-1]
    p=dict(predecessor_sha256=receipt_sha256(previous),copy_ordinal=n+3,copy_receipt_sha256=copy['receipt_sha256'],
        registers=regs,frame=frame,native_task=task,native_code_sha256=hashes,copy=deepcopy(copy),
        afe_before=deepcopy(afe),step=0,last_pc=None,board_store=False,global_store=False,
        native_store=None,afe_after=None,instructions=[])
    if sets is None:owner._profile_sets=[p]
    else:sets.append(p)
    return 0  # A confined equivalence representative; physical bit3 is still unknown.


def observe_instruction(owner,pc,**values):
    n=len(owner._profile_sets)-1
    return base.observe_instruction(owner,pc,record=owner._profile_sets[-1],requests=4+n,sets=3+n,**values)


def write(owner,address,width,value,*,pc,sp):
    n=len(owner._profile_sets)-1;p=base._store(owner,address,width,value,pc,owner._profile_sets[-1])
    _guard(not p['board_store']and sp==p['registers'][13]and base._iir(owner._afe(),3+n,2+n)
        and owner._known(ADDRESS)==KNOWN_MASK and callable(owner._record_followup),
        'followup OR8 duplicate Board store/source/publisher changed')
    owner._record_followup(value=8,pc=STORE_PC,prior_requests=3+n,prior_sets=2+n)
    after=owner._afe()
    _guard(base._iir(after,4+n,3+n)and owner._known(ADDRESS)==KNOWN_MASK,
        'followup publisher changed unknown physical bit3 or wrong counters')
    p['board_store']=True;p['native_store']=dict(address=address,width=width,value=value,pc=pc)
    p['afe_after']=deepcopy(after)
    return True


def global_write(owner,address,width,value,*,pc):
    return base.global_write(owner,address,width,value,pc=pc,record=owner._profile_sets[-1])


def validate(owner):
    records=owner._profile_sets
    if records is None:return 0
    original=owner._profile_set
    _guard(type(records)is list and bool(records)and original['step']is None
        and original['board_store']and original['global_store'],
        'followup OR8 ledger has no completed original source')
    copies=_current(owner);previous=original;stores=0
    _guard(len(copies)>=len(records),'followup OR8 copy tokens are missing')
    hashes=[sha256(owner._image[a-0x08000000:a-0x08000000+size]).hexdigest()for a,size in PROFILE_WINDOWS]
    for index,p in enumerate(records):
        _guard(type(p)is dict and set(p)==KEYS and _sha(p['predecessor_sha256'])
            and p['predecessor_sha256']==receipt_sha256(previous)
            and type(p['copy_ordinal'])is int and p['copy_ordinal']==index+3
            and p['copy_receipt_sha256']==copies[index]['receipt_sha256']and p['copy']==copies[index]
            and p['copy']['complete'] and type(p['registers'])is tuple and len(p['registers'])==16
            and all(base._uint(v)for v in p['registers']) and p['registers'][2]==ADDRESS
            and p['registers'][15]==READ_PC and _selection(p['frame'])==p['copy']['native_selection']
            and p['copy']['frame_sp']==p['registers'][13]
            and p['copy']['native_frame_sha256']==sha256(p['frame']).hexdigest()
            and _task(p['native_task'],p['registers'][13])and base._iir(p['afe_before'],3+index,2+index)
            and type(p['native_code_sha256'])is list and p['native_code_sha256']==hashes
            and type(p['instructions'])is list and len(p['instructions'])<=4
            and type(p['board_store'])is bool and type(p['global_store'])is bool,
            'followup OR8 retained source/copy token/predecessor changed')
        for n,row in enumerate(p['instructions']):
            _guard(type(row)is dict and set(row)=={'pc','r0','r1','r2','cpsr','sp'}
                and all(type(v)is int for v in row.values()) and row['pc']==FOLLOWING_PCS[n]
                and row['r0']==(0 if n<2 else 8)and row['r1']==(p['registers'][1]if n==0 else 8)
                and row['r2']==ADDRESS and row['sp']==p['registers'][13]
                and base._uint(row['cpsr'])and row['cpsr']&0xF0000000==0x20000000
                and row['cpsr']&0x0FFFFFFF==p['instructions'][0]['cpsr']&0x0FFFFFFF,
                'followup OR8 retained instruction/flags changed')
        n=len(p['instructions'])
        _guard((type(p['step'])is int and p['step']==n and n<4 or p['step']is None and n==4)
            and p['last_pc']==(None if n==0 else FOLLOWING_PCS[n-1])
            and (index==len(records)-1 or n==4), 'followup OR8 cursor/order changed')
        if p['board_store']:
            _guard(p['native_store']==dict(address=ADDRESS,width=2,value=8,pc=STORE_PC)
                and all(type(v)is int for v in p['native_store'].values())
                and base._iir(p['afe_after'],4+index,3+index),'followup OR8 native publisher receipt missing')
            stores+=1
        else:_guard(p['native_store']is None and p['afe_after']is None,'unobserved followup store invented')
        _guard(not(p['board_store']or p['global_store'])or n>=3,'followup store precedes native convergence')
        if n==4:_guard(p['board_store']and p['global_store'],'followup OR8 lacks both store observations')
        previous=p
    return stores


def snapshots(owner):
    return [dict(classification='CONFIRMED fresh-copy OR8 equivalence/request; physical bit3 UNKNOWN',
        copy_ordinal=p['copy_ordinal'],copy_receipt_sha256=p['copy_receipt_sha256'],
        predecessor_sha256=p['predecessor_sha256'],sequence_pending=p['step']is not None,
        completed=p['step']is None,frame_sp=p['registers'][13],frame_sha256=sha256(p['frame']).hexdigest(),
        native_instructions=deepcopy(p['instructions']),board_store_observed=p['board_store'],
        global_store_observed=p['global_store'],native_store=deepcopy(p['native_store']))for p in owner._profile_sets]
