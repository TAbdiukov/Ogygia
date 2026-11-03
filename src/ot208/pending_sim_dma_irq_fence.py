"""Bounded exact IRQ discards while a completed DMA's card response is pending.

Every observation requires a new accepted status/IDLE/sleep epoch. No response
projection, status source, card event, IRQ or DMA completion is supplied.
"""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .opaque_idle_emi_fence import ADDRESS, FLASH_POLICIES
from .opaque_idle_emi_recovery import OpaqueIdleEMIRecoveryRead, READ_PC, CLOBBER_PC
from .completed_sim_dma_fence import _receipt_valid
from .sim_dma_quiescence import completed_engine_source
from .variant import UNLOCKED_IMAGE_SHA256


LIMIT=512


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 pending-card IRQ EMI recovery: '+detail)


def _int(v,lo=0,hi=0xFFFFFFFFFFFFFFFF):return type(v)is int and lo<=v<=hi


def _same(actual,expected):
    return type(actual)is dict and all(type(actual.get(k))is type(v) and actual[k]==v for k,v in expected.items())


def _digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _source_valid(s):
    hashes={'status_sha256','idle_fence_sha256','idle_request_sha256','idle_wake_sha256',
        'irq_observation_sha256','irq_sha256'}
    keys=hashes|{'tag','command_serial','status_ordinal','idle_discard_count','sleep_sequence',
        'wake_device_tick','card_response_deadline','completed_engine_source','tdma_pulse',
        'tdma_validation','tdma_ctirq1_count','tdma_enabled','native_status_read_cpu',
        'native_status_read_tick','idle_request_store_tick'}
    if(type(s)is not dict or set(s)!=keys or s.get('tag')!='pending-local-sim-completed-dma-ctirq1-recovery-v1'
        or not _int(s.get('command_serial'),3,512)
        or any(not _int(s.get(k),1)for k in('status_ordinal','idle_discard_count','sleep_sequence',
            'wake_device_tick','tdma_validation','tdma_ctirq1_count','native_status_read_cpu','native_status_read_tick'))
        or not _int(s.get('idle_request_store_tick'),s['native_status_read_tick']+1,s['wake_device_tick']-1)
        or not _int(s.get('tdma_enabled'),1,0xFFFF)or not s['tdma_enabled']&1
        or not _int(s.get('card_response_deadline'),s['wake_device_tick']+40)
        or any(type(s.get(k))is not str or len(s[k])!=64
            or any(c not in '0123456789abcdef'for c in s[k])for k in hashes)):
        return False
    c=s['completed_engine_source'];n=s['command_serial']
    nested_hashes={'dma_idle_sha256','sim_dma_sha256','card_sha256','last_transfer_sha256','last_request_sha256'}
    if(not _same(c,dict(tag='completed-local-sim-select-before-response-v1',command_serial=n,
            completed_payload_transfers=n,native_cleaned_transfers=n-1,retained_start_word=0x8000,
            pending_card_response_deadline=s['card_response_deadline']))
        or set(c)!=nested_hashes|{'tag','command_serial','completed_payload_transfers',
            'native_cleaned_transfers','retained_start_word','pending_card_response_deadline'}
        or any(type(c.get(k))is not str or len(c[k])!=64
            or any(x not in '0123456789abcdef'for x in c[k])for k in nested_hashes)):
        return False
    pair=s['tdma_pulse'];pulse_keys={'kind','counter','total_qbits','instruction','logical_source','asserted'}
    if(type(pair)is not list or len(pair)!=2 or any(type(row)is not dict or set(row)!=pulse_keys for row in pair)):
        return False
    a,b=pair;position=a.get('counter')
    return(_int(position,0,4998)and _int(a.get('total_qbits'),1)
        and _same(a,dict(kind='ctirq_pulse',counter=position,instruction=s['wake_device_tick'],logical_source=1,asserted=True))
        and _same(b,dict(kind='ctirq_pulse',counter=position+1,total_qbits=a['total_qbits']+1,
            instruction=s['wake_device_tick']+32,logical_source=1,asserted=False)))


def pending_source(*,dma,sim_dma,card,status,idle_fence,idle_sleep,irq,tdma,device_tick):
    _guard(all(type(s)is dict for s in(dma,sim_dma,card,status,idle_fence,idle_sleep,irq,tdma))
        and _int(device_tick,1),'actual current owner/clock metadata is required')
    receipt=status.get('eligible_receipt')
    _guard(_same(status,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,unavailable_reason=None))
        and _receipt_valid(receipt) and type(status.get('observed_native_global_reads'))is int
        and status['observed_native_global_reads']==receipt['ordinal'],
        'the latest real accepted native global-status receipt must still be eligible')
    source=completed_engine_source(dma=dma,sim_dma=sim_dma,card=card,device_tick=device_tick)
    _guard(_digest(source)==_digest(receipt['source']),
        'completed DMA and still-pending card must exactly match the actual status source')
    count=idle_fence.get('completed_discards');proof=idle_fence.get('last_bus_proof')
    _guard(_int(count,1) and _same(idle_fence,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False,admitted_reads=count,native_known_stores=count,
        last_completed_dma_read_count=receipt['ordinal'])) and type(proof)is dict
        and _digest(proof.get('native_status_receipt'))==_digest(receipt),
        'the same actual status must already have completed its exact native IDLE discard')
    expected=dict(source,native_status_read_ordinal=receipt['ordinal'],
        native_status_read_cpu=receipt['instruction_clock'],native_status_read_tick=receipt['device_tick'])
    _guard(_digest(proof.get('completed_sim_dma_source'))==_digest(expected),
        'the completed IDLE source and current DMA/card state differ')
    sequence=idle_sleep.get('requests');request=idle_sleep.get('last_request')
    wake=idle_sleep.get('last_wake');observation=idle_sleep.get('last_irq_observation')
    deadline=source['pending_card_response_deadline']
    _guard(_int(sequence,1) and _same(idle_sleep,dict(enabled=True,sleeping=False,
        sequence_pending=False,wakes=sequence,wake_checks=sequence,pending_request=None))
        and _same(request,dict(value=3,store_pc=0x40000F10,poststore_pc=0x40000F12,
            sequence=sequence,committed_cpsr=0xF3,stop_mcu=True,stop_ahb=True,
            frame_sp=idle_fence.get('last_frame_sp')))
        and _int(request.get('store_time'),receipt['device_tick']+1,deadline-1)
        and type(request.get('commit_time'))is int and request['commit_time']==request['store_time']
        and _same(wake,dict(sequence=sequence,request_sequence=sequence,eligible_mask=1))
        and type(wake.get('hardware_lines'))is list and len(wake['hardware_lines'])==1
        and type(wake['hardware_lines'][0])is int and wake['hardware_lines'][0]==0
        and _int(wake.get('time'),request['commit_time']+1,deadline-1)
        and type(wake.get('elapsed_device_ticks'))is int
        and wake['elapsed_device_ticks']==wake['time']-request['commit_time']
        and _same(observation,dict(pending=1,asserted=1,requests=1,active=None,
            can_deliver=True,eligible_mask=1,time=wake['time']))
        and _same(irq,dict(pending=1,asserted=0,requests=1,active=None,can_deliver=True))
        and type(irq.get('mask'))is int and irq['mask']==observation.get('mask')
        and type(irq.get('mode'))is int and irq['mode']==observation.get('mode'),
        'an actual new IDLE sleep must wake on the observed hardware0 pulse before the card response')
    timed=tdma.get('timed_events');recent=timed.get('recent')if type(timed)is dict else None
    _guard(_same(tdma,dict(wrap=4999,wrap_immediate=4999,instructions_per_qbit=32))
        and type(timed)is dict and _int(timed.get('enabled'),1,0xFFFF) and timed['enabled']&1
        and type(recent)is list and len(recent)>=2,'native TDMA pulse timing metadata is absent')
    asserted,withdrawn=recent[-2:]
    position=timed.get('active_interrupt_positions',{}).get(0x80200014)
    _guard(_int(position,0,4998)
        and _same(asserted,dict(kind='ctirq_pulse',logical_source=1,asserted=True,
            counter=position,instruction=wake['time']))
        and _same(withdrawn,dict(kind='ctirq_pulse',logical_source=1,asserted=False,
            counter=position+1,instruction=wake['time']+32))
        and _int(asserted.get('total_qbits'),1)
        and type(withdrawn.get('total_qbits'))is int
        and withdrawn['total_qbits']==asserted['total_qbits']+1
        and _same(timed.get('irq_levels'),{1:False,2:False})
        and set(timed['irq_levels'])=={1,2}and all(type(k)is int for k in timed['irq_levels'])
        and _int(timed.get('validation_count'),1)
        and _int(timed.get('event_counts',{}).get('ctirq1'),1)
        and wake['time']+32<=device_tick<deadline,
        'actual native CTIRQ1 assertion/one-qbit withdrawal must explain the pending controller pulse')
    return dict(tag='pending-local-sim-completed-dma-ctirq1-recovery-v1',
        command_serial=source['command_serial'],status_ordinal=receipt['ordinal'],
        idle_discard_count=count,sleep_sequence=sequence,wake_device_tick=wake['time'],
        native_status_read_cpu=receipt['instruction_clock'],native_status_read_tick=receipt['device_tick'],
        idle_request_store_tick=request['store_time'],
        card_response_deadline=deadline,completed_engine_source=source,
        status_sha256=_digest(status),idle_fence_sha256=_digest(idle_fence),
        idle_request_sha256=_digest(request),idle_wake_sha256=_digest(wake),
        irq_observation_sha256=_digest(observation),irq_sha256=_digest(irq),
        tdma_pulse=deepcopy([asserted,withdrawn]),tdma_validation=timed['validation_count'],
        tdma_ctirq1_count=timed['event_counts']['ctirq1'],tdma_enabled=timed['enabled'])


class OpaquePendingSIMDMAIRQFence(OpaqueIdleEMIRecoveryRead):
    def __init__(self,firmware_data,*,memory_read,registers,bus_snapshot,dma_snapshot,
            sim_dma_snapshot,card_snapshot,status_snapshot,idle_fence_snapshot,idle_sleep_snapshot,
            irq_snapshot,tdma_snapshot,instruction_clock,device_clock,enabled=False):
        callbacks=(dma_snapshot,sim_dma_snapshot,card_snapshot,status_snapshot,idle_fence_snapshot,
            idle_sleep_snapshot,irq_snapshot,tdma_snapshot,instruction_clock,device_clock)
        if any(not callable(f)for f in callbacks):raise ValueError('Pending SIM IRQ fence requires explicit current source callbacks')
        super().__init__(firmware_data,memory_read=memory_read,registers=registers,bus_snapshot=bus_snapshot,enabled=enabled)
        (self._dma,self._sim,self._card,self._status,self._idle,self._sleep,self._irq,
            self._tdma,self._instruction,self._clock)=callbacks
        self._frame=None;self._records=[]
        self._last_status_ordinal=self._last_idle_count=self._last_sleep_sequence=0

    def read_override(self,address,width,*,pc,sp,r2=None):
        if not self.enabled or address!=ADDRESS or pc!=READ_PC:return None
        engine=self._sim()
        if type(engine)is dict and type(engine.get('accepted_starts'))is int and engine['accepted_starts']==0:return None
        card=self._card()
        phase=card.get('pending_kind')if type(card)is dict else None
        if(type(card)is dict and 'pending_kind'in card
            and(phase is None or type(phase)is str and phase in('reset','refill','off'))):
            return None  # Other proved readers own completed responses/reset/refill/off phases.
        _guard(len(self._records)<LIMIT,'the finite512 observed pending-card recovery budget is exhausted')
        return super().read_override(address,width,pc=pc,sp=sp,r2=r2)

    def _metadata(self):
        bus=self._bus();dma=self._dma();flash=bus.get('flash')if type(bus)is dict else None
        _guard(self._matches(bus,dict(coherent_memory=True,pending_flash_restores=0))
            and _digest(bus.get('dma'))==_digest(dma),'ordinary synchronous bus or actual retired DMA owner changed')
        _guard(type(flash)is dict and flash.get('state')=='ARRAY' and type(flash.get('policy'))is str
            and flash['policy']in FLASH_POLICIES,'bounded synchronous NOR array mode is required')
        counts={k:flash.get(k)for k in('program_requests','programmed_halfwords','erase_requests','erased_sectors')}
        _guard(all(_int(v)for v in counts.values())and counts['program_requests']==counts['programmed_halfwords']
            and counts['erase_requests']==counts['erased_sectors'],'accepted bounded NOR work must already be committed')
        source=pending_source(dma=dma,sim_dma=self._sim(),card=self._card(),status=self._status(),
            idle_fence=self._idle(),idle_sleep=self._sleep(),irq=self._irq(),tdma=self._tdma(),device_tick=self._clock())
        if not self.sequence_pending:
            last=self._records[-1]['proof']['pending_card_source']if self._records else None
            _guard(source['status_ordinal']>self._last_status_ordinal
                and source['idle_discard_count']>self._last_idle_count
                and source['sleep_sequence']>self._last_sleep_sequence
                and(last is None or source['wake_device_tick']>last['wake_device_tick']
                    and source['tdma_ctirq1_count']>last['tdma_ctirq1_count']
                    and source['command_serial']>=last['command_serial']
                    and source['native_status_read_cpu']>self._records[-1]['proof']['irq_read_cpu']
                    and source['native_status_read_tick']>self._records[-1]['proof']['irq_read_tick'])
                and self._clock()-source['wake_device_tick']==39 and self._regs(15)==READ_PC,
                'every recovery requires fresh actual status/IDLE/sleep epochs and its exact IRQ entry')
            cpu,tick=self._instruction(),self._clock()
            _guard(_int(cpu,1)and _int(tick,1),'actual native IRQ clocks are required')
        else:
            _guard(_digest(source)==_digest(self._bus_proof.get('pending_card_source')),
                'pending card, completed engine or native pulse changed before the unknown scalar clobber')
            cpu,tick=self._bus_proof['irq_read_cpu'],self._bus_proof['irq_read_tick']
        return dict(dma_reads=source['status_ordinal'],flash_policy=flash['policy'],**counts,
            pending_card_source=source,irq_read_cpu=cpu,irq_read_tick=tick)

    def observe_instruction(self,pc,**context):
        pending=self.sequence_pending
        super().observe_instruction(pc,**context)
        if not pending:return
        self._last_pc=pc
        if pc==CLOBBER_PC:
            source=self._bus_proof['pending_card_source']
            self._last_status_ordinal=source['status_ordinal']
            self._last_idle_count=source['idle_discard_count']
            self._last_sleep_sequence=source['sleep_sequence']
            self._records.append(dict(proof=deepcopy(self._bus_proof),entry=self._entry,frame=self._frame,
                sp=self._sp,flags=self._flags))

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='OPAQUE bounded pending-card/completed-DMA CTIRQ1 recovery; no supplied hardware data',
            recovery_limit=LIMIT,last_status_ordinal=self._last_status_ordinal,
            last_idle_count=self._last_idle_count,last_sleep_sequence=self._last_sleep_sequence,
            records=[self._record_view(row)for row in self._records],last_bus_proof=deepcopy(self._bus_proof))
        return state

    @staticmethod
    def _record_view(row):
        view=deepcopy(row)
        view['frame_hex']=view.pop('frame').hex()
        return view

    def trace_snapshot(self):
        return dict(policy='OPAQUE pending-card IRQ discard',enabled=self.enabled,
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
            or self._first_sp is not None):raise ValueError('Invalid completed pending-card IRQ fence history')
        status=idle=sleep=wake=count=serial=last_cpu=last_tick=0
        for row in self._records:
            if(type(row)is not dict or set(row)!={'proof','entry','frame','sp','flags'}
                or type(row['proof'])is not dict):raise ValueError('Incomplete pending-card IRQ receipt')
            proof=row['proof'];s=proof.get('pending_card_source')
            if(not _source_valid(s)or set(proof)!={'dma_reads','flash_policy','program_requests',
                    'programmed_halfwords','erase_requests','erased_sectors','pending_card_source','irq_read_cpu','irq_read_tick'}
                or not _int(s.get('status_ordinal'),status+1)or not _int(s.get('idle_discard_count'),idle+1)
                or not _int(s.get('sleep_sequence'),sleep+1)or not _int(s.get('command_serial'),3,512)
                or s['command_serial']<serial or not _int(s.get('wake_device_tick'),wake+1)
                or not _int(s.get('tdma_ctirq1_count'),count+1)
                or s['native_status_read_cpu']<=last_cpu or s['native_status_read_tick']<=last_tick
                or not _int(s.get('card_response_deadline'),s['wake_device_tick']+40)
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
                raise ValueError('Pending-card IRQ receipt lost its actual source/epochs/native frame')
            expected={0:ADDRESS,1:0x13,2:0,3:0x40000E40,4:0x4000612C,5:1,6:0,
                7:0x4000612C,12:0x080D6B31,13:row['sp'],14:0x40000DAC}
            if(any(row['entry'][k]!=v for k,v in expected.items())or any(
                int.from_bytes(row['frame'][offset:offset+4],'little')!=target
                for offset,target in((0x1C,0x40000DAC),(0x20,0x40000E44),(0x24,0x080D6B31)))):
                raise ValueError('Pending-card IRQ receipt lost the original native entry/returns')
            status,idle,sleep=s['status_ordinal'],s['idle_discard_count'],s['sleep_sequence']
            wake,count,serial=s['wake_device_tick'],s['tdma_ctirq1_count'],s['command_serial']
            last_cpu,last_tick=proof['irq_read_cpu'],proof['irq_read_tick']
        if (self._last_status_ordinal,self._last_idle_count,self._last_sleep_sequence)!=(status,idle,sleep):
            raise ValueError('Pending-card IRQ progress differs from retained append-only receipts')
        if self._records:
            last=self._records[-1]
            if (_digest(last['proof'])!=_digest(self._bus_proof)or type(self._entry)is not tuple
                or _digest(last['entry'])!=_digest(self._entry)or type(self._frame)is not bytes
                or last['frame']!=self._frame or last['sp']!=self._sp or last['flags']!=self._flags
                or self._last_pc!=CLOBBER_PC):raise ValueError('Pending-card IRQ latest receipt changed')
        elif any(v is not None for v in(self._entry,self._sp,self._flags,self._bus_proof,self._last_pc,self._frame)):
            raise ValueError('Unissued pending-card IRQ owner contains invented history')
