"""One source-bound OR8 after the observed profile1 or speaker profile2 pair."""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .opaque_vlb_set import ADDRESS,READ_PC,STORE_PC,FOLLOWING_PCS,KNOWN_MASK,UNKNOWN_MASK,_guard
from .dsp_audio_profile_copy import PROFILE_WINDOWS,_frame,_selection,_sources,_task,_row,ROW_KEYS
from .dsp_runtime_audio_copy import DESTINATIONS

KEYS={'legacy_sha256','registers','frame','native_task','native_code_sha256','copy','afe_before',
      'step','last_pc','board_store','global_store','native_store','afe_after','instructions'}


def _uint(v,limit=0xFFFFFFFF):
    return type(v) is int and 0<=v<=limit


def _digest(v):
    return sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _legacy(owner):
    _guard(owner.enabled is True and owner._issued is True and owner._step is None
        and owner._board_store is True and owner._global_store is True and owner._last_pc==FOLLOWING_PCS[-1]
        and _uint(owner._sp) and not owner._sp&3 and _uint(owner._initial_r1)
        and type(owner._other_registers) is dict and set(owner._other_registers)==set((*range(3,13),14))
        and all(_uint(v) for v in owner._other_registers.values()),
        'the original completed OR8 request/source cannot be replaced')
    return _digest(dict(enabled=owner.enabled,issued=owner._issued,step=owner._step,sp=owner._sp,
        last_pc=owner._last_pc,board_store=owner._board_store,global_store=owner._global_store,
        initial_r1=owner._initial_r1,other_registers=owner._other_registers))


def _iir(afe,requests,sets):
    r=afe.get('iir_request') if type(afe) is dict else None
    expected=dict(enabled=True,requests=requests,native_zero_overwrites=0,known_mask=KNOWN_MASK,
        unknown_mask=UNKNOWN_MASK,current_bus_word=8,opaque_masked_clears=1,opaque_masked_sets=sets)
    return (type(r) is dict and all(type(r.get(k)) is type(v) and r[k]==v for k,v in expected.items())
        and type(afe.get('registers')) is dict and type(afe['registers'].get('80400018')) is int
        and afe['registers']['80400018']==8)


def _copy(owner,source):
    try:
        p=source['profile_copy']
        selection=p.get('native_selection') if type(p)is dict else None
        expected=dict(enabled=True,firmware_sha256=sha256(owner._image).hexdigest(),writes=90,
            expected_writes=90,complete=True,completed_copies=1,total_writes=90,current_total_writes=180)
        if not(type(source) is dict and all(type(source.get(k)) is type(v) and source[k]==v for k,v in expected.items())
            and type(p) is dict and type(p.get('source_indices'))is list
            and type(selection)is int and selection in (1,2)
            and all(type(v)is int for v in p['source_indices']) and p['source_indices']==[selection,selection]
            and type(p.get('sources'))is list and all(type(v)is int for v in p['sources'])
            and p['sources']==list(_sources(selection)) and type(p.get('destinations'))is list
            and all(type(v)is int for v in p['destinations']) and p['destinations']==list(DESTINATIONS)
            and type(p.get('writes')) is int and p['writes']==p['expected_writes']==90
            and p['complete'] is True and p['words_per_stage']==45 and _uint(p['frame_sp'])
            and type(p['accepted_stores']) is list and len(p['accepted_stores'])==90):return False
        buffers=[bytearray(),bytearray()]
        for n,row in enumerate(p['accepted_stores']):
            stage,index=divmod(n,45);value=row.get('value') if type(row) is dict else None
            if not(_uint(value,0xFFFF) and set(row)==ROW_KEYS and all(type(v) is int for v in row.values())
                   and row==_row(stage,index,value,p['frame_sp'],selection)):return False
            buffers[stage].extend(value.to_bytes(2,'little'))
        return p['captured_sha256_le16']==[sha256(b).hexdigest()for b in buffers]
    except (KeyError,TypeError,IndexError):return False


def read(owner,address,width,*,pc,sp,r2):
    if owner._profile_set is not None:return None
    if owner._known(ADDRESS)==0xFFFF:return None
    copies=owner._copies()
    if type(copies) is not dict or copies.get('profile_copy') is None:return None
    _guard(callable(owner._record_profile),'profile OR8 requires its distinct native request publisher')
    _guard(all(type(v) is int for v in (address,width,pc,sp,r2))
        and (address,width,pc,r2)==(ADDRESS,2,READ_PC,ADDRESS)
        and not sp&3 and 0<sp<sp+0x50<=0x100000,'profile OR8 read/frame operands changed')
    legacy=_legacy(owner);regs=tuple(owner._registers(n)for n in range(16))
    _guard(all(_uint(v)for v in regs) and regs[2]==ADDRESS and regs[13]==sp and regs[15]==READ_PC,
        'profile OR8 native register source is incomplete')
    afe=owner._afe();frame=owner._ordinary(sp,0x50)
    _guard(_iir(afe,2,1) and owner._known(ADDRESS)==KNOWN_MASK and _copy(owner,copies)
        and _frame(frame,_selection(frame))
        and copies['profile_copy']['native_selection']==_selection(frame)
        and copies['profile_copy']['frame_sp']==sp
        and copies['profile_copy']['native_frame_sha256']==sha256(frame).hexdigest(),
        'actual complete profile copy/matching MED selection/retained unknown-bit3 source is missing')
    hashes=[]
    for a,n in PROFILE_WINDOWS:
        owner._unchanged(a,n);hashes.append(sha256(owner._image[a-0x08000000:a-0x08000000+n]).hexdigest())
    tcb=int.from_bytes(owner._ordinary(0x40006594,4),'little')
    _guard(0<tcb<tcb+0x60<=0x100000 and not tcb&3,'profile OR8 TCB is outside ordinary RAM')
    data=owner._ordinary(tcb,0x60)
    task=dict(tcb=tcb,header=data[0xC:0x18],stack_base=int.from_bytes(data[0x24:0x28],'little'),
        stack_size=int.from_bytes(data[0x30:0x34],'little'),entry=int.from_bytes(data[0x5C:0x60],'little'))
    _guard(_task(task,sp),'profile OR8 no longer belongs to the actual MED stack/entry')
    owner._profile_set=dict(legacy_sha256=legacy,registers=regs,frame=frame,native_task=task,
        native_code_sha256=hashes,copy=deepcopy(copies),afe_before=deepcopy(afe),step=0,last_pc=None,
        board_store=False,global_store=False,native_store=None,afe_after=None,instructions=[])
    return 0  # Only bit3 is unknown; either0/8 converges to the identical OR8 result.


def observe_instruction(owner,pc,*,r0,r1,r2,cpsr,sp,record=None,requests=3,sets=2):
    p=owner._profile_set if record is None else record;step=p['step'];regs=p['registers']
    _guard(type(step) is int and 0<=step<4 and pc==FOLLOWING_PCS[step] and sp==regs[13],
        'profile OR8 instruction order/frame changed')
    owner._unchanged(pc,2)
    _guard(all(type(v) is int for v in (pc,r0,r1,r2,cpsr,sp)) and r2==ADDRESS
        and all(owner._registers(n)==regs[n]for n in (*range(3,13),14))
        and cpsr&0xF0000000==0x20000000,'profile OR8 changed unrelated registers/flags')
    _guard(not p['instructions'] or cpsr&0x0FFFFFFF==p['instructions'][0]['cpsr']&0x0FFFFFFF,
        'profile OR8 changed execution mode/interrupt flags')
    expected_r0=0 if step<2 else 8;expected_r1=regs[1] if step==0 else 8
    _guard((r0,r1)==(expected_r0,expected_r1),'profile read representative escaped its native OR8 convergence')
    if step==3:
        _guard(p['board_store'] and p['global_store'] and _iir(owner._afe(),requests,sets)
            and owner._known(ADDRESS)==KNOWN_MASK,'profile OR8 lacks both native stores or learned physical bit3')
    p['instructions'].append(dict(pc=pc,r0=r0,r1=r1,r2=r2,cpsr=cpsr,sp=sp))
    p['last_pc']=pc;p['step']=None if step==3 else step+1


def _store(owner,address,width,value,pc,record=None):
    p=owner._profile_set if record is None else record
    _guard(p is not None and p['step']==3 and p['last_pc']==STORE_PC
        and all(type(v) is int for v in (address,width,value,pc))
        and (address,width,value,pc)==(ADDRESS,2,8,STORE_PC),'not the actual fresh profile OR8 store')
    return p


def write(owner,address,width,value,*,pc,sp):
    p=_store(owner,address,width,value,pc)
    _guard(not p['board_store'] and sp==p['registers'][13] and _iir(owner._afe(),2,1)
        and owner._known(ADDRESS)==KNOWN_MASK,'duplicate profile Board store or changed source/frame')
    owner._record_profile(value=8,pc=STORE_PC)
    after=owner._afe()
    _guard(_iir(after,3,2) and owner._known(ADDRESS)==KNOWN_MASK,'profile publisher changed physical knowledge or wrong counters')
    p['board_store']=True;p['native_store']=dict(address=address,width=width,value=value,pc=pc)
    p['afe_after']=deepcopy(after)
    return True


def global_write(owner,address,width,value,*,pc,record=None):
    p=_store(owner,address,width,value,pc,record)
    _guard(not p['global_store'],'duplicate independent profile store observation')
    p['global_store']=True


def validate(owner):
    p=owner._profile_set
    if p is None:
        if owner._profile_sets is not None:
            raise ValueError('Followup VLB ledger has no original profile receipt')
        source=owner._afe();request=source.get('iir_request')if type(source)is dict else None
        if type(request)is dict and type(request.get('opaque_masked_sets'))is int and request['opaque_masked_sets']>1:
            raise ValueError('AFE profile masked-set counter has no owned receipt')
        return
    try:
        _guard(type(p)is dict and set(p)==KEYS and p['legacy_sha256']==_legacy(owner)
            and type(p['registers'])is tuple and len(p['registers'])==16 and all(_uint(v)for v in p['registers'])
            and p['registers'][2]==ADDRESS and p['registers'][15]==READ_PC
            and _frame(p['frame'],_selection(p['frame'])) and _task(p['native_task'],p['registers'][13])
            and _copy(owner,p['copy']) and p['copy']['profile_copy']['frame_sp']==p['registers'][13]
            and p['copy']['profile_copy']['native_selection']==_selection(p['frame'])
            and p['copy']['profile_copy']['native_frame_sha256']==sha256(p['frame']).hexdigest()
            and _iir(p['afe_before'],2,1),'profile OR8 lost its retained native source/initial set')
        hashes=[sha256(owner._image[a-0x08000000:a-0x08000000+n]).hexdigest()for a,n in PROFILE_WINDOWS]
        _guard(type(p['native_code_sha256'])is list and p['native_code_sha256']==hashes
            and type(p['instructions'])is list and len(p['instructions'])<=4
            and type(p['board_store'])is bool and type(p['global_store'])is bool,'profile OR8 schema/code/history changed')
        for n,row in enumerate(p['instructions']):
            _guard(type(row)is dict and set(row)=={'pc','r0','r1','r2','cpsr','sp'}
                and all(type(v)is int for v in row.values()) and row['pc']==FOLLOWING_PCS[n]
                and row['r0']==(0 if n<2 else 8) and row['r1']==(p['registers'][1]if n==0 else 8)
                and row['r2']==ADDRESS and row['sp']==p['registers'][13]
                and _uint(row['cpsr']) and row['cpsr']&0xF0000000==0x20000000,
                'profile OR8 native instruction/flags history changed')
            _guard(row['cpsr']&0x0FFFFFFF==p['instructions'][0]['cpsr']&0x0FFFFFFF,
                'profile OR8 retained execution mode/interrupt flags changed')
        n=len(p['instructions'])
        _guard(type(p['step'])is int and p['step']==n and n<4 or p['step']is None and n==4,
            'profile OR8 instruction cursor differs from history')
        _guard(p['last_pc']==(None if n==0 else FOLLOWING_PCS[n-1]),'profile OR8 last native instruction changed')
        if p['board_store']:
            _guard(p['native_store']==dict(address=ADDRESS,width=2,value=8,pc=STORE_PC)
                and all(type(v)is int for v in p['native_store'].values()) and _iir(p['afe_after'],3,2),
                'profile OR8 request/publisher history is absent')
        else:_guard(p['native_store']is None and p['afe_after']is None,'unobserved profile OR8 store was invented')
        _guard(not(p['board_store']or p['global_store'])or n>=3,'profile OR8 store precedes its convergent instructions')
        if n==4:_guard(p['board_store']and p['global_store'],'profile OR8 completed without both stores')
        from .vlb_profile_followup import validate as validate_followups
        followup_stores=validate_followups(owner)
        current=owner._afe();iir=current.get('iir_request')if type(current)is dict else None
        _guard(type(iir)is dict and type(iir.get('opaque_masked_sets'))is int
            and iir['opaque_masked_sets']==(2 if p['board_store']else 1)+followup_stores
            and type(iir.get('requests'))is int and iir['requests']>=(3 if p['board_store']else 2)+followup_stores,
            'profile OR8 lost its current AFE request prefix')
        copies=owner._copies()
        _guard(_copy(owner,copies) and copies['profile_copy']==p['copy']['profile_copy'],
            'profile OR8 lost its original completed profile output receipt')
    except Trap as exc:raise ValueError('Invalid profile VLB OR8 receipt: '+str(exc))from exc
    except (KeyError,TypeError,IndexError,AttributeError)as exc:raise ValueError('Incomplete profile VLB OR8 receipt')from exc


def snapshot(owner):
    p=owner._profile_set
    return dict(classification='CONFIRMED native OR8 equivalence/request; physical bit3 UNKNOWN',
        issued=True,sequence_pending=p['step']is not None,completed=p['step']is None,
        frame_sp=p['registers'][13],frame_sha256=sha256(p['frame']).hexdigest(),
        profile_copy_sha256=_digest(p['copy']['profile_copy']),legacy_sha256=p['legacy_sha256'],
        representative=0,known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK,
        native_instructions=deepcopy(p['instructions']),board_store_observed=p['board_store'],
        global_store_observed=p['global_store'],native_store=deepcopy(p['native_store']),
        effects='bit3 remains unknown; no ADC/RF/DSP result, sound, completion or IRQ')
