"""The observed second MCU batch after job2's own first nine test words.

No input is supplied and no pending request is completed here. Later batch or
software-end/control phases remain diagnostic until independently observed.
"""
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS,JOB_WINDOWS
from .native_receive_job_cancellation import digest
from .receive_job_epoch_inputs import validate_initial_inputs


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 later job2 MCU request: '+detail)


def second_batch_sources(owner):
    index=owner._pending_commit if owner._pending_commit is not None else len(owner._requests)
    _guard(owner._input_enabled is True and owner._output_limit==2740
        and type(index) is int and 4<=index<8 and owner._input_words==9
        and owner._input_serial==4 and owner._input_stage==0 and owner._native_end is None,
        'only the actually observed second batch after the first native three results is admitted')
    validate_initial_inputs(owner)
    runtime,cancel,old=owner._original_requests(),owner._cancel(),owner._original_receive()
    parents=owner._parents;context=owner._input_context
    _guard(isinstance(parents,dict) and runtime.get('request_count')==runtime.get('pending_request_count')==164
        and parents.get('original_request_history_sha256')==digest(runtime['requests'])
        and parents.get('native_cancellation_sha256')==digest(cancel)
        and context.get('original_completed_receive_sha256')==digest(old) and old.get('issued_test_words')==480
        and context.get('initial_output_batch_sha256')==digest(owner.initial_output_snapshot())
        and parents.get('source_old_input_words')==477 and parents.get('source_old_next_logical_serial')==164,
        'new request admission cannot rebase the immutable first-output/old-drain parents')
    return runtime,cancel,old,parents


def second_batch_job_proof(owner,serial,producer):
    runtime,cancel,old,parents=second_batch_sources(owner)
    for address,size in JOB_WINDOWS:owner._code(address,size)
    words=struct.unpack('<11I',owner._ordinary(owner.job_address,44))
    old_words=struct.unpack('<11I',owner._ordinary(0x444CC,44))
    queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
    _guard(owner._ordinary(0xB9F20,8)==struct.pack('<2I',0x0819A761,0x080EF275)
        and owner._ordinary(0x44588,1)==owner._ordinary(0x6ACBC,1)==b'\x01'
        and words==(*JOB_CALLBACKS,548,2740,8,0,548,8,0,0)
        and old_words==(*JOB_CALLBACKS,548,164,164,163,548,164,163,0)
        and queue[:7]==(0,0,0,0,0x44590,172,163) and queue[23:25]==(167,163)
        and queue[7+163%16]==0x444CC and all(queue[7+n%16]==0x44590 for n in range(164,172))
        and producer==172 and 168<=serial<172
        and owner._ordinary(0x6AE5C,8)==struct.pack('<2I',0x44590,0x1583D0),
        'the next actual new-job producer/result FIFO, header generation or first credit changed')
    return dict(address=0x44590,job_serial=2,job_logical_serial=serial-164+1,
        issued=8,consumed=0,issue_limit=548,issue_index=8,consume_index=0,
        pending_job_producer=172,pending_job_consumer=163,result_fifo_producer=167,result_fifo_consumer=163,
        scheduling_retired=False,predecessor_history_sha256=digest(parents),
        own_first_input_context_sha256=digest(owner._input_context),own_published_test_words=9,
        classification='CONFIRMED native MCU outputs after separate deliberate test inputs; no DSP execution/completion')
