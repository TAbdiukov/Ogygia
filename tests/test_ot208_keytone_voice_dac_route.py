"""Actual native13 publication; detached negatives are synthetic policy tests."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import keytone_pending_tone
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_NATIVE_RUN')
    if not fw or not run:pytest.skip('external firmware and genuine native queued13 pre-store required')
    run=Path(run);path=run/'pre-queued13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='427d925e3daffc7d1571e007a1ef2012a1f0ada0babdb8415cc4e5a31d485d9b'
    proof=json.loads((run/'proof.json').read_text())
    assert proof['error']is None and proof['source_changes']==[] and proof['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-queued13-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path);tone=m.audio_runtime_epochs.active.tone
    old=deepcopy((tone.snapshot(),m.analog_audio_power_request.snapshot(),m.voice_dac_route_requests.snapshot()))
    assert m.cpu.reg(15)==0x080D8EAA and m.cpu.reg(0)==0x13
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==0x080D8EAC
    return fw,profile,m,old


@pytest.fixture
def f(actual):
    m=actual[2];tone=copy(m.audio_runtime_epochs.active.tone)
    f=SimpleNamespace(owner=tone,analog=deepcopy(tone._analog()),program=deepcopy(tone._program()),
        zero=deepcopy(tone._queued_zero()),ff=deepcopy(tone._queued_ff()))
    tone._analog=lambda:f.analog;tone._program=lambda:f.program
    tone._queued_zero=lambda:f.zero;tone._queued_ff=lambda:f.ff
    return f


def test_actual_single_native13_store_preserves_old_ff_history_wait_and_every_old_budget(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    fw,profile,m,old=actual;tone=m.audio_runtime_epochs.active.tone
    state=m.analog_audio_power_request.snapshot();route=m.voice_dac_route_requests.snapshot()
    assert route['mcu_vapdn_requests']==route['mcu_analog_requests']==1
    assert route['captured_analog_request']==state['captured_voice_dac_route_request']
    assert state['authored_configuration_word']==0x13
    assert state['partial_control_word']==dict(representative=0x13,known_mask=0x1F,unknown_mask=0xFFE0)
    phase,source=tone._analog_phase()
    assert phase=='voice-dac-route13' and source==old[1]
    assert tone.snapshot()==old[0] and tone._predecessors(after_request=True)==tone._parents
    assert tone.snapshot()['native_sleep_return']is None and tone.snapshot()['start_reply']is None
    assert tone.snapshot()['issued_test_inputs']==1 and m.native_key_event_count==20 and not m.keypad.pressed
    tone.validate_state()
    target=tmp_path/'actual-native13.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target)
    assert compare(m,clone)['equal']
    assert clone.voice_dac_route_requests.snapshot()==route


def test_synthetic_queue_phase_accepts_only_the_retained_actual13_output_at_return_or_reply(f):
    # This checks transport metadata only; it does not claim native Sleep2 returned.
    assert f.owner._analog_phase()[0]=='voice-dac-route13'
    f.owner._register_queue('sleep-return');f.owner._register_queue('reply')
    with pytest.raises(Trap,match='actual captured native13'):f.owner._register_queue('sleep-call')


@pytest.mark.parametrize('kind',['missing-count','missing-record','count-type','word','mask','representative',
    'request','sleep','program','notification','off','shutdown','source','queue','record-width',
    'record-register','record-frame','new-old-metadata','before-wait','future-tick','lost-request','lost-call'])
def test_synthetic_changed_native13_publication_cannot_rebase_old_authority_or_wait(f,kind):
    record=f.analog['captured_voice_dac_route_request'];p=record['proof']
    if kind=='missing-count':f.analog.pop('mcu_voice_dac_route_requests')
    elif kind=='missing-record':f.analog.pop('captured_voice_dac_route_request')
    elif kind=='count-type':f.analog['mcu_voice_dac_route_requests']=True
    elif kind=='word':f.analog['authored_configuration_word']=0xFF
    elif kind=='mask':f.analog['partial_control_word']['known_mask']=0xFFFF
    elif kind=='representative':f.analog['partial_control_word']['representative']=0
    elif kind in('request','sleep','program','notification','off','shutdown','source'):
        key=dict(request='tone_request_sha256',sleep='native_sleep_call_sha256',program='program_request_sha256',
            notification='program_notification_sha256',off='off_history_sha256',shutdown='shutdown_history_sha256',
            source='source_analog_history_sha256')[kind];p[key]='0'*64
    elif kind=='queue':p['register_queue']=tuple([*p['register_queue'][:1],p['register_queue'][1]-1,*p['register_queue'][2:]])
    elif kind=='record-width':record['width']=4
    elif kind=='record-register':p['registers']=tuple([0,*p['registers'][1:]])
    elif kind=='record-frame':p['native_frame']=tuple([*p['native_frame'][:5],0,*p['native_frame'][6:]])
    elif kind=='new-old-metadata':f.analog['captured_keytone_cycle_outputs'][0]['value']^=1
    elif kind=='before-wait':p['device_tick']=f.owner._sleep_call['device_tick']
    elif kind=='future-tick':p['device_tick']=f.owner._clock_state()[0]+1
    elif kind=='lost-request':f.owner._request=None
    else:f.owner._sleep_call=None
    with pytest.raises(Trap):f.owner._analog_phase()


@pytest.mark.parametrize('kind',['queue','flags'])
def test_synthetic_current_native_transport_cannot_restore_pre13_queue_or_flags(f,kind):
    original=f.owner._ordinary
    def read(address,size):
        if kind=='queue'and address==0x45B7C:return bytes(size)
        if kind=='flags'and address==0x45B74:return bytes.fromhex('0001000000000000')
        return original(address,size)
    f.owner._ordinary=read
    with pytest.raises(Trap):f.owner._register_queue('reply')


def test_actual13_still_does_not_authorize_reply2_before_the_native_sleep_return(actual):
    tone=actual[2].audio_runtime_epochs.active.tone;before=tone.snapshot()
    with pytest.raises(Trap,match='Sleep2 return'):
        tone.read_override(0x5800041C,2,pc=0x08188112,sp=0x27FA4,r2=tone._regs(2))
    assert tone.snapshot()==before


def test_synthetic_standard_program_with_historical_route_metadata_is_not_reinterpreted(f):
    f.program['captured_native_request'].pop(keytone_pending_tone.KEY)
    analog,record=keytone_pending_tone.analog_source(f.owner,f.analog,f.program)
    assert analog is f.analog and record is None


def test_actual13_native_sleep_return_single_start2_and_original_yes_up_archive(tmp_path):
    from tests.ot208_state_comparison import compare
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_WAIT_RUN')
    if not fw or not run:pytest.skip('external image and genuine continuous native13/wait/YesUP captures required')
    run=Path(run);proof=json.loads((run/'proof.json').read_text())
    assert proof['error']is None and proof['source_changes']==[] and proof['new_contacts']is False
    expected=[('native-queued13','06da20771da0a679704cd98deea36c59862ebbe7e36792d7fb620db7a2169dc7'),
        ('actual-sleep12-return','8d209b8efa463c9fe4f2d509f1f4c315a7c30afefbb330c28fdbc6e49ed7c2ea'),
        ('actual-start12-reply','ba093c5593749e9d8d8809243500bef9a20641fcc1f2c05ac1323e74285b15d2'),
        ('native-yes-up','d08e5f67183ce6452c9f7152843125d3738bd24297c688eef667b94547382973')]
    assert [r['name']for r in proof['archives']]==[n for n,_ in expected]
    source=None
    for index,(name,digest)in enumerate(expected):
        path=run/(name+'.ppst');assert sha256(path.read_bytes()).hexdigest()==digest
        profile=OT208Profile(**json.loads((run/(name+'-diagnostic.json')).read_text())['settings'])
        m=load_state(OT208Machine(fw,profile),path);tone=m.audio_runtime_epochs.active.tone;s=tone.snapshot()
        assert s['issued_idle_inputs']==s['recorded_native_requests']==s['initial_authored_polls']==1
        assert s['issued_start_replies']==int(index>=2)and s['issued_test_inputs']==1+int(index>=2)
        assert (s['native_sleep_return']is not None)==(index>=1)
        assert (s['start_reply']is not None)==(index>=2)
        assert not m.keypad.pressed and m.analog_audio_power_request.snapshot()['authored_configuration_word']==0x13
        assert m.board.sherif.known_words[0x5800041C]==1
        if source is None:source=deepcopy(m.analog_audio_power_request.snapshot())
        else:assert m.analog_audio_power_request.snapshot()==source
        if index>=2:
            assert s['native_sleep_return']['device_tick']>s['native_sleep_call']['device_tick']
            assert (s['native_sleep_return']['kernel_clock']-s['native_sleep_call']['kernel_clock'])&0xFFFFFFFF>=2
            assert s['start_reply']['request_write_ordinal']==s['request']['write_ordinal']
        if index==3:
            assert m.cpu.reg(15)==0x08019420 and m.native_key_event_count==22 and m.display.frame_count==58
            target=tmp_path/'actual-yes-up.ppst';save_state(m,target)
            clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
