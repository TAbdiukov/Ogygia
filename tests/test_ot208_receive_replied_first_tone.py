"""Real post-return RF provenance; no new tone response or HLE caller list."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_replied_first_tone import capture_replied,validate_replied
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_receive_active_first_tone import f as make_fixture


@pytest.fixture(scope='module')
def actual():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_REPLIED_FIRST_TONE_RUN')
    if not firmware or not root:pytest.skip('external image and genuine replied first-tone pre-read archive required')
    root=Path(root);path=root/'pre-next-boundary.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='3ea0ad241e144135ba778b07352622233c783b7e2867a7457e9bb15bb36f2101'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error']is None and proof['result']=='post_reply_active_receive'
    profile=OT208Profile(**proof['profile']);m=savestates.load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85835915,147788586,0x0818365E)
    return firmware,profile,path,m


@pytest.fixture
def f(actual):return make_fixture.__wrapped__(actual)


def test_completed_actual_reply_and_ff_join_without_new_budget_or_guest_mutation(f):
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    proof=capture_replied(f.view,f.source);validate_replied(f.view,proof)
    assert proof['first_serial']==proof['logical_serial']==1140
    assert proof['pre_reply_proof']['logical_serial']==1139
    assert proof['source']['keytone_start']['issued_test_inputs']==2
    assert proof['source']['keytone_start']['native_sleep_return']['kernel_clock']==740
    assert before==(bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)


def test_released_med_bytes_are_not_reinterpreted_as_an_owned_new_request(f):
    # The real archive already has refcount0 and ILM.localparaNULL. Synthetic
    # subsequent reuse verifies that retained provenance does not own them.
    assert int.from_bytes(f.low[0x12820:0x12824],'little')==0x240000
    f.low[0x12820:0x12844]=bytes([0xA5])*36
    proof=capture_replied(f.view,f.source)
    assert proof['source']['fir']['cold_first_tone_request']['request_words'][0]==0x240001
    assert f.owner._input_words==3417


def test_data_provenance_leaf_adds_no_current_pc_caller_allowlist(f):
    f.regs[15]=0x08123456
    assert capture_replied(f.view,f.source)['logical_serial']==1140
    assert f.owner._input_words==3417


@pytest.mark.parametrize('kind',['flags','queue','player','asset','registry','sp','code','request-count',
    'reply-budget','reply-value','reply-age','return-kernel','return-frame','call','ff-count','ff-mask','ff-request',
    'ff-call','ff-zero','zero','descriptor','old-phase','old-latest','authoritative','source-binding'])
def test_unproved_reply_output_or_playing_state_cannot_supply_an_rf_word(f,kind):
    addresses={'flags':0xBB544,'queue':0x45B80,'player':0x12700,'asset':0x1C9EC,'registry':0x6B624}
    tone=f.source['keytone_start']
    if kind in addresses:f.low[addresses[kind]]^=1
    elif kind=='sp':f.regs[13]-=4
    elif kind=='code':f.sram[0x321A]^=1
    elif kind=='request-count':f.owner._requests=f.owner._requests[:-1]
    elif kind=='reply-budget':tone['issued_start_replies']=0
    elif kind=='reply-value':tone['start_reply']['value']=1
    elif kind=='reply-age':tone['start_reply']['device_tick']=tone['native_sleep_call']['device_tick']
    elif kind=='return-kernel':tone['native_sleep_return']['kernel_clock']=tone['native_sleep_call']['kernel_clock']
    elif kind=='return-frame':tone['native_sleep_return']['frame_sha256']='0'*64
    elif kind=='call':tone['native_sleep_call']['device_tick']+=1
    elif kind=='ff-count':f.source['queued_ff']['mcu_ff_requests']=0
    elif kind=='ff-mask':f.source['queued_ff']['known_mask']=0xFFFF
    elif kind=='ff-request':f.source['queued_ff']['captured_request']['proof']['keytone_request_sha256']='0'*64
    elif kind=='ff-call':f.source['queued_ff']['captured_request']['proof']['keytone_sleep_call_sha256']='0'*64
    elif kind=='ff-zero':f.source['queued_ff']['captured_request']['proof']['second_zero_request_sha256']='0'*64
    elif kind=='zero':f.source['queued_zero']['mcu_zero_requests']=0
    elif kind=='descriptor':f.source['fir']['cold_first_tone_request']['med_request_address']=0x127D8
    elif kind=='old-phase':f.owner._input_triplet['active_audio_proof']['first_tone_proof'].pop('normal_origin')
    elif kind=='old-latest':f.owner._input_latest['job_logical_serial']-=1
    elif kind=='authoritative':f.source['stop']['authored_control']=[3,0xFFFF]
    elif kind=='source-binding':f.owner._audio_program=None
    else:raise AssertionError(kind)
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    with pytest.raises(Trap):capture_replied(f.view,f.source)
    assert before==(bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)


def test_native_three_then_nine_after_real_reply_preserves_inputs_and_complete_state(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    from ot208.receive_job_epoch_pipeline import validate_pipeline_inputs
    firmware,profile,path,_=actual;m=savestates.load_state(OT208Machine(firmware,profile),path);e=m.dsp_runtime_request_epoch
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_keytone_start.snapshot(),
        m.virtual_wt_stop_service.snapshot(),m.keypad.snapshot(),m.analog_audio_power_request.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','replied_first_tone_deferred_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='replied_first_tone_deferred_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3420,1141,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_keytone_start.snapshot(),
        m.virtual_wt_stop_service.snapshot(),m.keypad.snapshot(),m.analog_audio_power_request.snapshot())==before
    active=e._input_triplet['active_audio_proof'];proof=active['first_tone_replied_proof']
    assert proof['first_serial']==proof['logical_serial']==1140
    assert active['first_tone_proof']==proof['pre_reply_proof']
    assert int.from_bytes(m.diagnostic_memory_read(0x12820,4),'little')==0x240000
    saved_triplet,saved_job=e._input_triplet,e._input_last_job
    try:
        e._input_triplet,e._input_last_job=deepcopy((saved_triplet,saved_job))
        e._input_triplet['active_audio_proof'].pop('first_tone_replied_proof')
        e._input_last_job['active_audio_proof'].pop('first_tone_replied_proof',None)
        with pytest.raises(Trap):validate_pipeline_inputs(e)
    finally:e._input_triplet,e._input_last_job=saved_triplet,saved_job
    def main_stop(uc,pc,width,user):
        if m.pending is None and e._input_words>=3429:
            m.pending=('stop','replied_first_tone_main_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,main_stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='replied_first_tone_main_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3429,1144,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_keytone_start.snapshot(),
        m.virtual_wt_stop_service.snapshot(),m.keypad.snapshot(),m.analog_audio_power_request.snapshot())==before
    assert e._input_triplet['active_audio_proof']['first_tone_replied_proof']['logical_serial']==1143
    archive=tmp_path/'replied-first-tone-native-twelve.ppst';savestates.save_state(m,archive)
    clone=savestates.load_state(OT208Machine(firmware,profile),archive)
    assert compare(m,clone)['equal']
