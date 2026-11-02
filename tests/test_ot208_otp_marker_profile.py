"""Intrinsic defaults stay strict; the approved profile selects its marker."""
import json
from pathlib import Path
import tomllib

import pytest

from ot208.profile import OT208Profile, load_profile


ACTIVE_PROFILE = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'


def selected_values():
    return dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
                secro_policy='provided-clear', nvram_policy='virtual',
                nor_identification=True, otp_marker_policy='virtual-unprovisioned')


def test_original_and_unlocked_defaults_keep_the_marker_strict():
    original = OT208Profile()
    assert original.variant == 'original'
    assert original.mode == 'strict'
    assert original.otp_marker_policy == 'strict'
    assert load_profile().otp_marker_policy == 'strict'
    unlocked = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000)
    assert unlocked.otp_marker_policy == 'strict'
    assert unlocked.snapshot()['otp_marker_policy'] == 'strict'


def test_active_profile_explicitly_selects_the_user_approved_marker():
    raw = ACTIVE_PROFILE.read_bytes()
    parsed = tomllib.loads(raw.decode('utf8'))
    assert parsed['otp_marker_policy'] == 'virtual-unprovisioned'
    active = load_profile(ACTIVE_PROFILE)
    assert active.variant == 'alnl1-unlocked'
    assert active.mode == 'ui-first'
    assert active.secro_policy == 'provided-clear'
    assert active.nvram_policy == 'virtual'
    assert active.otp_marker_policy == 'virtual-unprovisioned'
    assert OT208Profile().otp_marker_policy == 'strict'
    assert ACTIVE_PROFILE.read_bytes() == raw


@pytest.mark.parametrize('value', ['', 'unknown', 'erased', 'virtual', 'VIRTUAL-UNPROVISIONED',
                                  None, True, False, 0, 1, 0.0, [], {}, b'strict'])
def test_selector_rejects_unknown_values_and_nonstring_types(value):
    values = selected_values()
    values['otp_marker_policy'] = value
    with pytest.raises(ValueError, match='otp_marker_policy'):
        OT208Profile(**values)


@pytest.mark.parametrize('changes, message', [
    (dict(variant='original', secro_policy='strict', nvram_policy='strict'), 'virtual-unprovisioned'),
    (dict(mode='strict', secro_policy='strict', nvram_policy='strict'), 'virtual-unprovisioned'),
    (dict(nvram_policy='strict'), 'virtual-unprovisioned'),
    (dict(nor_identification=False), 'virtual-unprovisioned'),
    (dict(secro_policy='strict'), 'virtual NVRAM requires'),
    (dict(security_engine=False), 'provided-clear SECRO requires'),
    (dict(security_replay='external-review-only.json'), 'provided-clear SECRO requires'),
])
def test_selection_requires_the_existing_unlocked_virtual_storage_chain(changes, message):
    values = selected_values()
    values.update(changes)
    with pytest.raises(ValueError, match=message):
        OT208Profile(**values)


def test_explicit_selection_is_valid_only_for_the_constructed_profile():
    values = selected_values()
    profile = OT208Profile(**values)
    assert profile.otp_marker_policy == 'virtual-unprovisioned'
    assert profile.snapshot()['otp_marker_policy'] == 'virtual-unprovisioned'
    assert OT208Profile().otp_marker_policy == 'strict'
    assert load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000']).otp_marker_policy == 'strict'
    assert values == selected_values()


def test_review_override_changes_only_the_selected_profile_and_never_the_active_file():
    raw = ACTIVE_PROFILE.read_bytes()
    baseline = load_profile(ACTIVE_PROFILE, overrides=['otp_marker_policy=strict'])
    selected = load_profile(ACTIVE_PROFILE,
        overrides=['otp_marker_policy=strict', 'otp_marker_policy=virtual-unprovisioned'])
    expected = baseline.snapshot()
    expected['otp_marker_policy'] = 'virtual-unprovisioned'
    assert selected.snapshot() == expected
    assert baseline.otp_marker_policy == 'strict'
    assert load_profile(ACTIVE_PROFILE).otp_marker_policy == 'virtual-unprovisioned'
    assert load_profile(ACTIVE_PROFILE, overrides=['otp_marker_policy=strict']).otp_marker_policy == 'strict'
    assert ACTIVE_PROFILE.read_bytes() == raw


@pytest.mark.parametrize('override', ['otp_marker_policy=true', 'otp_marker_policy=null',
                                     'otp_marker_policy=0', 'otp_marker_policy=[]'])
def test_command_line_type_parsing_cannot_enable_the_marker(override):
    with pytest.raises(ValueError, match='otp_marker_policy'):
        load_profile(ACTIVE_PROFILE, overrides=[override])


def test_external_json_profile_requires_explicit_marker_selection(tmp_path):
    values = selected_values()
    values.pop('otp_marker_policy')
    path = tmp_path / 'review.json'
    path.write_text(json.dumps(values), encoding='utf8')
    assert load_profile(path).otp_marker_policy == 'strict'
    selected = load_profile(path, overrides=['otp_marker_policy="virtual-unprovisioned"'])
    assert selected.otp_marker_policy == 'virtual-unprovisioned'
    assert json.loads(path.read_text()) == values
    assert load_profile(path).otp_marker_policy == 'strict'
