"""Native NoSIM Hands-Free selection2 copy, without additional inputs."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def speaker_copy(tmp_path_factory):
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory=os.environ.get('OT208_SPEAKER_PROFILE_COPY_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine native Hands-Free pre-store required')
    directory=Path(directory);path=directory/'pre-speaker-profile2-store.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='d4c6a5e11facc3abbf2b5fe822f394da902eee2986030cf27d5ad809cd4217bc'
    settings=json.loads((directory/'pre-speaker-profile2-store-diagnostic.json').read_text())['settings']
    profile=OT208Profile(**settings);m=load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(209831040,475951121,0x081854FC)
    o=m.board.dsp_runtime_audio_copy;assert o._profile_copy is None
    original=deepcopy((o._current_writes,o.total_writes,o.completed_copies,o._sources,o._sp,o._frame,o._bridge_proof,o._history))
    others=(m.virtual_headset_adc_input,m.virtual_headset,m.voice_analog_bias_request,
            m.headset_route_analog_ff_request,m.virtual_sim_card,m.keypad)
    before=deepcopy(tuple(None if r is None else r.snapshot()for r in others));initial=dict(o.registers)
    def stop(uc,pc,width,user):
        m.pending=('stop','native_speaker_profile90_before_vlb');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0818551C,end=0x0818551C)
    try:assert m.run(32,quantum=256)=='native_speaker_profile90_before_vlb'
    finally:m.uc.hook_del(hook)
    assert (o._current_writes,o.total_writes,o.completed_copies,o._sources,o._sp,o._frame,o._bridge_proof,o._history)==original
    assert tuple(None if r is None else r.snapshot()for r in others)==before
    assert o._profile_copy['initial_registers']==initial
    saved=tmp_path_factory.mktemp('native-speaker-profile2')/'after-speaker-profile90.ppst';save_state(m,saved)
    return firmware,profile,m,saved


def test_native_speaker_profile90_is_owned_separately_from_initial90(speaker_copy):
    _,_,m,_=speaker_copy;o=m.board.dsp_runtime_audio_copy;p=o._profile_copy
    assert len(p['stores'])==90 and p['source_addresses']==(0x62542,0x6275E)
    assert p['frame'][:12]==bytes.fromhex('020000000200000002000000')
    assert o.total_writes==90 and o.completed_copies==1
    assert o.snapshot()['profile_copy']['source_indices']==[2,2]
    assert o.snapshot()['current_total_writes']==180
    assert m.board.afe.snapshot()['iir_request']['opaque_masked_sets']==1
    assert m.opaque_afe_vlb_set._profile_set is None


def test_native_speaker_profile_full_graph_preserves_original_and_current_values(speaker_copy):
    firmware,profile,m,path=speaker_copy;clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
    assert clone.board.dsp_runtime_audio_copy._bridge.__self__ is clone.board.dsp_bridge
    assert clone.board.dsp_runtime_audio_copy._profile_copy==m.board.dsp_runtime_audio_copy._profile_copy
    assert clone.board.dsp_runtime_audio_copy.authored_words()==m.board.dsp_runtime_audio_copy.authored_words()


def test_native_speaker_values_cannot_drop_the_selected_profile_receipt(speaker_copy,monkeypatch,tmp_path):
    _,_,m,_=speaker_copy
    with monkeypatch.context()as patch:
        patch.setattr(m.board.dsp_runtime_audio_copy,'_profile_copy',None)
        with pytest.raises(ValueError,match='without its owned'):
            save_state(m,tmp_path/'missing-speaker-profile.ppst')
