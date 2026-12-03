"""The approved active stop policy leaves intrinsic defaults strict."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active():
    return load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_intrinsic_default_is_strict_and_active_profile_selects_the_approved_policy():
    assert OT208Profile().wt_stop_policy == 'strict'
    assert active().wt_stop_policy == 'virtual-first-stop'


def test_explicit_strict_override_still_disables_the_approved_active_input():
    standalone = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
                              dsp_policy='boot-peer', playback_ack_policy='virtual-initial-ack')
    enabled = replace(standalone, wt_stop_policy='virtual-first-stop')
    assert enabled.wt_stop_policy == 'virtual-first-stop'
    assert replace(enabled, wt_stop_policy='strict') == standalone

    with pytest.raises(ValueError, match='virtual-second-stop'):
        replace(active(), wt_stop_policy='strict', keytone_start_policy='strict')


@pytest.mark.parametrize('value', [None, True, 0, 'virtual', 'automatic', 'complete'])
def test_generic_or_untyped_stop_policy_is_rejected(value):
    with pytest.raises(ValueError, match='wt_stop_policy'):
        replace(active(), wt_stop_policy=value)


@pytest.mark.parametrize('change', [dict(mode='strict'), dict(startup_config=False),
    dict(dsp_policy='strict'), dict(interrupts=False), dict(timers=False),
    dict(playback_ack_policy='strict')])
def test_stop_candidate_requires_native_initial_request_and_interrupt_route(change):
    with pytest.raises(ValueError):
        replace(active(), wt_stop_policy='virtual-first-stop', **change)


def test_original_image_cannot_select_stop_service():
    with pytest.raises(ValueError, match='virtual-first-stop'):
        OT208Profile(wt_stop_policy='virtual-first-stop')
