"""The approved SIM shutdown test input is explicit; defaults remain strict."""
import json
from pathlib import Path
import tomllib

import pytest

from ot208.profile import OT208Profile, load_profile


ACTIVE = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'


def sim_values():
    return dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure',
        frame_control_policy='virtual-input', timers=True, interrupts=True,
        sim_policy='virtual-no-atr')


def test_shutdown_intrinsic_defaults_stay_strict_for_both_images():
    for p in (OT208Profile(), OT208Profile(variant='alnl1-unlocked', ram_size=0xA000),
              OT208Profile(**sim_values()), load_profile()):
        assert p.sim_shutdown_policy == p.snapshot()['sim_shutdown_policy'] == 'strict'


def test_active_profile_explicitly_selects_the_separately_approved_shutdown_policy():
    raw = ACTIVE.read_bytes()
    assert tomllib.loads(raw.decode('utf8'))['sim_shutdown_policy'] == 'virtual-completion'
    p = load_profile(ACTIVE)
    assert p.sim_policy == 'virtual-no-atr'
    assert p.sim_shutdown_policy == 'virtual-completion'
    assert ACTIVE.read_bytes() == raw


@pytest.mark.parametrize('value', ['', 'unknown', 'virtual-no-atr', 'completion', 'VIRTUAL-COMPLETION',
                                  None, True, False, 0, 1.0, [], {}, b'strict'])
def test_invalid_shutdown_selector_or_type_cannot_enable_an_input(value):
    with pytest.raises(ValueError, match='sim_shutdown_policy'):
        OT208Profile(**sim_values(), sim_shutdown_policy=value)


@pytest.mark.parametrize('values', [dict(), dict(variant='alnl1-unlocked', ram_size=0xA000)])
def test_shutdown_selection_requires_the_separate_virtual_no_atr_policy(values):
    with pytest.raises(ValueError, match='requires.*virtual-no-atr'):
        OT208Profile(**values, sim_shutdown_policy='virtual-completion')


@pytest.mark.parametrize('field', ['timers', 'interrupts'])
def test_shutdown_selection_cannot_bypass_the_parent_sim_clock_and_irq_requirements(field):
    values = sim_values()
    values[field] = False
    with pytest.raises(ValueError, match='requires'):
        OT208Profile(**values, sim_shutdown_policy='virtual-completion')


def test_valid_local_selection_changes_no_default_or_active_file():
    raw = ACTIVE.read_bytes()
    values = sim_values()
    p = OT208Profile(**values, sim_shutdown_policy='virtual-completion')
    assert p.sim_policy == 'virtual-no-atr'
    assert p.snapshot()['sim_shutdown_policy'] == 'virtual-completion'
    assert values == sim_values()
    assert OT208Profile().sim_shutdown_policy == 'strict'
    assert load_profile(ACTIVE).sim_shutdown_policy == 'virtual-completion'
    assert ACTIVE.read_bytes() == raw


def test_temporary_review_override_changes_only_shutdown_selector():
    raw = ACTIVE.read_bytes()
    baseline = load_profile(ACTIVE, overrides=['sim_retry_policy=strict', 'sim_shutdown_policy=strict'])
    selected = load_profile(ACTIVE, overrides=['sim_retry_policy=strict', 'sim_shutdown_policy=strict',
                                             'sim_shutdown_policy=virtual-completion'])
    expected = baseline.snapshot()
    expected['sim_shutdown_policy'] = 'virtual-completion'
    assert selected.snapshot() == expected
    assert load_profile(ACTIVE, overrides=['sim_retry_policy=strict']).snapshot() == selected.snapshot()
    assert ACTIVE.read_bytes() == raw
    restored = load_profile(ACTIVE, overrides=['sim_retry_policy=strict', 'sim_shutdown_policy=virtual-completion',
                                              'sim_shutdown_policy=strict'])
    assert restored.snapshot() == baseline.snapshot()


@pytest.mark.parametrize('override', ['sim_shutdown_policy=true', 'sim_shutdown_policy=null',
                                    'sim_shutdown_policy=0', 'sim_shutdown_policy=[]'])
def test_override_parser_preserves_shutdown_selector_types(override):
    with pytest.raises(ValueError, match='sim_shutdown_policy'):
        load_profile(ACTIVE, overrides=[override])


def test_external_json_requires_its_own_selection_without_mutating_source(tmp_path):
    path = tmp_path / 'shutdown-review.json'
    path.write_text(json.dumps(sim_values()), encoding='utf8')
    raw = path.read_bytes()
    assert load_profile(path).sim_shutdown_policy == 'strict'
    p = load_profile(path, overrides=['sim_shutdown_policy="virtual-completion"'])
    assert p.sim_shutdown_policy == 'virtual-completion'
    assert path.read_bytes() == raw
    assert load_profile(path).sim_shutdown_policy == 'strict'
    assert load_profile(ACTIVE).sim_shutdown_policy == 'virtual-completion'
