"""Real zero output precedes the first normal receive epoch during Sleep2."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_active_first_tone import capture_active_first_tone,validate_active_first_tone
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_receive_active_first_tone import f as make_fixture


@pytest.fixture(scope='module')
def actual():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_FIRST_TONE_NORMAL_RUN')
    if not firmware or not root:pytest.skip('external image and genuine normal-tone pre-read archive required')
    root=Path(root);path=root/'pre-next-boundary.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='d4c5ce88de3b408947990507771f1c63231c4d3de9cb40647a4c5dfb755763d2'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error']is None and proof['result']=='next-active-receive'
    profile=OT208Profile(**proof['profile'])
    m=savestates.load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85675923,147628594,0x0818365E)
    return firmware,profile,path,m


@pytest.fixture
def f(actual):return make_fixture.__wrapped__(actual)


def test_actual_next_normal_epoch_retains_zero_and_the_completed_omission_without_rebasing_wait(f):
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    proof=capture_active_first_tone(f.view,f.source);validate_active_first_tone(f.view,proof)
    assert (proof['first_serial'],proof['logical_serial'])==(1132,1136)
    origin=proof['normal_origin']
    assert origin['completed_omitted_proof']['logical_serial']==1135
    assert origin['completed_omitted_latest']['job_logical_serial']==1135
    assert proof['source']['queued_zero']['mcu_zero_requests']==1
    assert proof['source']['queued_ff']['mcu_ff_requests']==0
    assert proof['source']['keytone_start']['native_sleep_return']is None
    assert before==(bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)


@pytest.mark.parametrize('kind',['queue-producer','queue-consumer','queue-value','flags','code','zero-count',
    'zero-request','zero-call','zero-mask','zero-value','ff-count','ff-request','missing-zero','missing-ff',
    'completed-serial','completed-stage','omission','request-count','request','reply'])
def test_new_normal_queue_or_unproved_zero_cannot_mint_rf_or_tone_input(f,kind):
    addresses={'queue-producer':0x45B7C,'queue-consumer':0x45B80,'queue-value':0x45B98,'flags':0x45B75}
    if kind in addresses:f.low[addresses[kind]]^=1
    elif kind=='code':
        changed=bytearray(f.image);changed[0x1841A0]^=1;f.image=bytes(changed)
    elif kind=='zero-count':f.source['queued_zero']['mcu_zero_requests']=0
    elif kind=='zero-request':f.source['queued_zero']['captured_request']['proof']['keytone_request_sha256']='0'*64
    elif kind=='zero-call':f.source['queued_zero']['captured_request']['proof']['keytone_sleep_call_sha256']='0'*64
    elif kind=='zero-mask':f.source['queued_zero']['known_mask']=0xFFFF
    elif kind=='zero-value':f.source['queued_zero']['captured_request']['value']=0xFF
    elif kind=='ff-count':f.source['queued_ff']['mcu_ff_requests']=1
    elif kind=='ff-request':f.source['queued_ff']['captured_request']={}
    elif kind=='missing-zero':f.source.pop('queued_zero')
    elif kind=='missing-ff':f.source.pop('queued_ff')
    elif kind=='completed-serial':f.owner._input_latest['job_logical_serial']-=1
    elif kind=='completed-stage':f.owner._input_latest['stage']=1
    elif kind=='omission':f.owner._input_triplet['audio_marker_omitted']=False
    elif kind=='request-count':f.owner._requests=f.owner._requests[:-1]
    elif kind=='request':f.source['keytone_start']['request']['write_ordinal']+=1
    elif kind=='reply':f.source['keytone_start']['start_reply']={}
    else:raise AssertionError(kind)
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    with pytest.raises(Trap):capture_active_first_tone(f.view,f.source)
    assert before==(bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)


def test_installed_native_normal_three_keeps_zero_ff_queue_pending_and_complete_state(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    firmware,profile,path,_=actual;m=savestates.load_state(OT208Machine(firmware,profile),path);e=m.dsp_runtime_request_epoch
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_keytone_start.snapshot(),m.analog_queued_zero_request.snapshot(),m.analog_third_queued_ff_request.snapshot(),
        m.analog_audio_power_request.snapshot(),m.keypad.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','first_tone_normal_deferred_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='first_tone_normal_deferred_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3408,1137,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_keytone_start.snapshot(),m.analog_queued_zero_request.snapshot(),m.analog_third_queued_ff_request.snapshot(),
        m.analog_audio_power_request.snapshot(),m.keypad.snapshot())==before
    proof=e._input_triplet['active_audio_proof']['first_tone_proof']
    assert proof['normal_origin']['completed_omitted_latest']['job_logical_serial']==1135
    assert e._input_triplet['audio_marker_omitted']is False
    assert e._input_triplet['audio_transition']['normal_after_omission']['first_normal_serial']==1136
    archive=tmp_path/'normal-first-tone-native-three.ppst';savestates.save_state(m,archive)
    clone=savestates.load_state(OT208Machine(firmware,profile),archive)
    assert compare(m,clone)['equal']


def test_normal_receipt_cannot_import_recursive_or_repeated_epoch_history(f):
    proof=capture_active_first_tone(f.view,f.source)
    proof['normal_origin']['completed_omitted_proof']=proof
    with pytest.raises(Trap):validate_active_first_tone(f.view,proof)
    assert f.owner._input_words==3405
