"""Real coherent NoSIM archives and native internal-contact continuation.

No diagnostic/RAM import, guest patch, direct callback, IRQ forcing or physical
keyboard claim. Captures must come from the complete matching source-cold run.
"""
import hashlib
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.savestates import load_state
from scripts.probe_ot208_key_transition import InternalStarProbe, dark_body_pixels
from tests.ot208_state_comparison import compare, fingerprint


ROOT = Path(__file__).resolve().parents[1]
STANDBY_SHA256 = '584d54d85174cfeda080318f31dd63992dbd268759a1ee62bc5b1bc2e32d1300'
STAR_RAW_SHA256 = 'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'


@pytest.fixture(scope='module')
def warm_run():
    directory, firmware = os.environ.get('OT208_WARM_STATE_RUN'), os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not directory or not firmware:
        pytest.skip('OT208_WARM_STATE_RUN and external OT208_UNLOCKED_FIRMWARE are required')
    root = Path(directory).resolve()
    assert not root.is_relative_to(ROOT) and not (root / 'INVALID-CAPTURE.json').exists()
    manifest = json.loads((root / 'execution-source-manifest.json').read_text())
    assert manifest['starts_from_reset'] is True
    assert manifest['class_upgrades'] is manifest['guest_patches'] is manifest['reused_nvram'] is False
    assert manifest['source_consistency'] == 'start/end source hashes identical'
    assert manifest['sources_changed_during_run'] == []
    assert manifest['cli_exit_code'] == 0 and manifest['state_archive_exists'] is True
    for relative, metadata in manifest['sources'].items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == metadata['sha256'], relative
    assert hashlib.sha256((root / 'standby.ppst').read_bytes()).hexdigest() == STANDBY_SHA256
    return dict(root=root, firmware=Path(firmware), manifest=manifest)


def restored(run, relative):
    fresh = OT208Machine(run['firmware'], load_profile(ROOT / 'profiles/ot208-unlocked.toml'))
    return load_state(fresh, run['root'] / relative)


def screens(machine):
    data = machine.diagnostic_memory_read(0x712C6, 4)
    return [int.from_bytes(data[i:i + 2], 'little') for i in (0, 2)]


def test_genuine_nosim_archive_retains_native_positions_and_unspent_future_budgets(warm_run):
    m = restored(warm_run, 'standby.ppst')
    proof = json.loads((warm_run['root'] / 'warm-load-validation.json').read_text())
    live = fingerprint(m)
    assert live['graph_sha256'] and len(live['graph']['nodes']) == 18041
    assert compare(live, fingerprint(m))['fingerprint_a_sha256'] == proof['comparison']['fingerprint_a_sha256']
    assert proof['comparison']['equal'] and proof['comparison']['differences'] == []
    assert m.instruction_clock() == 194613970 and m.device_clock() == 221121969
    assert m.cpu.reg(15) == 0x0801C642 and screens(m) == [0x36E5, 0x36E5]
    assert m.display.frame_count == 8 and not m.frame_events
    assert m.native_key_event_count == 0 and not m.keypad.pressed
    assert list(m.keypad.recent_edges) == [dict(contact=6, pressed=True, sequence=1),
                                          dict(contact=6, pressed=False, sequence=2)]
    assert m.keypad.edge_count == 2 and not m._pending_contact_irq
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'] == 1
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 0
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 0
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 8208
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 2740
    assert m.opaque_dsp_word.snapshot()['issued'] and m.opaque_dsp_word.unknown_byte_mask == 3


def assert_native_star(machine):
    assert machine.instruction_clock() == 196608230 and machine.device_clock() == 226715639
    assert machine.display.frame_count == 19 and screens(machine) == [0x36ED, 0x36ED]
    assert machine.diagnostic_memory_read(0x735C, 4) == b'*\0\0\0'
    frame = machine.display.last_frame
    assert hashlib.sha256(frame.raw).hexdigest() == STAR_RAW_SHA256
    assert dark_body_pixels(frame.rgb, frame.width, frame.height) == dict(count=64,
        bounding_box=[110, 88, 121, 99], region='2 <= x < width-2; 16 <= y < 110; all RGB channels < 80')
    assert machine.native_key_event_count == 2
    assert [(item['code'], item['kind'], item['handler']) for item in machine.native_key_events] == [
        (18, 1, 0x08027EC1), (18, 0, 0x08065C6D)]  # Second dispatch is native editor replay.
    assert machine.keypad.edge_count == 4 and not machine.keypad.pressed
    assert machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'] == 1
    wt = machine.virtual_wt_stop_service.snapshot()
    assert wt['issued_notifications'] == 7 and len(wt['virtual_inputs']) == 7
    assert wt['native_state2_observed'] is True
    start = machine.virtual_keytone_start.snapshot()
    assert start['issued_idle_inputs'] == start['issued_start_replies'] == 1
    assert start['native_sleep_call']['kernel_clock'] == 995
    assert start['native_sleep_return']['kernel_clock'] == 997
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 2740


def test_actual_uninterrupted_and_restored_star_archives_have_all_guest_fields_and_aliases_equal(warm_run):
    original = restored(warm_run, 'uninterrupted-star/star.ppst')
    resumed = restored(warm_run, 'restored-star/star.ppst')
    assert_native_star(original)
    assert_native_star(resumed)
    result = compare(original, resumed)
    proof = json.loads((warm_run['root'] / 'native-star-continuation-validation.json').read_text())
    assert result['equal'] and result['differences'] == []
    assert result['graph_nodes_a'] == result['graph_nodes_b'] == 18232
    assert result['fingerprint_a_sha256'] == proof['fingerprint_a_sha256']


def test_warm_nosim_native_internal_contact_repeats_uninterrupted_visible_star(warm_run, tmp_path):
    m = restored(warm_run, 'standby.ppst')
    output = tmp_path / 'native-internal-star'
    (output / 'frames').mkdir(parents=True)
    probe = InternalStarProbe(m, output)
    for admission in range(1000):
        result = m.run(1, quantum=100000)
        probe.save_frames()
        if result == 'headless_native_star_visible': break
        assert result in ('budget_exhausted', 'headless_probe_contact_pressed')
    else:
        pytest.fail('warm native internal-contact probe did not reach a visible Star')
    assert admission + 1 == 159
    assert probe.snapshot()['successful'] and probe.snapshot()['classification'].startswith('INTERNAL HEADLESS')
    assert probe.press['instruction_admissions'] == 194613970
    assert probe.release['pc'] == 0x080E90D0
    assert probe.release['native_stop_request']['store_device_tick'] == 221858119
    assert probe.visible_star['changed_pixels'] == 1632
    assert_native_star(m)
    golden = restored(warm_run, 'uninterrupted-star/star.ppst')
    result = compare(m, golden)
    assert result['equal'], result
