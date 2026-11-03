"""The replacement job's fresh native outputs; old histories never move owners."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.dsp_runtime_request_epoch import DSPRuntimeRequestEpoch, COMMIT_PC
from ot208.dsp_runtime_request import REQUEST_PC
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_RECEIVE_JOB2_COMMAND_STATE')
    if not firmware or not path:pytest.skip('external image and genuine pre-replacement-command complete archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='d61a76d76271115a6bb313b6c5485bb01b24ca60e6078a397f46f2eaa2737506'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51647337,100750346,REQUEST_PC)
    assert m.dsp_runtime_request.snapshot()['request_count']==164
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==477
    return m


def kwargs(m):
    return dict(memory_read=m.diagnostic_memory_read,registers=m.cpu.reg,peer_snapshot=m.board.dsp_peer.snapshot,
        bsi_snapshot=m.bsi.snapshot,bpi_snapshot=m.bpi.snapshot,tdma_enable_snapshot=lambda:
            {a:m.board.config.get(a) for a in(0x80200158,0x8020015C)},
        original_request_snapshot=m.dsp_runtime_request.snapshot,cancellation_snapshot=m.native_receive_job_cancellation.snapshot,
        original_receive_snapshot=m.virtual_receive_job_underflow.snapshot,device_clock=m.device_clock)


@pytest.fixture
def source(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],clock=m.device_clock(),
        parent=deepcopy(m.dsp_runtime_request.snapshot()),cancel=deepcopy(m.native_receive_job_cancellation.snapshot()),
        receive=deepcopy(m.virtual_receive_job_underflow.snapshot()),bsi=deepcopy(m.bsi.snapshot()),bpi=deepcopy(m.bpi.snapshot()))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('new MCU output guard inspected MMIO or unbounded memory')
    f.kwargs=kwargs(m)|dict(memory_read=read,registers=lambda n:f.regs[n],original_request_snapshot=lambda:f.parent,
        cancellation_snapshot=lambda:f.cancel,original_receive_snapshot=lambda:f.receive,bsi_snapshot=lambda:f.bsi,
        bpi_snapshot=lambda:f.bpi,device_clock=lambda:f.clock)
    f.owner=DSPRuntimeRequestEpoch(f.image,**f.kwargs,enabled=True)
    return f


def issue(f):return f.owner.write_override(0x5000008A,2,3,pc=REQUEST_PC,sp=f.regs[13])


def test_default_off_and_no_word_status_irq_or_completion_even_after_an_actual_store(source):
    f=source;strict=DSPRuntimeRequestEpoch(f.image,**f.kwargs)
    assert strict.write_override(0x5000008A,2,3,pc=REQUEST_PC,sp=f.regs[13]) is False
    assert issue(f)
    state=f.owner.snapshot()
    assert state['request_count']==state['pending_request_count']==1 and not state['completed']
    assert state['pending_commit']==0 and state['issued_test_words']==0
    for address in(0x500000B0,0x500000B6,0x500000B8,0x50000110,0x58000002):
        assert f.owner.read_override(address,2,pc=0x081835CE,sp=f.regs[13]) is None
    assert len(f.parent['requests'])==164 and f.receive['issued_test_words']==477


@pytest.mark.parametrize('kind',['earlier-output','original-job'])
def test_other_native_requests_keep_their_existing_owner_without_parent_snapshot_work(source,kind):
    f=source
    if kind=='earlier-output':f.low[0xBB624:0xBB628]=(164).to_bytes(4,'little')
    else:f.low[0x45860:0x45864]=(0x444CC).to_bytes(4,'little')
    def forbidden():pytest.fail('unrelated old request copied the complete history')
    f.owner._original_requests=forbidden
    assert issue(f) is False
    assert f.owner.snapshot()['request_count']==0


def test_fresh_request_is_relative1_global165_with_absolute_bpi829_and_actual_next_pc_commit(source):
    f=source;before=deepcopy((f.parent,f.cancel,f.receive,f.bpi,f.bsi)),bytes(f.low),bytes(f.sram)
    assert issue(f)
    record=f.owner.snapshot()['requests'][0]
    assert (record['logical_serial'],record['job_logical_serial'],record['native_job']['address'])==(165,1,0x44590)
    assert (record['bpi_prefix_proof']['previous_data_writes'],record['bpi_prefix_proof']['data_writes'])==(824,829)
    assert not f.owner.observe_instruction(REQUEST_PC)
    f.clock+=1;f.regs[15]=COMMIT_PC
    assert f.owner.observe_instruction(COMMIT_PC)
    assert f.owner.snapshot()['pending_commit'] is None and len(f.owner.snapshot()['native_commits'])==1
    f.owner.validate_state()
    assert f.owner.request_snapshot_for(164)['request'] is None
    assert f.owner.request_snapshot_for(165)['request']==record
    assert f.owner.request_snapshot_for(169)['request'] is None
    assert (f.parent,f.cancel,f.receive,f.bpi,f.bsi)==before[0]
    assert (bytes(f.low),bytes(f.sram))==before[1:]


def test_one_request_query_never_copies_the_whole_prefix(source):
    f=source;assert issue(f)
    f.owner.snapshot=lambda:pytest.fail('one-record query called the full snapshot')
    result=f.owner.request_snapshot_for(165)
    assert result['request']['logical_serial']==165 and 'requests' not in result
    result['request']['command']=7
    assert f.owner.request_snapshot_for(165)['request']['command']==3


@pytest.mark.parametrize('kind',['missing-commit','missing-pre-store','record','parent','new-input','commit-time'])
def test_stored_request_and_actual_commit_are_required_together_without_new_input_credit(source,kind):
    f=source;assert issue(f);f.regs[15]=COMMIT_PC;f.clock+=1;assert f.owner.observe_instruction(COMMIT_PC)
    f.owner.validate_state()
    if kind=='missing-commit':f.owner._commits=[]
    elif kind=='missing-pre-store':f.owner._pre_stores=[]
    elif kind=='record':f.owner._requests[0]['command']=7
    elif kind=='parent':f.owner._parents['native_cancellation_sha256']='0'*64
    elif kind=='new-input':f.owner._input_words=1
    elif kind=='commit-time':f.owner._commits[0]['device_tick']=f.clock+1
    with pytest.raises(Trap):f.owner.validate_state()


@pytest.mark.parametrize('kind',['parent-count','parent-request','cancel-entry','cancel-commit','old-input-words','old-input-receipt',
    'old-target','new-target','new-issued','new-consumed','new-index','global-producer','old-fifo','new-fifo','timer','callback',
    'caller','frame','code','bsi-count','bpi-count','bpi-order'])
def test_missing_stale_or_changed_native_token_cannot_become_a_new_pending_request(source,kind):
    f=source
    if kind=='parent-count':f.parent['pending_request_count']=160
    elif kind=='parent-request':f.parent['requests'][159]['command']=7
    elif kind=='cancel-entry':f.cancel['native_entry']=None
    elif kind=='cancel-commit':f.cancel['native_commit']=None
    elif kind=='old-input-words':f.receive['issued_test_words']-=3
    elif kind=='old-input-receipt':f.receive['native_job_state']['native_cancellation_sha256']='0'*64
    elif kind in('old-target','new-target','new-issued','new-consumed','new-index','global-producer','old-fifo','new-fifo','timer','callback'):
        address={'old-target':0x444DC,'new-target':0x445A0,'new-issued':0x445A4,'new-consumed':0x445A8,
            'new-index':0x445B0,'global-producer':0x45864,'old-fifo':0x458A8,'new-fifo':0x4587C,'timer':0x6AE5C,
            'callback':0xB9F20}[kind];f.low[address]^=4
    elif kind=='caller':f.regs[14]^=2
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x28]^=1
    elif kind=='code':f.image=f.image[:REQUEST_PC-0x08000000]+bytes(2)+f.image[REQUEST_PC-0x08000000+2:]
    elif kind=='bsi-count':f.bsi['passive_timed_slot_configuration']['control_write_count']-=5
    elif kind=='bpi-count':f.bpi['data_writes']-=5
    elif kind=='bpi-order':f.bpi['recent_writes'][-1]['value']^=1
    with pytest.raises(Trap):issue(f)
    assert f.owner.snapshot()['request_count']==0 and f.owner.snapshot()['issued_test_words']==0


def test_missing_commit_cannot_replay_the_accepted_store_and_a_changed_commit_frame_invalidates(source):
    f=source;assert issue(f)
    with pytest.raises(Trap):issue(f)
    assert f.owner.snapshot()['request_count']==1
    f.regs[15]=COMMIT_PC
    with pytest.raises(Trap):f.owner.observe_instruction(COMMIT_PC)
    assert not f.owner.snapshot()['completed']


def test_real_native_four_outputs_and_next_pc_commits_leave_all_old_records_and_inputs_unchanged(evidence):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    owner=m.dsp_runtime_request_epoch
    before=deepcopy((m.dsp_runtime_request.snapshot(),m.native_receive_job_cancellation.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot()))
    def commit(uc,pc,width,user):
        if owner.snapshot()['completed']:
            m.pending=('stop','actual_replacement_four_commands');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,commit,begin=COMMIT_PC,end=COMMIT_PC)
    try:assert m.run(1,quantum=10000)=='actual_replacement_four_commands'
    finally:m.uc.hook_del(hook)
    state=owner.snapshot()
    assert state['completed'] and state['request_count']==state['pending_request_count']==4
    assert owner.initial_output_snapshot()==state
    assert [r['logical_serial'] for r in state['requests']]==[165,166,167,168]
    assert [r['job_logical_serial'] for r in state['requests']]==[1,2,3,4]
    assert [r['bpi_prefix_proof']['data_writes'] for r in state['requests']]==[829,834,839,844]
    assert len(state['native_commits'])==4 and state['issued_test_words']==0
    owner.validate_state()
    assert (m.dsp_runtime_request.snapshot(),m.native_receive_job_cancellation.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot())==before
    with pytest.raises(Trap):owner.write_override(0x5000008A,2,3,pc=REQUEST_PC,sp=m.cpu.reg(13))
    assert owner.snapshot()['request_count']==4
