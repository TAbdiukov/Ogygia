"""Second keytone virtual inputs require explicit, validated predecessor policy."""
from dataclasses import replace
import pytest
from ot208.profile import OT208Profile, load_profile


def active():
    return replace(load_profile('profiles/ot208-unlocked.toml'),
                   second_keytone_start_policy='strict', third_wt_stop_policy='strict', keytone_cycle_policy='strict')


def test_default_second_keytone_inputs_are_strict_and_explicit_selection_is_visible():
    assert OT208Profile().second_keytone_start_policy == 'strict'
    selected = replace(active(), second_keytone_start_policy='virtual-second-keytone-start')
    assert selected.snapshot()['second_keytone_start_policy'] == 'virtual-second-keytone-start'
    assert replace(selected, second_keytone_start_policy='strict') == active()


@pytest.mark.parametrize('value', [None, False, True, 0, 1, '', 'virtual', 'unknown', [], {}])
def test_second_keytone_rejects_unknown_or_mistyped_policy(value):
    with pytest.raises(ValueError, match='second_keytone_start_policy'):
        replace(active(), second_keytone_start_policy=value)


@pytest.mark.parametrize('changes', [
    dict(second_wt_stop_policy='strict'), dict(keytone_start_policy='strict'),
    dict(wt_stop_policy='strict'), dict(playback_ack_policy='strict'),
    dict(timers=False), dict(interrupts=False), dict(startup_config=False),
    dict(mode='strict'), dict(variant='original'), dict(dsp_policy='strict'),
])
def test_second_keytone_cannot_run_without_its_verified_unlocked_predecessors(changes):
    with pytest.raises(ValueError):
        replace(active(), second_keytone_start_policy='virtual-second-keytone-start', **changes)
