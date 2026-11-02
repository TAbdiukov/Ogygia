"""Repeat selection is explicit; construction creates no frame-input credit."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tomllib

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile, load_profile
from ot208 import virtual_frame_marker as marker
from phoneemu.errors import Trap


ACTIVE_PROFILE = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'


def selected_values():
    return dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure',
        frame_control_policy='virtual-input', frame_control_repeat_policy='verified-requests')


def test_intrinsic_and_unlocked_defaults_retain_one_input_scope():
    assert OT208Profile().frame_control_repeat_policy == 'strict'
    assert load_profile().frame_control_repeat_policy == 'strict'
    unlocked = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000)
    assert unlocked.snapshot()['frame_control_repeat_policy'] == 'strict'
    values = selected_values()
    values.pop('frame_control_repeat_policy')
    assert OT208Profile(**values).frame_control_repeat_policy == 'strict'


def test_active_profile_explicitly_selects_approved_repeat_policy():
    raw = ACTIVE_PROFILE.read_bytes()
    parsed = tomllib.loads(raw.decode('utf8'))
    assert parsed['frame_control_repeat_policy'] == 'verified-requests'
    assert load_profile(ACTIVE_PROFILE).frame_control_repeat_policy == 'verified-requests'
    selected = load_profile(ACTIVE_PROFILE,
        overrides=['frame_control_repeat_policy=strict', 'deferred_receive_policy=strict',
                   'receive_job_policy=strict'])
    baseline = load_profile(ACTIVE_PROFILE).snapshot()
    baseline['frame_control_repeat_policy'] = 'strict'
    baseline['deferred_receive_policy'] = 'strict'
    baseline['receive_job_policy'] = 'strict'
    assert selected.snapshot() == baseline
    assert ACTIVE_PROFILE.read_bytes() == raw


@pytest.mark.parametrize('value', ['', 'repeat', 'virtual', 'VERIFIED-REQUESTS',
    None, True, False, 0, 1, 0.0, [], {}, b'strict'])
def test_unknown_repeat_values_and_nonstring_types_are_rejected(value):
    values = selected_values()
    values['frame_control_repeat_policy'] = value
    with pytest.raises(ValueError, match='frame_control_repeat_policy'):
        OT208Profile(**values)


@pytest.mark.parametrize('changes', [dict(frame_control_policy='strict'),
    dict(frame_control_policy='strict', calibration_policy='strict', dsp_policy='strict'),
    dict(frame_control_policy='strict', calibration_policy='strict', dsp_policy='strict', mode='strict'),
    dict(frame_control_policy='strict', calibration_policy='strict', dsp_policy='strict', variant='original')])
def test_repeat_option_requires_existing_explicit_frame_input_chain(changes):
    values = selected_values()
    values.update(changes)
    with pytest.raises(ValueError, match='frame_control_repeat_policy'):
        OT208Profile(**values)


@pytest.mark.parametrize('override', ['frame_control_repeat_policy=true',
    'frame_control_repeat_policy=null', 'frame_control_repeat_policy=0',
    'frame_control_repeat_policy=[]'])
def test_override_type_parsing_cannot_select_repeated_inputs(override):
    with pytest.raises(ValueError, match='frame_control_repeat_policy'):
        load_profile(ACTIVE_PROFILE, overrides=[override])


def test_external_json_keeps_strict_default_and_requires_explicit_override(tmp_path):
    values = selected_values()
    values.pop('frame_control_repeat_policy')
    path = tmp_path / 'frame-repeat-review.json'
    path.write_text(json.dumps(values), encoding='utf8')
    assert load_profile(path).frame_control_repeat_policy == 'strict'
    assert load_profile(path, overrides=[
        'frame_control_repeat_policy=verified-requests']).frame_control_repeat_policy == 'verified-requests'
    assert json.loads(path.read_text()) == values


@pytest.mark.parametrize('selection', [None, 'strict', 'verified-requests'])
def test_machine_constructor_selects_only_requested_reuse_without_issuing_input(selection, monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    overrides = [] if selection is None else ['frame_control_repeat_policy=' + selection]
    if selection == 'strict':
        overrides.append('deferred_receive_policy=strict')
        overrides.append('receive_job_policy=strict')
    profile = replace(load_profile(ACTIVE_PROFILE, overrides=overrides),
        entry=0x08000000, reset_cpsr=0x13, remap=False, boot_power=False,
        boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    configure_calls = []
    configure = marker.VirtualFrameMarkerInput.configure_repeated_requests
    def observed_configure(self, enabled=False):
        configure_calls.append(enabled)
        configure(self, enabled=enabled)
    monkeypatch.setattr(marker.VirtualFrameMarkerInput, 'configure_repeated_requests', observed_configure)
    events = []
    machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
        events.append((category, event, fields)))
    model = machine.virtual_frame_marker
    selected = profile.frame_control_repeat_policy == 'verified-requests'
    assert model is not None and model.enabled
    assert configure_calls == ([False, True] if selected else [False])
    state = model.snapshot()
    assert state['repeated_requests_enabled'] is selected
    assert state['issued_test_inputs'] == state['observed_native_requests'] == 0
    assert state['consumed_observed_requests'] == state['superseded_unconsumed_requests'] == 0
    assert state['pending_request'] is None and not state['pending_request_eligible']
    assert state['accepted_write_barrier'] is None and not state['sequence_pending']
    assert machine.board.sherif.word_known_mask(marker.ADDRESS) == 0
    assert machine.diagnostic('isolated repeat selection')['virtual_frame_marker'] == state
    assert any(event == 'virtual_frame_marker_reuse_policy' for _, event, _ in events) is selected
    # The constructor option is not permission for an unproved first or later
    # consumer. No synthetic task, request, cleanup state or IRQ is installed.
    machine.cpu.branch(marker.READ_PC | 1)
    with pytest.raises(Trap, match='virtual frame marker'):
        machine.board.read_value(marker.ADDRESS, 2)
    assert model.snapshot()['issued_test_inputs'] == 0
    assert model.snapshot()['observed_native_requests'] == 0
