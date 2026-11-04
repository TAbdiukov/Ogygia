"""Genuine cold first-tone native wait/reply/dispatch; no host-key claim."""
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


@pytest.fixture(scope='module')
def evidence():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_COLD_FIRST_TONE_REPLY_RUN')
    if not firmware or not root:pytest.skip('external image and genuine cold native first-tone reply capture required')
    root=Path(root);proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error']is None
    assert proof['guest_patches']is proof['new_contacts']is proof['history_reconstruction']is False
    assert sha256((root/'before-key-handler.ppst').read_bytes()).hexdigest()=='e6c9318517c34583fda75704ec605b842035d74b3dc44efd6f7c0fb81cfa7e1b'
    pre=root.parent/'persistent-cold-first-tone-normal-receive-20261104-133000'/'pre-next-boundary.ppst'
    assert sha256(pre.read_bytes()).hexdigest()=='b6b4e2744cbdc6bc07fb4aa67d997281b31778214b8316c5e16a403dddbbee67'
    return firmware,root,pre,OT208Profile(**proof['profile']),proof


def test_real_first_wait_return_and_one_reply_precede_native_star_dispatch(evidence):
    _,root,_,_,proof=evidence
    rows=proof['prefix'];assert [row['result']for row in rows]==[
        'first-native-sleep-return','native-first-tone-reply-branch','native-first-cold-key-callback']
    assert [(row['cpu'],row['device'])for row in rows]==[(85682720,147635391),(85682729,147635400),(85686985,147639656)]
    tone=proof['keytone'];call,returned,reply=(tone[k]for k in('native_sleep_call','native_sleep_return','start_reply'))
    assert (call['kernel_clock'],returned['kernel_clock'],reply['kernel_clock'])==(738,740,740)
    assert call['frame_sha256']==returned['frame_sha256']==tone['request']['frame_sha256']
    assert (reply['value'],reply['iteration'],reply['request_write_ordinal'])==(2,1,22896)
    assert (tone['issued_idle_inputs'],tone['issued_start_replies'],tone['issued_test_inputs'])==(1,1,2)
    d=json.loads((root/'diagnostic.json').read_text())
    assert d['native_key_event_count']==1 and d['native_key_events'][-1]['code']==18
    assert d['native_key_events'][-1]['kind']==1 and d['native_key_events'][-1]['handler']==0x08027EC1
    assert d['virtual_wt_stop_service']['issued_notifications']==7
    assert len(d['virtual_wt_stop_service']['virtual_inputs'])==7
    assert d['analog_queued_zero_request']['mcu_zero_requests']==1
    assert d['analog_third_queued_ff_request']['mcu_ff_requests']==1
    assert proof['words']==3417 and proof['pending_commands']==1144


def test_normal_machine_executes_existing_third_ff_wait_and_reply_to_first_real_handler(evidence,tmp_path):
    from tests.ot208_state_comparison import compare
    firmware,_,pre,profile,_=evidence;m=savestates.load_state(OT208Machine(firmware,profile),pre)
    e=m.dsp_runtime_request_epoch
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85679357,147632028,0x080D8EAA)
    old_requests=deepcopy((e._requests,e._pre_stores,e._commits));count=len(e._requests)
    before=deepcopy((m.virtual_wt_stop_service.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.dsp_runtime_request.snapshot(),m.keypad.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','cold_native_star_handler');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x08027EC0,end=0x08027EC0)
    try:
        for _ in range(4):
            result=m.run(1,quantum=100000)
            if result!='budget_exhausted':break
        assert result=='cold_native_star_handler'
    finally:m.uc.hook_del(hook)
    assert (m.instruction_clock(),m.device_clock())==(85686985,147639656)
    old_request_snapshot=m.dsp_runtime_request.snapshot()
    assert old_request_snapshot['fresh_mode_readback']['reads']==before[2]['fresh_mode_readback']['reads']+1
    old_request_snapshot['fresh_mode_readback']['reads']-=1
    assert (m.virtual_wt_stop_service.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        old_request_snapshot,m.keypad.snapshot())==before
    assert len(e._requests)==count==1144
    assert (e._requests,e._pre_stores,e._commits)==old_requests
    assert (e._input_words,e._input_serial,e._input_stage)==(3417,1140,0)
    tone=m.virtual_keytone_start.snapshot()
    assert tone['issued_start_replies']==1 and tone['native_sleep_return']['kernel_clock']==740
    assert tone['start_reply']['request_write_ordinal']==22896
    assert m.analog_third_queued_ff_request.snapshot()['mcu_ff_requests']==1
    assert (m.board.sherif.known_words[0x5800041C],m.board.sherif.word_known_mask(0x5800041C))==(1,0xFFFF)
    assert m.native_key_event_count==1 and m.native_key_events[-1]['code']==18
    path=tmp_path/'cold-first-tone-native-handler.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
