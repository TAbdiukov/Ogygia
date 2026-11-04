"""Genuine native index1 output, complete state and retained initial data."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def copied(tmp_path_factory):
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value=os.environ.get('OT208_DSP_PROFILE_COPY_RUN')
    popup=os.environ.get('OT208_HEADSET_NATIVE_POPUP_RUN')
    if not firmware or not value or not popup:
        pytest.skip('external image, genuine ca042 pre-copy and recorded popup profile required')
    path=Path(value)/'pre-profile-copy.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='ca0423340d5c9c5e20ba932dc3415b0626d9d688f11beeb287313d9f2c108512'
    settings=json.loads((Path(popup)/'next-frontier-diagnostic.json').read_text())['settings']
    profile=OT208Profile(**settings);m=load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(209605597,365623791,0x081854FC)
    owner=m.board.dsp_runtime_audio_copy
    assert owner._profile_copy is None
    original=deepcopy((owner._current_writes,owner.total_writes,owner.completed_copies,owner._sources,
        owner._sp,owner._frame,owner._bridge_proof,owner._history))
    initial=dict(owner.registers)
    others=(m.virtual_headset_adc_input,m.virtual_headset,m.voice_analog_bias_request,
        m.headset_route_analog_ff_request,m.virtual_sim_card,m.keypad)
    before=deepcopy(tuple(o.snapshot()for o in others))
    def stop(uc,pc,width,user):
        m.pending=('stop','actual_profile90_before_read_tail');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0818551C,end=0x0818551C)
    try:assert m.run(32,quantum=256)=='actual_profile90_before_read_tail'
    finally:m.uc.hook_del(hook)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(209606229,365624423,0x0818551C)
    assert (owner._current_writes,owner.total_writes,owner.completed_copies,owner._sources,
        owner._sp,owner._frame,owner._bridge_proof,owner._history)==original
    assert tuple(o.snapshot()for o in others)==before
    assert owner._profile_copy['initial_registers']==initial
    saved=tmp_path_factory.mktemp('genuine-index1-coefficients')/'after-profile90.ppst';save_state(m,saved)
    return firmware,profile,m,saved


def test_genuine90_stores_keep_initial_payload_frame_and_single_adc(copied):
    _,_,m,_=copied;owner=m.board.dsp_runtime_audio_copy;p=owner._profile_copy
    assert len(p['stores'])==90 and owner.total_writes==90 and owner.completed_copies==1
    assert [sha256(b).hexdigest()for b in p['sources']]==['c39e879136cc05c8430900082d8aa6282b88835563e831323c87fc85d87a732d']*2
    assert [sha256(b).hexdigest()for b in owner._sources]==[
        '48d169052869db2269a493734eb000f294996ab83f196eac6cfdbcf9c72efba8',
        '94d4dda99ba3d1da8559eae9b698a951b25f28c806290e22563af075e8b69003']
    assert owner.authored_word(0x68107E94)==0x7FFF
    assert len(m.virtual_headset_adc_input._sample_reads)==1
    assert owner.snapshot()['current_total_writes']==180


def test_genuine_profile_full_state_restores_original_and_current_sources(copied):
    firmware,profile,m,path=copied
    clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
    assert clone.board.dsp_runtime_audio_copy._bridge.__self__ is clone.board.dsp_bridge
    assert clone.board.dsp_runtime_audio_copy._profile_copy==m.board.dsp_runtime_audio_copy._profile_copy
    assert clone.board.dsp_runtime_audio_copy.registers==m.board.dsp_runtime_audio_copy.registers


def test_current_profile_values_cannot_drop_their_owned_receipt(copied,monkeypatch,tmp_path):
    _,_,m,_=copied
    with monkeypatch.context()as patch:
        patch.setattr(m.board.dsp_runtime_audio_copy,'_profile_copy',None)
        with pytest.raises(ValueError,match='without its owned'):
            save_state(m,tmp_path/'missing-native-profile.ppst')
