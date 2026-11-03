"""Native software cleanup of old164 leaves every DSP output pending."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_end import ENTRY,RETURN,FREE,FREE_RETURN,observe_native_end,validate_native_end
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_OLD_END_STATE')
    if not firmware or not path:pytest.skip('external image and genuine native old164 end archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='9b38b0ed4f3f2467610a9d0c8734fc6acc8a5509e645aaee79ac130ef8d2d290'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


def load(evidence):return savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])


@pytest.fixture(scope='module')
def actual(evidence):
    m=load(evidence)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51809946,100912955,ENTRY)
    assert m.dsp_runtime_request_epoch._native_end is None
    return m


@pytest.fixture
def source(actual):
    m=actual;f=SimpleNamespace(low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),image=m.firmware.data,
        regs=[m.cpu.reg(n) for n in range(16)],clock=m.device_clock())
    f.owner=copy(m.dsp_runtime_request_epoch)
    for name,value in vars(f.owner).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request',
                '_cancellation','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('software-end guard inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._clock=lambda:f.clock
    return f


def test_actual_native_entry_is_a_receipt_and_not_an_input_or_dsp_completion(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._input_context)),bytes(f.low),bytes(f.sram)
    assert observe_native_end(o,ENTRY)
    validate_native_end(o);o.validate_state()
    assert o._native_end['entry']['software_consumed']==164 and o._native_end['returned'] is None
    assert o._input_words==9 and len(o._requests)==8
    assert ((o._requests,o._commits,o._input_context),bytes(f.low),bytes(f.sram))==before
    assert all(r['state']=='pending; DSP execution unsupported' for r in o._requests)
    assert observe_native_end(o,ENTRY) is False  # Same paused native entry carries no new credit.


@pytest.mark.parametrize('kind',['argument','target','end-callback','caller','frame','old-consumed',
    'new-consumed','global-consumer','result-consumer','new-tail','missing-commit','missing-input',
    'changed-context','code'])
def test_changed_native_end_cannot_retire_an_old_job_or_synthesize_a_return(source,kind):
    f=source;o=f.owner
    if kind=='argument':f.regs[0]=0x44590
    elif kind=='end-callback':f.regs[2]+=2
    elif kind=='caller':f.regs[14]+=2
    elif kind=='frame':f.regs[13]=0x4000A000
    elif kind=='missing-commit':o._commits.pop()
    elif kind=='missing-input':o._input_words=6
    elif kind=='changed-context':o._input_context['original_completed_receive_sha256']='0'*64
    elif kind=='code':f.image=f.image[:ENTRY-0x08000000]+bytes(2)+f.image[ENTRY-0x08000000+2:]
    else:
        address={'target':0x444DC,'old-consumed':0x444E4,'new-consumed':0x445A8,
            'global-consumer':0x45868,'result-consumer':0x458B0,'new-tail':0x4587C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):observe_native_end(o,ENTRY)
    assert o._native_end is None and o._input_words in(6,9)


def returned(m):
    def stop(uc,pc,width,user):
        if m.dsp_runtime_request_epoch._native_end.get('returned') is not None:
            m.pending=('stop','actual_old_job_end_native_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=RETURN,end=RETURN)
    try:assert m.run(1,quantum=10000)=='actual_old_job_end_native_return'
    finally:m.uc.hook_del(hook)
    return m


def test_original_native_free_and_return_execute_after_normal_partial_receipt_roundtrip(evidence,tmp_path):
    m=load(evidence);o=m.dsp_runtime_request_epoch;old=deepcopy((m.dsp_runtime_request.snapshot()['requests'],
        m.virtual_receive_job_underflow.snapshot(),o.initial_output_snapshot(),o._requests,o._input_context))
    # Archive a genuine observed entry before the original PUSH executes.
    assert o.observe_instruction(ENTRY);target=tmp_path/'actual-old-end-entry.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    returned(m);returned(restored)
    assert compare(m,restored)['equal']
    assert o._native_end['returned']['pc']==RETURN
    assert o._native_end['free_entry']['pc']==FREE and o._native_end['free_return']['pc']==FREE_RETURN
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o.initial_output_snapshot(),o._requests,o._input_context)==old
    assert o._input_words==9 and len(o._requests)==8
    target=tmp_path/'actual-old-end-return.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal'] and clone.dsp_runtime_request_epoch._native_end==o._native_end
    for _ in range(256):assert m.run(1,quantum=1)==clone.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,clone)['equal']


def test_retired_native_end_observer_never_reads_or_changes_later_context(source):
    f=source;o=f.owner;assert observe_native_end(o,ENTRY)
    # This isolated routing regression supplies only a spent-owner marker.
    o._native_end['returned']={'routing_only_fixture':True}
    before=deepcopy(o.snapshot())
    def forbidden(*args):pytest.fail('retired end observer re-read a later job')
    o._read=o._original_requests=forbidden
    assert observe_native_end(o,ENTRY) is False and observe_native_end(o,RETURN) is False
    assert o.snapshot()==before


@pytest.mark.parametrize('kind',['missing-entry','wrong-entry','missing-source','false-return','changed-request'])
def test_stored_software_end_does_not_reconstruct_missing_native_history(source,kind):
    f=source;o=f.owner;assert observe_native_end(o,ENTRY)
    if kind=='missing-entry':o._native_end.pop('entry')
    elif kind=='wrong-entry':o._native_end['entry']['old_job']=0x44590
    elif kind=='missing-source':o._native_end['source']={}
    elif kind=='false-return':o._native_end['returned']={'pc':RETURN}
    else:o._requests[7]['state']='completed'
    with pytest.raises(Trap):validate_native_end(o)
