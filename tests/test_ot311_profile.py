"""OT-311 profile validation rejects unknown keys."""
import pytest

from ot311.profile import load_profile


def test_default_profile_selects_the_device():
    profile = load_profile()
    assert profile.machine == 'alcatel-ot311'
    assert profile.backend == 'TI925T'
    assert profile.reset_cause == 1


def test_unknown_profile_key_is_rejected():
    with pytest.raises(ValueError, match='Unknown OT311 settings'):
        load_profile(overrides=['lcd=on'])
