"""Actual post-Cancel OR8 token, dual stores and complete V61 state."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def native_followup(tmp_path_factory):
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');directory=os.environ.get('OT208_CANCEL_PRE_VLB0_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine V60 profile0 pre-OR8 archive required')
    directory=Path(directory);path=directory/'pre-profile0-vlb-read.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='d05472a9f0d3018c9c22a20ff22261da59eb0cf71a4a86c50780ca5ad6869d1c'
    profile=OT208Profile(**json.loads((directory/'pre-vlb-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(215593938,610674762,0x0818552A)
    o=m.opaque_afe_vlb_set;assert o._profile_sets is None
    fields=('_issued','_step','_sp','_last_pc','_board_store','_global_store','_initial_r1','_other_registers','_profile_set')
    old=deepcopy(tuple(getattr(o,k)for k in fields));first=o.snapshot()
    others=(m.board.dsp_runtime_audio_copy,m.virtual_headset_adc_input,m.virtual_headset,
        m.voice_analog_bias_request,m.headset_route_analog_ff_request,m.virtual_sim_card,m.keypad)
    before=deepcopy(tuple(None if r is None else r.snapshot()for r in others))
    def stop(uc,pc,width,user):
        m.pending=('stop','native_cancel_vlb_return');uc.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0819CD1E,end=0x0819CD1E)
    try:assert m.run(2,quantum=32)=='native_cancel_vlb_return'
    finally:m.uc.hook_del(h)
    assert tuple(getattr(o,k)for k in fields)==old
    assert tuple(None if r is None else r.snapshot()for r in others)==before
    for k,v in first.items():assert o.snapshot()[k]==v
    path=tmp_path_factory.mktemp('native-cancel-vlb')/'after-native-followup.ppst';save_state(m,path)
    return firmware,profile,m,path


def test_native_followup_counts_one_store_and_keeps_unknown_bit(native_followup):
    _,_,m,_=native_followup;o=m.opaque_afe_vlb_set;p=o._profile_sets[0]
    assert p['copy_ordinal']==3 and p['copy_receipt_sha256']==m.board.dsp_runtime_audio_copy.snapshot()['current_profile_copy']['receipt_sha256']
    assert p['step']is None and len(p['instructions'])==4 and p['board_store']and p['global_store']
    afe=m.board.afe.snapshot()['iir_request']
    assert(afe['requests'],afe['opaque_masked_sets'],afe['known_mask'],afe['unknown_mask'])==(4,3,0xFFF7,8)


def test_native_followup_full_graph_and_callback_ownership(native_followup):
    firmware,profile,m,path=native_followup;clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal']
    o=clone.opaque_afe_vlb_set
    assert o._current_copies.__self__ is clone.board.dsp_runtime_audio_copy
    assert o._copies.__func__ is type(clone.board.dsp_runtime_audio_copy).retained_profile_snapshot
    assert o._record_followup.__self__ is clone.board.afe


def test_native_followup_cannot_drop_its_owned_request(native_followup,monkeypatch,tmp_path):
    _,_,m,_=native_followup
    with monkeypatch.context()as patch:
        patch.setattr(m.opaque_afe_vlb_set,'_profile_sets',None)
        with pytest.raises(ValueError,match='AFE request prefix|profile|masked'):
            save_state(m,tmp_path/'missing-followup.ppst')


def test_native_spent_copy_token_cannot_supply_a_second_read(native_followup):
    _,_,m,_=native_followup;o=m.opaque_afe_vlb_set;before=deepcopy(o._profile_sets)
    with pytest.raises(Trap,match='same, skipped'):
        o.read_override(0x80400018,2,pc=0x0818552A,sp=before[0]['registers'][13],r2=0x80400018)
    assert o._profile_sets==before
