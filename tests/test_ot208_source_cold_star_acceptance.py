"""Validate complete external reset-to-Star evidence against current source.

This accepts an internal-contact runtime result, not a physical host key.
Regenerate the capture with scripts/probe_ot208_key_transition.py after changes.
"""
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest
from PIL import Image

from ot208.variant import load_unlocked, UNLOCKED_IMAGE_SHA256


REPOSITORY = Path(__file__).resolve().parents[1]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@pytest.fixture(scope='module')
def source_cold_star():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SOURCE_COLD_STAR_CAPTURE')
    if not firmware or not capture:
        pytest.skip('external unlocked firmware and complete final source-cold Star capture are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return dict(root=root, image=load_unlocked(firmware)[0].data,
        manifest=json.loads((root / 'source-manifest.json').read_text()),
        diagnostic=json.loads((root / 'diagnostic.json').read_text()),
        low=(root / 'low-ram.bin').read_bytes())


def test_completed_reset_has_identical_current_source_and_no_guest_or_model_upgrades(source_cold_star):
    f = source_cold_star
    m, d = f['manifest'], f['diagnostic']
    assert hashlib.sha256(f['image']).hexdigest() == m['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    assert m['result'] == d['result'] == 'headless_native_star_visible'
    assert m['error'] is d['error'] is None
    assert m['starts_from_reset'] and not m['class_upgrades'] and not m['guest_patches']
    assert not m['reused_nvram'] and m['sources_changed_during_run'] == []
    assert m['source_consistency'] == 'start/end source hashes identical'
    assert m['settings'] == d['settings']
    for name, record in m['sources'].items():
        path = (REPOSITORY / name).resolve()
        assert path.is_relative_to(REPOSITORY)
        data = path.read_bytes()
        assert len(data) == record['bytes'] and hashlib.sha256(data).hexdigest() == record['sha256'], name
    helper = m['native_helper']
    assert helper and hashlib.sha256(Path(helper['path']).read_bytes()).hexdigest() == helper['sha256']
    hashes = json.loads((f['root'] / 'capture-hashes.json').read_text())
    assert {'source-manifest.json', 'diagnostic.json', 'low-ram.bin',
            'sram.bin', 'last-frame.png', 'last-frame.rgb565',
            'sherif-authored-words.json'} <= hashes.keys()
    for name, expected in hashes.items():
        path = (f['root'] / name).resolve()
        assert path.is_relative_to(f['root'].resolve())
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, name


def test_actual_contact_and_native_dispatch_chain_retains_internal_scope(source_cold_star):
    d = source_cold_star['diagnostic']
    p = d['headless_probe']
    assert p['successful'] and p['contact'] == 7 and p['driver_key'] == 10 and p['mmi_key'] == 18
    assert all(p['press']['guards'].values())
    assert p['press']['instruction_admissions'] < p['release']['instruction_admissions']
    release, stop = p['release'], d['virtual_wt_stop_service']
    assert release['pc'] == 0x080E90D0
    assert release['native_stop_request'] == stop['request']
    assert release['device_clock_ticks'] == stop['request']['commit_device_tick']
    assert d['keypad']['recent_edges'] == [
        dict(contact=6, pressed=True, sequence=1), dict(contact=6, pressed=False, sequence=2),
        dict(contact=7, pressed=True, sequence=3), dict(contact=7, pressed=False, sequence=4)]
    assert d['keypad']['pressed'] == []
    events = d['native_key_events']
    assert [(e['code'], e['kind'], e['handler']) for e in events] == [(18, 1, 0x08027EC1), (18, 0, 0x08065C6D)]
    assert events[0]['instruction'] < events[1]['instruction'] < p['visible_star']['instruction_admissions']
    for e in events:
        assert e['pc'] == 0x0801F1B6 and source_cold_star['image'][e['pc'] - 0x08000000:e['pc'] - 0x08000000 + 2] == b'\xA0\x47'
    assert 'physical host-key acceptance OPEN' in p['classification']
    assert 'editor replay' in p['dispatch_scope']
    assert not p['guest_patches'] and not p['native_callback_invocation']
    assert not p['manual_irq_unmask_or_queue_writes']


def test_visible_frame_is_actual_native_ram_and_differs_from_standby(source_cold_star):
    f = source_cold_star
    root, d, low = f['root'], f['diagnostic'], f['low']
    p, last = d['headless_probe'], d['display']['last_frame']
    visible = p['visible_star']
    raw = (root / 'last-frame.rgb565').read_bytes()
    baseline = (root / 'frames' / f"frame-{p['press']['baseline_frame']:06d}.rgb565").read_bytes()
    assert len(raw) == len(baseline) == 128 * 128 * 2
    assert low[last['source_address']:last['source_address'] + last['source_size']] == raw
    assert hashlib.sha256(raw).hexdigest() == last['native_sha256'] == last['canvas_sha256']
    changed = sum(raw[n:n+2] != baseline[n:n+2] for n in range(0, len(raw), 2))
    assert changed == visible['changed_pixels'] > 0
    rgb = Image.open(root / 'last-frame.png').convert('RGB').tobytes()
    assert hashlib.sha256(rgb).hexdigest() == visible['frame_rgb_sha256'] == last['rgb_sha256']
    points = [(x, y) for y in range(16, 110) for x in range(2, 126)
              if max(rgb[3*(y*128+x):3*(y*128+x)+3]) < 80]
    metrics = visible['dark_editor_body_pixels']
    assert len(points) == metrics['count'] > 0
    assert [min(x for x,y in points), min(y for x,y in points), max(x for x,y in points), max(y for x,y in points)] == metrics['bounding_box']
    assert struct.unpack_from('<2H', low, 0x712C6) == (0x36ED, 0x36ED)
    assert low[0x735C:0x7360] == b'\x2A\0\0\0' and visible['editor_text'] == '*'


def test_finite_approved_inputs_keep_their_native_request_and_wait(source_cold_star):
    d = source_cold_star['diagnostic']
    old, stop, current = d['virtual_initial_playback_ack'], d['virtual_wt_stop_service'], d['virtual_keytone_start']
    assert old['issued_test_inputs'] == old['recorded_native_requests'] == 1
    assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
    assert stop['native_state2_observed']
    assert current['issued_idle_inputs'] == current['issued_start_replies'] == current['recorded_native_requests'] == 1
    assert current['issued_test_inputs'] == 2 and current['invalidating_native_write'] is None
    request, call, returned, reply = (current[k] for k in ('request', 'native_sleep_call', 'native_sleep_return', 'start_reply'))
    assert request['source'] == 'continuously-observed-new-native-store'
    assert request['write_ordinal'] == current['idle_input']['write_baseline'] + 1 == reply['request_write_ordinal']
    assert request['frame_sha256'] == call['frame_sha256'] == returned['frame_sha256']
    assert call['kernel_clock'] + 2 <= returned['kernel_clock'] == reply['kernel_clock']
    assert call['device_tick'] < returned['device_tick'] <= reply['device_tick']
    assert reply['value'] == 2 and reply['iteration'] == 1
    words = json.loads((source_cold_star['root'] / 'sherif-authored-words.json').read_text())
    assert words['0x5800041c'] == 1


def test_pending_ff_commands_have_no_invented_cleanup_or_read_authority(source_cold_star):
    d = source_cold_star['diagnostic']
    a, r = d['analog_audio_power_request'], d['analog_pending_ff_restart_request']
    assert a['mcu_power_requests'] == a['mcu_pending_ff_restart_requests'] == 1
    assert a['captured_request']['value'] == a['captured_pending_ff_restart']['value'] == 0xFF
    assert not any(k in a for k in ('captured_partial_low2_clear', 'captured_second_queued_zero', 'captured_third_queued_ff'))
    assert not d['opaque_analog_audio_power_read']['issued'] and not d['opaque_analog_audio_power_low2_clear']['issued']
    assert d['analog_queued_zero_request']['mcu_zero_requests'] == d['analog_third_queued_ff_request']['mcu_ff_requests'] == 0
    assert r['mcu_restart_ff_requests'] == 1 and r['known_mask'] == 0x1F and r['unknown_mask'] == 0xFFE0
    proof = r['captured_request']['proof']
    keytone = d['virtual_keytone_start']
    assert proof['keytone_request_sha256'] == digest(keytone['request'])
    assert proof['keytone_sleep_call_sha256'] == digest(keytone['native_sleep_call'])
