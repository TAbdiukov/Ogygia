"""Receive test policy stays strict intrinsically and explicit in its profile."""
from dataclasses import replace
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


def active_profile():
    return load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')


def test_receive_test_input_is_intrinsically_strict_and_explicitly_selected():
    assert OT208Profile().receive_policy == 'strict'
    assert active_profile().receive_policy == 'virtual-underflow'


def test_prepared_receive_policy_requires_explicit_selection():
    profile = replace(active_profile(), receive_policy='virtual-underflow')
    assert profile.receive_policy == 'virtual-underflow'


@pytest.mark.parametrize('value', [None, True, 0, 'zero', 'no-signal', 'virtual', 'underflow'])
def test_unknown_or_untyped_receive_policies_are_errors(value):
    with pytest.raises(ValueError, match='receive_policy'):
        replace(active_profile(), receive_policy=value)


@pytest.mark.parametrize('change', [dict(startup_config=False), dict(advanced_startup=False),
    dict(timers=False), dict(frame_control_policy='strict', sim_policy='strict',
        sim_shutdown_policy='strict', sim_retry_policy='strict', fm_serial_policy='strict', adc_policy='strict')])
def test_virtual_receive_input_requires_existing_native_request_context(change):
    with pytest.raises(ValueError):
        replace(active_profile(), receive_policy='virtual-underflow', **change)


def test_locked_profile_cannot_select_the_receive_test_input():
    with pytest.raises(ValueError, match='receive input'):
        OT208Profile(receive_policy='virtual-underflow')
