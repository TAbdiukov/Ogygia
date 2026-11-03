"""Only the already-issued original job drains after actual cancel receipts."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_RECEIVE_DRAIN_STATE')
    if not firmware or not path:pytest.skip('external image and genuine continuously observed pre-drain archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='87cc63029f1fdb2c666753b5119960d9ecadcd357a3537f69bec8a4c62e223e1'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51485577,100588586,0x0818365E)
    assert m.native_receive_job_cancellation.snapshot()['completed']
    assert m.virtual_receive_job_underflow.snapshot()['next_logical_serial']==156
    return m


def build_source(m):
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        clock=m.device_clock(),initial=deepcopy(m.virtual_receive_underflow.snapshot()),
        deferred=deepcopy(m.virtual_deferred_receive_underflow.snapshot()),cancel=deepcopy(m.native_receive_job_cancellation.snapshot()),
        marker=deepcopy(m.virtual_frame_marker.snapshot()),timing=deepcopy(m.tdma_clock.snapshot()),
        queries={n:deepcopy(m.dsp_runtime_request.request_snapshot_for(n))
                 for n in range(1,m.dsp_runtime_request.snapshot()['request_count']+1)})
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('drain guard inspected MMIO or an unbounded source')
    owner=VirtualReceiveJobUnderflowInputs(f.image,memory_read=read,registers=lambda n:f.regs[n],
        request_query=lambda n:f.queries[n],initial_policy_snapshot=lambda:f.initial,deferred_policy_snapshot=lambda:f.deferred,
        marker_snapshot=lambda:f.marker,timing_snapshot=lambda:f.timing,device_clock=lambda:f.clock,
        cancellation_snapshot=lambda:f.cancel,enabled=True)
    # Explicit isolated fixture: all existing provider state comes from the genuine archive.
    for name,value in vars(m.virtual_receive_job_underflow).items():
        if not callable(value) and name not in('_image','_cancellation'):setattr(owner,name,deepcopy(value))
    f.owner=owner
    return f


@pytest.fixture
def source(actual):return build_source(actual)


def issue(f):return f.owner.read_override(0x50000110,2,pc=0x0818365E,sp=f.regs[13])


def test_actual_cancelled_inflight_old_request_accepts_one_existing_approved_word_only(source):
    f=source;before=deepcopy((f.initial,f.deferred,f.cancel,f.queries,f.marker,f.timing)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0
    state=f.owner.snapshot()
    assert state['issued_test_words']==454 and state['latest_input']['logical_serial']==156
    assert state['native_job_state']['effective_target']==164
    assert (f.initial,f.deferred,f.cancel,f.queries,f.marker,f.timing)==before[0]
    assert (bytes(f.low),bytes(f.sram))==before[1:]


@pytest.mark.parametrize('kind',['callback-absent','receipt-absent','uncommitted','missing-unlink','missing-target','missing-commit',
    'receipt-target','receipt-prefix','actual-target','old-issued','old-flags','old-pending','old-consumer','new-issued',
    'new-consumed','new-callback','new-wrap','new-target','new-registry','new-timer','period','prior-initial','prior-deferred',
    'captured-request','next-word','new-job-input'])
def test_no_drain_credit_from_missing_stale_or_changed_cancel_and_fifo_evidence(source,kind):
    f=source
    if kind=='callback-absent':f.owner.configure_cancellation_snapshot(None)
    elif kind=='receipt-absent':f.cancel['native_entry']=None
    elif kind=='uncommitted':f.cancel['completed']=False
    elif kind=='missing-unlink':f.cancel['native_registry_store']=None
    elif kind=='missing-target':f.cancel['native_target_store']=None
    elif kind=='missing-commit':f.cancel['native_commit']=None
    elif kind=='receipt-target':f.cancel['native_entry']['effective_target']=2740
    elif kind=='receipt-prefix':f.cancel['native_entry']['source_request_prefix_sha256']='0'*64
    elif kind in('actual-target','old-issued','old-flags','old-pending','old-consumer','new-issued','new-consumed','new-callback',
                  'new-wrap','new-target','new-registry','new-timer','period'):
        address={'actual-target':0x444DC,'old-issued':0x444E0,'old-flags':0x444F4,'old-pending':0x45898,
            'old-consumer':0x45868,'new-issued':0x445A4,'new-consumed':0x445A8,'new-callback':0x44590,
            'new-wrap':0x4459C,'new-target':0x445A0,'new-registry':0x45860,'new-timer':0x6AE5C,'period':0x6AE60}[kind]
        f.low[address]^=4
    elif kind=='prior-initial':f.initial['last_device_tick']+=1
    elif kind=='prior-deferred':f.deferred['last_device_tick']+=1
    elif kind=='captured-request':f.queries[160]['request']['command']=7
    elif kind=='next-word':f.owner._words=450
    elif kind=='new-job-input':f.owner._serial=165;f.owner._words=480
    with pytest.raises(Trap):issue(f)
    assert f.owner.snapshot()['issued_test_words']==(450 if kind=='next-word' else 480 if kind=='new-job-input' else 453)


def test_original_cpu_reads_three_words_and_publishes_its_result_without_retiring_any_dsp_request(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    before=deepcopy((m.dsp_runtime_request.snapshot(),m.virtual_receive_underflow.snapshot(),
        m.virtual_deferred_receive_underflow.snapshot(),m.native_receive_job_cancellation.snapshot()))
    for _ in range(1000):
        if (m.virtual_receive_job_underflow.snapshot()['issued_test_words']==456
                and int.from_bytes(m.diagnostic_memory_read(0x458AC,4),'little')==156):break
        assert m.run(1,quantum=1)=='budget_exhausted'
    else:pytest.fail('original deferred callback failed to publish logical156')
    assert (m.dsp_runtime_request.snapshot(),m.virtual_receive_underflow.snapshot(),
        m.virtual_deferred_receive_underflow.snapshot(),m.native_receive_job_cancellation.snapshot())==before
    assert m.diagnostic_memory_read(0x458C6,6)==struct.pack('<3H',0,0,2)
    target=tmp_path/'native-old-job-drain156.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal']
    assert restored.dsp_runtime_request.snapshot()['pending_request_count']==160


@pytest.fixture(scope='module')
def mixed_evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_RECEIVE_MIXED_DRAIN_STATE')
    if not firmware or not path:pytest.skip('external image and genuine mixed old/new pending FIFO archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='87aefa7a040b2af524444f31f1dc4d27daa07f748a0083dfc5fd21cf666919ad'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual_mixed(mixed_evidence):
    m=savestates.load_state(OT208Machine(mixed_evidence[0],mixed_evidence[2]),mixed_evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51645577,100748586,0x0818365E)
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==465
    assert m.dsp_runtime_request.snapshot()['request_count']==164
    return m


def test_old_input_160_is_bound_to_its_captured_token_while_new_queue_entries_get_no_credit(actual_mixed):
    f=build_source(actual_mixed);before=deepcopy(f.queries)
    assert issue(f)==0
    assert f.owner.snapshot()['issued_test_words']==466
    assert f.owner.snapshot()['latest_input']['logical_serial']==160
    assert f.queries==before


@pytest.mark.parametrize('kind',['old-tail','new-tail','global-producer','new-issued','new-limit','new-index','new-consumed',
    'uncaptured-new-command','new-job-input'])
def test_mixed_fifo_must_keep_old_tokens_first_and_new_work_strict(actual_mixed,kind):
    f=build_source(actual_mixed)
    if kind in('old-tail','new-tail','global-producer','new-issued','new-limit','new-index','new-consumed'):
        address={'old-tail':0x458A8,'new-tail':0x4587C,'global-producer':0x45864,'new-issued':0x445A4,
            'new-limit':0x445AC,'new-index':0x445B0,'new-consumed':0x445A8}[kind]
        f.low[address]^=4
    elif kind=='uncaptured-new-command':
        for query in f.queries.values():query['request_count']=query['record_count']=query['pending_request_count']=168
    else:f.owner._serial=165;f.owner._words=480
    with pytest.raises(Trap):issue(f)
    assert f.owner.snapshot()['issued_test_words']==(480 if kind=='new-job-input' else 465)


def test_native_old_160_through_163_then_unapproved_new_command165_stays_diagnostic(mixed_evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(mixed_evidence[0],mixed_evidence[2]),mixed_evidence[1])
    before=deepcopy((m.dsp_runtime_request.snapshot(),m.native_receive_job_cancellation.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot()))
    def stop(uc,pc,width,user):
        assert m.dsp_runtime_request.snapshot()['request_count']==164
        m.pending=('stop','observed_first_replacement_job_output');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE04E,end=0x080EE04E)
    try:assert m.run(1,quantum=10000)=='observed_first_replacement_job_output'
    finally:m.uc.hook_del(hook)
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==477
    assert m.virtual_receive_job_underflow.snapshot()['next_logical_serial']==164
    assert (m.dsp_runtime_request.snapshot(),m.native_receive_job_cancellation.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot())==before
    target=tmp_path/'pre-new-job165.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(mixed_evidence[0],mixed_evidence[2]),target)
    assert compare(m,restored)['equal']
    with pytest.raises(Trap,match='replacement|exhausted'):restored.run(1,quantum=1)
    assert restored.dsp_runtime_request.snapshot()['request_count']==164
    assert restored.virtual_receive_job_underflow.snapshot()['issued_test_words']==477
