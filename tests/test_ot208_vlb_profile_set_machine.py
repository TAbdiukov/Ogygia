"""Actual post-profile OR8, with all retained histories and unknown lanes."""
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
def native_profile(tmp_path_factory):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_VLB_PROFILE_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked image and genuine pre-VLB archive required')
    directory = Path(directory)
    path = directory / 'pre-vlb-read.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '0cc3746c3a4bb29171cf3f2393bf9bc61d0d695b15a52894433ffbde4341ff77'
    profile = OT208Profile(**json.loads((directory / 'proof-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (209606236, 365624430, 0x0818552A)
    owner = m.opaque_afe_vlb_set
    assert owner._profile_set is None
    fields = ('_issued', '_step', '_sp', '_last_pc', '_board_store', '_global_store',
              '_initial_r1', '_other_registers')
    original = deepcopy(tuple(getattr(owner, k) for k in fields))
    others = (m.board.dsp_runtime_audio_copy, m.virtual_headset_adc_input, m.virtual_headset,
              m.voice_analog_bias_request, m.headset_route_analog_ff_request, m.virtual_sim_card, m.keypad)
    retained = deepcopy(tuple(o.snapshot() for o in others))

    def stop(uc, pc, width, user):
        m.pending = ('stop', 'native_profile_vlb_return')
        uc.emu_stop()

    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0819CD1E, end=0x0819CD1E)
    try:
        assert m.run(2, quantum=32) == 'native_profile_vlb_return'
    finally:
        m.uc.hook_del(hook)
    assert tuple(getattr(owner, k) for k in fields) == original
    assert tuple(o.snapshot() for o in others) == retained
    saved = tmp_path_factory.mktemp('native-profile-vlb') / 'after-profile-vlb.ppst'
    save_state(m, saved)
    return firmware, profile, m, saved


def test_native_profile_or8_keeps_unknown_bit_and_original_copy(native_profile):
    _, _, m, _ = native_profile
    record = m.opaque_afe_vlb_set._profile_set
    assert record['step'] is None and len(record['instructions']) == 4
    assert record['board_store'] is True and record['global_store'] is True
    assert record['native_store'] == dict(address=0x80400018, width=2, value=8, pc=0x08185530)
    request = m.board.afe.snapshot()['iir_request']
    assert (request['requests'], request['opaque_masked_sets']) == (3, 2)
    assert (request['known_mask'], request['unknown_mask']) == (0xFFF7, 8)
    assert m.board.dsp_runtime_audio_copy.total_writes == 90
    assert len(m.board.dsp_runtime_audio_copy._profile_copy['stores']) == 90
    assert len(m.virtual_headset_adc_input._sample_reads) == 1


def test_native_profile_vlb_complete_graph_and_publisher_alias(native_profile):
    firmware, profile, m, saved = native_profile
    clone = load_state(OT208Machine(firmware, profile), saved)
    assert compare(m, clone)['equal']
    assert clone.opaque_afe_vlb_set._record_profile.__self__ is clone.board.afe
    assert clone.opaque_afe_vlb_set._profile_set == m.opaque_afe_vlb_set._profile_set


def test_native_masked_set_cannot_drop_owned_profile(native_profile, monkeypatch, tmp_path):
    _, _, m, _ = native_profile
    with monkeypatch.context() as patch:
        patch.setattr(m.opaque_afe_vlb_set, '_profile_set', None)
        with pytest.raises(ValueError, match='profile|masked'):
            save_state(m, tmp_path / 'missing-profile-receipt.ppst')


def test_native_profile_without_publisher_stays_diagnostic(native_profile, monkeypatch, tmp_path):
    firmware, profile, _, saved = native_profile
    # A normal restored completed receipt still requires its original publisher binding.
    m = load_state(OT208Machine(firmware, profile), saved)
    with monkeypatch.context() as patch:
        patch.setattr(m.opaque_afe_vlb_set, '_record_profile', None)
        with pytest.raises(ValueError, match='profile|publisher|callback|binding'):
            save_state(m, tmp_path / 'missing-native-publisher.ppst')
