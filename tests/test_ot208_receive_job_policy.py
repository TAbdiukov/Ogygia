"""An identified-job continuation requires a separately selected input policy."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active():
    return load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_intrinsic_continuation_is_strict_and_active_selection_is_explicit():
    assert OT208Profile().receive_job_policy == 'strict'
    assert active().receive_job_policy == 'virtual-underflow'
    assert replace(active(), receive_job_policy='strict').receive_job_policy == 'strict'


def test_continuation_requires_its_own_explicit_selection():
    assert replace(active(), receive_job_policy='virtual-underflow').receive_job_policy == 'virtual-underflow'


@pytest.mark.parametrize('change', [dict(deferred_receive_policy='strict'),
    dict(receive_policy='strict', deferred_receive_policy='strict'),
    dict(frame_control_repeat_policy='strict', deferred_receive_policy='strict')])
def test_continuation_requires_approved_predecessor_policies(change):
    with pytest.raises(ValueError, match='receive job input'):
        replace(active(), receive_job_policy='virtual-underflow', **change)


@pytest.mark.parametrize('value', [None, True, 0, 'virtual', 'no-signal', 'underflow'])
def test_unknown_or_untyped_job_inputs_are_rejected(value):
    with pytest.raises(ValueError, match='receive_job_policy'):
        replace(active(), receive_job_policy=value)


def test_original_profile_cannot_select_the_continuation():
    with pytest.raises(ValueError, match='receive job input'):
        OT208Profile(receive_job_policy='virtual-underflow')
