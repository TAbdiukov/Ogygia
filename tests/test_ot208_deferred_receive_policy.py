"""The fourth receive triplet remains separately selected and strict by default."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active():
    return load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_intrinsic_deferred_input_is_strict_and_active_selection_is_explicit():
    assert OT208Profile().deferred_receive_policy == 'strict'
    assert active().deferred_receive_policy == 'virtual-underflow'


def test_explicit_deferred_selection_requires_existing_approved_input_chain():
    assert replace(active(), deferred_receive_policy='virtual-underflow').deferred_receive_policy == 'virtual-underflow'
    with pytest.raises(ValueError, match='deferred receive input'):
        replace(active(), deferred_receive_policy='virtual-underflow', receive_policy='strict')
    with pytest.raises(ValueError, match='deferred receive input'):
        replace(active(), deferred_receive_policy='virtual-underflow', frame_control_repeat_policy='strict')


@pytest.mark.parametrize('value', [None, True, 0, 'virtual', 'no-signal', 'underflow'])
def test_deferred_policy_rejects_ambiguous_or_untyped_inputs(value):
    with pytest.raises(ValueError, match='deferred_receive_policy'):
        replace(active(), deferred_receive_policy=value)


def test_original_profile_cannot_select_deferred_test_data():
    with pytest.raises(ValueError, match='deferred receive input'):
        OT208Profile(deferred_receive_policy='virtual-underflow')
