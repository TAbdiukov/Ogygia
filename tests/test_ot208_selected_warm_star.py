"""Genuine selected-policy standby to native Star, preserving later budgets."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    value, firmware = os.environ.get('OT208_SELECTED_WARM_STAR_RUN'), os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value or not firmware:
        pytest.skip('external selected-policy warm Star capture and firmware are required')
    root = Path(value)
    archive = root/'star.ppst'
    assert sha256(archive.read_bytes()).hexdigest() == '889afc12db52d0384c40ee5a4b234919db7d9b56219ed89efa7b520774150126'
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    manifest = json.loads((root/'execution-source-manifest.json').read_text())
    return firmware, root, profile, manifest


def test_actual_selected_policy_star_preserves_later_input_budgets_and_native_pixels(actual):
    firmware, root, profile, manifest = actual
    m = load_state(OT208Machine(firmware, profile), root/'star.ppst')
    assert m.instruction_clock() == 196608230 and m.device_clock() == 226715639
    assert m.display.frame_count == 19 and m.native_key_event_count == 2
    assert m.diagnostic_memory_read(0x735C, 4) == b'*\0\0\0'
    assert sha256(m.display.last_frame.raw).hexdigest() == 'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
    assert not m.keypad.pressed and m.keypad.edge_count == 4
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'] == 1
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    assert m.virtual_second_wt_stop_service.snapshot()['issued_notifications'] == 0
    assert m.virtual_second_keytone_start.snapshot()['issued_test_inputs'] == 0
    assert m.virtual_third_wt_stop_service.snapshot()['issued_notifications'] == 0
    assert m.analog_shutdown_output_cycle.snapshot()['nonzero_read']['issued'] is False
    assert manifest['source_changes'] == [] and manifest['result'] == 'headless_native_star_visible'
    assert manifest['guest_patches'] is manifest['reconstructed_history'] is manifest['desktop_automation'] is False


def test_normal_selected_policy_star_roundtrip_keeps_all_guest_fields_and_continuation(actual, tmp_path):
    firmware, root, profile, _ = actual
    first = load_state(OT208Machine(firmware, profile), root/'star.ppst')
    target = tmp_path/'star.ppst'
    save_state(first, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    assert compare(first, restored)['equal']
    assert first.run(1, quantum=256) == restored.run(1, quantum=256) == 'budget_exhausted'
    proof = compare(first, restored)
    assert proof['equal'], proof['differences']
