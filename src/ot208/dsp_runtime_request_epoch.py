"""Fresh MCU outputs of the observed replacement receive job; no DSP inputs.

The original request owner and all spent underflow receipts remain independent.
Its first two observed native four-command batches remain separate from inputs.
"""
from copy import deepcopy
import hashlib
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import DSPRuntimeRequestCapture, REQUEST_PC, JOB_WINDOWS, JOB_CALLBACKS, JOB_WRAP, JOB_TARGET
from .native_receive_job_cancellation import validated_cancellation, validate_live_drain, digest
from .variant import UNLOCKED_IMAGE_SHA256
from . import receive_scan_restart


COMMIT_PC=REQUEST_PC+2
CANCELLED_TAIL_END = 168


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 replacement receive-job request: '+detail)


class DSPRuntimeRequestEpoch(DSPRuntimeRequestCapture):
    hook_pcs=(COMMIT_PC,0x080F8288,0x0819ACEC,0x080F829A,0x0819A8BC,
        0x0819A740,0x0819A74E,0x0819A750,0x0819A756,0x0819A758,0x0819BA4E)

    def __init__(self,image,*,memory_read,registers,peer_snapshot,bsi_snapshot,bpi_snapshot,
                 tdma_enable_snapshot,original_request_snapshot,cancellation_snapshot,original_receive_snapshot,
                 device_clock,job_serial=2,job_address=0x44590,global_output_base=164,enabled=False,
                 input_enabled=False,output_limit=4,timing_snapshot=None,marker_snapshot=None,audio_stop_snapshot=None,
                 audio_program_snapshot=None):
        if (type(job_serial) is not int or job_serial!=2 or type(job_address) is not int or job_address!=0x44590
                or type(global_output_base) is not int or global_output_base!=164):
            raise ValueError('Only the actually observed replacement job2 descriptor is supported')
        if any(not callable(fn) for fn in(original_request_snapshot,cancellation_snapshot,original_receive_snapshot,device_clock)):
            raise ValueError('Replacement receive job requires its actual immutable predecessor callbacks')
        if (type(input_enabled) is not bool or type(output_limit) is not int or output_limit not in(4,2740)
                or input_enabled and (not enabled or not callable(timing_snapshot) or not callable(marker_snapshot))
                or any(fn is not None and not callable(fn) for fn in(timing_snapshot,marker_snapshot,audio_stop_snapshot,audio_program_snapshot))):
            raise ValueError('New-job input requires explicit selection and actual timing/marker callbacks')
        super().__init__(image,memory_read=memory_read,registers=registers,peer_snapshot=peer_snapshot,
            bsi_snapshot=bsi_snapshot,bpi_snapshot=bpi_snapshot,tdma_enable_snapshot=tdma_enable_snapshot,
            enabled=enabled,allow_job_batches=True)
        self.job_serial,self.job_address,self.global_output_base=job_serial,job_address,global_output_base
        self._original_requests,self._cancel,self._original_receive=original_request_snapshot,cancellation_snapshot,original_receive_snapshot
        self._clock=device_clock
        self._input_enabled,self._output_limit=input_enabled,output_limit
        self._input_timing,self._input_marker=timing_snapshot,marker_snapshot
        self._audio_stop=audio_stop_snapshot
        self._audio_program=audio_program_snapshot
        self._parents=self._pending_commit=self._invalid=None
        self._normal_restart = False
        self._scan_address = None
        self._scan_history = []
        self._pre_stores=[];self._commits=[]
        # Future input phases are declared from reset, but receive no credit.
        self._input_words=self._input_stage=0;self._input_serial=1
        self._input_context=self._input_batch=self._input_triplet=self._input_last_job=self._input_latest=None
        self._input_first_tick=self._input_last_tick=self._native_end=None

    def _output_base(self):
        if not self._normal_restart:
            return self.global_output_base
        completed = len(self._scan_history)
        if self.global_output_base == CANCELLED_TAIL_END:
            return self.global_output_base + JOB_TARGET * completed
        return JOB_TARGET * (completed+1)

    def _job_address(self):
        return self._scan_address if self._scan_address is not None else self.job_address

    def _job_serial(self):
        return self.job_serial + len(self._scan_history)

    def _request_limit(self):
        return self._output_base() + (JOB_TARGET if self._normal_restart else self._output_limit)

    def _extended_cancelled_tail(self):
        return not self._normal_restart and self.global_output_base == CANCELLED_TAIL_END

    def _context(self,address,sp,**unused):
        return super()._context(address,sp,logical_offset=self._output_base())

    def _sources(self):
        if self._input_words==3288 and len(self._requests)>=1096:
            from .receive_job_epoch_credit_cycle import sources
            return sources(self)
        if self._input_words==1644 and len(self._requests)>=548:
            from .receive_job_epoch_after_credit import sources
            return sources(self)
        if self._input_words>12:
            from .receive_job_epoch_pipeline import pipeline_sources
            return pipeline_sources(self)
        if self._input_words:
            from .receive_job_epoch_outputs import second_batch_sources
            return second_batch_sources(self)
        runtime,cancel,receive=self._original_requests(),self._cancel(),self._original_receive()
        _guard(isinstance(runtime,dict) and isinstance(receive,dict)
            and runtime.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256 and runtime.get('enabled') is True
            and runtime.get('request_count')==runtime.get('pending_request_count')==self.global_output_base
            and runtime.get('pending') is True and runtime.get('sequence_pending') is False,
            'the separate original command owner must retain every actual pending output')
        records=runtime.get('requests');pre=validated_cancellation(cancel,records)
        _guard(pre is not None and pre['effective_target']==self.global_output_base
            and len(records)==self.global_output_base
            and receive.get('issued_test_words')==3*(self.global_output_base-5)
            and receive.get('next_logical_serial')==self.global_output_base and receive.get('next_word_index')==0
            and receive.get('native_job_state',{}).get('native_cancellation_sha256')==digest(cancel)
            and all(row.get('native_job',{}).get('native_cancellation_sha256')==digest(cancel)
                    for row in records[pre['source_request_count']:]),
            'only the observed old-job drain boundary can precede this new MCU batch')
        validate_live_drain(self._read,pre)
        parents=dict(original_request_history_sha256=digest(records),native_cancellation_sha256=digest(cancel),
            original_receive_history_sha256=digest(receive),last_original_request_sha256=digest(records[-1]),
            original_global_output_end=self.global_output_base,source_old_input_words=receive['issued_test_words'],
            source_old_next_logical_serial=receive['next_logical_serial'],job_serial=self.job_serial,job_address=self.job_address)
        if self._extended_cancelled_tail():
            _guard(pre['source_request_count'] == 164, 'the extended drain requires its native four-command tail')
            parents.update(original_bpi_data_writes=records[-1]['bpi_prefix_proof']['data_writes'],
                original_input_prefix_tick=receive['latest_input']['device_tick'])
        _guard(self._parents is None or parents==self._parents, 'an actual predecessor history changed during the new output batch')
        return runtime,cancel,receive,parents

    def _job_proof(self,serial,producer):
        if self._normal_restart or self._extended_cancelled_tail() and serial >= self.global_output_base+4:
            return receive_scan_restart.job(self, serial, producer)
        if self.global_output_base+1096<=serial<self.global_output_base+1100:
            from .receive_job_epoch_credit_cycle import job_proof
            return job_proof(self,serial,producer)
        if self.global_output_base+548<=serial<self.global_output_base+552:
            from .receive_job_epoch_after_credit import job_proof
            return job_proof(self,serial,producer)
        if serial>=self.global_output_base+8:
            from .receive_job_epoch_pipeline import pipeline_job_proof
            return pipeline_job_proof(self,serial,producer)
        if serial>=self.global_output_base+4:
            from .receive_job_epoch_outputs import second_batch_job_proof
            return second_batch_job_proof(self,serial,producer)
        runtime,cancel,receive,parents=self._sources()
        for address,size in JOB_WINDOWS:self._code(address,size)
        _guard(self._ordinary(0xB9F20,8)==struct.pack('<2I',0x0819A761,0x080EF275), 'native filler/result callback changed')
        words=struct.unpack('<11I',self._ordinary(self.job_address,44))
        queue=struct.unpack('<25I',self._ordinary(0x45850,100))
        _guard(words==(*JOB_CALLBACKS,JOB_WRAP,JOB_TARGET,4,0,JOB_WRAP,4,0,0)
            and queue[:5]==(0,0,0,0,self.job_address) and queue[5:7]==(self.global_output_base+4,self.global_output_base-5)
            and queue[23:25]==(self.global_output_base-1,self.global_output_base-5)
            and producer==self.global_output_base+4
            and self._ordinary(0x6AE5C,8)==struct.pack('<2I',self.job_address,0x1583D0),
            'fresh new job, global pending/result FIFO or native timer credit changed')
        self._parents=parents
        return dict(address=self.job_address,job_serial=self.job_serial,job_logical_serial=serial-self.global_output_base+1,
            issued=4,consumed=0,issue_limit=JOB_WRAP,issue_index=4,consume_index=0,
            pending_job_producer=queue[5],pending_job_consumer=queue[6],result_fifo_producer=queue[23],
            result_fifo_consumer=queue[24],scheduling_retired=False,predecessor_history_sha256=digest(parents))

    def _bpi_prefix_proof(self,bpi,words,serial,job):
        if self._normal_restart or self._extended_cancelled_tail():
            return receive_scan_restart.bpi_prefix(self, bpi, words, serial, job)
        if serial>=self.global_output_base+1096:
            from .receive_job_epoch_credit_cycle import bpi_prefix
            return bpi_prefix(self,bpi,words,serial,job)
        if serial>=self.global_output_base+548:
            from .receive_job_epoch_after_credit import bpi_prefix
            return bpi_prefix(self,bpi,words,serial,job)
        original=self._original_requests()['requests'][-1]
        previous=self._requests[-1] if self._requests else original
        cursor=previous.get('bpi_prefix_proof');anchor=original.get('bpi_prefix_proof')
        _guard(isinstance(cursor,dict) and isinstance(anchor,dict)
            and cursor.get('logical_serial')==serial and anchor.get('logical_serial')==self.global_output_base
            and anchor.get('data_writes')==4+5*self.global_output_base
            and anchor.get('initial_setup_data_writes')==4
            and anchor.get('accounted_intervening_data_writes')==0 and anchor.get('gap_after_logical_serial')==0,
            'the actual last original BPI cursor cannot be recreated or rebased')
        expected=dict(data_writes=cursor['data_writes']+5,control_writes=9,event_enable_writes=21,
                      opaque_enable_writes=7,petev=0,immediate_output=0)
        _guard(all(type(bpi.get(k)) is int and bpi[k]==v for k,v in expected.items())
            and bpi.get('active_slots')=={}, 'new command requires its next five actual native BPI outputs')
        self._bpi_recent_suffix(bpi,self._bpi_store_rows(words))
        return dict(anchor,logical_serial=serial+1,previous_data_writes=cursor['data_writes'],data_writes=bpi['data_writes'],
            intervening_data_writes=0,job_serial=self.job_serial,job_logical_serial=serial-self.global_output_base+1,
            predecessor_request_sha256=digest(previous),original_anchor_request_sha256=digest(original),
            scope='actual five-store native replacement-job prefix; absolute BPI cursor retained; no hardware input')

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.enabled or pc!=REQUEST_PC:return False
        if not self._requests:
            producer, consumer = struct.unpack('<2I', self._ordinary(0xBB620, 8))
            if (consumer <= self.global_output_base
                    or int.from_bytes(self._ordinary(0x45860,4),'little') != self.job_address):
                return False
            if self._cancel().get('effective_target') == CANCELLED_TAIL_END:
                # The active scheduler has changed, but the original job still
                # owns any queued output up to its committed cancellation target.
                if consumer <= CANCELLED_TAIL_END:
                    return False
                _guard((producer, consumer) == (CANCELLED_TAIL_END+4, CANCELLED_TAIL_END+1),
                    'the first replacement command must follow the full cancelled output prefix')
                self.global_output_base = CANCELLED_TAIL_END
        try:
            _guard(self._invalid is None and self._pending_commit is None, 'invalidated output or missing previous next-PC commit')
            if not self._requests or len(self._requests) == JOB_TARGET:
                receive_scan_restart.observe_rollover(self)
            before = len(self._requests)
            accepted=super().write_override(address,width,value,pc=pc,sp=sp)
            tick=self._clock()
            _guard(accepted is True and len(self._requests)==before+1 and type(tick) is int and tick>=0,
                'only one actually accepted native store can create a request')
            record=self._requests[-1]
            record.update(job_serial=self._job_serial(),job_logical_serial=len(self._requests),
                accepted_device_tick=tick)
            receipt=dict(pc=pc,frame_sp=sp,registers=[self._regs(n) for n in range(16)],
                native_frame_sha256=record['native_frame_sha256'],request_sha256=digest(record),device_tick=tick,
                predecessor_history_sha256=digest(self._parents))
            self._pre_stores.append(receipt);self._pending_commit=before
            return True
        except Trap as error:
            self._invalid=dict(pc=pc,reason=str(error));raise

    def observe_instruction(self,pc):
        legacy = not self._normal_restart and not self._extended_cancelled_tail()
        if legacy and pc in(0x0819A740,0x0819A74E,0x0819A750,0x0819A756,0x0819A758,0x0819BA4E):
            from .receive_job_epoch_credit_observer import observe_credit_instruction
            from .receive_job_epoch_credit_chain import observe_credit_instruction as observe_next_credit
            try:return observe_next_credit(self,pc) or observe_credit_instruction(self,pc)
            except Trap as error:
                self._invalid=dict(pc=pc,reason=str(error));raise
        if legacy and pc in(0x080F8288,0x0819ACEC,0x080F829A,0x0819A8BC):
            from .receive_job_epoch_end import observe_native_end
            try:return observe_native_end(self,pc)
            except Trap as error:
                self._invalid=dict(pc=pc,reason=str(error));raise
        if not self.enabled or pc!=COMMIT_PC or self._pending_commit is None:return False
        try:
            index=self._pending_commit;pre=self._pre_stores[index];record=self._requests[index]
            self._code(0x080EDE10,0x274)
            _guard(self._invalid is None and self._regs(15)==pc and index==len(self._commits)
                and [self._regs(n) for n in range(15)]==pre['registers'][:15]
                and hashlib.sha256(self._ordinary(pre['frame_sp'],0x80)).hexdigest()==pre['native_frame_sha256']
                and digest(record)==pre['request_sha256'] and self._clock()>=pre['device_tick'],
                'next-PC commit lost its actual store, exact frame or original native register context')
            if legacy or self._extended_cancelled_tail() and index < 4:
                self._sources()
            self._commits.append(dict(pc=pc,request_sha256=digest(record),pre_store_sha256=digest(pre),device_tick=self._clock()))
            self._pending_commit=None
            return True
        except Trap as error:
            self._invalid=dict(pc=pc,reason=str(error));raise

    def read_override(self,address,width,**context):
        if self._normal_restart:
            return receive_scan_restart.read(self, address, width, **context)
        if not self._input_enabled or not self._requests:return None
        if self._extended_cancelled_tail():
            return receive_scan_restart.read(self, address, width, **context)
        from .receive_job_epoch_inputs import read_initial_input
        try:
            if self._input_serial==1096:
                from .receive_job_epoch_empty_credit import read_empty_credit_input
                return read_empty_credit_input(self,address,width,timing_snapshot=self._input_timing,
                    marker_snapshot=self._input_marker,enabled=True,**context)
            if self._input_serial==548:
                from .receive_job_epoch_credit import read_credit_input
                return read_credit_input(self,address,width,timing_snapshot=self._input_timing,
                    marker_snapshot=self._input_marker,enabled=True,**context)
            if self._input_serial>=5:
                from .receive_job_epoch_pipeline import read_pipeline_input
                return read_pipeline_input(self,address,width,timing_snapshot=self._input_timing,
                    marker_snapshot=self._input_marker,enabled=True,**context)
            from .receive_job_epoch_deferred import PCS,read_deferred_input
            if context.get('pc') in PCS:
                # Replacement commands can precede the original job's final
                # deferred triplet. Until this owner has its actual first nine
                # words, leave that consumer to the original bounded provider.
                if self._input_words<9:return None
                return read_deferred_input(self,address,width,timing_snapshot=self._input_timing,
                    marker_snapshot=self._input_marker,enabled=True,**context)
            return read_initial_input(self,address,width,timing_snapshot=self._input_timing,
                marker_snapshot=self._input_marker,enabled=True,**context)
        except Trap as error:
            self._invalid=dict(pc=context.get('pc'),reason=str(error));raise

    def validate_state(self):
        """Verify stored native receipts; loading cannot fill an absent commit."""
        _guard(type(self._normal_restart) is bool and type(self._scan_history) is list
            and (self._normal_restart or self._scan_address is None and not self._scan_history),
            'invalid native restart selection')
        if self._normal_restart or self._extended_cancelled_tail():
            receive_scan_restart.validate(self)
            return
        _guard(type(self.enabled) is bool and type(self.job_serial) is int and self.job_serial==2
            and type(self.job_address) is int and self.job_address==0x44590
            and type(self.global_output_base) is int and self.global_output_base==164 and self._invalid is None
            and all(type(rows) is list for rows in(self._requests,self._pre_stores,self._commits)),
            'stored epoch selection or native history is invalid')
        count,committed=len(self._requests),len(self._commits)
        from .receive_job_epoch_credit_cycle import capture_limit
        _guard(0<=committed<=count<=min(capture_limit(self),self._output_limit) and count-committed<=1 and len(self._pre_stores)==count
            and (self._pending_commit is None or type(self._pending_commit) is int)
            and self._pending_commit==(committed if count>committed else None)
            and (self.enabled or count==0)
            and type(self._input_enabled) is bool and type(self._output_limit) is int and self._output_limit in(4,2740)
            and all(type(value) is int for value in(self._input_words,self._input_stage,self._input_serial))
            and self._first_four_request_digest is self._mode_baseline is None and self.fresh_mode_reads==self.blocked_reads==0
            and (self._input_last_job is None if self._input_words<=9 else type(self._input_last_job) is dict),
            'missing native output stages or unsupported new-job input history')
        if not self._input_enabled:
            _guard(self._input_words==self._input_stage==0 and self._input_serial==1,
                'new-job words require their separately selected finite virtual policy')
        from .receive_job_epoch_inputs import validate_initial_inputs
        validate_initial_inputs(self)
        from .receive_job_epoch_end import validate_native_end
        validate_native_end(self)
        from .receive_job_epoch_credit_observer import validate_credit_release
        validate_credit_release(self)
        from .receive_job_epoch_credit_chain import validate_credit_chain
        validate_credit_chain(self)
        if not count:
            _guard(self._parents is None and self._sp is None and self._job_state is None, 'unissued epoch has fabricated parents')
            return
        runtime,cancel,receive=self._original_requests(),self._cancel(),self._original_receive()
        _guard(type(self._parents) is dict and runtime.get('request_count')==runtime.get('pending_request_count')==164
            and len(runtime.get('requests',[]))==164
            and self._parents.get('original_request_history_sha256')==digest(runtime['requests'])
            and self._parents.get('native_cancellation_sha256')==digest(cancel)
            and self._parents.get('last_original_request_sha256')==digest(runtime['requests'][-1])
            and self._parents.get('source_old_input_words')==477
            and self._parents.get('source_old_next_logical_serial')==164
            and self._parents.get('original_global_output_end')==164
            and self._parents.get('job_serial')==2 and self._parents.get('job_address')==0x44590
            and type(receive.get('issued_test_words')) is int and 477<=receive['issued_test_words']<=480,
            'stored epoch lost its independent immutable original history')
        _guard(validated_cancellation(cancel,runtime['requests']) is not None, 'stored epoch lacks native cancellation')
        from .receive_job_epoch_credit_cycle import gap_limits
        gaps=gap_limits(self)
        for index,(record,pre) in enumerate(zip(self._requests,self._pre_stores)):
            _guard(isinstance(record,dict) and isinstance(pre,dict)
                and all(type(record.get(k)) is int and record[k]==v for k,v in dict(sequence=165+index,
                    logical_serial=165+index,job_logical_serial=1+index,job_serial=2,command=3,width=2,
                    address=0x5000008A+4*(index%4),pc=REQUEST_PC,slot=index%4,
                    queue_producer=168+4*(index//4),queue_consumer=165+index).items())
                and record.get('state')=='pending; DSP execution unsupported'
                and record.get('frame_sp')==self._sp==pre.get('frame_sp')
                and pre.get('request_sha256')==digest(record)
                and pre.get('predecessor_history_sha256')==digest(self._parents)
                and record.get('native_frame_sha256')==pre.get('native_frame_sha256')
                and type(pre.get('device_tick')) is int and 0<=pre['device_tick']<=self._clock()
                and record.get('accepted_device_tick')==pre['device_tick']
                and type(pre.get('registers')) is list and len(pre['registers'])==16
                and pre['registers'][15]==pre.get('pc')==REQUEST_PC
                and pre['registers'][13]==self._sp
                and record.get('native_job',{}).get('address')==self.job_address
                and record.get('native_job',{}).get('predecessor_history_sha256')==digest(self._parents)
                and record.get('bpi_prefix_proof',{}).get('previous_data_writes')==824+5*index+sum(index>n for n in gaps)
                and record.get('bpi_prefix_proof',{}).get('data_writes')==829+5*index+sum(index>=n for n in gaps),
                'stored new request lost its actual caller/frame/BPI/output receipt')
            if 4<=index<8:
                job=record['native_job']
                _guard(self._input_words>=9 and job.get('own_published_test_words')==9
                    and job.get('own_first_input_context_sha256')==digest(self._input_context)
                    and all(job.get(k)==v for k,v in dict(job_logical_serial=index+1,issued=8,consumed=0,
                        issue_limit=548,issue_index=8,consume_index=0,pending_job_producer=172,
                        pending_job_consumer=163,result_fifo_producer=167,result_fifo_consumer=163).items()),
                    'stored second batch lost its own actual first-pass/native FIFO proof')
            elif 1096<=index<1100:
                from .receive_job_epoch_credit_cycle import validate_output
                validate_output(self,index,record)
            elif 548<=index<552:
                from .receive_job_epoch_after_credit import validate_output
                validate_output(self,index,record)
            elif index>=8:
                from .receive_job_epoch_pipeline import validate_pipeline_output
                validate_pipeline_output(self,index,record,pre)
            if index<committed:
                commit=self._commits[index]
                _guard(isinstance(commit,dict) and commit.get('pc')==COMMIT_PC
                    and commit.get('request_sha256')==digest(record) and commit.get('pre_store_sha256')==digest(pre)
                    and type(commit.get('device_tick')) is int and pre['device_tick']<=commit['device_tick']<=self._clock(),
                    'stored new request has no actual native next-PC commit')

    def _metadata(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED native MCU replacement-job output capture; no DSP execution or input',
            job_serial=self._job_serial(),job_address=self._job_address(),job_target=JOB_TARGET,job_wrap=JOB_WRAP,
            global_output_base=self._output_base(),native_output_limit=self._request_limit()-self._output_base(),
            request_count=len(self._requests),pending_request_count=len(self._requests),pending=bool(self._requests),
            completed=len(self._requests)==len(self._commits)==self._request_limit()-self._output_base(),sequence_pending=False,
            pending_commit=self._pending_commit,predecessor_history=deepcopy(self._parents),
            invalidating_native_observation=deepcopy(self._invalid),issued_test_words=self._input_words,
            input_scope=('DELIBERATE VIRTUAL underflow for the verified scan after normal completion; physical RF/DSP meanings UNKNOWN'
                if self._normal_restart else
                'DELIBERATE VIRTUAL underflow for the verified replacement after the extended cancelled tail; physical RF/DSP meanings UNKNOWN'
                if self._extended_cancelled_tail() and self._input_enabled else
                'DELIBERATE VIRTUAL underflow for observed job2 only; actual native request/credit pipeline; physical RF/DSP meanings UNKNOWN'
                if self._input_enabled else 'strict; no replacement-job sample, companion word, status, IRQ or completion is supplied'))

    def snapshot(self):
        result=dict(self._metadata(),requests=deepcopy(self._requests),
            native_pre_stores=deepcopy(self._pre_stores),native_commits=deepcopy(self._commits))
        if self._normal_restart or self._extended_cancelled_tail():
            result.update(next_job_logical_serial=self._input_serial,next_word_index=self._input_stage,
                latest_virtual_input=deepcopy(self._input_latest),
                first_virtual_input_device_tick=self._input_first_tick,last_virtual_input_device_tick=self._input_last_tick)
            if self._normal_restart:
                result['completed_refreshes'] = deepcopy(self._scan_history)
        elif self._input_enabled:
            from .receive_job_epoch_resume import normal_limit
            from .receive_job_epoch_credit_cycle import capture_limit
            cap=normal_limit(self)
            result.update(virtual_job_input_limit=3*JOB_TARGET,
                supported_virtual_input_prefix=3*cap if cap<=1096 else 3*(cap-1),
                supported_native_output_prefix=capture_limit(self),
                next_job_logical_serial=self._input_serial,next_word_index=self._input_stage,
                native_first_input_context=deepcopy(self._input_context),latest_virtual_input=deepcopy(self._input_latest),
                first_virtual_input_device_tick=self._input_first_tick,last_virtual_input_device_tick=self._input_last_tick)
            if self._native_end is not None:result['native_old_job_end']=deepcopy(self._native_end)
            if isinstance(self._input_last_job,dict) and self._input_last_job.get('native_credit_release') is not None:
                result['native_credit_release']=deepcopy(self._input_last_job['native_credit_release'])
            if isinstance(self._input_last_job,dict) and 'native_credit_releases' in self._input_last_job:
                result['native_credit_releases']=deepcopy(self._input_last_job['native_credit_releases'])
        return result

    def initial_output_snapshot(self):
        """The genuine first four receipts stay independent of later epochs."""
        if self._normal_restart and self.global_output_base == CANCELLED_TAIL_END:
            return deepcopy(self._scan_history[0]['cancelled_handoff'])
        count,committed=min(4,len(self._requests)),min(4,len(self._commits))
        complete=count==committed==4
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED native MCU replacement-job output capture; no DSP execution or input',
            job_serial=self._job_serial(),job_address=self._job_address(),job_target=JOB_TARGET,job_wrap=JOB_WRAP,
            global_output_base=self._output_base(),native_output_limit=4,request_count=count,pending_request_count=count,
            pending=bool(count),completed=complete,sequence_pending=False,
            pending_commit=None if complete else self._pending_commit,predecessor_history=deepcopy(self._parents),
            invalidating_native_observation=None if complete else deepcopy(self._invalid),issued_test_words=0,
            input_scope='strict; no replacement-job sample, companion word, status, IRQ or completion is supplied',
            requests=deepcopy(self._requests[:4]),native_pre_stores=deepcopy(self._pre_stores[:4]),native_commits=deepcopy(self._commits[:4]))

    def request_snapshot_for(self,global_serial):
        if type(global_serial) is not int or global_serial<=0:raise ValueError('Actual global request serial must be positive')
        index=global_serial-self._output_base()-1
        return dict(self._metadata(),requested_global_serial=global_serial,
            request=deepcopy(self._requests[index]) if 0<=index<len(self._requests) else None,
            native_pre_store=deepcopy(self._pre_stores[index]) if 0<=index<len(self._pre_stores) else None,
            native_commit=deepcopy(self._commits[index]) if 0<=index<len(self._commits) else None)

    def trace_snapshot(self):
        from .receive_job_epoch_trace import trace_snapshot
        return trace_snapshot(self)


def validated_output_batch(state,*,original_request_history_sha256,last_original_request_sha256,cancellation_snapshot):
    """Join one fully observed four-store/four-commit batch, without live reads."""
    base = cancellation_snapshot.get('effective_target')
    _guard(type(base) is int and base in (164, CANCELLED_TAIL_END), 'unknown cancelled output boundary')
    end = base + 4
    expected=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,job_serial=2,job_address=0x44590,
        global_output_base=base,native_output_limit=4,request_count=4,pending_request_count=4,pending=True,
        completed=True,sequence_pending=False,pending_commit=None,invalidating_native_observation=None,issued_test_words=0)
    _guard(isinstance(state,dict) and all(type(state.get(k)) is type(v) and state[k]==v for k,v in expected.items()),
        'following work requires its actual complete MCU-only output batch')
    parents=state.get('predecessor_history')
    _guard(isinstance(parents,dict)
        and parents.get('original_request_history_sha256')==original_request_history_sha256
        and parents.get('last_original_request_sha256')==last_original_request_sha256
        and parents.get('native_cancellation_sha256')==digest(cancellation_snapshot)
        and parents.get('original_global_output_end')==base and parents.get('source_old_input_words')==3*(base-5)
        and parents.get('source_old_next_logical_serial')==base
        and parents.get('job_serial')==2 and parents.get('job_address')==0x44590,
        'following output batch lost its immutable original request/cancellation parents')
    records,stores,commits=(state.get(k) for k in('requests','native_pre_stores','native_commits'))
    _guard(all(isinstance(rows,list) and len(rows)==4 for rows in(records,stores,commits)), 'following native stages are incomplete')
    last_tick=-1
    bpi_anchor = 4 + 5*base
    for index,(record,pre,commit) in enumerate(zip(records,stores,commits)):
        _guard(isinstance(record,dict) and isinstance(pre,dict) and isinstance(commit,dict)
            and all(type(record.get(k)) is int and record[k]==v for k,v in dict(sequence=base+1+index,
                logical_serial=base+1+index,job_logical_serial=index+1,job_serial=2,command=3,width=2,pc=REQUEST_PC,
                address=0x5000008A+4*index,slot=index,queue_producer=end,queue_consumer=base+1+index).items())
            and record.get('state')=='pending; DSP execution unsupported'
            and record.get('native_job',{}).get('address')==0x44590
            and record.get('native_job',{}).get('predecessor_history_sha256')==digest(parents)
            and record.get('bpi_prefix_proof',{}).get('previous_data_writes')==bpi_anchor+5*index
            and record.get('bpi_prefix_proof',{}).get('data_writes')==bpi_anchor+5*(index+1)
            and pre.get('pc')==REQUEST_PC and pre.get('frame_sp')==record.get('frame_sp')
            and pre.get('native_frame_sha256')==record.get('native_frame_sha256')
            and pre.get('predecessor_history_sha256')==digest(parents) and pre.get('request_sha256')==digest(record)
            and commit.get('pc')==COMMIT_PC and commit.get('pre_store_sha256')==digest(pre)
            and commit.get('request_sha256')==digest(record)
            and type(pre.get('device_tick')) is int and type(commit.get('device_tick')) is int
            and last_tick<=pre['device_tick']<=commit['device_tick']
            and record.get('accepted_device_tick')==pre['device_tick'],
            'following request order, actual store/frame/BPI or native next-PC commit changed')
        last_tick=commit['device_tick']
    return end,last_tick


# Definition-time reference used only to qualify a private read-only fast path.
# Class-level or instance query overrides keep their ordinary callback behavior.
_CANONICAL_REQUEST_SNAPSHOT_FOR = DSPRuntimeRequestEpoch.request_snapshot_for
