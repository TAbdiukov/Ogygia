"""The approved virtual SIM input is explicit; intrinsic defaults stay strict."""
import json
from pathlib import Path
import tomllib

import pytest

from ot208.profile import OT208Profile, load_profile


ACTIVE_PROFILE = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'


def selected_values():
    return dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure',
        frame_control_policy='virtual-input', timers=True, interrupts=True,
        sim_policy='virtual-no-atr')


def test_original_and_unlocked_intrinsic_defaults_keep_virtual_sim_input_off():
    original = OT208Profile()
    assert original.variant == 'original'
    assert original.mode == 'strict'
    assert original.sim_policy == 'strict'
    assert load_profile().sim_policy == 'strict'
    unlocked = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000)
    assert unlocked.sim_policy == 'strict'
    assert unlocked.snapshot()['sim_policy'] == 'strict'


def test_active_profile_explicitly_selects_the_approved_sim_test_policy():
    raw = ACTIVE_PROFILE.read_bytes()
    parsed = tomllib.loads(raw.decode('utf8'))
    assert parsed['sim_policy'] == 'virtual-no-atr'
    active = load_profile(ACTIVE_PROFILE)
    assert active.variant == 'alnl1-unlocked' and active.mode == 'ui-first'
    assert active.frame_control_policy == 'virtual-input'
    assert active.sim_policy == 'virtual-no-atr'
    assert ACTIVE_PROFILE.read_bytes() == raw


@pytest.mark.parametrize('value', ['', 'unknown', 'no-card', 'absent', 'VIRTUAL-NO-ATR',
                                  None, True, False, 0, 1, 0.0, [], {}, b'strict'])
def test_invalid_selectors_and_nonstring_types_cannot_enable_a_virtual_input(value):
    values = selected_values()
    values['sim_policy'] = value
    with pytest.raises(ValueError, match='sim_policy'):
        OT208Profile(**values)


@pytest.mark.parametrize('changes', [
    dict(variant='original', dsp_policy='strict', calibration_policy='strict', frame_control_policy='strict'),
    dict(mode='strict', dsp_policy='strict', calibration_policy='strict', frame_control_policy='strict'),
    dict(frame_control_policy='strict'), dict(timers=False), dict(interrupts=False),
    dict(startup_config=False), dict(dsp_policy='strict'), dict(calibration_policy='strict'),
])
def test_selection_requires_unlocked_ui_virtual_input_timing_irq_and_its_existing_chain(changes):
    values = selected_values()
    values.update(changes)
    with pytest.raises(ValueError, match='requires'):
        OT208Profile(**values)


def test_explicit_valid_selection_does_not_change_intrinsic_defaults():
    values = selected_values()
    selected = OT208Profile(**values)
    assert selected.sim_policy == selected.snapshot()['sim_policy'] == 'virtual-no-atr'
    assert values == selected_values()
    assert OT208Profile().sim_policy == 'strict'
    assert load_profile(ACTIVE_PROFILE).sim_policy == 'virtual-no-atr'


def test_temporary_strict_override_disables_the_sim_dependency_chain_without_changing_active_file():
    raw = ACTIVE_PROFILE.read_bytes()
    baseline = load_profile(ACTIVE_PROFILE)
    selected = load_profile(ACTIVE_PROFILE, overrides=['sim_retry_policy=strict',
        'sim_shutdown_policy=strict', 'sim_policy=strict'])
    expected = baseline.snapshot()
    expected['sim_policy'] = 'strict'
    expected['sim_shutdown_policy'] = 'strict'
    expected['sim_retry_policy'] = 'strict'
    assert selected.snapshot() == expected
    assert baseline.sim_policy == 'virtual-no-atr'
    assert load_profile(ACTIVE_PROFILE).sim_policy == 'virtual-no-atr'
    assert ACTIVE_PROFILE.read_bytes() == raw


@pytest.mark.parametrize('override', ['sim_policy=true', 'sim_policy=null', 'sim_policy=0', 'sim_policy=[]'])
def test_override_parser_preserves_selector_type_checks(override):
    with pytest.raises(ValueError, match='sim_policy'):
        load_profile(ACTIVE_PROFILE, overrides=[override])


def test_external_json_config_stays_strict_until_its_own_explicit_override(tmp_path):
    values = selected_values()
    values.pop('sim_policy')
    path = tmp_path / 'review.json'
    path.write_text(json.dumps(values), encoding='utf8')
    raw = path.read_bytes()
    assert load_profile(path).sim_policy == 'strict'
    selected = load_profile(path, overrides=['sim_policy="virtual-no-atr"'])
    assert selected.sim_policy == 'virtual-no-atr'
    assert path.read_bytes() == raw
    assert load_profile(path).sim_policy == 'strict'
    assert load_profile(ACTIVE_PROFILE).sim_policy == 'virtual-no-atr'
