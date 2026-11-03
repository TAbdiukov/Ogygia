"""The final original triplet is separate from every replacement-job input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_cancelled_drain import build_source,issue


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_FINAL_OLD_RECEIVE_STATE')
    if not firmware or not path:pytest.skip('external image and genuine pre-final-old-triplet archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='46b48c6dfe7523c5f75323522a80551572b7fdbd361a5931ecf97ea00c3e5507'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51805577,100908586,0x0818365E)
    assert m.dsp_runtime_request_epoch.snapshot()['completed']
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==477
    return m


@pytest.fixture
def source(actual):
    f=build_source(actual);f.epoch=deepcopy(actual.dsp_runtime_request_epoch.snapshot())
    f.owner.configure_following_requests_snapshot(lambda:f.epoch)
    return f


def test_original164_word_uses_old_saved_channel_gain_and_only_actual_following_output_proof(source):
    f=source;before=deepcopy((f.queries,f.epoch,f.cancel,f.initial,f.deferred)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0
    state=f.owner.snapshot()
    assert state['issued_test_words']==478
    assert (state['latest_input']['logical_serial'],state['latest_input']['channel'],state['latest_input']['gain'])==(164,1013,159)
    assert state['native_job_state']['global_output_consumer']==168
    assert (f.queries,f.epoch,f.cancel,f.initial,f.deferred)==before[0]
    assert (bytes(f.low),bytes(f.sram))==before[1:]


@pytest.mark.parametrize('kind',['no-callback','count-only','missing-commit','missing-store','record-order','request','parent',
    'old-receipt','global-consumer','global-producer','old-tail','new-tail','new-issued','new-consumed','new-index',
    'current-channel','current-gain','saved-channel','saved-gain','too-early','new-input'])
def test_queued_counters_alone_and_stale_or_wrong_output_proof_never_grant_old_or_new_words(source,kind):
    f=source
    if kind=='no-callback':f.owner.configure_following_requests_snapshot(None)
    elif kind=='count-only':f.epoch['native_pre_stores']=[];f.epoch['native_commits']=[]
    elif kind=='missing-commit':f.epoch['native_commits'].pop()
    elif kind=='missing-store':f.epoch['native_pre_stores'].pop()
    elif kind=='record-order':f.epoch['requests'][0],f.epoch['requests'][1]=f.epoch['requests'][1],f.epoch['requests'][0]
    elif kind=='request':f.epoch['requests'][0]['command']=7
    elif kind=='parent':f.epoch['predecessor_history']['original_request_history_sha256']='0'*64
    elif kind=='old-receipt':f.cancel['native_commit']=None
    elif kind in('global-consumer','global-producer','old-tail','new-tail','new-issued','new-consumed','new-index',
                  'current-channel','current-gain','saved-channel','saved-gain'):
        address={'global-consumer':0xBB624,'global-producer':0x45864,'old-tail':0x45878,'new-tail':0x4587C,
            'new-issued':0x445A4,'new-consumed':0x445A8,'new-index':0x445B0,'current-channel':0xBB5F4,
            'current-gain':0xBB600,'saved-channel':0xBB61C,'saved-gain':0xBB61E}[kind];f.low[address]^=4
    elif kind=='too-early':f.clock=f.epoch['native_commits'][-1]['device_tick']
    elif kind=='new-input':f.owner._serial=165;f.owner._words=480
    with pytest.raises(Trap):issue(f)
    assert f.owner.snapshot()['issued_test_words']==(480 if kind=='new-input' else 477)
    assert f.epoch['issued_test_words']==0


def test_normal_final_three_words_then_first_replacement_read_is_still_strict(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    before=deepcopy((m.dsp_runtime_request.snapshot(),m.dsp_runtime_request_epoch.snapshot(),
        m.native_receive_job_cancellation.snapshot(),m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot()))
    def stop(uc,pc,width,user):
        if m.virtual_receive_job_underflow._serial==165:
            m.pending=('stop','observed_first_replacement_input');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x081835CE,end=0x081835CE)
    try:assert m.run(1,quantum=10000)=='observed_first_replacement_input'
    finally:m.uc.hook_del(hook)
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==480
    assert m.virtual_receive_job_underflow.snapshot()['next_logical_serial']==165
    assert m.dsp_runtime_request_epoch.snapshot()['issued_test_words']==0
    assert (m.dsp_runtime_request.snapshot(),m.dsp_runtime_request_epoch.snapshot(),
        m.native_receive_job_cancellation.snapshot(),m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot())==before
    target=tmp_path/'pre-first-new-input.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal']
    with pytest.raises(Trap,match='original|tail'):restored.run(1,quantum=1)
    assert restored.virtual_receive_job_underflow.snapshot()['issued_test_words']==480
    assert restored.dsp_runtime_request_epoch.snapshot()['issued_test_words']==0
