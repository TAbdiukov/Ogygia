"""The actual second13 CPU output, after call-stop13 software completion."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_ANALOG_REPEAT_RUN')
    if not fw or not run:pytest.skip('external image and genuine second native13 pre-store required')
    run=Path(run);path=run/'pre-next13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='3169c42fb8ce1798964ccf136f6c8c04b9ca912a74ec194256a9c6ab1d16f216'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    assert proof['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-next13-diagnostic.json').read_text())['settings'])
    return fw,profile,path,load_state(OT208Machine(fw,profile),path)


def test_actual_original_strh13_preserves_original_receipts_unknownmask_native_queues_and_all_inputs(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    fw,profile,path,_=actual;m=load_state(OT208Machine(fw,profile),path);row=m.audio_runtime_epochs.active
    before=deepcopy((row.stop.snapshot(),row.off.snapshot(),row.tone.snapshot(),
        m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot()))
    memory=(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    assert m.cpu.reg(15)==0x080D8EAA and m.cpu.reg(0)==0x13
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==0x080D8EAC
    assert(row.stop.snapshot(),row.off.snapshot(),row.tone.snapshot(),m.voice_dac_route_requests.snapshot(),
        m.analog_audio_power_request.snapshot())==before
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    assert m.diagnostic_memory_read(0x45BAC,16)==bytes.fromhex('02000000000000001b0000001b000000')
    assert m.diagnostic_memory_read(0x45B74,8)==bytes.fromhex('0001000001000000')
    assert m.diagnostic_memory_read(0x45B7C,8)==bytes.fromhex('1800000018000000')
    assert row.tone._request is None and row.tone._reply is None and row.stop._event==7
    assert m.native_key_event_count==22 and not m.keypad.pressed
    target=tmp_path/'actual-second-native13.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']


def test_synthetic_ordinary_known_command_reassert_has_no_caller_acl_or_second_publication(actual):
    actor=copy(actual[3].voice_dac_route_requests);actor.backing=dict(actor.backing)
    before=deepcopy(actor.snapshot())
    actor._record=lambda **kwargs:pytest.fail('same-word reassert published another initial request')
    actor._regs=lambda *args:pytest.fail('ordinary known-control reassert inspected caller registers')
    actor._read=lambda *args:pytest.fail('historical validation reread an expired frame')
    assert actor.write_override(0x80500208,2,0x13,pc=0x08000010)is True
    assert actor.snapshot()==before
    with pytest.raises(Trap,match='readback'):actor.read_override(0x80500208,2)


@pytest.mark.parametrize('kind',['width','type','word','missing-route','missing13','request','authority','mask','representative'])
def test_synthetic_changed_source_or_current_control_cannot_use_same_word_reassert(actual,kind):
    actor=copy(actual[3].voice_dac_route_requests);actor.backing=dict(actor.backing)
    actor._route=deepcopy(actor._route);actor._analog_request=deepcopy(actor._analog_request);width=2
    if kind=='width':width=4
    elif kind=='type':width=True
    elif kind=='word':actor.backing[0x80500208]=0
    elif kind=='missing-route':actor._route=None
    elif kind=='missing13':actor._analog_request=None
    elif kind=='request':actor._analog_request['proof']['tone_request_sha256']='0'*64
    else:
        current=deepcopy(actor._analog())
        if kind=='authority':current.pop('captured_voice_dac_route_request')
        elif kind=='mask':current['partial_control_word']['known_mask']=0xFFFF
        else:current['partial_control_word']['representative']=0
        actor._analog=lambda:current
    before=deepcopy(actor.snapshot());word=actor.backing[0x80500208]
    with pytest.raises((Trap,ValueError)):actor.write_override(0x80500208,width,0x13,pc=0x080D8EAA)
    assert actor.snapshot()==before and actor.backing[0x80500208]==word
