"""The prepared playback input remains strict until separately selected."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active():
    return load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_intrinsic_and_checked_in_profiles_leave_the_unapproved_input_disabled():
    assert OT208Profile().playback_ack_policy == 'strict'
    assert active().playback_ack_policy == 'strict'


def test_prepared_input_requires_its_own_explicit_selection():
    assert replace(active(), playback_ack_policy='virtual-initial-ack').playback_ack_policy == 'virtual-initial-ack'


@pytest.mark.parametrize('value', [None, True, 0, 'virtual', 'automatic', 'ready'])
def test_untyped_or_generic_playback_results_are_rejected(value):
    with pytest.raises(ValueError, match='playback_ack_policy'):
        replace(active(), playback_ack_policy=value)


@pytest.mark.parametrize('change', [dict(mode='strict'), dict(startup_config=False), dict(dsp_policy='strict')])
def test_candidate_requires_the_existing_unlocked_native_output_profile(change):
    with pytest.raises(ValueError):
        replace(active(), playback_ack_policy='virtual-initial-ack', **change)


def test_original_image_cannot_select_the_input():
    with pytest.raises(ValueError, match='playback input'):
        OT208Profile(playback_ack_policy='virtual-initial-ack')
