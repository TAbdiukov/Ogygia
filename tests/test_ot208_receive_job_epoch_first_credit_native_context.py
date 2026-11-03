"""Actual post-shutdown native first credit stores/return and full archives."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_after_credit import returned_credit
from ot208.receive_job_epoch_first_empty_context import SOURCE
from ot208.receive_job_epoch_resume import normal_limit
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_POST_SHUTDOWN_JOB2_FIRST_CREDIT_RUN')
    if not firmware or not value:pytest.skip('external image and genuine post-shutdown first-credit capture required')
    root=Path(value)
    assert sha256((root/'actual-credit-return.ppst').read_bytes()).hexdigest()=='7e3d80d76a598cab022a992cee8cb520f2c567bd648e28c52b16883870a87d7e'
    assert sha256((root/'pre-credit-store.ppst').read_bytes()).hexdigest()=='5e5e51153f0aa2d01f07c5c273fa1864a7accbb3d7ad48f7eac74d17b2ebe73c'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['result']=='actual_native_first_credit_returned' and proof['error'] is None
    assert proof['old_histories_unchanged'] is True
    assert proof['guest_patches'] is proof['host_credit_store'] is proof['reconstructed_history'] is False
    assert json.loads((root/'execution-source-manifest.json').read_text())['source_changes_during_execution']==[]
    return firmware,root,OT208Profile(**json.loads((root/'selected-profile.json').read_text()))


def load(evidence,name):
    return savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]/name)


def test_real_native_arithmetic_store_commit_and_return_own_the_new_credit(evidence):
    m=load(evidence,'actual-credit-return.ppst');o=m.dsp_runtime_request_epoch
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(73491225,122991040,0x0819BA50)
    state=returned_credit(o);pre=state['pre']
    assert pre['old_limit']==pre['requested_increment']==548 and pre['target']==2740
    assert [state[k]['value'] for k in('store','commit','exit','returned')]==[1096]*4
    assert [state[k]['device_tick'] for k in('store','commit','exit','returned')]==[122991034,122991035,122991038,122991039]
    assert state['clamp'] is None and normal_limit(o)==1096
    assert m.read(0x445AC,4)==(1096).to_bytes(4,'little')
    source=pre['empty_input_progress']['job'][SOURCE]
    assert source['words']==1641 and source['latest']['job_logical_serial']==547
    assert source['batch']['epoch']==(765,766,179)
    assert o._input_words==1644 and len(o._requests)==len(o._commits)==548
    assert m.dsp_runtime_request.snapshot()['pending_request_count']==164
    assert o.snapshot()['pending_request_count']==548 and o.snapshot()['completed'] is False


def test_pre_store_register_sum_and_later_ordinary_word_do_not_release_credit_before_return(evidence):
    m=load(evidence,'pre-credit-store.ppst');o=m.dsp_runtime_request_epoch
    assert (m.cpu.reg(15),m.cpu.reg(1),m.cpu.reg(2))==(0x0819A74E,548,1096)
    assert m.read(0x445AC,4)==(548).to_bytes(4,'little') and normal_limit(o)==548
    assert o._input_last_job['native_credit_release']['returned'] is None
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.read(0x445AC,4)==(1096).to_bytes(4,'little') and normal_limit(o)==548
    with pytest.raises(Trap):returned_credit(o)
    for _ in range(32):
        if o._input_last_job['native_credit_release']['returned'] is not None:break
        assert m.run(1,quantum=1)=='budget_exhausted'
    assert returned_credit(o)['returned']['value']==1096 and normal_limit(o)==1096
    assert o._input_words==1644 and len(o._requests)==548


def test_actual_return_roundtrip_and_256_native_steps_keep_all_protected_histories(evidence,tmp_path):
    m=load(evidence,'actual-credit-return.ppst');o=m.dsp_runtime_request_epoch
    old=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o._requests[:548],o._commits[:548],o._input_context,o._native_end,o._input_last_job['native_credit_release']))
    target=tmp_path/'actual-post-shutdown-native-credit.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==clone.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,clone)['equal']
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        o._requests[:548],o._commits[:548],o._input_context,o._native_end,o._input_last_job['native_credit_release'])==old
    assert o._input_words==1644 and not m.keypad.pressed and m.native_key_event_count==0
