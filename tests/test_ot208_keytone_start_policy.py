"""The approved active keytone policy leaves intrinsic defaults strict."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active():
    return load_profile(Path(__file__).parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_intrinsic_strict_and_approved_active_selection_are_explicit():
    assert OT208Profile().keytone_start_policy == 'strict'
    current = active()
    assert current.keytone_start_policy == 'virtual-first-keytone-start'
    with pytest.raises(ValueError, match='virtual-second-stop'):
        replace(current, keytone_start_policy='strict')

    standalone = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
                              dsp_policy='boot-peer', playback_ack_policy='virtual-initial-ack',
                              wt_stop_policy='virtual-first-stop')
    assert standalone.keytone_start_policy == 'strict'
    enabled = replace(standalone, keytone_start_policy='virtual-first-keytone-start')
    assert enabled.keytone_start_policy == 'virtual-first-keytone-start'
    assert replace(enabled, keytone_start_policy='strict') == standalone


@pytest.mark.parametrize('value', ['', 'virtual', 'virtual-initial-ack', True, None, 0])
def test_unknown_or_ill_typed_selection_is_rejected(value):
    with pytest.raises(ValueError, match='keytone_start_policy'):
        replace(active(), keytone_start_policy=value)


@pytest.mark.parametrize('change', [dict(variant='original'), dict(mode='strict'),
    dict(dsp_policy='strict'), dict(startup_config=False), dict(interrupts=False),
    dict(timers=False), dict(playback_ack_policy='strict'), dict(wt_stop_policy='strict')])
def test_keytone_candidate_requires_all_separate_predecessor_policies(change):
    # Other selected policies can reject an inconsistent predecessor first.
    with pytest.raises(ValueError):
        replace(active(), keytone_start_policy='virtual-first-keytone-start', **change)


def test_default_original_profile_cannot_select_keytone_inputs():
    with pytest.raises(ValueError, match='virtual-first-keytone-start'):
        OT208Profile(keytone_start_policy='virtual-first-keytone-start')
