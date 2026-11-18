"""Prospectively selected finite input, native clock gate and complete restore."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE,UC_HOOK_MEM_WRITE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def native(tmp_path_factory):
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_AUDIO_OFF_ACCEPT_RUN')
    if not firmware or not value:pytest.skip('external image and genuine prospective-policy native capture required')
    root=Path(value);seed=root/'selected-before-input.ppst'
    assert sha256(seed.read_bytes()).hexdigest()=='4f86c128a9adb2b7f5cbf3e648f77ea2fa3edabf9389c111dd96607fdffb948c'
    proof=json.loads((root/'proof.json').read_text(encoding='utf-8'))
    assert proof['error']is None and proof['source_changes']==[] and proof['prospective_selection_guest_unchanged']
    assert proof['strict_error'] and all(c['equal']for c in proof['fullgraph_comparisons'])
    profile=OT208Profile(**proof['selected_profile']);m=load_state(OT208Machine(firmware,profile),seed)
    assert m.virtual_voice_audio_off_zero.enabled and m.virtual_voice_audio_off_zero._request is None
    before=dict(source=m.voice_audio_off_source_snapshot(),keys=m.keypad.snapshot(),callbacks=m.native_key_event_count,
        clocks=(m.instruction_clock(),m.device_clock()),ram=sha256(m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)).hexdigest())
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==0x080D8EEA
    folder=tmp_path_factory.mktemp('native-post-voice-zero');issued=folder/'issued.ppst';save_state(m,issued)
    assert compare(m,load_state(OT208Machine(firmware,profile),issued))['equal']
    stores=[]
    def gate(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','pre_afe_operation_read');uc.emu_stop()
    def store(uc,k,a,w,v,u):stores.append((a,w,v,m.cpu.reg(15)))
    first=m.uc.hook_add(UC_HOOK_CODE,gate,begin=0x080D8EF8,end=0x080D8EF8)
    second=m.uc.hook_add(UC_HOOK_MEM_WRITE,store,begin=0x80000318,end=0x80000318)
    try:assert m.run(1,quantum=32)=='pre_afe_operation_read'
    finally:m.uc.hook_del(first);m.uc.hook_del(second)
    after=folder/'before-afe.ppst';save_state(m,after)
    return firmware,profile,m,issued,after,before,stores


def test_single_native_virtual_read_and_clock_gate_preserve_authority_and_old_history(native):
    firmware,profile,m,issued,after,before,stores=native
    row=m.virtual_voice_audio_off_zero._request
    assert row['value']==0 and row['device_tick']==before['clocks'][1]+1
    assert (m.instruction_clock(),m.device_clock())==(before['clocks'][0]+8,before['clocks'][1]+8)
    assert stores==[(0x80000318,2,0x1000,0x080D8EF2)]
    assert m.cpu.reg(15)==0x080D8EF8 and m.cpu.reg(0)==0x80400020 and m.board.config[0x80400020]==1
    assert m.voice_audio_off_source_snapshot()==before['source'] and m.keypad.snapshot()==before['keys'] and m.native_key_event_count==before['callbacks']
    assert sha256(m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)).hexdigest()==before['ram']
    assert m.analog_audio_power_request.snapshot()['partial_control_word']==dict(representative=0,known_mask=31,unknown_mask=65504)
    assert compare(m,load_state(OT208Machine(firmware,profile),after))['equal']


def test_loaded_budget_stays_spent_when_next_native_afe_confinement_starts(native):
    firmware,profile,_,_,after,*_=native;m=load_state(OT208Machine(firmware,profile),after);old=m.virtual_voice_audio_off_zero.snapshot()
    with pytest.raises(Trap):m.virtual_voice_audio_off_zero.read_override(0x80500208,2,pc=0x080D8EE8)
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==0x080D8EFA
    assert m.opaque_voice_afe_off_clear._issued and m.opaque_voice_afe_off_clear.sequence_pending
    assert m.board.afe._voice_audio_off_clear is None
    assert m.virtual_voice_audio_off_zero.snapshot()==old and m.board.config[0x80400020]==1


@pytest.mark.parametrize('kind',['missing-input-compare','missing-input-afe','disabled','value','parent','frame','clock','post-hash','source-owner'])
def test_current_creator_refuses_erased_budget_or_damaged_input_ancestry(native,tmp_path,kind):
    firmware,profile,_,issued,after,*_=native
    m=load_state(OT208Machine(firmware,profile),issued if kind=='missing-input-compare'else after)
    owner=m.virtual_voice_audio_off_zero
    if kind.startswith('missing-input'):owner._request=None
    elif kind=='disabled':owner.enabled=False
    elif kind=='value':owner._request['value']=1
    elif kind=='parent':owner._request['queued_output_sha256']='0'*64
    elif kind=='frame':q=list(owner._request['native_frame']);q[0]^=1;owner._request['native_frame']=tuple(q)
    elif kind=='clock':owner._request['device_tick']=True
    elif kind=='post-hash':owner._request['post_analog_sha256']='0'*64
    else:m.opaque_vapdn_route_update=None
    with pytest.raises((ValueError,RuntimeError)):save_state(m,tmp_path/'invalid.ppst')
