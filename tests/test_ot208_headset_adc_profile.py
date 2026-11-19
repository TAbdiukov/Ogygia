"""An accessory test input requires explicit selection and a fresh state owner."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from ot208.profile import OT208Profile, load_profile
from ot208.state import HEADSET_ROUTE_POLICY, POLICY, _prior_schemas, configuration


def test_sensor_input_is_strict_in_intrinsic_and_historical_profiles():
    assert OT208Profile().headset_adc_policy == 'strict'
    assert load_profile('profiles/ot208-unlocked.toml').headset_adc_policy == 'strict'
    assert load_profile('profiles/ot208-unlocked-shutdown.toml').headset_adc_policy == 'strict'


@pytest.mark.parametrize('value', [None, True, 400, '', 'raw400', 'virtual-battery'])
def test_unlabelled_or_unknown_sensor_policy_is_rejected(value):
    with pytest.raises(ValueError, match='headset_adc_policy'):
        OT208Profile(headset_adc_policy=value)


@pytest.mark.parametrize('change', [dict(mode='strict'), dict(boot_inputs=False),
                                   dict(interrupts=False), dict(timers=False), dict(adc_policy='strict')])
def test_sensor_input_requires_the_native_accessory_and_timing_board(change):
    profile = load_profile('profiles/ot208-unlocked-interactive.toml')
    with pytest.raises(ValueError):
        replace(profile, headset_adc_policy='virtual-headset-raw400', **change)


@pytest.mark.parametrize('policy', ['strict', 'virtual-headset-raw400'])
def test_v55_identity_is_retained_but_both_new_owners_start_pristine(policy):
    profile = replace(load_profile('profiles/ot208-unlocked-interactive.toml'), headset_adc_policy=policy)
    machine = SimpleNamespace(profile=profile, instruction_meter=object())
    current = configuration(machine)
    old, additions = next((config, omitted) for config, omitted in _prior_schemas(machine)
                          if config['state_policy'] == HEADSET_ROUTE_POLICY)
    expected = dict(current, state_policy=HEADSET_ROUTE_POLICY, profile=dict(current['profile']))
    for field in ('headset_adc_policy', 'voice_audio_off_policy'):
        expected['profile'].pop(field)
    assert old == expected and current['state_policy'] == POLICY
    assert additions == ('voice_dac_route_requests', 'virtual_headset_adc_input',
        'opaque_voice_analog_nonzero_read', 'opaque_voice_dac_shutdown', 'opaque_vapdn_route_update',
        'virtual_voice_audio_off_zero', 'opaque_voice_afe_off_clear')
    assert current['profile']['headset_adc_policy'] == policy
