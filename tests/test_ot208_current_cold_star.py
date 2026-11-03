"""Current frozen-source reset/NoSIM/Star evidence with complete native states."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def capture():
    directory, firmware = os.environ.get('OT208_CURRENT_COLD_STAR_RUN'), os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not directory or not firmware:
        pytest.skip('external current cold-reset capture and unlocked firmware are required')
    root = Path(directory)
    assert not root.resolve().is_relative_to(ROOT)
    for relative, digest in {
        'standby.ppst': 'c00487f4650fa511a3f4ce16c85fbaef7002940ba4f7d1622955cb34ccbebed7',
        'star/star.ppst': '4f5bc45cddcb7ca3446b81d59b94791ac6522f667fc6da97519e016d6efa5714',
    }.items():
        assert sha256((root/relative).read_bytes()).hexdigest() == digest
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    return root, firmware, OT208Profile(**diagnostic['settings'])


def test_frozen_current_source_really_runs_reset_without_history_or_storage_reuse(capture):
    root, _, _ = capture
    manifest = json.loads((root/'execution-source-manifest.json').read_text())
    assert manifest['starts_from_reset'] and manifest['source_changes'] == []
    assert manifest['class_upgrades'] is manifest['guest_patches'] is manifest['reused_nvram'] is False
    assert manifest['reconstructed_history'] is manifest['desktop_automation'] is False
    assert manifest['result'] == 'headless_native_star_visible' and manifest['error'] is None
    for relative, metadata in manifest['sources'].items():
        assert sha256((ROOT/relative).read_bytes()).hexdigest() == metadata['sha256'], relative


def test_actual_cold_standby_keeps_all_future_credit_unissued(capture):
    root, firmware, profile = capture
    m = load_state(OT208Machine(firmware, profile), root/'standby.ppst')
    assert m.instruction_clock() == 194613970 and m.device_clock() == 221121969
    assert m.cpu.reg(15) == 0x0801C642 and m.display.frame_count == 8
    assert m.diagnostic_memory_read(0x712C6, 4) == bytes.fromhex('e536e536')
    assert m.native_key_event_count == 0 and m.keypad.edge_count == 2 and not m.keypad.pressed
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'] == 1
    assert all(getattr(m, name).snapshot()['issued_notifications'] == 0 for name in (
        'virtual_wt_stop_service', 'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service'))
    assert all(getattr(m, name).snapshot()['issued_test_inputs'] == 0 for name in (
        'virtual_keytone_start', 'virtual_second_keytone_start', 'virtual_keytone_cycle'))
    assert m.keytone_power_output_cycle.snapshot()['phase'] == 'unissued'
    assert m.analog_audio_power_request._keytone_cycle_outputs is None
    proof = json.loads((root/'standby-roundtrip.json').read_text())
    assert proof['equal'] and proof['differences'] == []
    assert proof['graph_nodes_a'] == proof['graph_nodes_b'] == 18069


def test_actual_reset_to_star_keeps_native_pixels_callbacks_and_later_budgets(capture):
    root, firmware, profile = capture
    m = load_state(OT208Machine(firmware, profile), root/'star/star.ppst')
    assert m.instruction_clock() == 196608230 and m.device_clock() == 226715639
    assert m.display.frame_count == 19 and m.native_key_event_count == 2
    assert m.diagnostic_memory_read(0x735C, 4) == b'*\0\0\0'
    assert sha256(m.display.last_frame.raw).hexdigest() == 'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
    assert [(e['code'], e['kind'], e['handler']) for e in m.native_key_events] == [
        (18, 1, 0x08027EC1), (18, 0, 0x08065C6D)]
    assert m.keypad.edge_count == 4 and not m.keypad.pressed
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    assert m.virtual_second_wt_stop_service.snapshot()['issued_notifications'] == 0
    assert m.virtual_keytone_cycle.snapshot()['issued_test_inputs'] == 0
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 2740


def test_current_cold_star_normal_roundtrip_and_native_continuation_are_equal(capture, tmp_path):
    root, firmware, profile = capture
    original = load_state(OT208Machine(firmware, profile), root/'star/star.ppst')
    target = tmp_path/'current-star.ppst'
    save_state(original, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    assert compare(original, restored)['equal']
    assert original.run(1, quantum=256) == restored.run(1, quantum=256) == 'budget_exhausted'
    result = compare(original, restored)
    assert result['equal'], result['differences']
