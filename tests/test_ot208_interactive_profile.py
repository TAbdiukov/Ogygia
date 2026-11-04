"""Explicit interactive policy retains the historical profile identity."""
from dataclasses import replace

from ot208.profile import OT208Profile, load_profile


def test_interactive_profile_selects_fresh_audio_and_explicit_headset_test_input():
    historical = load_profile('profiles/ot208-unlocked.toml')
    interactive = load_profile('profiles/ot208-unlocked-interactive.toml')
    assert historical.audio_cycle_policy == OT208Profile().audio_cycle_policy == 'strict'
    assert interactive == replace(historical, audio_cycle_policy='virtual-request-cycles',
                                  headset_adc_policy='virtual-headset-raw400')
    assert interactive.sim_policy == 'virtual-no-atr'
