"""Explicit interactive policy retains the historical profile identity."""
from dataclasses import replace

from ot208.profile import OT208Profile, load_profile


def test_interactive_profile_selects_only_fresh_audio_request_policy():
    historical = load_profile('profiles/ot208-unlocked.toml')
    interactive = load_profile('profiles/ot208-unlocked-interactive.toml')
    assert historical.audio_cycle_policy == OT208Profile().audio_cycle_policy == 'strict'
    assert interactive == replace(historical, audio_cycle_policy='virtual-request-cycles')
    assert interactive.sim_policy == 'virtual-no-atr'
