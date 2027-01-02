"""Bounded observed CTIRQ1/2 recovery after cleaned local SIM transfers.

Every observation joins actual49 status/IDLE and native sleep/wake receipts.
No status, card data, publication, IRQ or DMA completion is supplied.
"""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .opaque_idle_emi_fence import ADDRESS, FLASH_POLICIES
from .opaque_idle_emi_recovery import OpaqueIdleEMIRecoveryRead, READ_PC, CLOBBER_PC
from .retired_sim_dma_fence import valid_receipt as _receipt_valid
from .retired_sim_dma_quiescence import (COMMANDS, LEGACY_OFF_TAG, LEGACY_RESET_TAG, startup_card_identity,
    retired_engine_source, valid_source)
from .sim_dma import live_dma_snapshot
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_sim_card import live_card_snapshot


LIMIT=512
CTIRQ2_V1='retired-local-sim139-ctirq2-recovery-v1'
CTIRQ1_V2='retired-local-sim139-ctirq1-recovery-v2'
GPT0_V3='retired-local-sim139-gpt0-recovery-v3'
SIM_OFF='retired-first-local-sim-deactivation-irq'
SIM_ATR='retired-first-local-sim-reactivation-irq'


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 fully retired SIM IRQ EMI recovery: '+detail)


def _int(v,lo=0,hi=0xFFFFFFFFFFFFFFFF):return type(v)is int and lo<=v<=hi


def _same(actual,expected):
    return type(actual)is dict and all(k in actual and type(actual[k])is type(v) and actual[k]==v
        for k,v in expected.items())


def _digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _source_valid(s):
    if type(s)is not dict:return False
    if s.get('tag')==GPT0_V3:return _gpt_source_valid(s)
    if s.get('tag') in (SIM_OFF, SIM_ATR):
        return _startup_source_valid(s)
    if s.get('tag')==CTIRQ2_V1:
        logical,count_key,extra=2,'tdma_ctirq2_count',set()
    elif s.get('tag')==CTIRQ1_V2 and type(s.get('ctirq_logical_source'))is int and s['ctirq_logical_source']==1:
        logical,count_key,extra=1,'tdma_selected_event_count',{'ctirq_logical_source'}
    else:return False
    hashes={'status_sha256','idle_fence_sha256','idle_request_sha256','idle_wake_sha256',
        'irq_observation_sha256','irq_sha256'}
    keys=hashes|{'tag','command_serial','status_ordinal','idle_discard_count','sleep_sequence',
        'wake_device_tick','retired_engine_source','tdma_pulse',
        'tdma_validation',count_key,'tdma_enabled','native_status_read_cpu',
        'native_status_read_tick','idle_request_store_tick'}|extra
    if(set(s)!=keys
        or not (_int(s.get('command_serial'),COMMANDS) or _int(s.get('command_serial'),2,2))
        or any(not _int(s.get(k),1)for k in('status_ordinal','idle_discard_count','sleep_sequence',
            'wake_device_tick','tdma_validation',count_key,'native_status_read_cpu','native_status_read_tick'))
        or not _int(s.get('idle_request_store_tick'),s['native_status_read_tick']+1,s['wake_device_tick']-1)
        or not _int(s.get('tdma_enabled'),1,0xFFFF)or not s['tdma_enabled']&(1<<logical)
        or any(type(s.get(k))is not str or len(s[k])!=64
            or any(c not in '0123456789abcdef'for c in s[k])for k in hashes)):
        return False
    if (not valid_source(s['retired_engine_source'])
            or s['command_serial']!=s['retired_engine_source']['command_serial']):return False
    pair=s['tdma_pulse'];pulse_keys={'kind','counter','total_qbits','instruction','logical_source','asserted'}
    if(type(pair)is not list or len(pair)!=2 or any(type(row)is not dict or set(row)!=pulse_keys for row in pair)):
        return False
    a,b=pair;position=a.get('counter')
    return(_int(position,0,4998)and _int(a.get('total_qbits'),1)and a['total_qbits']%5000==position
        and _same(a,dict(kind='ctirq_pulse',counter=position,instruction=s['wake_device_tick'],logical_source=logical,asserted=True))
        and _same(b,dict(kind='ctirq_pulse',counter=position+1,total_qbits=a['total_qbits']+1,
            instruction=s['wake_device_tick']+32,logical_source=logical,asserted=False)))



def _gpt_source_valid(s):
    hashes={'status_sha256','idle_fence_sha256','idle_request_sha256','idle_wake_sha256',
        'irq_observation_sha256','irq_sha256'}
    keys=hashes|{'tag','command_serial','status_ordinal','idle_discard_count','sleep_sequence',
        'wake_device_tick','retired_engine_source','gpt_expiration_count','gpt_timer',
        'native_status_read_cpu','native_status_read_tick','idle_request_store_tick'}
    timer=dict(channel=0,hardware_line=9,control=0xC000,period=9,prescaler=4,
        instructions_per_tick=34667,status=1,remaining=9,running=True,irq_asserted=True,
        expiry_phase_numerator=0)
    return(type(s)is dict and set(s)==keys and s.get('tag')==GPT0_V3
        and (_int(s.get('command_serial'),COMMANDS) or _int(s.get('command_serial'),2,2))
        and all(_int(s.get(k),1)for k in('status_ordinal','idle_discard_count','sleep_sequence',
            'wake_device_tick','gpt_expiration_count','native_status_read_cpu','native_status_read_tick'))
        and _int(s.get('idle_request_store_tick'),s['native_status_read_tick']+1,s['wake_device_tick']-1)
        and all(type(s.get(k))is str and len(s[k])==64 and all(c in '0123456789abcdef'for c in s[k])for k in hashes)
        and valid_source(s.get('retired_engine_source'))
        and s['command_serial']==s['retired_engine_source']['command_serial']
        and _same(s.get('gpt_timer'),timer)and set(s['gpt_timer'])==set(timer))


def _gpt_source(source,receipt,count,status,idle_fence,idle_sleep,irq,timers,device_tick):
    sequence=idle_sleep.get('requests');request=idle_sleep.get('last_request')
    wake=idle_sleep.get('last_wake');observation=idle_sleep.get('last_irq_observation');mask=1<<9
    _guard(_int(sequence,1)and _same(idle_sleep,dict(enabled=True,sleeping=False,
        sequence_pending=False,wakes=sequence,wake_checks=sequence,pending_request=None))
        and _same(request,dict(value=3,store_pc=0x40000F10,poststore_pc=0x40000F12,
            sequence=sequence,committed_cpsr=0xF3,stop_mcu=True,stop_ahb=True,
            frame_sp=idle_fence.get('last_frame_sp'),tcb_pointer=0x29798))
        and _int(request.get('store_time'),receipt['device_tick']+1,device_tick-1)
        and type(request.get('commit_time'))is int and request['commit_time']==request['store_time']
        and _same(wake,dict(sequence=sequence,request_sequence=sequence,eligible_mask=mask))
        and type(wake.get('hardware_lines'))is list and wake['hardware_lines']==[9]
        and _int(wake.get('time'),request['commit_time']+1,device_tick-1)
        and type(wake.get('elapsed_device_ticks'))is int
        and wake['elapsed_device_ticks']==wake['time']-request['commit_time']
        and _same(observation,dict(pending=0,asserted=mask,requests=mask,active=None,
            can_deliver=True,eligible_mask=mask,time=wake['time']))
        and _same(irq,dict(pending=0,asserted=mask,requests=mask,active=None,can_deliver=True))
        and type(irq.get('mask'))is int and irq['mask']==observation.get('mask')
        and type(irq.get('mode'))is int and irq['mode']==observation.get('mode'),
        'an actual new IDLE sleep and GPT0 level must explain this recovery')
    registers=timers.get('registers')if type(timers)is dict else None
    elapsed=device_tick-wake['time'];divisor=34667<<4
    _guard(type(registers)is dict and all(type(k)is int for k in registers)
        and _same(registers,{0:0xC000,4:9,0x14:4})
        and _same(timers,dict(last_clock=device_tick,instructions_per_tick=34667,status=1,irq_asserted=True))
        and type(timers.get('running'))is list and len(timers['running'])==2
        and all(type(v)is bool for v in timers['running'])and timers['running']==[True,False]
        and type(timers.get('remaining'))is list and len(timers['remaining'])==2
        and all(type(v)is int for v in timers['remaining'])and timers['remaining']==[9,0]
        and type(timers.get('expirations'))is list and len(timers['expirations'])==2
        and _int(timers['expirations'][0],1)and type(timers['expirations'][1])is int and timers['expirations'][1]==0
        and type(timers.get('phase_numerators'))is list and len(timers['phase_numerators'])==3
        and all(_int(v)for v in timers['phase_numerators'])
        and 0<=elapsed*16<divisor and timers['phase_numerators'][0]==elapsed*16
        and timers['phase_numerators'][1]==0,
        'fresh GPT0 status/configuration/expiration and exact elapsed phase must retain the real level wake')
    # A stable expiry-based record is rebuilt only after fresh current phase
    # validation. No observed clock, live timer or earlier receipt is rewritten.
    return dict(tag=GPT0_V3,command_serial=source['command_serial'],status_ordinal=receipt['ordinal'],
        idle_discard_count=count,sleep_sequence=sequence,wake_device_tick=wake['time'],
        native_status_read_cpu=receipt['instruction_clock'],native_status_read_tick=receipt['device_tick'],
        idle_request_store_tick=request['store_time'],retired_engine_source=source,
        status_sha256=_digest(status),idle_fence_sha256=_digest(idle_fence),
        idle_request_sha256=_digest(request),idle_wake_sha256=_digest(wake),
        irq_observation_sha256=_digest(observation),irq_sha256=_digest(irq),
        gpt_expiration_count=timers['expirations'][0],
        gpt_timer=dict(channel=0,hardware_line=9,control=0xC000,period=9,prescaler=4,
            instructions_per_tick=34667,status=1,remaining=9,running=True,irq_asserted=True,
            expiry_phase_numerator=0))

def _selected_counter(source):
    if source['tag'] in (SIM_OFF, SIM_ATR): return 3, source['wake_device_tick']
    if source['tag']==GPT0_V3:return 9,source['gpt_expiration_count']
    if source['tag']==CTIRQ2_V1:return 2,source['tdma_ctirq2_count']
    return source['ctirq_logical_source'],source['tdma_selected_event_count']


def _startup_source_valid(source):
    hashes = {'status_sha256', 'idle_fence_sha256', 'idle_request_sha256', 'idle_wake_sha256',
        'irq_observation_sha256', 'irq_sha256', 'published_card_sha256'}
    clocks = {'status_ordinal', 'idle_discard_count', 'sleep_sequence', 'wake_device_tick',
        'native_status_read_cpu', 'native_status_read_tick', 'idle_request_store_tick'}
    engine = source.get('retired_engine_source')
    return (set(source) == hashes | clocks | {'tag', 'command_serial', 'retired_engine_source'}
        and source['tag'] in (SIM_OFF, SIM_ATR) and _same(source, dict(command_serial=2))
        and all(_int(source[k], 1) for k in clocks)
        and all(type(source.get(k)) is str and len(source[k]) == 64
            and all(ch in '0123456789abcdef' for ch in source[k]) for k in hashes)
        and source['native_status_read_tick'] < source['idle_request_store_tick'] < source['wake_device_tick']
        and valid_source(engine) and engine['tag'] == (LEGACY_OFF_TAG if source['tag'] == SIM_OFF else LEGACY_RESET_TAG)
        and engine['pending_card_response_deadline'] == source['wake_device_tick'])


def _startup_source(*, source, receipt, count, dma, sim_dma, card, status, idle_fence, idle_sleep, irq, device_tick):
    deadline = source['pending_card_response_deadline']
    reset = source['tag'] == LEGACY_RESET_TAG
    sequence = idle_sleep.get('requests')
    request, wake, observed = (idle_sleep.get(k) for k in ('last_request', 'last_wake', 'last_irq_observation'))
    _guard(_digest(dma) == source['dma_idle_sha256'] and _digest(sim_dma) == source['sim_dma_sha256']
        and _same(card, dict(powered=reset, deactivations=1, pending_kind=None, next_deadline=None, irq_asserted=True))
        and startup_card_identity(card, source['tag']) == source['legacy_card_stable_sha256'],
        'the startup power event must keep both cleaned transfers and its actual card state')
    if reset:
        _guard(_same(card, dict(atr_events=2, rx=[0x3B, 0]))
            and _same(card['card'], dict(resets=2, selected='0x3f00'))
            and _same(card['dma_request']['legacy_activation'], dict(phase='atr-published', atr_tick=deadline)),
            'the actual native reactivation must publish the second ATR at its scheduled deadline')
    irq_state = dict(pending=0, asserted=8, requests=8, active=None, can_deliver=True)
    _guard(_int(sequence, 1) and _same(idle_sleep, dict(enabled=True, sleeping=False, sequence_pending=False,
        wakes=sequence, wake_checks=sequence, pending_request=None))
        and _same(request, dict(value=3, store_pc=0x40000F10, poststore_pc=0x40000F12, sequence=sequence,
            committed_cpsr=0xF3, stop_mcu=True, stop_ahb=True, frame_sp=receipt['sp'], tcb_pointer=0x29798))
        and _int(request.get('store_time'), receipt['device_tick']+1, deadline-1)
        and _same(request, dict(commit_time=request['store_time']))
        and _same(wake, dict(sequence=sequence, request_sequence=sequence, time=deadline, eligible_mask=8,
            hardware_lines=[3], elapsed_device_ticks=deadline-request['commit_time']))
        and all(type(line) is int for line in wake['hardware_lines'])
        and _same(observed, dict(**irq_state, eligible_mask=8, time=deadline))
        and _same(irq, irq_state) and type(irq.get('mask')) is int and irq['mask'] == observed.get('mask')
        and type(irq.get('mode')) is int and irq['mode'] == observed.get('mode')
        and deadline <= device_tick, 'the actual SIM power event must wake the same native IDLE sleep')
    return dict(tag=SIM_ATR if reset else SIM_OFF, command_serial=2, status_ordinal=receipt['ordinal'], idle_discard_count=count,
        sleep_sequence=sequence, wake_device_tick=deadline, native_status_read_cpu=receipt['instruction_clock'],
        native_status_read_tick=receipt['device_tick'], idle_request_store_tick=request['store_time'],
        retired_engine_source=source, status_sha256=_digest(status), idle_fence_sha256=_digest(idle_fence),
        idle_request_sha256=_digest(request), idle_wake_sha256=_digest(wake),
        irq_observation_sha256=_digest(observed), irq_sha256=_digest(irq), published_card_sha256=_digest(card))


def retired_irq_source(*,dma,sim_dma,card,status,idle_fence,idle_sleep,irq,tdma,device_tick,timers=None):
    _guard(all(type(s)is dict for s in(dma,sim_dma,card,status,idle_fence,idle_sleep,irq,tdma))
        and _int(device_tick,1),'actual current owner/clock metadata is required')
    _guard('global_status'in dma and {'active_transfer','next_deadline'}<=set(sim_dma)
        and {'pending_kind','next_deadline'}<=set(card),
        'explicit idle/unknown lanes may not be inferred from missing source fields')
    receipt=status.get('eligible_receipt')
    _guard(_same(status,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,unavailable_reason=None))
        and _receipt_valid(receipt) and type(status.get('observed_native_global_reads'))is int
        and status['observed_native_global_reads']==receipt['ordinal'],
        'the latest real accepted native global-status receipt must still be eligible')
    source = receipt['source']
    count=idle_fence.get('completed_discards');proof=idle_fence.get('last_bus_proof')
    _guard(_int(count,1) and _same(idle_fence,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False,admitted_reads=count,native_known_stores=count,
        last_completed_dma_read_count=receipt['ordinal'],last_frame_sp=receipt['sp'])) and type(proof)is dict
        and _digest(proof.get('native_status_receipt'))==_digest(receipt),
        'the same actual status must already have completed its exact native IDLE discard')
    _guard(_digest(proof.get('retired_sim_dma_source'))==_digest(source),
        'the completed IDLE source differs from the accepted status')
    if source['tag'] in (LEGACY_OFF_TAG, LEGACY_RESET_TAG) and card.get('pending_kind') is None:
        return _startup_source(source=source, receipt=receipt, count=count, dma=dma, sim_dma=sim_dma,
            card=card, status=status, idle_fence=idle_fence, idle_sleep=idle_sleep, irq=irq, device_tick=device_tick)
    current = retired_engine_source(dma=dma, sim_dma=sim_dma, card=card, device_tick=device_tick)
    _guard(_digest(current)==_digest(source),
        'all cleaned transfers and the idle card must match the actual status source')
    sequence=idle_sleep.get('requests');request=idle_sleep.get('last_request')
    wake=idle_sleep.get('last_wake');observation=idle_sleep.get('last_irq_observation')
    lines=wake.get('hardware_lines')if type(wake)is dict else None
    if type(lines)is list and len(lines)==1 and type(lines[0])is int and lines[0]==9:
        return _gpt_source(source,receipt,count,status,idle_fence,idle_sleep,irq,timers,device_tick)
    _guard(type(lines)is list and len(lines)==1 and type(lines[0])is int and lines[0]in(0,1),
        'a single actual observed CTIRQ1/2 wake line is required')
    logical=lines[0]+1;mask=1<<lines[0]
    tdma_enable=1<<logical  # EVTENA0 bit0 is DTIRQ; controller hardware lines start at0.
    pending_mask = mask
    recent_irq = irq.get('recent')
    if (type(recent_irq) is list and len(recent_irq) >= 2
            and _same(recent_irq[-2], dict(operation='level', line=lines[0], asserted=False))
            and _same(recent_irq[-1], dict(operation='request', line=7))):
        # The controller recorded the native keypad pulse after CTIRQ withdrew.
        # The copied fence still runs with IRQ masked. Leave both requests pending.
        pending_mask |= 1 << 7
    _guard(_int(sequence,1) and _same(idle_sleep,dict(enabled=True,sleeping=False,
        sequence_pending=False,wakes=sequence,wake_checks=sequence,pending_request=None))
        and _same(request,dict(value=3,store_pc=0x40000F10,poststore_pc=0x40000F12,
            sequence=sequence,committed_cpsr=0xF3,stop_mcu=True,stop_ahb=True,
            frame_sp=idle_fence.get('last_frame_sp'),tcb_pointer=0x29798))
        and _int(request.get('store_time'),receipt['device_tick']+1,device_tick-1)
        and type(request.get('commit_time'))is int and request['commit_time']==request['store_time']
        and _same(wake,dict(sequence=sequence,request_sequence=sequence,eligible_mask=mask))
        and type(wake.get('hardware_lines'))is list and len(wake['hardware_lines'])==1
        and _int(wake.get('time'),request['commit_time']+1,device_tick-32)
        and type(wake.get('elapsed_device_ticks'))is int
        and wake['elapsed_device_ticks']==wake['time']-request['commit_time']
        and _same(observation,dict(pending=mask,asserted=mask,requests=mask,active=None,
            can_deliver=True,eligible_mask=mask,time=wake['time']))
        and _same(irq,dict(pending=pending_mask,asserted=0,requests=pending_mask,active=None,can_deliver=True))
        and type(irq.get('mask'))is int and irq['mask']==observation.get('mask')
        and type(irq.get('mode'))is int and irq['mode']==observation.get('mode'),
        'an actual new IDLE sleep and selected CTIRQ pulse must explain this recovery')
    timed=tdma.get('timed_events');recent=timed.get('recent')if type(timed)is dict else None
    _guard(_same(tdma,dict(wrap=4999,wrap_immediate=4999,instructions_per_qbit=32))
        and type(timed)is dict and _int(timed.get('enabled'),1,0xFFFF) and timed['enabled']&tdma_enable
        and type(recent)is list and len(recent)>=2,'native TDMA pulse timing metadata is absent')
    asserted,withdrawn=recent[-2:]
    position=timed.get('active_interrupt_positions',{}).get(0x80200010+4*logical)
    _guard(_int(position,0,4998)
        and _same(asserted,dict(kind='ctirq_pulse',logical_source=logical,asserted=True,
            counter=position,instruction=wake['time']))
        and _same(withdrawn,dict(kind='ctirq_pulse',logical_source=logical,asserted=False,
            counter=position+1,instruction=wake['time']+32))
        and _int(asserted.get('total_qbits'),1)
        and asserted['total_qbits']%5000==position
        and type(withdrawn.get('total_qbits'))is int
        and withdrawn['total_qbits']==asserted['total_qbits']+1
        and _same(timed.get('irq_levels'),{1:False,2:False})
        and set(timed['irq_levels'])=={1,2}and all(type(k)is int for k in timed['irq_levels'])
        and _int(timed.get('validation_count'),1)
        and _int(timed.get('event_counts',{}).get('ctirq'+str(logical)),1)
        and _same(timed,dict(total_qbits=withdrawn['total_qbits']))
        and _same(tdma,dict(counter=position+1))
        and wake['time']+32<=device_tick<wake['time']+64,
        'actual selected CTIRQ assertion/one-qbit withdrawal must explain the pending controller pulse')
    selected=({'tdma_ctirq2_count':timed['event_counts']['ctirq2']}if logical==2 else
        dict(ctirq_logical_source=logical,tdma_selected_event_count=timed['event_counts']['ctirq1']))
    return dict(tag=CTIRQ2_V1 if logical==2 else CTIRQ1_V2,
        command_serial=source['command_serial'],status_ordinal=receipt['ordinal'],
        idle_discard_count=count,sleep_sequence=sequence,wake_device_tick=wake['time'],
        native_status_read_cpu=receipt['instruction_clock'],native_status_read_tick=receipt['device_tick'],
        idle_request_store_tick=request['store_time'],
        retired_engine_source=source,
        status_sha256=_digest(status),idle_fence_sha256=_digest(idle_fence),
        idle_request_sha256=_digest(request),idle_wake_sha256=_digest(wake),
        irq_observation_sha256=_digest(observation),irq_sha256=_digest(irq),
        tdma_pulse=deepcopy([asserted,withdrawn]),tdma_validation=timed['validation_count'],
        **selected,tdma_enabled=timed['enabled'])


class OpaqueRetiredSIMDMAIRQFence(OpaqueIdleEMIRecoveryRead):
    def __init__(self,firmware_data,*,memory_read,registers,bus_snapshot,dma_snapshot,
            sim_dma_snapshot,card_snapshot,status_snapshot,idle_fence_snapshot,idle_sleep_snapshot,
            irq_snapshot,tdma_snapshot,instruction_clock,device_clock,timers_snapshot=None,enabled=False):
        if timers_snapshot is not None and not callable(timers_snapshot):raise ValueError('Retired SIM GPT source must be a callback or None')
        self._timers=timers_snapshot
        callbacks=(dma_snapshot,sim_dma_snapshot,card_snapshot,status_snapshot,idle_fence_snapshot,
            idle_sleep_snapshot,irq_snapshot,tdma_snapshot,instruction_clock,device_clock)
        if any(not callable(f)for f in callbacks):raise ValueError('Retired SIM IRQ fence requires explicit current source callbacks')
        super().__init__(firmware_data,memory_read=memory_read,registers=registers,bus_snapshot=bus_snapshot,enabled=enabled)
        (self._dma,self._sim,self._card,self._status,self._idle,self._sleep,self._irq,
            self._tdma,self._instruction,self._clock)=callbacks
        self._frame=None;self._records=[]
        self._last_status_ordinal=self._last_idle_count=self._last_sleep_sequence=0

    def read_override(self,address,width,*,pc,sp,r2=None):
        if not self.enabled or address!=ADDRESS or pc!=READ_PC:return None
        engine=live_dma_snapshot(self._sim)
        card=live_card_snapshot(self._card)
        starts = engine.get('accepted_starts') if type(engine) is dict else None
        phase=card.get('pending_kind')if type(card)is dict else None
        startup = _int(starts, 2, 2) and (phase in ('off', 'reset')
            or _same(card, dict(irq_asserted=True, deactivations=1, pending_kind=None))
            or _same(card, dict(atr_events=2, pending_kind=None)))
        if not startup and (not _int(starts, COMMANDS) or phase in ('t0','reset','refill','off')):
            return None  # Other proved readers retain pending/response/reset/off categories.
        _guard(len(self._records)<LIMIT,'the finite512 observed retired-SIM recovery budget is exhausted')
        frame=self._frame
        try:return super().read_override(address,width,pc=pc,sp=sp,r2=r2)
        except Exception:
            # The original reader takes a frame before source admission. A
            # rejected new source must not publish a reconstructed receipt.
            if not self.sequence_pending:self._frame=frame
            raise

    def _metadata(self):
        bus=self._bus();dma=self._dma();flash=bus.get('flash')if type(bus)is dict else None
        _guard(self._matches(bus,dict(coherent_memory=True,pending_flash_restores=0))
            and _digest(bus.get('dma'))==_digest(dma),'ordinary synchronous bus or actual retired DMA owner changed')
        _guard(type(flash)is dict and flash.get('state')=='ARRAY' and type(flash.get('policy'))is str
            and flash['policy']in FLASH_POLICIES,'bounded synchronous NOR array mode is required')
        counts={k:flash.get(k)for k in('program_requests','programmed_halfwords','erase_requests','erased_sectors')}
        _guard(all(_int(v)for v in counts.values())and counts['program_requests']==counts['programmed_halfwords']
            and counts['erase_requests']==counts['erased_sectors'],'accepted bounded NOR work must already be committed')
        sleep=self._sleep()
        wake=sleep.get('last_wake')if type(sleep)is dict else None
        gpt=type(wake)is dict and wake.get('hardware_lines')==[9]
        source=retired_irq_source(dma=dma,sim_dma=live_dma_snapshot(self._sim),card=live_card_snapshot(self._card),status=self._status(),
            idle_fence=self._idle(),idle_sleep=sleep,irq=self._irq(),tdma=self._tdma(),device_tick=self._clock(),
            timers=self._timers()if gpt and getattr(self,'_timers',None)is not None else None)
        if not self.sequence_pending:
            last=self._records[-1]['proof']['retired_sim_dma_source']if self._records else None
            logical,event_count=_selected_counter(source)
            previous=next((row['proof']['retired_sim_dma_source']for row in reversed(self._records)
                if _selected_counter(row['proof']['retired_sim_dma_source'])[0]==logical),None)
            _guard(source['status_ordinal']>self._last_status_ordinal
                and source['idle_discard_count']>self._last_idle_count
                and source['sleep_sequence']>self._last_sleep_sequence
                and(last is None or source['wake_device_tick']>last['wake_device_tick']
                    and source['command_serial']>=last['command_serial']
                    and source['native_status_read_cpu']>self._records[-1]['proof']['irq_read_cpu']
                    and source['native_status_read_tick']>self._records[-1]['proof']['irq_read_tick'])
                and(previous is None or event_count>_selected_counter(previous)[1])
                and self._clock()-source['wake_device_tick']==39 and self._regs(15)==READ_PC,
                'every recovery requires fresh actual status/IDLE/sleep epochs and its exact IRQ entry')
            cpu,tick=self._instruction(),self._clock()
            _guard(_int(cpu,1)and _int(tick,1),'actual native IRQ clocks are required')
        else:
            _guard(_digest(source)==_digest(self._bus_proof.get('retired_sim_dma_source')),
                'retired engine, idle card or native pulse changed before the unknown scalar clobber')
            cpu,tick=self._bus_proof['irq_read_cpu'],self._bus_proof['irq_read_tick']
        return dict(dma_reads=source['status_ordinal'],flash_policy=flash['policy'],**counts,
            retired_sim_dma_source=source,irq_read_cpu=cpu,irq_read_tick=tick)

    def observe_instruction(self,pc,**context):
        pending=self.sequence_pending
        super().observe_instruction(pc,**context)
        if not pending:return
        self._last_pc=pc
        if pc==CLOBBER_PC:
            source=self._bus_proof['retired_sim_dma_source']
            self._last_status_ordinal=source['status_ordinal']
            self._last_idle_count=source['idle_discard_count']
            self._last_sleep_sequence=source['sleep_sequence']
            self._records.append(dict(proof=deepcopy(self._bus_proof),entry=self._entry,frame=self._frame,
                sp=self._sp,flags=self._flags))

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='OPAQUE bounded retired-SIM139/completed-DMA CTIRQ2 recovery; no supplied hardware data',
            dma_scope='139 actual payload/STOP/ACK histories; reset owner remains retired and unknown; fresh49 status/IDLE and CTIRQ2 wake',
            recovery_limit=LIMIT,last_status_ordinal=self._last_status_ordinal,
            last_idle_count=self._last_idle_count,last_sleep_sequence=self._last_sleep_sequence,
            records=[self._record_view(row)for row in self._records],last_bus_proof=deepcopy(self._bus_proof))
        sources=[row['proof']['retired_sim_dma_source']for row in self._records]
        if self._bus_proof is not None:sources.append(self._bus_proof['retired_sim_dma_source'])
        if any(s['tag']==CTIRQ1_V2 for s in sources):
            state.update(policy='OPAQUE bounded retired-SIM139/completed-DMA observed CTIRQ1/2 recovery; no supplied hardware data',
                dma_scope='139 actual payload/STOP/ACK histories; reset owner remains retired and unknown; fresh49 status/IDLE and selected real CTIRQ wake')
        if any(s['tag']==GPT0_V3 for s in sources):
            state.update(policy='OPAQUE bounded retired-SIM139/completed-DMA observed CTIRQ1/2 or GPT0 recovery; no supplied hardware data',
                dma_scope='139 actual payload/STOP/ACK histories; fresh49 status/IDLE and selected actual pulse or GPT level wake')
        return state

    @staticmethod
    def _record_view(row):
        view=deepcopy(row)
        view['frame_hex']=view.pop('frame').hex()
        return view

    def trace_snapshot(self):
        return dict(policy='OPAQUE retired-SIM139 IRQ discard',enabled=self.enabled,
            admitted_reads=self.admitted_reads,completed_discards=self.completed_discards,
            sequence_pending=self.sequence_pending,record_count=len(self._records),
            last_record=None if not self._records else self._record_view(self._records[-1]))

    def validate_state(self):
        if(type(self._image)is not bytes or len(self._image)!=0x400000
            or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256 or type(self.enabled)is not bool
            or self.sequence_pending or type(self._records)is not list or len(self._records)>LIMIT
            or any(type(v)is not int for v in(self.admitted_reads,self.completed_discards,self.native_known_stores,
                self._last_dma_reads,self._last_status_ordinal,self._last_idle_count,self._last_sleep_sequence))
            or self.admitted_reads!=self.completed_discards or self.completed_discards!=len(self._records)
            or self.native_known_stores!=0 or self._last_dma_reads!=0 or self._store_seen is not False
            or self._first_sp is not None):raise ValueError('Invalid completed retired-SIM139 IRQ fence history')
        status=idle=sleep=wake=serial=last_cpu=last_tick=0
        selected_counts={}
        for row in self._records:
            if(type(row)is not dict or set(row)!={'proof','entry','frame','sp','flags'}
                or type(row['proof'])is not dict):raise ValueError('Incomplete retired-SIM139 IRQ receipt')
            proof=row['proof'];s=proof.get('retired_sim_dma_source')
            if not _source_valid(s):raise ValueError('Retired-SIM139 IRQ source variant is invalid')
            logical,event_count=_selected_counter(s)
            if(not _source_valid(s)or set(proof)!={'dma_reads','flash_policy','program_requests',
                    'programmed_halfwords','erase_requests','erased_sectors','retired_sim_dma_source','irq_read_cpu','irq_read_tick'}
                or not _int(s.get('status_ordinal'),status+1)or not _int(s.get('idle_discard_count'),idle+1)
                or not _int(s.get('sleep_sequence'),sleep+1)
                or s['command_serial']<serial or not _int(s.get('wake_device_tick'),wake+1)
                or event_count<=selected_counts.get(logical,0)
                or s['native_status_read_cpu']<=last_cpu or s['native_status_read_tick']<=last_tick
                or not _int(proof.get('irq_read_cpu'),1)or not _int(proof.get('irq_read_tick'),1)
                or proof['irq_read_cpu']<=s['native_status_read_cpu']
                or proof['irq_read_tick']-s['wake_device_tick']!=39
                or type(proof.get('dma_reads'))is not int or proof['dma_reads']!=s['status_ordinal']
                or proof.get('flash_policy')not in FLASH_POLICIES
                or any(not _int(proof.get(k))for k in('program_requests','programmed_halfwords','erase_requests','erased_sectors'))
                or proof['program_requests']!=proof['programmed_halfwords']or proof['erase_requests']!=proof['erased_sectors']
                or type(row['entry'])is not tuple or len(row['entry'])!=15
                or not all(_int(v,0,0xFFFFFFFF)for v in row['entry'])
                or not _int(row['sp'],0x40000000,0x40009FD8)or row['sp']&3 or row['entry'][13]!=row['sp']
                or type(row['frame'])is not bytes or len(row['frame'])!=0x28
                or not _int(row['flags'],0,0xFFFFFFFF)or row['flags']&0xF00000FF!=0xB2):
                raise ValueError('Retired-SIM139 IRQ receipt lost its actual source/epochs/native frame')
            expected={0:ADDRESS,1:0x13,2:0,3:0x40000E40,4:0x4000612C,5:1,6:0,
                7:0x4000612C,12:0x080D6B31,13:row['sp'],14:0x40000DAC}
            if(any(row['entry'][k]!=v for k,v in expected.items())or any(
                int.from_bytes(row['frame'][offset:offset+4],'little')!=target
                for offset,target in((0x1C,0x40000DAC),(0x20,0x40000E44),(0x24,0x080D6B31)))):
                raise ValueError('Retired-SIM139 IRQ receipt lost the original native entry/returns')
            status,idle,sleep=s['status_ordinal'],s['idle_discard_count'],s['sleep_sequence']
            wake,serial=s['wake_device_tick'],s['command_serial']
            selected_counts[logical]=event_count
            last_cpu,last_tick=proof['irq_read_cpu'],proof['irq_read_tick']
        if (self._last_status_ordinal,self._last_idle_count,self._last_sleep_sequence)!=(status,idle,sleep):
            raise ValueError('Retired-SIM139 IRQ progress differs from retained append-only receipts')
        if self._records:
            last=self._records[-1]
            if (_digest(last['proof'])!=_digest(self._bus_proof)or type(self._entry)is not tuple
                or _digest(last['entry'])!=_digest(self._entry)or type(self._frame)is not bytes
                or last['frame']!=self._frame or last['sp']!=self._sp or last['flags']!=self._flags
                or self._last_pc!=CLOBBER_PC):raise ValueError('Retired-SIM139 IRQ latest receipt changed')
        elif any(v is not None for v in(self._entry,self._sp,self._flags,self._bus_proof,self._last_pc,self._frame)):
            raise ValueError('Unissued retired-SIM139 IRQ owner contains invented history')
