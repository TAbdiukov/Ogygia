"""Genuine post-Cancel profile0 stores retain bootstrap and speaker history."""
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
def native_ledger(tmp_path_factory):
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');directory=os.environ.get('OT208_PROFILE_COPY_LEDGER_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked image and genuine post-Cancel pre-store required')
    directory=Path(directory);path=directory/'pre-profile0-store.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='8829e74fa255cd24fe36669d986a2b06b453036e20cf8d729adf2b3d5dc1452c'
    settings=json.loads((directory/'diagnostic.json').read_text())['settings']
    profile=OT208Profile(**settings);m=load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(215593299,610674123,0x081854FC)
    o=m.board.dsp_runtime_audio_copy;assert o._profile_copies is None
    old=deepcopy((o._current_writes,o.total_writes,o.completed_copies,o._sources,o._sp,o._frame,o._bridge_proof,o._history,o._profile_copy))
    original_map=dict(o.registers);historical=o.retained_profile_snapshot()
    afe=m.board.afe.snapshot()['iir_request'];assert (afe['requests'],afe['opaque_masked_sets'])==(3,2)
    vlb=deepcopy(m.opaque_afe_vlb_set._profile_set)
    others=(m.virtual_headset_adc_input,m.virtual_headset,m.voice_analog_bias_request,
            m.headset_route_analog_ff_request,m.virtual_sim_card,m.keypad)
    before=deepcopy(tuple(None if r is None else r.snapshot()for r in others))
    def stop(uc,pc,width,user):
        m.pending=('stop','native_cancel_profile90_before_control');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0818551C,end=0x0818551C)
    try:assert m.run(32,quantum=256)=='native_cancel_profile90_before_control'
    finally:m.uc.hook_del(hook)
    assert (o._current_writes,o.total_writes,o.completed_copies,o._sources,o._sp,o._frame,o._bridge_proof,o._history,o._profile_copy)==old
    assert tuple(None if r is None else r.snapshot()for r in others)==before
    assert o.retained_profile_snapshot()==historical and m.opaque_afe_vlb_set._profile_set==vlb
    assert o._profile_copies[0]['initial_registers']==original_map
    path=tmp_path_factory.mktemp('native-cancel-profile0')/'after-native-profile0.ppst';save_state(m,path)
    return firmware,profile,m,path


def test_native_profile0_is_an_owned_new90_not_a_replayed_bootstrap(native_ledger):
    _,_,m,_=native_ledger;o=m.board.dsp_runtime_audio_copy;r=o._profile_copies[0]
    assert r['ordinal']==3 and len(r['stores'])==90 and r['source_addresses']==(0x6248E,0x626AA)
    assert r['sources']==o._sources  # Actual matching bytes, separately captured frame/stores.
    assert r['frame']!=o._frame and r['frame'][:12]==bytes(12)
    assert o.snapshot()['current_total_writes']==270 and o.total_writes==90 and o.completed_copies==1
    assert o.snapshot()['profile_copy']['native_selection']==2
    assert o.snapshot()['current_profile_copy']['native_selection']==0
    assert m.board.afe.snapshot()['iir_request']['opaque_masked_sets']==2


def test_native_copy_ledger_roundtrip_keeps_all_history_and_retained_vlb_binding(native_ledger):
    firmware,profile,m,path=native_ledger;clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
    o=clone.board.dsp_runtime_audio_copy
    assert clone.opaque_afe_vlb_set._copies.__self__ is o
    assert clone.opaque_afe_vlb_set._copies.__func__ is type(o).retained_profile_snapshot
    assert o._profile_copies==m.board.dsp_runtime_audio_copy._profile_copies
    assert o.authored_words()==m.board.dsp_runtime_audio_copy.authored_words()


def test_native_current_map_cannot_drop_its_new_copy_receipt(native_ledger,monkeypatch,tmp_path):
    _,_,m,_=native_ledger
    with monkeypatch.context()as patch:
        patch.setattr(m.board.dsp_runtime_audio_copy,'_profile_copies',None)
        with pytest.raises(ValueError,match='stale|unobserved|current'):
            save_state(m,tmp_path/'missing-later-copy.ppst')
