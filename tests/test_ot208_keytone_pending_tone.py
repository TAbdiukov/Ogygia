"""Genuine program13 idle; detached malformed-source tests are synthetic."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_keytone_epoch import VirtualKeytoneEpoch
from ot208.keytone_pending_tone import KEY
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


@pytest.fixture(scope='module')
def actual():
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_TONE_START_RUN')
    if not fw or not root:pytest.skip('external image and genuine pending-tone pre-idle archive required')
    root=Path(root);path=root/'pre-idle12.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='9fe0355b53914ee68ca7fc7245ef4ab8c3c76b2e996a30d3ff1c2c3a56c0e6b1'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['error']is None and proof['source_changes']==[] and proof['new_contacts']is False
    profile=OT208Profile(**json.loads((root/'pre-idle12-diagnostic.json').read_text())['settings'])
    return fw,profile,path,load_state(OT208Machine(fw,profile),path)


@pytest.fixture
def f(actual):
    m=actual[3];old=m.audio_runtime_epochs.active.tone
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        program=deepcopy(old._program()),shutdown=deepcopy(old._shutdown()),analog=deepcopy(old._analog()),
        stop=deepcopy(old._wt()),stops=[deepcopy(fn())for fn in old._prior_stops],
        starts=[deepcopy(fn())for fn in old._prior_starts],initial=deepcopy(old._initial()),afe=deepcopy(old._afe()),
        sherif=deepcopy(old._sherif()),word=old._word(),tick=m.device_clock(),
        zero=deepcopy(old._queued_zero()),ff=deepcopy(old._queued_ff()))
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('ordinary start proof performed a functional MMIO read')
    f.owner=VirtualKeytoneEpoch(f.image,cycle_serial=12,memory_read=read,registers=lambda n:f.regs[n],
        authored_word=lambda:f.word,sherif_snapshot=lambda:f.sherif,programming_snapshot=lambda:f.program,
        shutdown_snapshot=lambda:f.shutdown,analog_power_snapshot=lambda:f.analog,stop_snapshot=lambda:f.stop,
        prior_stop_snapshots=tuple(lambda n=n:f.stops[n]for n in range(11)),
        prior_start_snapshots=tuple(lambda n=n:f.starts[n]for n in range(11)),initial_ack_snapshot=lambda:f.initial,
        afe_start_snapshot=lambda:f.afe,device_clock=lambda:f.tick,sherif_write_count=lambda:f.sherif['counts']['writes'],
        queued_zero_snapshot=lambda:f.zero,queued_ff_snapshot=lambda:f.ff,enabled=True)
    return f


def idle(f,**changes):
    return f.owner.read_override(**(dict(address=0x5800041C,width=2,pc=0x081880E6,sp=0x27FA4,r2=f.regs[2])|changes))


def test_actual_idle0_seals_existing_program_source_without_mutating_mcu3_or_any_prior_budget(f):
    old=deepcopy((f.program,f.stop,f.analog,f.shutdown,f.starts,f.stops,f.initial))
    assert idle(f)==0
    assert f.word==(3,0xFFFF) and f.owner._idle[KEY]==f.program['captured_native_request'][KEY]
    assert f.owner.snapshot()['issued_test_inputs']==1 and f.owner.snapshot()['recorded_native_requests']==0
    assert f.owner._analog_phase()[0]=='retained-tone-ff'
    assert (f.program,f.stop,f.analog,f.shutdown,f.starts,f.stops,f.initial)==old
    f.owner.validate_state()
    with pytest.raises(Trap):idle(f)


def test_disabled_owner_never_reads_or_creates_new_credit(f):
    f.owner.enabled=False;f.owner._read=lambda *args:pytest.fail('disabled start read guest')
    assert idle(f)is None and f.owner._idle is None


@pytest.mark.parametrize('kind',['width','poll-bootstrap','missing-program','seal','seal-type','tone','native2','fake839',
    'shutdown','analog','known-mask','source-hash','med','operation','prefix','enqueue','prior-budget','prior-start',
    'initial','mcu-word','mcu-mask','frame','am','register-queue','queued-zero'])
def test_synthetic_changed_actual_source_cannot_issue_idle0(f,kind):
    args={}
    if kind=='width':args['width']=4
    elif kind=='poll-bootstrap':args['pc']=0x08188112
    elif kind=='missing-program':f.program['completed']=False
    elif kind=='seal':f.program['captured_native_request'].pop(KEY)
    elif kind=='seal-type':f.program['captured_native_request'][KEY]['cycle_serial']=True
    elif kind=='tone':f.stop['pending_native_tone_on']['state_commit']=None
    elif kind=='native2':f.stop['native_state2_observed']=False
    elif kind=='fake839':f.stop['captured_pending_vbi839']={}
    elif kind=='shutdown':f.shutdown['low2_clear']['completed']=True
    elif kind=='analog':f.analog['authored_configuration_word']=0x1C
    elif kind=='known-mask':f.analog['partial_control_word']['known_mask']=0xFFFF
    elif kind=='source-hash':f.program['source_analog_history_sha256']='0'*64
    elif kind=='med':f.program['med']['captured_accesses'][1]['value']=0x100
    elif kind=='operation':f.program['operation']['unknown_mask']=0
    elif kind=='prefix':f.program['captured_notification']['proof']['native_parameter_prefix'][0]['value']^=1
    elif kind=='enqueue':f.program['captured_am_dequeue']['enqueue_sha256']='0'*64
    elif kind=='prior-budget':f.stops[0]['issued_notifications']=6
    elif kind=='prior-start':f.starts[0]['issued_start_replies']=0
    elif kind=='initial':f.initial['issued_test_inputs']=0
    elif kind=='mcu-word':f.word=(1,0xFFFF)
    elif kind=='mcu-mask':f.word=(3,1)
    elif kind=='frame':f.low[0x27FA4+0xC]^=1
    elif kind=='am':f.low[0x45BAC]=0x10
    elif kind=='register-queue':f.low[0x45B7C]+=1
    else:f.zero['mcu_zero_requests']=1;f.zero['captured_request']={}
    try:result=idle(f,**args)
    except Trap:pass
    else:assert result is None
    assert f.owner._idle is None and f.owner._request is None and f.owner._reply is None


@pytest.mark.parametrize('kind',['missing','changed','program-lost'])
def test_synthetic_idle_receipt_cannot_lose_its_first_store_source(f,kind):
    assert idle(f)==0
    if kind=='missing':f.owner._idle.pop(KEY)
    elif kind=='changed':f.owner._idle[KEY]['native_tone_sha256']='0'*64
    else:f.program['captured_native_request'].pop(KEY)
    with pytest.raises(Trap):f.owner.validate_state()


def test_installed_actual_idle_request_poll_and_first_sleep_call_preserve_reply2(actual,tmp_path,monkeypatch):
    from tests.ot208_state_comparison import compare
    from unicorn import UC_HOOK_CODE
    fw,profile,path,_=actual;m=load_state(OT208Machine(fw,profile),path)
    row=m.audio_runtime_epochs.active;owner=row.tone
    old=deepcopy((row.stop.snapshot(),row.off.snapshot(),row.shutdown.snapshot(),m.analog_audio_power_request.snapshot()))
    prior=deepcopy([fn()for fn in owner._prior_starts])
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','actual_tone12_first_sleep');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x08188136,end=0x08188136)
    try:assert m.run(1,quantum=1000)=='actual_tone12_first_sleep'
    finally:m.uc.hook_del(hook)
    state=owner.snapshot()
    assert state['issued_idle_inputs']==state['recorded_native_requests']==state['initial_authored_polls']==1
    assert state['issued_start_replies']==0 and state['native_sleep_return']is state['start_reply']is None
    assert state['idle_input'][KEY]==row.program._request[KEY]
    assert state['request']['cycle_serial']==12 and state['accepted_native_store']==state['request']
    assert state['native_request_pre']['pc']==0x08188108 and state['native_request_commit']['pc']==0x0818810A
    assert state['native_sleep_call']['pc']==0x08188136 and m.board.sherif.known_words[0x5800041C]==1
    assert (row.stop.snapshot(),row.off.snapshot(),row.shutdown.snapshot(),m.analog_audio_power_request.snapshot())==old
    for before,after in zip(prior,[fn()for fn in owner._prior_starts]):
        for key in('idle_input','request','initial_authored_poll','native_sleep_call','native_sleep_return','start_reply'):
            assert before[key]==after[key]
    assert m.native_key_event_count==20 and not m.keypad.pressed
    target=tmp_path/'actual-tone12-first-sleep.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
    with monkeypatch.context()as patch:
        missing=deepcopy(owner._idle);missing.pop(KEY);patch.setattr(owner,'_idle',missing)
        with pytest.raises((Trap,ValueError)):save_state(m,tmp_path/'missing-tone12-idle-source.ppst')


def test_actual_first_sleep_call_does_not_authorize_a_premature_reply2():
    fw,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_TONE_START_PREFIX_RUN')
    if not fw or not root:pytest.skip('external image and genuine first-SleepCall archive required')
    root=Path(root);path=root/'first-sleep12-call.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='f5f2a8737c8f50d93840af61e03650d607698f9adb5b91e636cca4cace1eccaf'
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    profile=OT208Profile(**json.loads((root/'first-sleep12-call-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path);owner=m.audio_runtime_epochs.active.tone
    before=owner.snapshot()
    assert before['native_sleep_call']is not None and before['native_sleep_return']is None
    assert before['issued_test_inputs']==1 and m.board.sherif.known_words[0x5800041C]==1
    # A deliberately premature host-side candidate query, never CPU execution.
    with pytest.raises(Trap,match='Sleep2 return'):
        owner.read_override(0x5800041C,2,pc=0x08188112,sp=0x27FA4,r2=m.cpu.reg(2))
    assert owner.snapshot()==before
