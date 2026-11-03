"""Third stop is a distinct, explicit finite virtual input capability."""
from dataclasses import replace

import pytest

from ot208.profile import OT208Profile, load_profile


def strict():
    return replace(load_profile('profiles/ot208-unlocked.toml'), third_wt_stop_policy='strict',
                   keytone_cycle_policy='strict')


def test_intrinsic_default_is_strict_and_selection_changes_profile_identity():
    assert OT208Profile().third_wt_stop_policy == 'strict'
    selected = replace(strict(), third_wt_stop_policy='virtual-third-stop')
    assert selected.snapshot()['third_wt_stop_policy'] == 'virtual-third-stop'
    assert replace(selected, third_wt_stop_policy='strict') == strict()


@pytest.mark.parametrize('value', [None, False, True, 0, 1, '', 'virtual',
                                  'virtual-second-stop', [], {}])
def test_untyped_and_generic_third_stop_selections_are_rejected(value):
    with pytest.raises(ValueError, match='third_wt_stop_policy'):
        replace(strict(), third_wt_stop_policy=value)


@pytest.mark.parametrize('change', [dict(second_keytone_start_policy='strict'),
    dict(second_wt_stop_policy='strict'), dict(keytone_start_policy='strict'),
    dict(wt_stop_policy='strict'), dict(playback_ack_policy='strict'),
    dict(variant='original'), dict(mode='strict'), dict(dsp_policy='strict'),
    dict(startup_config=False), dict(timers=False), dict(interrupts=False)])
def test_third_stop_requires_every_real_predecessor_and_timed_irq_profile(change):
    with pytest.raises(ValueError):
        replace(strict(), third_wt_stop_policy='virtual-third-stop', **change)
