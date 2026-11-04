"""Genuine speaker profile2 OR8 request and complete-state ownership."""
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
def speaker_vlb(tmp_path_factory):
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');directory=os.environ.get('OT208_SPEAKER_VLB_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine native speaker pre-OR8 archive required')
    directory=Path(directory);path=directory/'pre-speaker-vlb-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='9784be3908ca6e9196354b96210e5cfa1a6045693f73c355fea57bc00d51b95e'
    profile=OT208Profile(**json.loads((directory/'pre-vlb-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(209831679,475951760,0x0818552A)
    o=m.opaque_afe_vlb_set;assert o._profile_set is None
    fields=('_issued','_step','_sp','_last_pc','_board_store','_global_store','_initial_r1','_other_registers')
    original=deepcopy(tuple(getattr(o,k)for k in fields))
    others=(m.board.dsp_runtime_audio_copy,m.virtual_headset_adc_input,m.virtual_headset,
            m.voice_analog_bias_request,m.headset_route_analog_ff_request,m.virtual_sim_card,m.keypad)
    before=deepcopy(tuple(None if r is None else r.snapshot()for r in others))
    def stop(uc,pc,width,user):
        m.pending=('stop','native_speaker_vlb_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0819CD1E,end=0x0819CD1E)
    try:assert m.run(2,quantum=32)=='native_speaker_vlb_return'
    finally:m.uc.hook_del(hook)
    assert tuple(getattr(o,k)for k in fields)==original
    assert tuple(None if r is None else r.snapshot()for r in others)==before
    path=tmp_path_factory.mktemp('native-speaker-vlb')/'after-speaker-vlb.ppst';save_state(m,path)
    return firmware,profile,m,path


def test_native_speaker_vlb_retains_both_coefficients_and_unknown_hardware(speaker_vlb):
    _,_,m,_=speaker_vlb;o=m.opaque_afe_vlb_set;p=o._profile_set
    assert p['copy']['profile_copy']['native_selection']==2 and p['step'] is None
    assert len(p['instructions'])==4 and p['board_store'] is True and p['global_store'] is True
    assert p['frame'][:12]==bytes.fromhex('020000000200000002000000')
    afe=m.board.afe.snapshot()['iir_request']
    assert (afe['requests'],afe['opaque_masked_sets'],afe['known_mask'],afe['unknown_mask'])==(3,2,0xFFF7,8)


def test_native_speaker_vlb_normal_state_and_publisher_binding(speaker_vlb):
    firmware,profile,m,path=speaker_vlb;clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
    assert clone.opaque_afe_vlb_set._record_profile.__self__ is clone.board.afe
    assert clone.opaque_afe_vlb_set._profile_set==m.opaque_afe_vlb_set._profile_set


def test_native_speaker_masked_set_cannot_lose_owned_history(speaker_vlb,monkeypatch,tmp_path):
    _,_,m,_=speaker_vlb
    with monkeypatch.context()as patch:
        patch.setattr(m.opaque_afe_vlb_set,'_profile_set',None)
        with pytest.raises(ValueError,match='profile|masked'):
            save_state(m,tmp_path/'missing-speaker-vlb.ppst')
