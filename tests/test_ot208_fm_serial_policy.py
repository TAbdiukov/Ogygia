"""The prepared serial non-acknowledgment input requires explicit selection."""
from pathlib import Path

import pytest

from ot208.profile import OT208Profile, load_profile


ACTIVE = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'


def selected():
    return dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure',
        frame_control_policy='virtual-input')


def test_intrinsic_defaults_are_strict_and_active_profile_selects_approved_input():
    assert OT208Profile().fm_serial_policy == 'strict'
    assert OT208Profile(**selected()).fm_serial_policy == 'strict'
    assert load_profile(ACTIVE).fm_serial_policy == 'virtual-no-ack'


@pytest.mark.parametrize('value', [None, True, False, 0, 1.0, [], {}, '', 'no-ack', 'virtual-ack'])
def test_bad_selector_cannot_admit_a_serial_input(value):
    with pytest.raises(ValueError, match='fm_serial_policy'):
        OT208Profile(**selected(), fm_serial_policy=value)


@pytest.mark.parametrize('parent,value', [('gpio', False), ('startup_config', False),
                                         ('frame_control_policy', 'strict')])
def test_selection_requires_its_explicit_gpio_and_guard_chain(parent, value):
    settings = selected()
    settings[parent] = value
    with pytest.raises(ValueError, match='require'):
        OT208Profile(**settings, fm_serial_policy='virtual-no-ack')


def test_review_override_changes_only_serial_policy_and_does_not_mutate_active_file():
    raw = ACTIVE.read_bytes()
    baseline = load_profile(ACTIVE, overrides=['fm_serial_policy=strict'])
    reviewed = load_profile(ACTIVE, overrides=['fm_serial_policy=virtual-no-ack'])
    expected = baseline.snapshot()
    expected['fm_serial_policy'] = 'virtual-no-ack'
    assert reviewed.snapshot() == expected
    assert ACTIVE.read_bytes() == raw
    assert load_profile(ACTIVE).fm_serial_policy == 'virtual-no-ack'
