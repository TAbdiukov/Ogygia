"""Installed Feeling_Off selection, native request transport and complete states."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from ot208.virtual_keytone_start import SLEEP_CALL


@pytest.fixture(scope='module')
def source():
    fw,filename=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_IDLE_STATE')
    if not fw or not filename:pytest.skip('external image and genuine Feeling_Off idle archive required')
    path=Path(filename);profile=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    return fw,path,profile


def selected(source):
    fw,path,profile=source
    m=load_state(OT208Machine(fw,profile),path)
    m.profile=replace(profile,shutdown_audio_start_policy='virtual-feeling-off-start')
    m.install_shutdown_audio_start_policy()
    return m


def test_intrinsic_profile_strict_and_dependency_is_explicit():
    assert OT208Profile().shutdown_audio_start_policy=='strict'
    with pytest.raises(ValueError):OT208Profile(shutdown_audio_start_policy='virtual-feeling-off-start')
    with pytest.raises(ValueError):OT208Profile(shutdown_audio_start_policy='success')


def test_exact_old_archive_adds_only_pristine_passive_receipts_and_no_inputs(source,tmp_path):
    fw,path,profile=source;m=load_state(OT208Machine(fw,profile),path)
    assert m.virtual_shutdown_audio_start is None
    assert m.native_shutdown_lifecycle._entry is None
    assert m.native_shutdown_lifecycle._rtc_commands==[]
    before=m.shutdown_audio_histories()
    output=tmp_path/'strict-v34.ppst';save_state(m,output)
    restored=load_state(OT208Machine(fw,profile),output)
    proof=compare(m,restored);assert proof['equal'],proof['differences']
    assert restored.shutdown_audio_histories()==before
    # New active inputs do not become eligible just by loading an older identity.
    with pytest.raises(ValueError):load_state(OT208Machine(fw,replace(profile,
        shutdown_audio_start_policy='virtual-feeling-off-start')),path)


def test_installed_original_native_idle_request_commit_poll_and_sleep_call(source,tmp_path):
    m=selected(source);old=deepcopy(m.shutdown_audio_histories())
    old_off=deepcopy(m.virtual_commanded_off.snapshot())
    before=(m.instruction_clock(),m.device_clock(),m.diagnostic_memory_read(0,0x100000))
    prospective=tmp_path/'selected-before-idle.ppst';save_state(m,prospective)
    restored=load_state(OT208Machine(source[0],m.profile),prospective)
    proof=compare(m,restored);assert proof['equal'],proof['differences']
    assert (m.instruction_clock(),m.device_clock(),m.diagnostic_memory_read(0,0x100000))==before
    def stop(cpu,pc,width,user):
        if pc==SLEEP_CALL and m.pending is None:
            m.pending=('stop','native_feeling_off_first_sleep');cpu.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=SLEEP_CALL,end=SLEEP_CALL)
    assert m.run(100,quantum=1)=='native_feeling_off_first_sleep'
    m.uc.hook_del(h)
    state=m.virtual_shutdown_audio_start.snapshot()
    assert state['issued_idle_inputs']==1 and state['issued_start_replies']==0
    assert state['recorded_native_requests']==1 and state['initial_authored_polls']==1
    assert state['request']['source']=='continuously-observed-native-feeling-off-start-store'
    assert state['native_request_pre'] and state['accepted_native_store'] and state['native_request_commit']
    assert state['native_sleep_call']['pc']==SLEEP_CALL and state['native_sleep_return'] is None
    assert m.board.sherif.known_words[0x5800041C]==1
    assert m.virtual_commanded_off.snapshot()==old_off
    now=m.shutdown_audio_histories()
    assert [s['virtual_inputs']for s in now['stops']]==[s['virtual_inputs']for s in old['stops']]
    assert [s['issued_test_inputs']for s in now['starts']]==[s['issued_test_inputs']for s in old['starts']]
    assert now['pending_start']['issued_test_inputs']==0
    output=tmp_path/'native-feeling-off-request.ppst';save_state(m,output)
    restored=load_state(OT208Machine(source[0],m.profile),output)
    proof=compare(m,restored);assert proof['equal'],proof['differences']
    assert restored.virtual_shutdown_audio_start.snapshot()==state
