"""Only explicit selection enables the approved single initial playback input."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active():
    return load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_intrinsic_default_is_strict_and_active_approved_selection_is_explicit():
    assert OT208Profile().playback_ack_policy == 'strict'
    assert active().playback_ack_policy == 'virtual-initial-ack'
    standalone = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
                              dsp_policy='boot-peer')
    enabled = replace(standalone, playback_ack_policy='virtual-initial-ack')
    assert enabled.playback_ack_policy == 'virtual-initial-ack'
    assert replace(enabled, playback_ack_policy='strict') == standalone

    with pytest.raises(ValueError, match='virtual-second-stop'):
        replace(active(), playback_ack_policy='strict', wt_stop_policy='strict',
                keytone_start_policy='strict')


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
