"""Observe the cancelled old job's real software end/free callback.

No DSP record changes state, and this observer supplies no input or completion.
"""
from copy import deepcopy
import hashlib
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS
from .native_receive_job_cancellation import digest

ENTRY,RETURN=0x080F8288,0x0819A8BC
FREE,FREE_RETURN=0x0819ACEC,0x080F829A
WINDOWS=((ENTRY,0x1C),(0x0819A872,0x4C),(0x0819ACEC,0x40))


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 cancelled-job software end: '+detail)


def _sources(owner):
    from .receive_job_epoch_inputs import validate_initial_inputs
    if owner._input_words==9:
        validate_initial_inputs(owner)
        first9_latest,first9_triplet=deepcopy(owner._input_latest),deepcopy(owner._input_triplet)
    else:
        from .receive_job_epoch_deferred import validate_retained_first9
        first9_latest,first9_triplet=validate_retained_first9(owner)
    _guard(owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        # This validates the immutable first-nine ancestor. Later live input
        # eligibility is checked by the phase owner, not by this old receipt.
        and 9<=owner._input_words<=3*2740 and owner._input_serial==1+owner._input_words//3
        and owner._input_stage==owner._input_words%3
        and 8<=len(owner._commits)<=len(owner._requests)==len(owner._pre_stores)<=2740,
        'only the observed old164 end after new first9 and eight actual new outputs is supported')
    original,cancel,old=owner._original_requests(),owner._cancel(),owner._original_receive()
    _guard(original.get('request_count')==original.get('pending_request_count')==164
        and digest(original['requests'])==owner._parents['original_request_history_sha256']
        and digest(cancel)==owner._parents['native_cancellation_sha256']
        and old.get('issued_test_words')==480
        and digest(old)==owner._input_context['original_completed_receive_sha256'],
        'software end cannot alter the separate pending requests or old spent input history')
    return dict(original_request_history_sha256=digest(original['requests']),
        native_cancellation_sha256=digest(cancel),original_completed_receive_sha256=digest(old),
        new_output_history_sha256=digest((owner._requests[:8],owner._pre_stores[:8],owner._commits[:8])),
        own_first_input_context_sha256=digest(owner._input_context),
        own_first9_latest_virtual_input=first9_latest,
        own_first9_triplet=first9_triplet,own_published_test_words=9)


def observe_native_end(owner,pc):
    if not owner.enabled or not owner._input_enabled or pc not in(ENTRY,FREE,FREE_RETURN,RETURN):return False
    current=owner._native_end
    if current is not None and current.get('returned') is not None:return False
    if pc!=ENTRY and current is None:return False
    if current is None:
        _guard(owner._input_words==9 and len(owner._requests)==len(owner._pre_stores)==len(owner._commits)==8
            and owner._pending_commit is None, 'a missed native old-job entry cannot be reconstructed later')
    sources=_sources(owner)
    for address,size in WINDOWS:owner._code(address,size)
    registers=[owner._regs(n) for n in range(16)];sp=registers[13];now=owner._clock()
    _guard(registers[15]==pc and type(sp) is int and not sp&3
        and 0x40000000<=sp<sp+0x80<=0x4000A000
        and type(now) is int and owner._commits[7]['device_tick']<=now,
        'native callback frame, current PC or chronology changed')
    queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
    _guard(queue[:7]==(0,0,0,0,0x44590,172,164) and queue[23:25]==(167,164)
        and all(queue[7+n%16]==0x44590 for n in range(164,172))
        and owner._ordinary(0x44590,44)==struct.pack('<11I',*JOB_CALLBACKS,548,2740,8,0,548,8,0,0)
        and owner._ordinary(0xBB620,8)==struct.pack('<2I',172,172),
        'the real old final result and new pending FIFO must precede software cleanup')
    frame_sha=hashlib.sha256(owner._ordinary(sp,0x80)).hexdigest()
    if pc==ENTRY:
        _guard(registers[0]==registers[4]==0x444CC and registers[1]==164
            and registers[2]==0x080F8289 and registers[5]==0x45850 and registers[14]==RETURN+1
            and owner._ordinary(0x444CC,44)==struct.pack('<11I',*JOB_CALLBACKS,548,164,164,164,548,164,164,0)
            and owner._ordinary(0x444C4,1)==b'\0' and owner._ordinary(0x6ACBC,1)==b'\1',
            'the exact native old-job end dispatch and shortened target are required')
        if current is not None:
            _guard(current.get('entry',{}).get('registers')==registers
                and current['entry'].get('frame_sha256')==frame_sha and current.get('source')==sources,
                'a paused native entry cannot be replaced by another callback')
            return False
        owner._native_end=dict(classification='CONFIRMED native old-job software end/free; no DSP completion',
            source=sources,entry=dict(pc=ENTRY,registers=registers,frame_sp=sp,frame_sha256=frame_sha,
                device_tick=now,old_job=0x444CC,effective_target=164,software_consumed=164),
            free_entry=None,free_return=None,returned=None)
        return True
    entry=current['entry']
    if pc in(FREE,FREE_RETURN):
        _guard(current.get('source')==sources and sp==entry['frame_sp']-16
            and registers[4]==0x444BC and now>entry['device_tick'],
            'native release call lost the real callback stack or original allocation pointer')
        if pc==FREE:
            _guard(registers[0]==0x444BC and registers[14]==FREE_RETURN+1
                and current.get('free_return') is None, 'only the native callback release call is supported')
            if current.get('free_entry') is not None:
                _guard(current['free_entry']['registers']==registers, 'paused release entry changed')
                return False
            current['free_entry']=dict(pc=FREE,registers=registers,device_tick=now,entry_sha256=digest(entry))
            return True
        free=current.get('free_entry')
        _guard(isinstance(free,dict) and now>free['device_tick'], 'release return has no actual preceding native call')
        if current.get('free_return') is not None:
            _guard(current['free_return']['registers']==registers, 'paused release return changed')
            return False
        current['free_return']=dict(pc=FREE_RETURN,registers=registers,device_tick=now,free_entry_sha256=digest(free))
        return True
    _guard(current.get('source')==sources and sp==entry['frame_sp'] and frame_sha==entry['frame_sha256']
        and registers[4:12]==entry['registers'][4:12] and isinstance(current.get('free_return'),dict)
        and now>current['free_return']['device_tick'],
        'native end/free did not return to its original dispatcher and saved caller frame')
    owner._native_end['returned']=dict(pc=RETURN,registers=registers,device_tick=now,entry_sha256=digest(entry))
    return True


def validate_native_end(owner):
    state=owner._native_end
    if state is None:return
    _guard(type(state) is dict, 'stored software end must be an actual callback receipt')
    sources=_sources(owner);entry=state.get('entry');returned=state.get('returned')
    _guard(type(state) is dict and state.get('source')==sources and type(entry) is dict
        and entry.get('pc')==ENTRY and entry.get('old_job')==0x444CC
        and entry.get('effective_target')==entry.get('software_consumed')==164
        and type(entry.get('registers')) is list and len(entry['registers'])==16
        and entry['registers'][0]==entry['registers'][4]==0x444CC and entry['registers'][1]==164
        and entry['registers'][2]==ENTRY+1 and entry['registers'][5]==0x45850
        and entry['registers'][13]==entry.get('frame_sp') and entry['registers'][14]==RETURN+1
        and entry['registers'][15]==ENTRY and type(entry.get('frame_sha256')) is str
        and len(entry['frame_sha256'])==64 and type(entry.get('device_tick')) is int
        and owner._commits[7]['device_tick']<=entry['device_tick']<=owner._clock(),
        'stored software end lost its actual original callback and immutable source')
    free,free_return=state.get('free_entry'),state.get('free_return')
    if free is not None:
        _guard(type(free) is dict and free.get('pc')==FREE and free.get('entry_sha256')==digest(entry)
            and type(free.get('registers')) is list and len(free['registers'])==16
            and free['registers'][0]==free['registers'][4]==0x444BC
            and free['registers'][13]==entry['frame_sp']-16 and free['registers'][14]==FREE_RETURN+1
            and free['registers'][15]==FREE and type(free.get('device_tick')) is int
            and entry['device_tick']<free['device_tick']<=owner._clock(), 'stored release call is not native')
    if free_return is not None:
        _guard(type(free_return) is dict and isinstance(free,dict) and free_return.get('pc')==FREE_RETURN
            and free_return.get('free_entry_sha256')==digest(free)
            and type(free_return.get('registers')) is list and len(free_return['registers'])==16
            and free_return['registers'][4]==0x444BC and free_return['registers'][13]==entry['frame_sp']-16
            and free_return['registers'][15]==FREE_RETURN and type(free_return.get('device_tick')) is int
            and free['device_tick']<free_return['device_tick']<=owner._clock(), 'stored release return is not native')
    if returned is not None:
        _guard(type(returned) is dict and returned.get('pc')==RETURN
            and returned.get('entry_sha256')==digest(entry)
            and type(returned.get('registers')) is list and len(returned['registers'])==16
            and returned['registers'][15]==RETURN and returned['registers'][13]==entry['frame_sp']
            and returned['registers'][4:12]==entry['registers'][4:12]
            and type(returned.get('device_tick')) is int
            and isinstance(free_return,dict) and free_return['device_tick']<returned['device_tick']<=owner._clock(),
            'stored software cleanup has no actual native return')
