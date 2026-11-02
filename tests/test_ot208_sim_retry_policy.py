"""Repeated virtual responses require their own explicit bounded policy."""
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


ACTIVE = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'


def selected():
    return dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure',
        frame_control_policy='virtual-input', sim_policy='virtual-no-atr',
        sim_shutdown_policy='virtual-completion')


def test_intrinsic_defaults_remain_strict_and_active_profile_selects_approved_retry_policy():
    assert OT208Profile().sim_retry_policy == 'strict'
    assert OT208Profile(variant='alnl1-unlocked', ram_size=0xA000).sim_retry_policy == 'strict'
    assert load_profile(ACTIVE).sim_retry_policy == 'virtual-no-response'


@pytest.mark.parametrize('value', [None, True, False, 0, 1.0, [], {}, '',
                                  'virtual-completion', 'VIRTUAL-NO-RESPONSE'])
def test_bad_retry_selectors_do_not_enable_responses(value):
    with pytest.raises(ValueError, match='sim_retry_policy'):
        OT208Profile(**selected(), sim_retry_policy=value)


@pytest.mark.parametrize('parent', ['sim_policy', 'sim_shutdown_policy'])
def test_retry_selection_requires_both_initial_policies(parent):
    values = selected()
    values[parent] = 'strict'
    if parent == 'sim_policy':
        values['sim_shutdown_policy'] = 'strict'
    with pytest.raises(ValueError, match='require'):
        OT208Profile(**values, sim_retry_policy='virtual-no-response')


def test_review_override_is_explicit_and_leaves_active_file_unchanged():
    raw = ACTIVE.read_bytes()
    baseline = load_profile(ACTIVE, overrides=['sim_retry_policy=strict'])
    reviewed = load_profile(ACTIVE, overrides=['sim_retry_policy=virtual-no-response'])
    expected = baseline.snapshot()
    expected['sim_retry_policy'] = 'virtual-no-response'
    assert reviewed.snapshot() == expected
    assert ACTIVE.read_bytes() == raw
    assert load_profile(ACTIVE).sim_retry_policy == 'virtual-no-response'
