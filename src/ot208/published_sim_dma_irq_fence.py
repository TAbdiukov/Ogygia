"""Exact native IRQ discard joined to a prospectively observed SIM response.

No inverse card-state projection, new status, card byte or IRQ is supplied.
The old SIM73 reader and pending-card category retain their own histories.
"""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .opaque_idle_emi_fence import ADDRESS, FLASH_POLICIES
from .opaque_idle_emi_recovery import OpaqueIdleEMIRecoveryRead, READ_PC, CLOBBER_PC
from .completed_sim_dma_fence import _receipt_valid
from .sim_dma_quiescence import select_send_serial
from .sim_t0_publication import publication_receipt_valid
from .variant import UNLOCKED_IMAGE_SHA256


LIMIT = 512


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 observed SIM publication IRQ discard: ' + detail)


def _int(v, lo=0, hi=0xFFFFFFFFFFFFFFFF):
    return type(v) is int and lo <= v <= hi


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _same(actual, expected):
    return type(actual) is dict and all(type(actual.get(k)) is type(v) and actual[k] == v for k, v in expected.items())


def _source_valid(s):
    hashes = {'status_sha256', 'idle_fence_sha256', 'idle_request_sha256', 'idle_wake_sha256',
        'irq_observation_sha256', 'irq_sha256', 'publication_history_sha256'}
    keys = hashes | {'tag', 'command_serial', 'status_ordinal', 'idle_discard_count', 'sleep_sequence',
        'publication_ordinal', 'wake_device_tick', 'native_status_read_cpu', 'native_status_read_tick',
        'idle_request_store_tick', 'publication_receipt'}
    if (type(s) is not dict or set(s) != keys
            or s.get('tag') != 'observed-local-sim-completed-dma-response-irq-v1'
            or not select_send_serial(s.get('command_serial')) or s['command_serial'] == 73
            or any(not _int(s.get(k), 1) for k in ('status_ordinal', 'idle_discard_count',
                'sleep_sequence', 'publication_ordinal', 'wake_device_tick', 'native_status_read_cpu',
                'native_status_read_tick'))
            or not _int(s.get('idle_request_store_tick'), s['native_status_read_tick']+1, s['wake_device_tick']-1)
            or any(type(s.get(k)) is not str or len(s[k]) != 64
                or any(c not in '0123456789abcdef' for c in s[k]) for k in hashes)):
        return False
    p = s['publication_receipt']
    return (publication_receipt_valid(p) and p['command_serial'] == s['command_serial']
        and p['ordinal'] == s['publication_ordinal'] and p['deadline'] == p['publication_tick'] == s['wake_device_tick']
        and s['native_status_read_cpu'] < p['instruction_clock']
        and s['native_status_read_tick'] < p['publication_tick'])


def published_source(*, dma, sim_dma, card, status, idle_fence, idle_sleep, irq, publication, device_tick):
    _guard(all(type(v) is dict for v in (dma, sim_dma, card, status, idle_fence, idle_sleep, irq, publication))
        and _int(device_tick, 1), 'actual current source metadata is required')
    r = status.get('eligible_receipt')
    _guard(_same(status, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, unavailable_reason=None))
        and _receipt_valid(r) and type(status.get('observed_native_global_reads')) is int
        and status['observed_native_global_reads'] == r['ordinal'], 'latest accepted native status receipt is unavailable')
    p = publication.get('eligible_receipt')
    _guard(_same(publication, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, unavailable_reason=None)) and publication_receipt_valid(p)
        and type(publication.get('observed_publications')) is int
        and publication['observed_publications'] == p['ordinal']
        and type(publication.get('completed_publications')) is int
        and type(publication.get('records')) is list and len(publication['records']) == publication['completed_publications']
        and 1 <= len(publication['records']) <= LIMIT
        and _digest(publication['records'][-1]) == _digest(p), 'a fresh complete prospective publication pair is required')
    serial, deadline = p['command_serial'], p['deadline']
    _guard(serial != 73 and _digest(p['completed_engine_source']) == _digest(r['source'])
        and p['before_card_sha256'] == r['source']['card_sha256']
        and p['after_card_sha256'] == _digest(card)
        and p['after_backend_sha256'] == _digest(card.get('card'))
        and _digest(dma) == r['source']['dma_idle_sha256']
        and _digest(sim_dma) == r['source']['sim_dma_sha256'],
        'actual status/before-publication/current-card and unchanged DMA sources must join exactly')
    token = card.get('dma_request')
    _guard(type(token) is dict, 'published response lost its native INS history')
    if serial != 1:
        later = token.get('later_requests')
        _guard(type(later) is list and len(later) == serial-2,
            'published response lost its complete native INS history')
        token = later[-1]
    _guard(_same(card, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False,
        powered=True, irq_asserted=True, t0_commands=serial, pending_kind=None, next_deadline=None,
        wire_remaining=0, rx=[], tx=[])) and _same(card.get('registers'),
            {'0x80140064': 0, '0x80140068': p['response_status'][0], '0x8014006c': p['response_status'][1]})
        and _digest(token) == p['native_request_sha256'],
        'published SELECT must retain its exact native INS token and actual response words')
    count = idle_fence.get('completed_discards'); previous = idle_fence.get('last_bus_proof')
    _guard(_int(count, 1) and _same(idle_fence, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, admitted_reads=count, native_known_stores=count, last_completed_dma_read_count=r['ordinal']))
        and type(previous) is dict and _digest(previous.get('native_status_receipt')) == _digest(r),
        'the same accepted status must have completed its original IDLE discard')
    expected = dict(r['source'], native_status_read_ordinal=r['ordinal'],
        native_status_read_cpu=r['instruction_clock'], native_status_read_tick=r['device_tick'])
    _guard(_digest(previous.get('completed_sim_dma_source')) == _digest(expected), 'completed IDLE source changed')
    sequence = idle_sleep.get('requests'); request = idle_sleep.get('last_request')
    wake = idle_sleep.get('last_wake'); observed = idle_sleep.get('last_irq_observation')
    _guard(_int(sequence, 1) and _same(idle_sleep, dict(enabled=True, sleeping=False, sequence_pending=False,
        wakes=sequence, wake_checks=sequence, pending_request=None))
        and _same(request, dict(value=3, store_pc=0x40000F10, poststore_pc=0x40000F12, sequence=sequence,
            committed_cpsr=0xF3, stop_mcu=True, stop_ahb=True, frame_sp=idle_fence.get('last_frame_sp')))
        and _int(request.get('store_time'), r['device_tick']+1, deadline-1)
        and type(request.get('commit_time')) is int and request['commit_time'] == request['store_time']
        and _same(wake, dict(sequence=sequence, request_sequence=sequence, time=deadline, eligible_mask=8))
        and type(wake.get('hardware_lines')) is list and len(wake['hardware_lines']) == 1
        and type(wake['hardware_lines'][0]) is int and wake['hardware_lines'][0] == 3
        and type(wake.get('elapsed_device_ticks')) is int
        and wake['elapsed_device_ticks'] == deadline-request['commit_time']
        and _same(observed, dict(pending=0, asserted=8, requests=8, active=None,
            can_deliver=True, eligible_mask=8, time=deadline))
        and _same(irq, dict(pending=0, asserted=8, requests=8, active=None, can_deliver=True))
        and type(irq.get('mask')) is int and irq['mask'] == observed.get('mask')
        and type(irq.get('mode')) is int and irq['mode'] == observed.get('mode')
        and p['publication_tick'] == deadline <= device_tick,
        'actual same-frame native sleep and published response hardware3 wake are required')
    result = dict(tag='observed-local-sim-completed-dma-response-irq-v1', command_serial=serial,
        status_ordinal=r['ordinal'], idle_discard_count=count, sleep_sequence=sequence,
        publication_ordinal=p['ordinal'], wake_device_tick=deadline,
        native_status_read_cpu=r['instruction_clock'], native_status_read_tick=r['device_tick'],
        idle_request_store_tick=request['store_time'], publication_receipt=deepcopy(p),
        status_sha256=_digest(status), idle_fence_sha256=_digest(idle_fence),
        idle_request_sha256=_digest(request), idle_wake_sha256=_digest(wake),
        irq_observation_sha256=_digest(observed), irq_sha256=_digest(irq),
        publication_history_sha256=_digest(publication))
    _guard(_source_valid(result), 'observed publication source is malformed')
    return result


class OpaquePublishedSIMDMAIRQFence(OpaqueIdleEMIRecoveryRead):
    def __init__(self,firmware_data,*,memory_read,registers,bus_snapshot,dma_snapshot,
            sim_dma_snapshot,card_snapshot,status_snapshot,idle_fence_snapshot,idle_sleep_snapshot,
            irq_snapshot,publication_snapshot,instruction_clock,device_clock,enabled=False):
        callbacks=(dma_snapshot,sim_dma_snapshot,card_snapshot,status_snapshot,idle_fence_snapshot,
            idle_sleep_snapshot,irq_snapshot,publication_snapshot,instruction_clock,device_clock)
        if any(not callable(f)for f in callbacks):raise ValueError('Published SIM IRQ fence requires explicit current source callbacks')
        super().__init__(firmware_data,memory_read=memory_read,registers=registers,bus_snapshot=bus_snapshot,enabled=enabled)
        (self._dma,self._sim,self._card,self._status,self._idle,self._sleep,self._irq,
            self._publication,self._instruction,self._clock)=callbacks
        self._frame=None;self._records=[]
        self._last_status_ordinal=self._last_idle_count=self._last_sleep_sequence=0

    def read_override(self,address,width,*,pc,sp,r2=None):
        if not self.enabled or address!=ADDRESS or pc!=READ_PC:return None
        engine=self._sim()
        if type(engine)is dict and type(engine.get('accepted_starts'))is int and engine['accepted_starts']==0:return None
        card=self._card()
        phase=card.get('pending_kind')if type(card)is dict else None
        if(type(card)is dict and 'pending_kind'in card and type(phase)is str
            and phase in('t0','reset','refill','off')):return None
        if(type(card)is dict and type(card.get('t0_commands'))is int and card['t0_commands']==73):return None
        _guard(len(self._records)<LIMIT,'the finite512 observed published-card recovery budget is exhausted')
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
        source=published_source(dma=dma,sim_dma=self._sim(),card=self._card(),status=self._status(),
            idle_fence=self._idle(),idle_sleep=self._sleep(),irq=self._irq(),publication=self._publication(),device_tick=self._clock())
        if not self.sequence_pending:
            last=self._records[-1]['proof']['published_card_source']if self._records else None
            _guard(source['status_ordinal']>self._last_status_ordinal
                and source['idle_discard_count']>self._last_idle_count
                and source['sleep_sequence']>self._last_sleep_sequence
                and(last is None or source['wake_device_tick']>last['wake_device_tick']
                    and source['publication_ordinal']>last['publication_ordinal']
                    and source['command_serial']>=last['command_serial']
                    and source['native_status_read_cpu']>self._records[-1]['proof']['irq_read_cpu']
                    and source['native_status_read_tick']>self._records[-1]['proof']['irq_read_tick'])
                and self._clock()-source['wake_device_tick']==39 and self._regs(15)==READ_PC,
                'every recovery requires fresh actual status/IDLE/sleep epochs and its exact IRQ entry')
            cpu,tick=self._instruction(),self._clock()
            _guard(_int(cpu,1)and _int(tick,1),'actual native IRQ clocks are required')
        else:
            _guard(_digest(source)==_digest(self._bus_proof.get('published_card_source')),
                'published card, completed engine or native IRQ changed before the unknown scalar clobber')
            cpu,tick=self._bus_proof['irq_read_cpu'],self._bus_proof['irq_read_tick']
        return dict(dma_reads=source['status_ordinal'],flash_policy=flash['policy'],**counts,
            published_card_source=source,irq_read_cpu=cpu,irq_read_tick=tick)

    def observe_instruction(self,pc,**context):
        pending=self.sequence_pending
        super().observe_instruction(pc,**context)
        if not pending:return
        self._last_pc=pc
        if pc==CLOBBER_PC:
            source=self._bus_proof['published_card_source']
            self._last_status_ordinal=source['status_ordinal']
            self._last_idle_count=source['idle_discard_count']
            self._last_sleep_sequence=source['sleep_sequence']
            self._records.append(dict(proof=deepcopy(self._bus_proof),entry=self._entry,frame=self._frame,
                sp=self._sp,flags=self._flags))

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='OPAQUE bounded published-card/completed-DMA response recovery; no supplied hardware data',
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
        return dict(policy='OPAQUE published-card IRQ discard',enabled=self.enabled,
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
            or self._first_sp is not None):raise ValueError('Invalid completed published-card IRQ fence history')
        status=idle=sleep=wake=count=serial=last_cpu=last_tick=0
        for row in self._records:
            if(type(row)is not dict or set(row)!={'proof','entry','frame','sp','flags'}
                or type(row['proof'])is not dict):raise ValueError('Incomplete published-card IRQ receipt')
            proof=row['proof'];s=proof.get('published_card_source')
            if(not _source_valid(s)or set(proof)!={'dma_reads','flash_policy','program_requests',
                    'programmed_halfwords','erase_requests','erased_sectors','published_card_source','irq_read_cpu','irq_read_tick'}
                or not _int(s.get('status_ordinal'),status+1)or not _int(s.get('idle_discard_count'),idle+1)
                or not _int(s.get('sleep_sequence'),sleep+1)or not select_send_serial(s.get('command_serial'))
                or s['command_serial']<serial or not _int(s.get('wake_device_tick'),wake+1)
                or not _int(s.get('publication_ordinal'),count+1)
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
                raise ValueError('Published-card IRQ receipt lost its actual source/epochs/native frame')
            expected={0:ADDRESS,1:0x13,2:0,3:0x40000E40,4:0x4000612C,5:1,6:0,
                7:0x4000612C,12:0x080D6B31,13:row['sp'],14:0x40000DAC}
            if(any(row['entry'][k]!=v for k,v in expected.items())or any(
                int.from_bytes(row['frame'][offset:offset+4],'little')!=target
                for offset,target in((0x1C,0x40000DAC),(0x20,0x40000E44),(0x24,0x080D6B31)))):
                raise ValueError('Published-card IRQ receipt lost the original native entry/returns')
            status,idle,sleep=s['status_ordinal'],s['idle_discard_count'],s['sleep_sequence']
            wake,count,serial=s['wake_device_tick'],s['publication_ordinal'],s['command_serial']
            last_cpu,last_tick=proof['irq_read_cpu'],proof['irq_read_tick']
        if (self._last_status_ordinal,self._last_idle_count,self._last_sleep_sequence)!=(status,idle,sleep):
            raise ValueError('Published-card IRQ progress differs from retained append-only receipts')
        if self._records:
            last=self._records[-1]
            if (_digest(last['proof'])!=_digest(self._bus_proof)or type(self._entry)is not tuple
                or _digest(last['entry'])!=_digest(self._entry)or type(self._frame)is not bytes
                or last['frame']!=self._frame or last['sp']!=self._sp or last['flags']!=self._flags
                or self._last_pc!=CLOBBER_PC):raise ValueError('Published-card IRQ latest receipt changed')
        elif any(v is not None for v in(self._entry,self._sp,self._flags,self._bus_proof,self._last_pc,self._frame)):
            raise ValueError('Unissued published-card IRQ owner contains invented history')
