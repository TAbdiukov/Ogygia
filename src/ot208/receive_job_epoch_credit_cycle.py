"""Fresh native CPU packet after the next actually returned job2 credit.

Each interval starts with its four native commands; following commands also
require the normal parser's actual publications. This module supplies no
receive word, timing request, DSP reply, acknowledgement or completion.
"""
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import JOB_CALLBACKS,JOB_WINDOWS,BPI_GAP_WINDOWS
from .native_receive_job_cancellation import digest
from .receive_job_epoch_credit_chain import KEY,validate_credit_chain
from .receive_job_epoch_resume import normal_limit


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 fresh native credit packet: '+detail)


def returned(owner):
    job=owner._input_last_job
    rows=job.get(KEY,()) if isinstance(job,dict) else ()
    _guard(type(rows) is tuple and len(rows)==1 and type(rows[0]) is dict
        and type(rows[0].get('returned')) is dict, 'a fresh packet requires its actual complete next native credit receipt')
    validate_credit_chain(owner)
    return rows[-1]


def capture_limit(owner):
    job=owner._input_last_job;rows=job.get(KEY,()) if isinstance(job,dict) else ()
    if not rows or type(rows) is tuple and type(rows[-1]) is dict and rows[-1].get('returned') is None:
        return normal_limit(owner)
    receipt=returned(owner)
    base=receipt['pre']['old_limit']
    if (owner._input_words>3*base and isinstance(owner._input_latest,dict)
            and owner._input_latest.get('job_logical_serial',0)>base):
        return receipt['returned']['value']
    return min(receipt['returned']['value'],receipt['pre']['old_limit']+4)


def gap_limits(owner):
    """Already validated actual gap boundaries; never derive one from RAM."""
    limits=(548,) if normal_limit(owner)>548 else ()
    job=owner._input_last_job;rows=job.get(KEY,()) if isinstance(job,dict) else ()
    if isinstance(rows,tuple) and rows and isinstance(rows[-1],dict) and rows[-1].get('returned') is not None:
        limits=(*limits,rows[-1]['pre']['old_limit'])
    return limits


def sources(owner):
    index=owner._pending_commit if owner._pending_commit is not None else len(owner._requests)
    state=returned(owner);base=state['pre']['old_limit'];p=state['pre']['empty_input_progress']
    _guard(owner.enabled is True and owner._input_enabled is True and owner._output_limit==2740 and owner._invalid is None
        and base<=index<base+4 and owner._input_words==p['words']==3*base
        and owner._input_serial==base+1 and owner._input_stage==0
        and owner._input_latest==p['latest'] and owner._input_triplet==p['triplet'],
        'only the fresh first four CPU commands after this recorded return are supported')
    return owner._original_requests(),owner._cancel(),owner._original_receive(),owner._parents


def job_proof(owner,serial,producer):
    sources(owner);state=returned(owner);base=state['pre']['old_limit'];index=serial-164
    for address,size in((*JOB_WINDOWS,*BPI_GAP_WINDOWS,(0x0819A740,0x20))):owner._code(address,size)
    words=struct.unpack('<11I',owner._ordinary(0x44590,44));queue=struct.unpack('<25I',owner._ordinary(0x45850,100))
    end=164+base
    _guard(state['returned']['device_tick']<owner._clock()
        and words==(*JOB_CALLBACKS,548,2740,base+4,base,state['returned']['value'],4,0,0)
        and queue[:7]==(0,0,0,0,0x44590,end+4,end) and queue[23:25]==(end,end)
        and all(queue[7+n%16]==0x44590 for n in range(end,end+4)) and producer==end+4
        and owner._ordinary(0x6AE5C,8)==struct.pack('<2I',0x44590,0x1583D0)
        and owner._ordinary(0x44588,1)==owner._ordinary(0x6ACBC,1)==b'\1',
        'actual next producer/result/limit does not follow the recorded native return')
    return dict(address=0x44590,job_serial=2,job_logical_serial=index+1,issued=base+4,consumed=base,
        issue_limit=state['returned']['value'],issue_index=4,consume_index=0,pending_job_producer=end+4,
        pending_job_consumer=end,result_fifo_producer=end,result_fifo_consumer=end,scheduling_retired=False,
        predecessor_history_sha256=digest(owner._parents),native_credit_release_sha256=digest(state),
        own_published_test_words=3*base,source_empty_input_sha256=digest(state['pre']['empty_input_progress']),
        classification='CONFIRMED fresh CPU output after actual native credit return; DSP request remains pending')


def bpi_prefix(owner,bpi,words,serial,job):
    state=returned(owner);base=state['pre']['old_limit'];index=serial-164
    previous=owner._requests[-1];cursor=previous['bpi_prefix_proof'];first=index==base
    gap=state['pre']['bpi_gap'];added=1 if first else 0
    _guard(base<=index<state['returned']['value'] and cursor.get('logical_serial')==serial
        and all(type(bpi.get(k)) is int and bpi[k]==gap[k] for k in('control_writes','event_enable_writes',
            'opaque_enable_writes','pin_drive_configuration','immediate_output'))
        and bpi.get('active_slots')=={} and bpi.get('data_writes')==cursor['data_writes']+5+added,
        'a fresh BPI prefix cannot rebase its absolute cursor or invent another gap')
    current=owner._bpi_store_rows(words)
    owner._bpi_recent_suffix(bpi,(gap['recent_writes'] if first else [])+current)
    _guard(first or cursor.get('native_credit_release_sha256')==digest(state),
        'all four native commands must retain the same actually returned credit')
    return dict(cursor,logical_serial=serial+1,previous_data_writes=cursor['data_writes'],data_writes=bpi['data_writes'],
        intervening_data_writes=added,accounted_intervening_data_writes=len(gap_limits(owner)),
        gap_after_logical_serial=164+base,
        native_gap_history_sha256=digest(gap['recent_writes']+current) if first else cursor['native_gap_history_sha256'],
        native_credit_release_sha256=digest(state),predecessor_request_sha256=digest(previous),
        job_logical_serial=index+1,scope='actual fresh native credit-cycle BPI gap and packet; absolute cursor retained')


def validate_output(owner,index,record):
    state=returned(owner);base=state['pre']['old_limit'];native=record.get('native_job');proof=record.get('bpi_prefix_proof')
    _guard(base<=index<base+4 and type(native) is dict and type(proof) is dict
        and native.get('native_credit_release_sha256')==proof.get('native_credit_release_sha256')==digest(state)
        and native.get('own_published_test_words')==3*base
        and native.get('source_empty_input_sha256')==digest(state['pre']['empty_input_progress'])
        and state['returned']['device_tick']<record.get('accepted_device_tick',-1)
        and all(native.get(k)==v for k,v in dict(issued=base+4,consumed=base,issue_limit=state['returned']['value'],
            issue_index=4,consume_index=0,pending_job_producer=168+base,pending_job_consumer=164+base,
            result_fifo_producer=164+base,result_fifo_consumer=164+base).items())
        and proof.get('accounted_intervening_data_writes')==len(gap_limits(owner))
        and proof.get('gap_after_logical_serial')==164+base
        and proof.get('intervening_data_writes')==(1 if index==base else 0),
        'stored packet lost its actual credit, empty-input source or cumulative native BPI gap')
