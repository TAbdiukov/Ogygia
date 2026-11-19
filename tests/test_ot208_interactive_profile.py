"""Explicit interactive policy retains the historical profile identity."""
from dataclasses import replace

import pytest

from ot208.profile import OT208Profile, load_profile


def test_interactive_profile_selects_fresh_audio_and_explicit_headset_test_input():
    historical = load_profile('profiles/ot208-unlocked.toml')
    interactive = load_profile('profiles/ot208-unlocked-interactive.toml')
    assert historical.audio_cycle_policy == OT208Profile().audio_cycle_policy == 'strict'
    assert interactive == replace(historical, audio_cycle_policy='virtual-request-cycles',
                                  headset_adc_policy='virtual-headset-raw400', voice_audio_off_policy='strict')
    assert interactive.sim_policy == 'virtual-no-atr'


def test_game_idle_requires_explicit_test_sim_and_interactive_cycles():
    profile = load_profile('profiles/ot208-unlocked-interactive.toml')
    with pytest.raises(ValueError, match='local TEST SIM'):
        replace(profile, voice_audio_off_policy='virtual-game-start-idle')
    selected = replace(profile, sim_policy='virtual-card', sim_shutdown_policy='strict',
                       sim_retry_policy='strict', voice_audio_off_policy='virtual-game-start-idle')
    assert selected.voice_audio_off_policy == 'virtual-game-start-idle'
    with pytest.raises(ValueError, match='interactive audio cycle'):
        replace(selected, audio_cycle_policy='strict')
