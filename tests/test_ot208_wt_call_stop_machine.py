"""Installed actual native call-origin stop; no contacts or injected history."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_service import READ_SEQUENCE
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from phoneemu.trace import Trace


@pytest.fixture(scope='module')
def evidence():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_CALL_STOP_RUN')
    if not fw or not run:pytest.skip('external firmware and genuine pre-call-stop archive required')
    run=Path(run);path=run/'pre-stop13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='f63e456f174ad5da4a6fb07d51d32a84e9504c1a6199b07c350e744f614b1381'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'pre-stop13-diagnostic.json').read_text())['settings'])
    return fw,profile,path


def phone(evidence,trace=None):
    fw,profile,path=evidence;return load_state(OT208Machine(fw,profile,trace=trace),path)


def run_to(m,pc,name):
    def boundary(uc,address,width,user):
        if m.pending is None:m.pending=('stop',name);uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=pc,end=pc)
    try:
        for _ in range(100):
            result=m.run(1,quantum=10000)
            if result!='budget_exhausted':return result
        pytest.fail('actual native continuation exhausted its bounded budget')
    finally:m.uc.hook_del(hook)


def budgets(m):
    stops=(m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service,
        *(r.stop for r in m.audio_runtime_epochs.epochs))
    starts=(m.virtual_keytone_start,m.virtual_second_keytone_start,m.virtual_keytone_cycle,
        *(r.tone for r in m.audio_runtime_epochs.epochs))
    return deepcopy(([{k:s.snapshot().get(k)for k in('request','issued_notifications','virtual_inputs',
        'completed_native_tick_events','native_state2_observed')}for s in stops],
        [{k:t.snapshot().get(k)for k in('request','idle_input','native_sleep_call','native_sleep_return',
            'start_reply','issued_test_inputs')}for t in starts]))


def test_actual_native_pre_store_commit_preserves_the_normal_deadline_archive_gate(evidence,tmp_path):
    from tests.ot208_state_comparison import compare
    m=phone(evidence);prior=budgets(m);voice=deepcopy(m.voice_dac_route_requests.snapshot())
    assert run_to(m,0x080E90D0,'actual_call_stop_commit')=='actual_call_stop_commit'
    o=m.audio_runtime_epochs.active.stop
    assert o.cycle_serial==13 and o._request['frame_sp']==0x27FEC and o._saw_store
    assert o._event==0 and m.diagnostic_memory_read(0x12748,2)==b'\x03\x01'
    assert o._request['native_call_stop_sha256']is not None and o._pre['native_call_stop']['packet_hex']=='252441007c150000ec09010000000000'
    with pytest.raises(ValueError,match='deadline_gate'):save_state(m,tmp_path/'unsupported-armed.ppst')
    for _ in range(16):
        if not m.deadline_gate.active:break
        assert m.run(1,quantum=1)=='budget_exhausted'
    else:pytest.fail('native scheduling did not retire its armed transition')
    assert o._event==1 and o._stage==0 and m.native_key_event_count==22 and not m.keypad.pressed
    after=budgets(m)
    assert after[0][:-1]==prior[0]and after[1][:-1]==prior[1]
    assert m.voice_dac_route_requests.snapshot()==voice
    target=tmp_path/'scheduled-call-stop.ppst';save_state(m,target)
    clone=load_state(OT208Machine(evidence[0],evidence[1]),target);assert compare(m,clone)['equal']


@pytest.fixture(scope='module')
def pre_off(evidence,tmp_path_factory):
    output=tmp_path_factory.mktemp('native-call-stop-trace');trace=Trace(output,categories='mmio')
    m=phone(evidence,trace);prior=budgets(m);analog=deepcopy(m.analog_audio_power_request.snapshot())
    voice=deepcopy(m.voice_dac_route_requests.snapshot())
    assert run_to(m,0x080D9856,'actual_call_stop_pre_off')=='actual_call_stop_pre_off'
    trace.close()
    rows=[json.loads(line)for line in(output/'trace.jsonl').read_text().splitlines()]
    reads=[(r['address'],r['pc'],r['width'],r['value'])for r in rows if r.get('category')=='mmio'
        and r.get('event')=='access'and r.get('direction')=='read'
        and(r.get('address'),r.get('pc'))in[(a,pc)for a,pc,v in READ_SEQUENCE]]
    assert reads==[(a,pc,2,(2 if event<6 else 0)if value is None else value)
        for event in range(7)for a,pc,value in READ_SEQUENCE]
    return m,prior,analog,voice


def test_actual_seven_notifications_and42_reads_reach_retained_am2_without_fake839(pre_off,evidence,tmp_path):
    from tests.ot208_state_comparison import compare
    m,prior,analog,voice=pre_off;o=m.audio_runtime_epochs.active.stop
    assert o._event==o._completed==o._stage==7 and len(o._inputs)==7
    assert [r['control']for r in o._inputs]==[2]*6+[0]
    assert o._request is not None and o._native_clear is not None and o._control_stop is not None
    assert o._vbi_stop is None and o._native_state2 is False and not m.audio_runtime_epochs.active.off._issued
    assert m.diagnostic_memory_read(0x45BAC,16)==bytes.fromhex('02000000000000001b0000001b000000')
    assert m.diagnostic_memory_read(0x45B7C,8)==bytes.fromhex('1800000017000000')
    assert m.diagnostic_memory_read(0x45B9C,8)==bytes.fromhex('0802508013000000')
    assert m.analog_audio_power_request.snapshot()==analog and m.voice_dac_route_requests.snapshot()==voice
    after=budgets(m);assert after[0][:-1]==prior[0]and after[1][:-1]==prior[1]
    assert not m.keypad.pressed and m.native_key_event_count==22 and m.display.frame_count==58
    assert m.board.sherif.word_known_mask(0x5800037E)==3
    target=tmp_path/'actual-call-pre-off.ppst';save_state(m,target)
    clone=load_state(OT208Machine(evidence[0],evidence[1]),target);assert compare(m,clone)['equal']


@pytest.mark.parametrize('kind',['receipt','tag','queue','request','authority'])
def test_installed_creator_rejects_lost_or_changed_call_provenance(pre_off,tmp_path,monkeypatch,kind):
    m=pre_off[0];o=m.audio_runtime_epochs.active.stop
    if kind=='authority':
        field=m.analog_audio_power_request._voice_dac_route
        record=deepcopy(field);record['proof']['tone_request_sha256']='0'*64
        monkeypatch.setattr(m.analog_audio_power_request,'_voice_dac_route',record)
    elif kind=='request':
        record=deepcopy(o._request);record['native_call_stop_sha256']='0'*64;monkeypatch.setattr(o,'_request',record)
    else:
        record=deepcopy(o._pre)
        if kind=='receipt':record.pop('native_call_stop')
        elif kind=='tag':record['native_call_stop']['tag']='unowned'
        else:record['native_call_stop']['register_queue_before_hex']='00'*40
        monkeypatch.setattr(o,'_pre',record)
    with pytest.raises((Trap,ValueError)):save_state(m,tmp_path/(kind+'.ppst'))
