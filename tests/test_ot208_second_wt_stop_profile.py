"""Explicit second-stop selection, separate from first-stop/keytone approvals."""
from dataclasses import replace
import json

import pytest

from ot208.profile import OT208Profile, load_profile


def compatible():
    """Profile validation only; no fake board, firmware or physical input."""
    return OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', playback_ack_policy='virtual-initial-ack',
        wt_stop_policy='virtual-first-stop', keytone_start_policy='virtual-first-keytone-start')


def test_intrinsic_and_existing_compatible_defaults_remain_strict():
    assert OT208Profile().second_wt_stop_policy == 'strict'
    assert compatible().second_wt_stop_policy == 'strict'


def test_explicit_selection_is_in_profile_identity_and_can_be_disabled():
    profile = replace(compatible(), second_wt_stop_policy='virtual-second-stop')
    assert profile.second_wt_stop_policy == 'virtual-second-stop'
    assert profile.snapshot()['second_wt_stop_policy'] == 'virtual-second-stop'
    assert replace(profile, second_wt_stop_policy='strict').second_wt_stop_policy == 'strict'
    assert profile.playback_ack_policy == 'virtual-initial-ack'
    assert profile.wt_stop_policy == 'virtual-first-stop'
    assert profile.keytone_start_policy == 'virtual-first-keytone-start'


@pytest.mark.parametrize('value', [None, True, False, 0, 1, '', 'virtual', 'automatic',
                                  'virtual-first-stop', 'virtual-first-keytone-start'])
def test_generic_or_untyped_second_policy_is_rejected(value):
    with pytest.raises(ValueError, match='second_wt_stop_policy'):
        replace(compatible(), second_wt_stop_policy=value)


@pytest.mark.parametrize('change', [dict(variant='original'), dict(mode='strict'),
    dict(dsp_policy='strict'), dict(startup_config=False), dict(interrupts=False), dict(timers=False),
    dict(playback_ack_policy='strict'), dict(wt_stop_policy='strict'), dict(keytone_start_policy='strict')])
def test_all_actual_predecessor_selections_and_irq_timing_are_required(change):
    with pytest.raises(ValueError):
        replace(compatible(), second_wt_stop_policy='virtual-second-stop', **change)


def test_original_profile_cannot_select_the_second_stop_policy():
    with pytest.raises(ValueError, match='virtual-second-stop'):
        OT208Profile(second_wt_stop_policy='virtual-second-stop')


def test_explicit_json_and_override_selection_roundtrip_without_mutating_file(tmp_path):
    path = tmp_path / 'profile.json'
    original = json.dumps(compatible().snapshot())
    path.write_text(original)
    profile = load_profile(path, ['second_wt_stop_policy=virtual-second-stop'])
    assert profile.second_wt_stop_policy == 'virtual-second-stop'
    assert load_profile(path).second_wt_stop_policy == 'strict'
    assert path.read_text() == original
