"""Prospective status receipt and exact opaque discard for fully cleaned SIM139."""
from copy import deepcopy
from hashlib import sha256
import marshal

from .variant import UNLOCKED_IMAGE_SHA256
from .opaque_idle_emi_fence import (OpaqueIdleEMIFenceRead, ADDRESS, READ_PC, CLOBBER_PC,
    HELPER, HELPER_SOURCE, HELPER_SIZE, VENEER, VENEER_SOURCE, VENEER_SIZE,
    SAVED_RETURN, FLASH_POLICIES)
from .retired_sim_dma_quiescence import (retired_engine_source, valid_source, guard,
    integer, digest, same, sha, STATUS_ADDRESS, STATUS_PC, READ_DISTANCE, COMMANDS)
from .sim_dma import live_dma_snapshot
from .virtual_sim_card import live_card_snapshot

SP = 0x40007B9C
RECEIPT_KEYS = {'address','width','value','pc','sp','instruction_clock','device_tick','ordinal',
    'source','entry_registers','frame_sha256','native_code_sha256'}
READ_KEYS = {'address','width','value','pc','sp','instruction_clock','device_tick','ordinal'}


def _image(data):
    if not isinstance(data,(bytes,bytearray,memoryview)) or sha256(data).hexdigest() != UNLOCKED_IMAGE_SHA256:
        raise ValueError('Retired SIM fence requires the verified external unlocked image')


def _code_hashes(image):
    return [sha256(image[source-0x08000000:source-0x08000000+size]).hexdigest()
        for source,size in ((HELPER_SOURCE,HELPER_SIZE),(VENEER_SOURCE,VENEER_SIZE))]


def valid_receipt(row):
    return (type(row) is dict and set(row) == RECEIPT_KEYS
        and same(row,dict(address=STATUS_ADDRESS,width=4,value=0,pc=STATUS_PC,sp=SP))
        and all(integer(row.get(k),1) for k in ('instruction_clock','device_tick','ordinal'))
        and valid_source(row.get('source')) and sha(row.get('frame_sha256'))
        and (row['source']['pending_card_response_deadline'] is None
            or row['device_tick'] < row['source']['pending_card_response_deadline'])
        and type(row.get('native_code_sha256')) is list and len(row['native_code_sha256']) == 2
        and all(sha(v) for v in row['native_code_sha256'])
        and type(row.get('entry_registers')) is list and len(row['entry_registers']) == 16
        and all(integer(v,0,0xFFFFFFFF) for v in row['entry_registers'])
        and all(row['entry_registers'][k] == v for k,v in
            {0:STATUS_ADDRESS,6:1,7:0x4000612C,13:SP,14:0x40000E93,15:STATUS_PC}.items()))


class NativeRetiredSIMDMAStatusReceipt:
    def __init__(self, image, *, memory_read, registers, dma_snapshot, sim_dma_snapshot,
                 card_snapshot, instruction_clock, device_clock, enabled=False):
        _image(image)
        callbacks=(memory_read,registers,dma_snapshot,sim_dma_snapshot,card_snapshot,instruction_clock,device_clock)
        if type(enabled) is not bool or any(not callable(fn) for fn in callbacks):
            raise ValueError('Retired SIM receipt requires explicit source/clock/memory callbacks and boolean enable')
        self._image=bytes(image);self.enabled=enabled
        self._read,self._regs,self._dma,self._sim,self._card,self._instruction,self._clock=callbacks
        self._observed=0;self._receipt=self._last_read=self._invalidated=None
        self._source_cache = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self,address,size):
        guard(any(lo<=address<address+size<=hi for lo,hi in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'receipt context source is outside ordinary memory')
        data=self._read(address,size)
        guard(isinstance(data,(bytes,bytearray,memoryview)) and len(data)==size,
            'receipt context source is incomplete')
        return bytes(data)

    def _context(self,sp):
        regs=[self._regs(i) for i in range(16)]
        guard(type(sp) is int and sp==SP and all(integer(v,0,0xFFFFFFFF) for v in regs)
            and all(regs[k]==v for k,v in {0:STATUS_ADDRESS,6:1,
                7:0x4000612C,13:SP,14:0x40000E93,15:STATUS_PC}.items()),
            'the accepted read must be the actual masked native IDLE caller')
        frame=self._ordinary(sp,0x28)
        guard(int.from_bytes(frame[0x24:0x28],'little')==SAVED_RETURN
            and self._ordinary(0x40006138,4)==bytes(4)
            and self._ordinary(0x40006594,4)==(0x29798).to_bytes(4,'little')
            and self._ordinary(0x29798+0xC,8)==b'KSATIDLE'
            and self._ordinary(0x29798+0x5C,4)==(HELPER|1).to_bytes(4,'little'),
            'the actual IDLE TCB, native entry/caller or DCM guard changed')
        hashes=[]
        for target,source,size in ((HELPER,HELPER_SOURCE,HELPER_SIZE),(VENEER,VENEER_SOURCE,VENEER_SIZE)):
            code=self._image[source-0x08000000:source-0x08000000+size]
            guard(self._ordinary(source,size)==code and self._ordinary(target,size)==code,
                'the real copied IDLE/status/clock sequence changed')
            hashes.append(sha256(code).hexdigest())
        return regs,sha256(frame).hexdigest(),hashes

    def observe_native_read(self,address,width,value,*,pc,sp=None):
        if not self.enabled or address != STATUS_ADDRESS:
            return False
        self._observed+=1;self._receipt=None
        row=dict(address=address,width=width,value=value,pc=pc,sp=sp,
            instruction_clock=None,device_tick=None,ordinal=self._observed)
        self._last_read=row
        try:
            cpu,tick=self._instruction(),self._clock()
            row.update(instruction_clock=cpu,device_tick=tick)
            guard(all(type(v) is int for v in (address,width,value,pc))
                and (address,width,value,pc)==(STATUS_ADDRESS,4,0,STATUS_PC)
                and integer(cpu,1) and integer(tick,1),
                'only an already accepted native W32 status zero can seal this receipt')
            regs,frame,code=self._context(sp)
            source = self._engine_source(tick)
            self._receipt=dict(row,source=source,entry_registers=regs,frame_sha256=frame,native_code_sha256=code)
            self._invalidated=None
            return True
        except Exception as error:
            # The ordinary SIMDMA owner has already accepted the read. Missing
            # provenance changes only this passive eligibility, never the bus.
            self._invalidated=type(error).__name__+': '+str(error)[:384]
            return False

    def _engine_source(self, tick):
        dma, sim, card = self._dma(), live_dma_snapshot(self._sim), live_card_snapshot(self._card)
        # Recheck live content on every poll. The binary key distinguishes bools,
        # integers and container types and omits object identity and references.
        # It is process-local and is never loaded from a save state.
        try:
            key = marshal.dumps((dma, sim, card), 2)
        except ValueError:
            return retired_engine_source(dma=dma, sim_dma=sim, card=card, device_tick=tick)
        cached = self._source_cache
        if cached is not None:
            prior_key, completion_tick, source = cached
            deadline = source['pending_card_response_deadline']
            if tick >= completion_tick and (deadline is None or tick < deadline) and key == prior_key:
                return dict(source)
        source = retired_engine_source(dma=dma, sim_dma=sim, card=card, device_tick=tick)
        # A successful proof bounds every earlier transfer by the final
        # completion. Keep checking that live tick bound on cache hits.
        self._source_cache = (key, sim['completed_transfers'][-1]['completion_tick'], dict(source))
        return source

    def snapshot(self):
        return dict(policy='PASSIVE prospective fully-cleaned local SIM status receipt; no supplied status',
            enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
            observed_native_global_reads=self._observed,eligible_receipt=deepcopy(self._receipt),
            last_native_read=deepcopy(self._last_read),unavailable_reason=self._invalidated)

    trace_snapshot=snapshot

    def validate_state(self):
        _image(self._image)
        if type(self.enabled) is not bool or not integer(self._observed):
            raise ValueError('Invalid retired SIM receipt counters')
        if self._observed==0:
            if any(v is not None for v in (self._receipt,self._last_read,self._invalidated)):
                raise ValueError('Unissued retired SIM receipt contains reconstructed history')
            return
        row=self._last_read
        if (type(row) is not dict or set(row)!=READ_KEYS
                or not same(row,dict(address=STATUS_ADDRESS,ordinal=self._observed))
                or not integer(row.get('width'),1,8) or not integer(row.get('value'),0,0xFFFFFFFF)
                or not integer(row.get('pc'),0,0xFFFFFFFF) or not integer(row.get('sp'),0,0xFFFFFFFF)
                or any(row.get(k) is not None and not integer(row[k],1)
                    for k in ('instruction_clock','device_tick'))):
            raise ValueError('Retired SIM receipt lost its actual latest accepted read')
        if self._receipt is None:
            if type(self._invalidated) is not str or not 1<=len(self._invalidated)<=512:
                raise ValueError('Unavailable retired SIM receipt lost its diagnostic')
        elif (not valid_receipt(self._receipt) or self._invalidated is not None
                or self._receipt['native_code_sha256']!=_code_hashes(self._image)
                or any(type(self._receipt[k]) is not type(v) or self._receipt[k]!=v for k,v in row.items())):
            raise ValueError('Retired SIM receipt does not join its actual accepted read')


class OpaqueRetiredSIMDMAEMIFence(OpaqueIdleEMIFenceRead):
    def __init__(self,image,*,memory_read,registers,bus_snapshot,dma_snapshot,sim_dma_snapshot,
                 card_snapshot,status_snapshot,instruction_clock,device_clock,enabled=False):
        callbacks=(dma_snapshot,sim_dma_snapshot,card_snapshot,status_snapshot,instruction_clock,device_clock)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Retired SIM fence requires explicit actual source/clock callbacks')
        super().__init__(image,memory_read=memory_read,registers=registers,bus_snapshot=bus_snapshot,enabled=enabled)
        self._dma,self._sim,self._card,self._status,self._instruction,self._clock=callbacks

    def read_override(self,address,width,*,pc,sp,r2=None):
        if not self.enabled or address!=ADDRESS or pc!=READ_PC:
            return None
        engine,card=live_dma_snapshot(self._sim),live_card_snapshot(self._card)
        if type(engine) is not dict or type(card) is not dict:
            return None
        starts = engine.get('accepted_starts')
        startup = integer(starts, 2, 2) and (card.get('pending_kind') in ('off', 'reset')
            or same(card, dict(atr_events=2, pending_kind=None)))
        if not startup and (not integer(starts, COMMANDS) or card.get('pending_kind') is not None
                or card.get('next_deadline') is not None):
            return None  # Earlier boot/pending-response owners keep their exact scopes.
        return super().read_override(address,width,pc=pc,sp=sp,r2=r2)

    def _metadata(self):
        bus=self._bus();dma,engine,card=self._dma(),live_dma_snapshot(self._sim),live_card_snapshot(self._card)
        guard(same(bus,dict(coherent_memory=True,pending_flash_restores=0))
            and type(bus.get('dma')) is dict and digest(bus['dma'])==digest(dma),
            'ordinary coherent bus and the unchanged DMA owner must agree')
        flash=bus.get('flash')
        guard(type(flash) is dict and flash.get('state')=='ARRAY' and flash.get('policy') in FLASH_POLICIES,
            'bounded synchronous NOR must have returned to ARRAY')
        counts={k:flash.get(k)for k in ('program_requests','programmed_halfwords','erase_requests','erased_sectors')}
        guard(all(integer(v)for v in counts.values())
            and counts['program_requests']==counts['programmed_halfwords']
            and counts['erase_requests']==counts['erased_sectors'], 'NOR work cannot remain deferred')
        status=self._status()
        guard(same(status,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,unavailable_reason=None)),
            'a prospectively observed fully-retired status receipt is required')
        row=status.get('eligible_receipt')
        guard(valid_receipt(row) and row['native_code_sha256']==_code_hashes(self._image)
            and type(status.get('observed_native_global_reads')) is int
            and status['observed_native_global_reads']==row['ordinal'], 'the latest accepted status receipt changed')
        current=retired_engine_source(dma=dma,sim_dma=engine,card=card,device_tick=self._clock())
        guard(digest(current)==digest(row['source']), 'engine/card history changed after the real status read')
        # E9C overwrites R1 and EA2 overwrites R2 before either incoming
        # value is read. Keep both actual pre-values in the receipt. The
        # original native fence still requires its known post-prefix R2.
        post_r2=self._regs(2)
        guard(sha256(self._ordinary(SP,0x28)).hexdigest()==row['frame_sha256']
            and type(post_r2)is int and post_r2==0x80000300
            and all(self._regs(i)==row['entry_registers'][i] for i in range(3,15)),
            'native caller/frame diverged between status and the opaque discard')
        if not self.sequence_pending:
            guard(row['ordinal']>self._last_dma_reads
                and self._instruction()==row['instruction_clock']+READ_DISTANCE
                and self._clock()==row['device_tick']+READ_DISTANCE,
                'the real read-to-read27-admission join is missing, stale or replayed')
        else:
            guard(digest(row)==digest(self._bus_proof['native_status_receipt']),
                'status changed during the original three-instruction discard')
        return dict(dma_reads=row['ordinal'],flash_policy=flash['policy'],**counts,
            retired_sim_dma_source=current,native_status_receipt=deepcopy(row))

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='OPAQUE native IDLE discard after fully cleaned local SIM transfers',
            dma_scope='genuine START/payload/STOP/ACK receipts; card idle; reset-owner uncertainty retained',
            last_bus_proof=deepcopy(self._bus_proof))
        return state

    trace_snapshot=snapshot

    def validate_state(self):
        _image(self._image)
        if (type(self.enabled) is not bool or self.sequence_pending
                or any(not integer(v)for v in (self.admitted_reads,self.completed_discards,
                    self.native_known_stores,self._last_dma_reads))
                or self.admitted_reads!=self.completed_discards or self.native_known_stores!=self.completed_discards
                or self.completed_discards>self._last_dma_reads):
            raise ValueError('Retired SIM fence archives require the exact completed discard')
        if not self.completed_discards:
            if (any(v is not None for v in (self._entry,self._sp,self._flags,self._bus_proof,self._first_sp,self._last_pc))
                    or self._store_seen is not False or self._last_dma_reads!=0):
                raise ValueError('Unissued retired SIM fence contains reconstructed history')
            return
        saved=self._bus_proof
        if (type(saved) is not dict or set(saved)!={'dma_reads','flash_policy','program_requests',
                'programmed_halfwords','erase_requests','erased_sectors','retired_sim_dma_source','native_status_receipt'}
                or not valid_receipt(saved.get('native_status_receipt'))
                or saved['native_status_receipt']['native_code_sha256']!=_code_hashes(self._image)
                or type(saved.get('dma_reads')) is not int or saved['dma_reads']!=self._last_dma_reads
                or saved['dma_reads']!=saved['native_status_receipt']['ordinal']
                or not valid_source(saved.get('retired_sim_dma_source'))
                or digest(saved['retired_sim_dma_source'])!=digest(saved['native_status_receipt']['source'])
                or saved.get('flash_policy') not in FLASH_POLICIES
                or any(not integer(saved.get(k))for k in ('program_requests','programmed_halfwords','erase_requests','erased_sectors'))
                or saved['program_requests']!=saved['programmed_halfwords'] or saved['erase_requests']!=saved['erased_sectors']
                or type(self._entry) is not tuple or len(self._entry)!=15
                or any(not integer(v,0,0xFFFFFFFF)for v in self._entry)
                or self._sp!=SP or self._first_sp!=SP or self._entry[13]!=SP
                or self._entry[0]!=ADDRESS or self._entry[1]!=0x303 or self._entry[2]!=0x80000300 or self._entry[4]>4999
                or any(self._entry[i]!=saved['native_status_receipt']['entry_registers'][i]for i in range(3,15))
                or not integer(self._flags,0,0xFFFFFFFF) or self._flags&0xF00000FF!=0xF3
                or self._last_pc!=CLOBBER_PC or self._store_seen is not True):
            raise ValueError('Retired SIM fence lost its actual source, native frame or finished tail')
        status=self._status()
        if (type(status) is not dict or not integer(status.get('observed_native_global_reads'),self._last_dma_reads)
                or status['observed_native_global_reads']==self._last_dma_reads
                and digest(status.get('eligible_receipt'))!=digest(saved['native_status_receipt'])):
            raise ValueError('Retired fence no longer joins its separate passive observer')
