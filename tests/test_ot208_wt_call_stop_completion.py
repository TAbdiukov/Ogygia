"""Actual native byte-state2 store after the owned call-stop cleanup."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.wt_tone_off_completion import native_completion,validate_pending_tone_completion
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state


@pytest.fixture(scope='module')
def evidence():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_CALL_STOP_END_RUN')
    if not fw or not run:pytest.skip('external image and genuine call-stop pre-end byte store required')
    run=Path(run);path=run/'pre-native-end13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='5825670644553073038cf44c22af9b5fec7af99017f81050673cfcb6378a4928'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    assert proof['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-native-end13-diagnostic.json').read_text())['settings'])
    return fw,profile,path


@pytest.fixture(scope='module')
def completed(evidence):
    fw,profile,path=evidence;m=load_state(OT208Machine(fw,profile),path)
    stop=m.audio_runtime_epochs.active.stop;off=m.audio_runtime_epochs.active.off
    assert stop._event==stop._completed==7 and stop._end_store is True and not stop._native_state2
    before=deepcopy((stop.snapshot(),off.snapshot(),m.analog_audio_power_request.snapshot(),m.voice_dac_route_requests.snapshot()))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def boundary(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','actual_call_stop_native_state2');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=0x0813D32A,end=0x0813D32A)
    try:assert m.run(1,quantum=10)=='actual_call_stop_native_state2'
    finally:m.uc.hook_del(hook)
    expected=bytearray(low);expected[0x12748]=2
    assert m.diagnostic_memory_read(0,0x100000)==expected and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert stop._native_state2 is True and stop._vbi_stop is None and stop._event==7
    after=stop.snapshot();old=deepcopy(before[0]);old['native_state2_observed']=True
    assert after==old and(off.snapshot(),m.analog_audio_power_request.snapshot(),m.voice_dac_route_requests.snapshot())==before[1:]
    assert m.native_key_event_count==22 and m.display.frame_count==58 and not m.keypad.pressed
    return m


def test_actual_native_strb2_joins_own_closed_cleanup_and_normal_wholegraph(completed,evidence,tmp_path):
    from tests.ot208_state_comparison import compare
    m=completed;row=m.audio_runtime_epochs.active
    validate_pending_tone_completion(row.stop,row.off);row.off.validate_state()
    assert m.diagnostic_memory_read(0x45BAC,16)==bytes.fromhex('02000000000000001b0000001b000000')
    assert m.board.sherif.word_known_mask(0x5800037E)==3
    assert m.board.sherif.snapshot()['counts']['audio_ctrl2_cycle_clears']==10
    target=tmp_path/'actual-call-native-state2.ppst';save_state(m,target)
    clone=load_state(OT208Machine(evidence[0],evidence[1]),target);assert compare(m,clone)['equal']


@pytest.mark.parametrize('kind',['completed','board','global','request','frame','entry','parents','known'])
def test_installed_native2_creator_cannot_lose_own_closed_partial_clear(completed,tmp_path,monkeypatch,kind):
    m=completed;off=m.audio_runtime_epochs.active.off
    name,value={'completed':('_completed',False),'board':('_board_store',False),'global':('_global_store',False),
        'request':('_request_hash','0'*64),'frame':('_frame',bytes(40)),
        'entry':('_entry',tuple([0,*off._entry[1:]])),'parents':('_parents_hash','g'*64),'known':('_known_hash',None)}[kind]
    monkeypatch.setattr(off,name,value)
    with pytest.raises((Trap,ValueError)):save_state(m,tmp_path/(kind+'.ppst'))


@pytest.mark.parametrize('kind',['publication','counter','mask','flags','am'])
def test_synthetic_native_commit_query_cannot_infer_missing_publication_or_actual_state(completed,monkeypatch,kind):
    m=completed;owner=m.audio_runtime_epochs.active.stop
    state=deepcopy(owner._sherif())
    if kind=='publication':state['recent']=[]
    elif kind=='counter':state['counts']['audio_ctrl2_cycle_clears']-=1
    elif kind=='mask':state['partial_words'][0x5800037E]['known_mask']=0xFFFF
    else:
        read=owner._ordinary
        def changed(address,size):
            if kind=='flags'and address==0x45B77:return b'\1\1'
            if kind=='am'and address==0x45BAC:return bytes(size)
            return read(address,size)
        monkeypatch.setattr(owner,'_ordinary',changed)
    monkeypatch.setattr(owner,'_sherif',lambda:state)
    with pytest.raises(Trap):native_completion(owner)
