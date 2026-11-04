"""One observed native profile1/2 pair; initial output stays owned."""
from copy import deepcopy
from collections import deque
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .dsp_runtime_audio_copy import WORD_COUNT, SOURCES, DESTINATIONS, STORE_PCS, CODE_WINDOWS, SAVED_RETURNS, _guard

PROFILE_SOURCES = tuple(a+WORD_COUNT*2 for a in SOURCES)
PROFILE_WINDOWS = (*CODE_WINDOWS, (0x081B5408,0x40))
KEYS = {'initial_registers','legacy_history_sha256','source_addresses','sources','frame_sp','frame',
        'bridge_proof','native_task','native_code_sha256','stores'}
ROW_KEYS = {'stage','index','address','width','value','pc','sp','r0','r1','r2','r3'}


def _uint(v, limit=0xFFFFFFFF):
    return type(v) is int and 0<=v<=limit


def _digest(v):
    return sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _initial_map(owner):
    return {destination+2*n:int.from_bytes(owner._sources[stage][2*n:2*n+2],'little')
            for stage,destination in enumerate(DESTINATIONS) for n in range(WORD_COUNT)}


def _legacy(owner, initial):
    _guard(type(owner._current_writes) is int and owner._current_writes==90
        and type(owner.total_writes) is int and owner.total_writes==90
        and type(owner.completed_copies) is int and owner.completed_copies==1
        and type(owner._sources) is tuple and len(owner._sources)==2
        and all(type(b) is bytes and len(b)==90 for b in owner._sources)
        and type(owner._frame) is bytes and len(owner._frame)==0x50
        and owner._frame[:12]==bytes(12) and _uint(owner._sp) and not owner._sp&3
        and all(int.from_bytes(owner._frame[o:o+4],'little')==v for o,v in SAVED_RETURNS)
        and type(initial) is dict and initial==_initial_map(owner)
        and all(type(k) is int and type(v) is int for k,v in initial.items()),
        'index1 requires the complete unchanged initial90 output and source/frame ownership')
    _guard(type(owner._history) is deque and owner._history.maxlen==16,
        'initial coefficient history container changed')
    history=list(owner._history)
    _guard(len(history)==1 and type(history[0]) is dict and type(history[0].get('sequence')) is int
        and history[0]==dict(sequence=1,frame_sp=owner._sp,
        source_sha256_le16=[sha256(b).hexdigest()for b in owner._sources]),
        'initial coefficient receipt or complete old source hashes changed')
    bridge=owner._bridge_proof
    _guard(type(bridge) is dict and set(bridge)=={'initial_total','runtime12_copies','runtime12_writes'}
        and all(type(v) is int for v in bridge.values()) and bridge['initial_total']==300
        and bridge['runtime12_copies']>0 and bridge['runtime12_writes']==12*bridge['runtime12_copies'],
        'initial coefficient copy lost its complete earlier bridge-output proof')
    return _digest(dict(writes=owner._current_writes,total=owner.total_writes,completed=owner.completed_copies,
        source_sha256=[sha256(b).hexdigest()for b in owner._sources],frame_sp=owner._sp,
        frame_sha256=sha256(owner._frame).hexdigest(),bridge=owner._bridge_proof,history=history,registers=initial))


def _sources(selection):
    return tuple(a+WORD_COUNT*2*selection for a in SOURCES)


def _selection(frame):
    if type(frame) is bytes and len(frame)==0x50:
        values=struct.unpack_from('<3I',frame)
        if values[0] in (1,2) and values==(values[0],)*3:return values[0]
    return None


def _frame(frame,selection=1):
    return (type(selection)is int and selection in (1,2) and type(frame) is bytes
        and len(frame)==0x50 and frame[:12]==struct.pack('<3I',selection,selection,selection)
        and int.from_bytes(frame[0x10:0x14],'little')==0x8330
        and all(int.from_bytes(frame[o:o+4],'little')==v for o,v in SAVED_RETURNS[:-1])
        and int.from_bytes(frame[0x4C:0x50],'little')==0x081B5437)


def _task(source, sp):
    return (type(source) is dict and set(source)=={'tcb','header','stack_base','stack_size','entry'}
        and all(_uint(source[k]) for k in ('tcb','stack_base','stack_size','entry'))
        and 0<source['tcb']<source['tcb']+0x60<=0x100000 and not source['tcb']&3
        and type(source['header']) is bytes and len(source['header'])==12
        and source['header'][:8]==b'KSATMED\0' and source['entry']==0x081ED355
        and 0<source['stack_base']<=sp<sp+0x50<=source['stack_base']+source['stack_size']<=0x100000)


def _hashes(owner, *, live=False):
    hashes=[]
    for a,n in PROFILE_WINDOWS:
        code=owner._image[a-0x08000000:a-0x08000000+n]
        _guard(len(code)==n and (not live or owner._ordinary(a,n)==code),
               'native index1 coefficient helper/selection/caller code changed')
        hashes.append(sha256(code).hexdigest())
    return hashes


def candidate(owner, stage, r0, r1):
    return owner._profile_copy is not None or (stage==0 and type(r0) is int and type(r1) is int
        and any((r0,r1)==(s[0]+2,s[1]) for s in (_sources(1),_sources(2))))


def _row(stage,index,value,sp,selection=1):
    sources=_sources(selection)
    address=DESTINATIONS[stage]+2*index
    regs=((sources[0]+2*(index+1),sources[1],index,address) if stage==0 else
          (index,sources[1]+2*(index+1),address,value))
    return dict(stage=stage,index=index,address=address,width=2,value=value,pc=STORE_PCS[stage],sp=sp,
                **dict(zip(('r0','r1','r2','r3'),regs)))


def write(owner,address,width,value,*,pc,sp,r0,r1,r2,r3):
    p=owner._profile_copy
    _guard(p is not None or owner._profile_copies is None,
        'later coefficient ledger cannot replace a missing first profile receipt')
    if p is not None:
        try:
            validate(owner)
        except ValueError:
            _guard(False,'the native index1 copy lost its retained initial/current store history')
    count=0 if p is None else len(p['stores'])
    if count==90:
        from .dsp_audio_copy_ledger import write as later_write
        return later_write(owner,address,width,value,pc=pc,sp=sp,r0=r0,r1=r1,r2=r2,r3=r3)
    _guard(count<90,'the observed native index1 pair is spent; later profile copies remain unknown')
    stage,index=divmod(count,WORD_COUNT)
    _guard(all(type(v) is int for v in (address,width,value,pc,sp,r0,r1,r2,r3))
        and not sp&3 and 0<sp<sp+0x50<=0x100000,'native profile MED stack/operands are not bounded ordinary data')
    frame=owner._ordinary(sp,0x50);selection=_selection(frame)
    _guard(_frame(frame,selection),'native profile descriptor, saved MED caller or source-selection frame changed')
    source_addresses=_sources(selection)
    _guard(all(type(v) is int for v in (address,width,value,pc,sp,r0,r1,r2,r3)) and 0<=value<=0xFFFF
        and dict(stage=stage,index=index,address=address,width=width,value=value,pc=pc,sp=sp,
                 r0=r0,r1=r1,r2=r2,r3=r3)==_row(stage,index,value,sp,selection),
        'index1 source/count/destination/width/store operands changed')
    _guard(owner._ordinary(0x8330,4)==struct.pack('<I',0x62374)
        and owner._ordinary(0x45BA8,1)==b'\1' and owner._ordinary(0x45C00,1)==b'\0',
        'native coefficient table/admission flags changed')
    hashes=_hashes(owner,live=True);bridge=owner._prior_bridge()
    tcb=int.from_bytes(owner._ordinary(0x40006594,4),'little')
    _guard(0<tcb<tcb+0x60<=0x100000 and not tcb&3,'native index1 TCB pointer is not ordinary RAM')
    task_data=owner._ordinary(tcb,0x60)
    task=dict(tcb=tcb,header=task_data[0x0C:0x18],stack_base=int.from_bytes(task_data[0x24:0x28],'little'),
              stack_size=int.from_bytes(task_data[0x30:0x34],'little'),entry=int.from_bytes(task_data[0x5C:0x60],'little'))
    _guard(_task(task,sp),'native index1 copy is not in the registered MED stack/entry')
    if p is None:
        initial=dict(owner.registers);legacy=_legacy(owner,initial)
        sources=tuple(owner._ordinary(a,90)for a in source_addresses)
        proposed=dict(initial_registers=initial,legacy_history_sha256=legacy,source_addresses=source_addresses,
            sources=sources,frame_sp=sp,frame=frame,bridge_proof=bridge,native_task=task,
            native_code_sha256=hashes,stores=[])
    else:
        _guard(p['frame_sp']==sp and p['frame']==frame and p['native_task']==task
            and p['source_addresses']==source_addresses
            and p['bridge_proof']==bridge and p['native_code_sha256']==hashes,
            'native index1 frame/task/bridge source changed during the pair')
        sources=p['sources'];proposed=p
    expected=sources[stage][2*index:2*index+2]
    _guard(owner._ordinary(source_addresses[stage]+2*index,2)==expected
        and value==int.from_bytes(expected,'little'),'native index1 source changed or bus value differs')
    row=_row(stage,index,value,sp,selection)
    proposed['stores'].append(row)
    owner.registers[address]=value  # Current authored map overlays only this observed store.
    owner._profile_copy=proposed
    return True


def validate(owner):
    p=owner._profile_copy
    if p is None:
        if owner._profile_copies is not None:
            raise ValueError('Later coefficient ledger has no retained first profile receipt')
        if owner._current_writes==90:
            if (type(owner._sources) is not tuple or len(owner._sources)!=2
                    or any(type(b) is not bytes or len(b)!=90 for b in owner._sources)
                    or type(owner.registers) is not dict or owner.registers!=_initial_map(owner)
                    or any(type(k) is not int or type(v) is not int for k,v in owner.registers.items())):
                raise ValueError('Current coefficient map changed without its owned profile-copy history')
        return
    try:
        _guard(owner.enabled is True and type(p) is dict and set(p)==KEYS,
               'index1 coefficient record has an invalid schema/capability')
        selection=_selection(p['frame'])
        _guard(p['legacy_history_sha256']==_legacy(owner,p['initial_registers'])
            and type(p['source_addresses']) is tuple and p['source_addresses']==_sources(selection or 0)
            and type(p['sources']) is tuple and len(p['sources'])==2
            and all(type(b) is bytes and len(b)==90 for b in p['sources'])
            and _uint(p['frame_sp']) and not p['frame_sp']&3 and _frame(p['frame'],selection)
            and _task(p['native_task'],p['frame_sp']) and type(p['native_code_sha256']) is list
            and p['native_code_sha256']==_hashes(owner),
            'index1 coefficient sources/frame/task/code or original90 provenance changed')
        bridge=p['bridge_proof']
        _guard(type(bridge) is dict and set(bridge)=={'initial_total','runtime12_copies','runtime12_writes'}
            and all(type(v) is int for v in bridge.values()) and bridge['initial_total']==300
            and bridge['runtime12_copies']>0 and bridge['runtime12_writes']==12*bridge['runtime12_copies'],
            'index1 coefficient request lost its native prior bridge output proof')
        rows=p['stores'];_guard(type(rows) is list and 1<=len(rows)<=90,'index1 store history is empty/truncated/overspent')
        current=dict(p['initial_registers'])
        for n,row in enumerate(rows):
            stage,index=divmod(n,45);value=int.from_bytes(p['sources'][stage][2*index:2*index+2],'little')
            expected=_row(stage,index,value,p['frame_sp'],selection)
            _guard(type(row) is dict and set(row)==ROW_KEYS and all(type(row[k]) is int for k in row)
                and row==expected,'index1 accepted store history changed or is out of order')
            current[row['address']]=row['value']
        from .dsp_audio_copy_ledger import validate as validate_later
        current=validate_later(owner,current)
        _guard(type(owner.registers) is dict and owner.registers==current
            and all(type(k) is int and type(v) is int for k,v in owner.registers.items()),
            'current authored coefficient map is stale or contains an unobserved value')
    except Trap as exc:
        raise ValueError('Invalid native index1 coefficient-copy history: '+str(exc)) from exc
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError('Incomplete native index1 coefficient-copy history') from exc


def snapshot(owner):
    p=owner._profile_copy
    selection=_selection(p['frame'])
    return dict(classification=f'CONFIRMED MCU index{selection} coefficient outputs; no DSP results or physical audio',
        source_indices=[selection,selection],native_selection=selection,sources=list(p['source_addresses']),destinations=list(DESTINATIONS),
        words_per_stage=45,writes=len(p['stores']),expected_writes=90,complete=len(p['stores'])==90,
        frame_sp=p['frame_sp'],native_frame_sha256=sha256(p['frame']).hexdigest(),
        captured_sha256_le16=[sha256(b).hexdigest()for b in p['sources']],
        accepted_stores=deepcopy(p['stores']),initial_history_sha256=p['legacy_history_sha256'],
        current_map_scope=f'observed index{selection} stores overlay retained initial values; physical readback UNKNOWN')
