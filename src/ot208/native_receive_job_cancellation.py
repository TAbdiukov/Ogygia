"""Observe one native cancel4/0 and its original in-flight receive-job drain.

This is an ordinary CPU-store receipt. It supplies no word, IRQ, completion,
callback, replacement-job input or mutation of a job's counters/target.
"""
from copy import deepcopy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


JOB, REGISTRY, TARGET = 0x444CC, 0x45860, 0x444DC
ENTRY, UNLINK, TARGET_STORE, COMMIT = 0x0819A91C, 0x0819A92A, 0x0819A936, 0x0819A938
CALLER = 0x081A0789
CALLBACKS = (0x080E3845, 0x081A63A5, 0x080F8289)
CODE_WINDOWS = ((0x0819A91C, 0x2C), (0x081A0768, 0x2C))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _guard(condition, detail):
    if not condition: raise Trap('Unsupported OT208 native receive-job cancellation: '+detail)


def _matches(value, expected):
    return isinstance(value, dict) and all(type(value.get(k)) is type(v) and value[k] == v for k,v in expected.items())


class NativeReceiveJobCancellation:
    hook_pcs = (ENTRY, COMMIT)
    ordinary_write_ranges = ((TARGET, TARGET+3), (REGISTRY, REGISTRY+3))

    def __init__(self, image, *, memory_read, registers, request_snapshot, initial_snapshot,
                 deferred_snapshot, receive_snapshot, bpi_snapshot, device_clock, enabled=False):
        if not isinstance(image, (bytes, bytearray, memoryview)) or len(image) != 0x400000 or hashlib.sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Native cancellation requires the exact external unlocked image')
        if type(enabled) is not bool or any(not callable(fn) for fn in (memory_read, registers, request_snapshot,
            initial_snapshot, deferred_snapshot, receive_snapshot, bpi_snapshot, device_clock)):
            raise ValueError('Native cancellation requires strict enable and complete actual source callbacks')
        self._image, self.enabled = bytes(image), enabled
        self._read, self._regs = memory_read, registers
        self._requests, self._initial, self._deferred, self._receive = request_snapshot, initial_snapshot, deferred_snapshot, receive_snapshot
        self._bpi, self._clock = bpi_snapshot, device_clock
        self._pre = self._unlink = self._target_store = self._commit = self._invalid = None

    @property
    def sequence_pending(self):
        return False  # No opaque value or substituted instruction sequence.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address+size <= end for begin,end in ((0,0x100000),
                (0x08000000,0x08400000),(0x40000000,0x4000A000))), 'ordinary source is unbounded')
        data=self._read(address,size)
        _guard(isinstance(data,(bytes,bytearray,memoryview)) and len(data)==size, 'ordinary source is incomplete')
        return bytes(data)

    def _u32(self,address): return int.from_bytes(self._ordinary(address,4),'little')

    def _code(self):
        for address,size in CODE_WINDOWS:
            offset=address-0x08000000
            _guard(self._ordinary(address,size)==self._image[offset:offset+size], 'native cancel/caller code changed')

    def _stamp(self):
        tick=self._clock()
        _guard(type(tick) is int and tick>=0, 'actual device clock is missing')
        return dict(device_tick=tick,kernel_clock=self._u32(0x40005ED8))

    def _sources(self):
        runtime,initial,deferred,receive,bpi=self._requests(),self._initial(),self._deferred(),self._receive(),self._bpi()
        _guard(_matches(runtime,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,job_batches_enabled=True,
            native_request_limit=2740,pending=True,sequence_pending=False)), 'the original finite captured job must remain pending')
        records=runtime.get('requests');count=runtime.get('request_count')
        _guard(type(count) is int and count>=8 and count%4==0 and runtime.get('pending_request_count')==count
            and isinstance(records,list) and len(records)==count, 'actual command output prefix is incomplete')
        _guard(_matches(initial,dict(issued_test_words=9,delivered_test_triplets=3))
            and isinstance(initial.get('native_cold_receive_context'),dict)
            and _matches(deferred,dict(issued_test_words=3,source_batch=1,source_slot=3)),
            'this cancel requires the actually completed persisted-cold initial and deferred inputs')
        from .receive_cold_job_context import initial_descriptor
        context=initial_descriptor(initial,runtime)
        _guard(context is not None and _matches(receive,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            first_logical_serial=5,next_word_index=0,sequence_pending=False)), 'the first original job must be between actual triplets')
        words,serial=receive.get('issued_test_words'),receive.get('next_logical_serial')
        latest=receive.get('latest_input')
        _guard(type(words) is int and words>0 and words%3==0 and type(serial) is int and serial==5+words//3
            and _matches(latest,dict(logical_serial=serial-1,stage=2,value=0))
            and initial.get('pending_request_digest')==digest(records[:4])
            and deferred.get('pending_request_digest')==digest(records[:8]), 'actual old input and command histories disagree')
        source=records[0].get('bpi_prefix_proof');last=records[-1].get('bpi_prefix_proof')
        _guard(isinstance(source,dict) and isinstance(last,dict)
            and _matches(last,dict(logical_serial=count,data_writes=4+5*count,
                initial_setup_data_writes=4,accounted_intervening_data_writes=0,gap_after_logical_serial=0))
            and last.get('native_initial_history_sha256')==source.get('native_initial_history_sha256')
            and _matches(bpi,dict(data_writes=last['data_writes'],control_writes=9,event_enable_writes=21,
                opaque_enable_writes=7,petev=0,immediate_output=0)) and bpi.get('active_slots')=={},
            'the actual original BPI cursor/source changed before this cancellation')
        return runtime,initial,deferred,receive,bpi,count,serial

    def _entry(self):
        _guard(self._invalid is None, 'an invalidated native entry cannot be repaired or rearmed')
        self._code()
        _guard(self._regs(15)==ENTRY and self._regs(0)==4 and self._regs(1)==0 and self._regs(14)==CALLER,
            'only the actual native cancel4/0 caller is supported')
        sp=self._regs(13)
        _guard(type(sp) is int and not sp&3, 'native entry frame is unaligned')
        frame=self._ordinary(sp,0x80)
        runtime,initial,deferred,receive,bpi,count,serial=self._sources()
        job=struct.unpack('<11I',self._ordinary(JOB,44));queue=struct.unpack('<25I',self._ordinary(0x45850,100))
        issued,consumed=job[5:7]
        _guard(job[:5]==(*CALLBACKS,548,2740) and job[10]==0 and count<=issued<=count+4
            and issued<=2740 and issued%4==0 and consumed==serial-1 and consumed<count
            and job[7]==548 and job[8:10]==(issued%548,consumed%548)
            and self._u32(REGISTRY)==self._u32(0x6AE5C)==JOB and self._u32(0x6AE60)==0x1583D0
            and self._ordinary(0xBB620,8)==struct.pack('<2I',issued,count)
            and queue[:5]==(0,0,0,0,JOB) and queue[5:7]==(issued,consumed)
            and queue[23:25]==(consumed,consumed)
            and all(queue[7+n%16]==JOB for n in range(consumed,issued)),
            'the live original pending job and already issued in-flight tail changed')
        self._pre=dict(source='continuously-observed-native-cancel4-drain',pc=ENTRY,frame_sp=sp,
            frame_sha256=hashlib.sha256(frame).hexdigest(),registers=[self._regs(n) for n in range(16)],
            original_job=JOB,original_target=2740,effective_target=issued,source_request_count=count,
            source_request_prefix_sha256=digest(runtime['requests']),source_initial_sha256=digest(initial),
            source_deferred_sha256=digest(deferred),source_receive_sha256=digest(receive),source_bpi_sha256=digest(bpi),
            first_drain_logical_serial=serial,source_input_words=receive['issued_test_words'],
            native_job_words=list(job),native_queue_words=list(queue),**self._stamp())
        return True

    def _frame(self,pc):
        _guard(self._pre is not None and self._invalid is None and self._regs(15)==pc
            and self._regs(13)==self._pre['frame_sp']-8 and self._regs(0)==JOB
            and self._regs(4)==0x45850 and self._regs(14)==CALLER
            and hashlib.sha256(self._ordinary(self._pre['frame_sp'],0x80)).hexdigest()==self._pre['frame_sha256'],
            'actual native cancel frame or first observed entry is missing')
        self._code()
        stamp=self._stamp()
        _guard(stamp['device_tick']>=self._pre['device_tick']
            and stamp['kernel_clock']==self._pre['kernel_clock'], 'native cancel chronology changed')
        return stamp

    def _observe_native_store(self,address,width,value,*,pc,sp=None):
        if not self.enabled or self._pre is None or self._commit is not None or address not in(TARGET,REGISTRY):return False
        _guard(all(type(v) is int for v in(address,width,value,pc,sp)) and width==4 and sp==self._regs(13),
            'only exact actual ordinary word stores are owned')
        stamp=self._frame(pc)
        if address==REGISTRY:
            _guard(pc==UNLINK and value==0 and self._unlink is None and self._target_store is None
                and self._u32(REGISTRY)==JOB and self._u32(TARGET)==2740
                and self._regs(2)==16 and self._regs(3)==0, 'actual registry unlink store changed or replayed')
            self._unlink=dict(address=address,width=width,value=value,pc=pc,pre_sha256=digest(self._pre),**stamp)
        else:
            _guard(pc==TARGET_STORE and value==self._pre['effective_target'] and self._unlink is not None
                and self._target_store is None and self._u32(REGISTRY)==0 and self._u32(TARGET)==2740
                and self._u32(JOB+0x14)==value and self._regs(2)==value,
                'target change must be the native issued value after the actual unlink')
            self._target_store=dict(address=address,width=width,value=value,pc=pc,
                pre_sha256=digest(self._pre),unlink_sha256=digest(self._unlink),**stamp)
        return True

    def _observe_instruction(self,pc):
        if not self.enabled or pc not in self.hook_pcs or self._commit is not None:return False
        if pc==ENTRY:
            if self._pre is not None:return False
            # Other boots/jobs cannot acquire this receipt from held RAM.
            initial=self._initial()
            if not isinstance(initial,dict) or 'native_cold_receive_context' not in initial:return False
            return self._entry()
        if self._pre is None:return False
        stamp=self._frame(pc)
        _guard(self._unlink is not None and self._target_store is not None
            and self._u32(REGISTRY)==0 and self._u32(TARGET)==self._pre['effective_target']
            and self._u32(JOB+0x14)==self._pre['effective_target'] and self._ordinary(JOB+0x28,1)==b'\0',
            'a held target cannot reconstruct missing native unlink/store/commit observations')
        self._commit=dict(pc=pc,pre_sha256=digest(self._pre),unlink_sha256=digest(self._unlink),
            target_store_sha256=digest(self._target_store),**stamp)
        return True

    def observe_native_store(self,address,width,value,*,pc,sp=None):
        try:
            return self._observe_native_store(address,width,value,pc=pc,sp=sp)
        except Trap as error:
            self._invalid=dict(pc=pc,reason=str(error))
            raise

    def observe_instruction(self,pc):
        try:
            return self._observe_instruction(pc)
        except Trap as error:
            self._invalid=dict(pc=pc,reason=str(error))
            raise

    def validate_state(self):
        """A partial receipt stays partial; archive loading never fills a stage."""
        rows=(self._pre,self._unlink,self._target_store,self._commit)
        _guard(type(self.enabled) is bool and self._invalid is None
            and all(row is None or type(row) is dict for row in rows)
            and not (not self.enabled and any(row is not None for row in rows))
            and all(row is None or all(prior is not None for prior in rows[:index])
                    for index,row in enumerate(rows)), 'incomplete or invalidated cancellation receipt')
        if self._pre is None:return
        records=self._requests()['requests']
        pre=self._pre;count=pre.get('source_request_count')
        _guard(type(count) is int and 8<=count<=len(records) and count%4==0
            and type(pre.get('effective_target')) is int and count<=pre['effective_target']<=count+4
            and pre['effective_target']%4==0 and pre['effective_target']<=2740
            and pre.get('source_request_prefix_sha256')==digest(records[:count])
            and pre.get('source_initial_sha256')==digest(self._initial())
            and pre.get('source_deferred_sha256')==digest(self._deferred())
            and type(pre.get('source_input_words')) is int and pre['source_input_words']>0
            and pre['source_input_words']%3==0
            and pre.get('first_drain_logical_serial')==5+pre['source_input_words']//3
            and self._receive()['issued_test_words']>=pre['source_input_words'],
            'stored cancellation source prefixes or finite target changed')
        for index,row in enumerate(rows):
            if row is None:continue
            _guard(type(row.get('device_tick')) is int and 0<=row['device_tick']<=self._clock()
                and type(row.get('kernel_clock')) is int and row['kernel_clock']==pre['kernel_clock']
                and row['device_tick']>=pre['device_tick'], 'stored cancellation chronology changed')
            if index:
                _guard(row.get('pre_sha256')==digest(pre), 'stored cancellation entry link changed')
        if self._unlink is not None:
            _guard(_matches(self._unlink,dict(address=REGISTRY,width=4,value=0,pc=UNLINK)), 'stored unlink changed')
        if self._target_store is not None:
            _guard(_matches(self._target_store,dict(address=TARGET,width=4,value=pre['effective_target'],pc=TARGET_STORE,
                unlink_sha256=digest(self._unlink))), 'stored target link changed')
        if self._commit is not None:validated_cancellation(self.snapshot(),records)

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED native CPU cancel4/0 and in-flight drain receipt; no input or physical completion',
            phase='committed' if self._commit is not None else 'observing' if self._pre is not None else 'unissued',
            completed=self._commit is not None,sequence_pending=False,
            native_entry=deepcopy(self._pre),native_registry_store=deepcopy(self._unlink),
            native_target_store=deepcopy(self._target_store),native_commit=deepcopy(self._commit),
            invalidating_native_observation=deepcopy(self._invalid),
            effective_target=None if self._pre is None else self._pre['effective_target'],
            future_jobs='strict; this receipt supplies no replacement-job input',
            dsp_completion_samples_irqs='UNKNOWN; none supplied')


def validated_cancellation(state, records):
    """Join only actual immutable receipts to still-owned command history."""
    if not isinstance(state,dict) or state.get('native_entry') is None:return None
    _guard(_matches(state,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,completed=True,
        phase='committed',sequence_pending=False,invalidating_native_observation=None)), 'native cancellation is not committed')
    pre,unlink,target,commit=(state.get(k) for k in('native_entry','native_registry_store','native_target_store','native_commit'))
    _guard(_matches(pre,dict(source='continuously-observed-native-cancel4-drain',pc=ENTRY,original_job=JOB,original_target=2740))
        and type(pre.get('effective_target')) is int and type(pre.get('source_request_count')) is int
        and 8<=pre['source_request_count']<=pre['effective_target']<=pre['source_request_count']+4
        and pre['effective_target']<=2740 and pre['effective_target']%4==0
        and state.get('effective_target')==pre['effective_target']
        and isinstance(records,list) and len(records)>=pre['source_request_count']
        and digest(records[:pre['source_request_count']])==pre.get('source_request_prefix_sha256'),
        'the cancellation receipt lost its original command prefix or finite native target')
    _guard(_matches(unlink,dict(address=REGISTRY,width=4,value=0,pc=UNLINK,pre_sha256=digest(pre)))
        and _matches(target,dict(address=TARGET,width=4,value=pre['effective_target'],pc=TARGET_STORE,
            pre_sha256=digest(pre),unlink_sha256=digest(unlink)))
        and _matches(commit,dict(pc=COMMIT,pre_sha256=digest(pre),unlink_sha256=digest(unlink),target_store_sha256=digest(target)))
        and all(type(row.get('device_tick')) is int and type(row.get('kernel_clock')) is int for row in(pre,unlink,target,commit))
        and [row['device_tick'] for row in(pre,unlink,target,commit)]==sorted(row['device_tick'] for row in(pre,unlink,target,commit))
        and len({row['kernel_clock'] for row in(pre,unlink,target,commit)})==1,
        'the actual pre/unlink/target/commit chronology or native store links changed')
    return pre


def validate_live_drain(read, pre, *, following_output_end=None):
    """The old unread FIFO, rather than the newly active scheduler, owns this tail."""
    def words(address,count):
        _guard(type(address) is int and not address&3 and 0<=address<address+4*count<=0x100000,
            'drain source is outside bounded ordinary RAM')
        data=read(address,4*count)
        _guard(isinstance(data,(bytes,bytearray,memoryview)) and len(data)==4*count, 'drain source is incomplete')
        return struct.unpack('<'+'I'*count,data)
    job=words(JOB,11);queue=words(0x45850,25);active=queue[4];target=pre['effective_target']
    _guard(job[:5]==(*CALLBACKS,548,target) and job[5]==target and job[7]==pre['native_job_words'][7]
        and job[8]==target%548 and job[9]==job[6]%548 and job[10]==0
        and pre['native_job_words'][6]<=job[6]<=target
        and queue[:4]==(0,0,0,0) and queue[6]==queue[24]==job[6]
        and all(queue[7+index%16]==JOB for index in range(job[6],target)),
        'only the already-issued unread original job may drain after its native cancellation')
    timer,period=words(0x6AE5C,2)
    _guard(words(REGISTRY,1)==(active,) and active!=JOB and period==0x1583D0,
        'the cancelled job must remain unlinked from new scheduling')
    if active==0:
        _guard(timer==JOB and queue[5]==target, 'the native unlink-before-replacement timer context changed')
    else:
        replacement=words(active,11);issued=replacement[5]
        following=(following_output_end==target+4 and type(following_output_end) is int
                   and job[6]==queue[23]==target-1)
        _guard(timer==active and replacement[:5]==(*CALLBACKS,548,2740)
            and (issued in (0,4) or following and issued==8)
            and replacement[6:]==(0,548 if issued else 0,issued,0,0)
            and queue[5]==target+issued
            and all(queue[7+index%16]==active for index in range(target,queue[5])),
            'only the observed first replacement MCU queue batch may coexist; it receives no input credit')
    return target
