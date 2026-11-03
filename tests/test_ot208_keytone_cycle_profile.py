"""A finite third tone start requires an explicit compatible policy."""
from dataclasses import replace

import pytest

from ot208.profile import OT208Profile, load_profile


def compatible():
    return replace(load_profile('profiles/ot208-unlocked.toml'), keytone_cycle_policy='strict')


def test_new_input_policy_is_intrinsically_strict_and_changes_configuration_identity():
    assert OT208Profile().keytone_cycle_policy == 'strict'
    selected = replace(compatible(), keytone_cycle_policy='virtual-cycle3-start')
    assert selected.snapshot()['keytone_cycle_policy'] == 'virtual-cycle3-start'
    assert replace(selected, keytone_cycle_policy='strict') == compatible()


@pytest.mark.parametrize('value', [None, False, True, 0, 1, '', 'virtual', [], {}, 'virtual-cycle4-start'])
def test_untyped_or_unbounded_cycle_selection_is_rejected(value):
    with pytest.raises(ValueError, match='keytone_cycle_policy'):
        replace(compatible(), keytone_cycle_policy=value)


@pytest.mark.parametrize('change', [dict(third_wt_stop_policy='strict'),
    dict(second_keytone_start_policy='strict'), dict(second_wt_stop_policy='strict'),
    dict(variant='original'), dict(mode='strict'), dict(dsp_policy='strict'),
    dict(startup_config=False), dict(timers=False), dict(interrupts=False)])
def test_cycle3_selection_requires_the_evidenced_unlocked_predecessors(change):
    with pytest.raises(ValueError):
        replace(compatible(), keytone_cycle_policy='virtual-cycle3-start', **change)
