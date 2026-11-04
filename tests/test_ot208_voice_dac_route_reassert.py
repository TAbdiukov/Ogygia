"""Native second24; synthetic state negatives do not create a new request."""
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
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_REPEAT_RUN')
    if not fw or not run:pytest.skip('external image and genuine second24 pre-store required')
    run=Path(run);path=run/'pre-repeat24.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='c645aa53a328c69cc0af326b6f2243c8f666acd079698622e78e9c1089000320'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    assert proof['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'diagnostic.json').read_text())['settings'])
    return fw,profile,path,load_state(OT208Machine(fw,profile),path)


def test_actual_native_second24_is_only_a_control_reassert_with_unchanged_receipts_and_no_input(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    fw,profile,path,_=actual;m=load_state(OT208Machine(fw,profile),path)
    actor=m.voice_dac_route_requests;tone=m.audio_runtime_epochs.active.tone
    old=deepcopy((actor.snapshot(),tone.snapshot(),m.analog_audio_power_request.snapshot()))
    memory=(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    assert m.cpu.reg(15)==0x0818425E and m.cpu.reg(5)==0x24
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==0x08184260
    assert (actor.snapshot(),tone.snapshot(),m.analog_audio_power_request.snapshot())==old
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    assert m.native_key_event_count==22 and not m.keypad.pressed
    assert tone.snapshot()['issued_test_inputs']==2 and actor.backing[0x8050010C]==0x24
    target=tmp_path/'native-second24.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']


def test_synthetic_same_word_control_reassert_is_not_a_caller_allowlist_or_new_receipt(actual):
    actor=copy(actual[3].voice_dac_route_requests);actor.backing=dict(actor.backing)
    before=deepcopy(actor.snapshot())
    actor._regs=lambda *args:pytest.fail('ordinary retained control consulted caller registers')
    actor._read=lambda *args:pytest.fail('retained source validation reread an expired native frame')
    assert actor.write_override(0x8050010C,2,0x24,pc=0x08000010)is True
    assert actor.snapshot()==before
    with pytest.raises(Trap,match='readback'):actor.read_override(0x8050010C,2)


@pytest.mark.parametrize('kind',['width','width-type','current-route','missing-route','missing13','route-source',
    'analog-source','authority','known-mask'])
def test_synthetic_reassert_cannot_replace_changed_control_or_missing_original_ownership(actual,kind):
    actor=copy(actual[3].voice_dac_route_requests);actor.backing=dict(actor.backing)
    actor._route=deepcopy(actor._route);actor._analog_request=deepcopy(actor._analog_request)
    width=2
    if kind=='width':width=4
    elif kind=='width-type':width=True
    elif kind=='current-route':actor.backing[0x8050010C]=0x20
    elif kind=='missing-route':actor._route=None
    elif kind=='missing13':actor._analog_request=None
    elif kind=='route-source':actor._route['proof']['tone_request_sha256']='0'*64
    elif kind=='analog-source':actor._analog_request['proof']['route_request_sha256']='0'*64
    else:
        current=deepcopy(actor._analog())
        if kind=='authority':current.pop('captured_voice_dac_route_request')
        else:current['partial_control_word']['known_mask']=0xFFFF
        actor._analog=lambda:current
    before=deepcopy(actor.snapshot());backing=dict(actor.backing)
    with pytest.raises((Trap,ValueError)):actor.write_override(0x8050010C,width,0x24,pc=0x0818425E)
    assert actor.snapshot()==before and actor.backing==backing
