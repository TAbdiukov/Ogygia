"""Exact IRQ recovery discard after the observed 73rd local SIM response.

The detached historical projection below is used only to compare a captured
digest. It never restores a request, changes a clock/owner, or supplies status.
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


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 completed SIM IRQ EMI recovery: ' + detail)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _int(value, lo=0, hi=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and lo <= value <= hi


def _same(actual, expected):
    return type(actual) is dict and all(type(actual.get(k)) is type(v)
        and actual[k] == v for k, v in expected.items())


def response_source(*, dma, sim_dma, card, status, idle_fence, idle_sleep, irq, device_tick):
    """Current inactive engine plus the exact previously admitted response join."""
    _guard(all(type(v) is dict for v in (dma, sim_dma, card, status, idle_fence, idle_sleep, irq))
        and _int(device_tick, 1), 'actual owner/clock metadata is required')
    receipt = status.get('eligible_receipt')
    _guard(_receipt_valid(receipt) and _same(status, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        observed_native_global_reads=receipt['ordinal'], unavailable_reason=None))
        and receipt['source']['command_serial'] == 73,
        'the current native SIM73 DMA status receipt must remain retained')
    previous = idle_fence.get('last_bus_proof')
    _guard(_same(idle_fence, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, admitted_reads=1, completed_discards=1,
        native_known_stores=1, last_completed_dma_read_count=receipt['ordinal']))
        and type(previous) is dict and _digest(previous.get('native_status_receipt')) == _digest(receipt),
        'the original exact completed IDLE1 source/receipt must remain retained')
    old_source = dict(receipt['source'], native_status_read_ordinal=receipt['ordinal'],
        native_status_read_cpu=receipt['instruction_clock'], native_status_read_tick=receipt['device_tick'])
    _guard(_digest(previous.get('completed_sim_dma_source')) == _digest(old_source)
        and _digest(dma) == receipt['source']['dma_idle_sha256']
        and _digest(sim_dma) == receipt['source']['sim_dma_sha256'],
        'no DMA start, transfer, programming, cleanup or retirement history may change')
    _guard(_same(card, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, powered=True, irq_asserted=True, t0_commands=73,
        next_deadline=None, pending_kind=None, wire_remaining=0))
        and type(card.get('rx')) is list and card['rx'] == []
        and type(card.get('tx')) is list and card['tx'] == []
        and _same(card.get('registers'), {'0x80140064':0,'0x80140068':0x94,'0x8014006c':4})
        and _same(card.get('card'), dict(transactions=73)),
        'only the actual73rd SELECT7F43 error9404 response/IRQ is evidenced')
    rows = sim_dma.get('completed_transfers')
    _guard(type(rows) is list and len(rows) == 73
        and _same(rows[-1], dict(command_serial=73, control=0x14, byte_count=2, payload='7f43')),
        'the response must retain its actual completed SELECT payload')
    # Exact comparison-only inverse of VirtualSIMCard.advance's observed T=0
    # response publication. No live object, saved request or timestamp changes.
    projection = deepcopy(card)
    deadline = receipt['source']['pending_card_response_deadline']
    projection.update(t0_commands=72, next_deadline=deadline, pending_kind='t0',
        irq_asserted=False, tx=[0xA0,0xA4,0,0,2])
    projection['registers'].update({'0x80140064':2,'0x80140068':0x9F,'0x8014006c':0x16})
    projection['card']['transactions']=72
    _guard(_digest(projection) == receipt['source']['card_sha256'],
        'current response differs from the exact already captured pre-response source')
    historical = completed_engine_source(dma=dma, sim_dma=sim_dma, card=projection,
        device_tick=receipt['device_tick'])  # Historical digest validation, never a clock callback.
    _guard(_digest(historical) == _digest(receipt['source']),
        'all actual DMA/request/cleanup histories must still satisfy the admitted IDLE proof')
    request, wake = idle_sleep.get('last_request'), idle_sleep.get('last_wake')
    observation = idle_sleep.get('last_irq_observation')
    _guard(_same(idle_sleep, dict(enabled=True, sleeping=False, sequence_pending=False,
        requests=187, wakes=187, wake_checks=187, pending_request=None))
        and _same(request, dict(value=3, store_pc=0x40000F10, poststore_pc=0x40000F12,
            sequence=187, committed_cpsr=0xF3, stop_mcu=True, stop_ahb=True))
        and _int(request.get('store_time'), receipt['device_tick']+1, deadline-1)
        and type(request.get('commit_time')) is int and request['commit_time'] == request['store_time']
        and _same(wake, dict(sequence=187, request_sequence=187, time=deadline, eligible_mask=8))
        and type(wake.get('hardware_lines')) is list and len(wake['hardware_lines']) == 1
        and type(wake['hardware_lines'][0]) is int and wake['hardware_lines'][0] == 3
        and type(wake.get('elapsed_device_ticks')) is int
        and wake['elapsed_device_ticks'] == deadline-request['commit_time']
        and _same(observation, dict(pending=0, asserted=8, requests=8, active=None,
            can_deliver=True, eligible_mask=8, time=deadline))
        and _same(irq, dict(pending=0, asserted=8, requests=8, active=None, can_deliver=True))
        and irq.get('mask') == observation.get('mask') and type(irq.get('mask')) is int
        and irq.get('mode') == observation.get('mode') and type(irq.get('mode')) is int
        and device_tick >= deadline,
        'actual native IDLE187 sleep and its eligible line3 wake must remain observed')
    return dict(tag='completed-local-sim73-response9404-irq-v1',
        command_serial=73, native_status_ordinal=receipt['ordinal'], native_idle_discard=1,
        native_sleep_sequence=187, wake_device_tick=deadline,
        dma_idle_sha256=_digest(dma), sim_dma_sha256=_digest(sim_dma), card_sha256=_digest(card),
        retained_pre_response_card_sha256=_digest(projection), status_sha256=_digest(status),
        idle_fence_sha256=_digest(idle_fence), idle_sleep_sha256=_digest(idle_sleep), irq_sha256=_digest(irq))


class OpaqueCompletedSIMDMAIRQFence(OpaqueIdleEMIRecoveryRead):
    def __init__(self, firmware_data, *, memory_read, registers, bus_snapshot,
                 dma_snapshot, sim_dma_snapshot, card_snapshot, status_snapshot,
                 idle_fence_snapshot, idle_sleep_snapshot, irq_snapshot,
                 instruction_clock, device_clock, enabled=False):
        callbacks=(dma_snapshot,sim_dma_snapshot,card_snapshot,status_snapshot,
            idle_fence_snapshot,idle_sleep_snapshot,irq_snapshot,instruction_clock,device_clock)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Completed SIM IRQ fence requires explicit current owner/clock callbacks')
        super().__init__(firmware_data,memory_read=memory_read,registers=registers,
            bus_snapshot=bus_snapshot,enabled=enabled)
        (self._dma,self._sim,self._card,self._status,self._idle,self._sleep,
            self._irq,self._instruction,self._clock)=callbacks
        self._frame=None

    def read_override(self,address,width,*,pc,sp,r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        engine=self._sim()
        if type(engine) is dict and type(engine.get('accepted_starts')) is int and engine['accepted_starts']==0:
            return None  # Historical no-DMA recovery retains its own186 receipts.
        _guard(self.admitted_reads == self.completed_discards == 0,
            'only one evidenced SIM73-response recovery is supported')
        return super().read_override(address,width,pc=pc,sp=sp,r2=r2)

    def _metadata(self):
        bus=self._bus();dma=self._dma()
        _guard(self._matches(bus,dict(coherent_memory=True,pending_flash_restores=0))
            and _digest(bus.get('dma')) == _digest(dma), 'ordinary synchronous bus/actual DMA owner changed')
        flash=bus.get('flash')
        _guard(type(flash) is dict and flash.get('state') == 'ARRAY'
            and type(flash.get('policy')) is str and flash['policy'] in FLASH_POLICIES,
            'NOR must remain in bounded synchronous array mode')
        counts={k:flash.get(k) for k in ('program_requests','programmed_halfwords','erase_requests','erased_sectors')}
        _guard(all(_int(v) for v in counts.values())
            and counts['program_requests'] == counts['programmed_halfwords']
            and counts['erase_requests'] == counts['erased_sectors'], 'bounded NOR work must already be committed')
        source=response_source(dma=dma,sim_dma=self._sim(),card=self._card(),status=self._status(),
            idle_fence=self._idle(),idle_sleep=self._sleep(),irq=self._irq(),device_tick=self._clock())
        if not self.sequence_pending:
            _guard(self._clock()-source['wake_device_tick'] == 39 and self._regs(15) == READ_PC,
                'initial actual IRQ-read timestamp must follow the observed wake by39 admissions')
            cpu,tick=self._instruction(),self._clock()
            _guard(_int(cpu,1) and _int(tick,1),'actual IRQ admission clocks are required')
        else:
            _guard(type(self._bus_proof) is dict
                and _digest(source) == _digest(self._bus_proof.get('completed_sim_response_source')),
                'DMA/card/IDLE/IRQ source changed during the store-free clobber')
            cpu,tick=self._bus_proof['irq_read_instruction_clock'],self._bus_proof['irq_read_device_tick']
        return dict(dma_reads=source['native_status_ordinal'],flash_policy=flash['policy'],**counts,
            completed_sim_response_source=source,irq_read_instruction_clock=cpu,irq_read_device_tick=tick)

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='OPAQUE exact IRQ discard after observed local-SIM73 response9404',
            dma_scope='unchanged completed73 payloads/START8000; no additional status read or cleanup supplied',
            last_bus_proof=deepcopy(self._bus_proof))
        return state

    trace_snapshot=snapshot

    def observe_instruction(self,pc,**context):
        pending=self.sequence_pending
        super().observe_instruction(pc,**context)
        if pending:
            self._last_pc=pc

    def validate_state(self):
        if (type(self._image) is not bytes or len(self._image) != 0x400000
            or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256
            or type(self.enabled) is not bool or self.sequence_pending
            or any(not _int(v,0,1) for v in (self.admitted_reads,self.completed_discards))
            or self.admitted_reads != self.completed_discards
            or type(self.native_known_stores) is not int or self.native_known_stores != 0
            or type(self._last_dma_reads) is not int or self._last_dma_reads != 0
            or self._first_sp is not None or self._store_seen is not False):
            raise ValueError('Completed SIM IRQ fence requires a finished one-shot discard')
        if self.admitted_reads == 0:
            if any(v is not None for v in (self._entry,self._sp,self._flags,self._bus_proof,self._last_pc,self._frame)):
                raise ValueError('Unissued completed SIM IRQ fence contains invented history')
            return
        p=self._bus_proof
        if (type(p) is not dict or set(p) != {'dma_reads','flash_policy','program_requests',
                'programmed_halfwords','erase_requests','erased_sectors','completed_sim_response_source',
                'irq_read_instruction_clock','irq_read_device_tick'}
            or not _int(p.get('dma_reads'),1)
            or type(self._entry) is not tuple or len(self._entry) != 15
            or not all(_int(v,0,0xFFFFFFFF) for v in self._entry)
            or not _int(self._sp,0x40000000,0x40009FD8) or self._sp&3 or self._entry[13] != self._sp
            or not _int(self._flags,0,0xFFFFFFFF) or self._flags&0xF00000FF != 0xB2
            or self._last_pc != CLOBBER_PC or type(getattr(self,'_frame',None)) is not bytes
            or len(self._frame) != 0x28 or p.get('flash_policy') not in FLASH_POLICIES
            or any(not _int(p.get(k)) for k in ('program_requests','programmed_halfwords','erase_requests','erased_sectors'))
            or p['program_requests'] != p['programmed_halfwords'] or p['erase_requests'] != p['erased_sectors']):
            raise ValueError('Completed SIM IRQ fence lost its finished native frame/bus proof')
        source=p.get('completed_sim_response_source')
        expected_entry={0:ADDRESS,1:0x13,2:0,3:0x40000E40,4:0x4000612C,
            5:1,6:0,7:0x4000612C,12:0x080D6B31,13:self._sp,14:0x40000DAC}
        if (any(self._entry[k] != v for k,v in expected_entry.items())
            or any(int.from_bytes(self._frame[offset:offset+4],'little') != target
                for offset,target in ((0x1C,0x40000DAC),(0x20,0x40000E44),(0x24,0x080D6B31)))):
            raise ValueError('Completed SIM IRQ fence lost its original native entry or saved returns')
        scalar=dict(tag='completed-local-sim73-response9404-irq-v1',command_serial=73,
            native_status_ordinal=p['dma_reads'],native_idle_discard=1,native_sleep_sequence=187)
        hashes={'dma_idle_sha256','sim_dma_sha256','card_sha256','retained_pre_response_card_sha256',
            'status_sha256','idle_fence_sha256','idle_sleep_sha256','irq_sha256'}
        if (not _same(source,scalar) or set(source) != set(scalar)|hashes|{'wake_device_tick'}
            or not _int(source.get('wake_device_tick'),1)
            or any(type(source.get(k)) is not str or len(source[k]) != 64
                or any(c not in '0123456789abcdef' for c in source[k]) for k in hashes)
            or not _int(p.get('irq_read_instruction_clock'),1) or not _int(p.get('irq_read_device_tick'),1)
            or p['irq_read_device_tick']-source['wake_device_tick'] != 39):
            raise ValueError('Completed SIM IRQ fence lost its retained exact response/source receipt')
