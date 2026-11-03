"""Native short-End return to Home, using complete external archives only.

No new contact, host input, hardware reply, diagnostic-memory import or patch.
"""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.lcd import decode_rgb565
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu import savestates
from tests.ot208_state_comparison import compare


ROOT = Path(__file__).resolve().parents[1]
RAW_SHA = 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
RGB_SHA = '723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290'
ARCHIVES = {
    'home-return.ppst': ('b55d8201d4e2673861d946db7e07161f87db08c9454aa16a3e860ab185356cda',
        199735093, 367017886, 0x0801F428, 31, bytes((5, 6))),
    'home-stable.ppst': ('5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af',
        200735093, 435948215, 0x40000F4A, 32, bytes((6, 6))),
}


@pytest.fixture(scope='module')
def evidence():
    directory, firmware = os.environ.get('OT208_HOME_RETURN_RUN'), os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not directory or not firmware:
        pytest.skip('external OT208_HOME_RETURN_RUN and OT208_UNLOCKED_FIRMWARE are required')
    run = Path(directory).resolve()
    assert not run.is_relative_to(ROOT) and not (run/'INVALID-CAPTURE.json').exists()
    hashes = json.loads((run/'capture-hashes.json').read_text())
    for name in (*ARCHIVES, 'home-proof.json', 'continued-validation.json', 'execution-source-manifest.json',
        'home-diagnostic.json', 'diagnostic.json', 'home.rgb565', 'home.png', 'last-frame.png'):
        assert sha256((run/name).read_bytes()).hexdigest() == hashes[name]
    for name, values in ARCHIVES.items(): assert hashes[name] == values[0]
    manifest = json.loads((run/'execution-source-manifest.json').read_text())
    assert manifest['source_changes'] == [] and manifest['error'] is None
    assert manifest['home_accepted'] is True and manifest['result'] == 'budget_exhausted'
    assert all(manifest[k] is False for k in ('guest_patches', 'reconstructed_history', 'desktop_automation', 'new_contacts'))
    profile = load_profile(ROOT/'profiles/ot208-unlocked.toml')
    captured = json.loads((run/'home-diagnostic.json').read_text())['settings']
    assert {key: asdict(profile)[key] for key in captured} == captured
    additions = set(asdict(profile)) - set(captured)
    assert all(key.endswith('_policy') and asdict(profile)[key] == 'strict' for key in additions)
    return dict(run=run, firmware=firmware, profile=profile)


@pytest.fixture(scope='module')
def homes(evidence):
    return {name: savestates.load_state(OT208Machine(evidence['firmware'], evidence['profile']), evidence['run']/name)
        for name in ARCHIVES}


def budgets(machine):
    records = (
        (machine.virtual_initial_playback_ack.snapshot(), 'issued_test_inputs'),
        (machine.virtual_wt_stop_service.snapshot(), 'issued_notifications'),
        (machine.virtual_keytone_start.snapshot(), 'issued_test_inputs'),
        (machine.virtual_second_wt_stop_service.snapshot(), 'issued_notifications'),
        (machine.virtual_second_keytone_start.snapshot(), 'issued_test_inputs'),
        (machine.virtual_third_wt_stop_service.snapshot(), 'issued_notifications'),
        (machine.virtual_keytone_cycle.snapshot(), 'issued_test_inputs'))
    result = tuple(record[field] for record, field in records)
    assert all(type(value) is int for value in result)
    assert result == (1, 7, 2, 7, 2, 7, 2)
    return result


@pytest.mark.parametrize('name', ARCHIVES)
def test_coherent_native_end_callback_and_home_fields_are_actual(homes, name):
    m = homes[name]
    _, cpu, device, pc, frames, ring = ARCHIVES[name]
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15), m.display.frame_count) == (cpu, device, pc, frames)
    assert m.diagnostic_memory_read(0x712C6, 4) == bytes.fromhex('e536e536')
    assert m.diagnostic_memory_read(0x42E38, 2) == ring
    assert type(m.native_key_event_count) is int and m.native_key_event_count == 5
    events = list(m.native_key_events)
    assert [(e['sequence'], e['code'], e['kind']) for e in events] == [(1, 18, 1), (2, 18, 0), (3, 1, 0), (4, 1, 1), (5, 17, 0)]
    assert events[-1] == dict(sequence=5, code=17, kind=0, handler=0x0800DECD,
        pc=0x0801F1B6, instruction=199070417)
    assert m.diagnostic_memory_read(events[-1]['pc'], 2) == b'\xA0\x47'
    assert m.diagnostic_memory_read(0x7346, 2) == b'\xFF\xFF'
    assert m.diagnostic_memory_read(0x72640, 16) == bytes(16)
    assert m.diagnostic_memory_read(0x7143C, 8) == struct.pack('<2I', 0x08027B1D, 0)
    assert m.diagnostic_memory_read(0x42DF0, 6) == b'\xFF'*6
    contacts = m.keypad.snapshot()
    assert contacts['pressed'] == [] and contacts['matrix'] == [65535]*3 and contacts['status'] == 0
    assert contacts['edge_count'] == 8 and not m._pending_contact_irq
    assert [(e['contact'], e['pressed'], e['sequence']) for e in contacts['recent_edges']] == [
        (6, True, 1), (6, False, 2), (7, True, 3), (7, False, 4),
        (11, True, 5), (11, False, 6), (6, True, 7), (6, False, 8)]


@pytest.mark.parametrize('name', ARCHIVES)
def test_native_ram_canvas_rgb_and_exported_png_are_the_same_home_pixels(evidence, homes, name):
    m, run = homes[name], evidence['run']
    frame = m.display.last_frame
    assert (frame.width, frame.height) == (128, 128)
    meta = frame.metadata
    assert (meta['source_address'], meta['source_size'], meta['source_width'], meta['source_height'],
        meta['source_stride'], meta['control'], meta['layer'], meta['coordinate_bias']) == (0x59CE0, 32768, 128, 128, 256, 0, 0, 128)
    assert meta['physical_orientation'] == 'UNKNOWN' and meta['native_key_event_count'] == 5
    raw = m.diagnostic_memory_read(meta['source_address'], meta['source_size'])
    assert raw == frame.raw == (run/'home.rgb565').read_bytes()
    assert sha256(raw).hexdigest() == meta['native_sha256'] == meta['canvas_sha256'] == RAW_SHA
    assert decode_rgb565(raw, 128, 128) == frame.rgb
    assert sha256(frame.rgb).hexdigest() == meta['rgb_sha256'] == RGB_SHA
    for filename in ('home.png', 'last-frame.png'):
        with Image.open(run/filename) as exported:
            assert exported.size == (128, 128) and exported.convert('RGB').tobytes() == frame.rgb
    expected_roi = dict(x=0, y=0, width=128, height=128) if name == 'home-return.ppst' else dict(x=55, y=110, width=18, height=18)
    assert meta['source_roi'] == meta['destination_roi'] == meta['panel_window'] == expected_roi


@pytest.mark.parametrize('name', ARCHIVES)
def test_home_keeps_typed_finite_budgets_real_sleep_return_and_two_cpu_power_outputs(homes, name):
    m = homes[name]
    budgets(m)
    tone, power, analog = (m.virtual_keytone_cycle.snapshot(), m.keytone_power_output_cycle.snapshot(),
        m.analog_audio_power_request.snapshot())
    assert tone['request']['write_ordinal'] == tone['start_reply']['request_write_ordinal'] == 55699
    assert tone['native_sleep_call']['pc'] == 0x08188136 and tone['native_sleep_call']['kernel_clock'] == 1895
    assert tone['native_sleep_return']['pc'] == 0x0818813A and tone['native_sleep_return']['kernel_clock'] == 1897
    assert tone['start_reply']['value'] == 2 and tone['start_reply']['iteration'] == 1 and tone['start_reply']['kernel_clock'] == 1897
    assert tone['native_sleep_call']['device_tick'] < tone['native_sleep_return']['device_tick'] < tone['start_reply']['device_tick']
    assert m.board.sherif.known_words[0x5800041C] == 1
    assert power['phase'] == 'complete' and power['completed'] is True
    assert type(power['zero']['mcu_zero_requests']) is type(power['ff']['mcu_ff_requests']) is int
    assert power['zero']['mcu_zero_requests'] == power['ff']['mcu_ff_requests'] == 1
    zero, ff = (power[k]['captured_request'] for k in ('zero', 'ff'))
    assert (zero['value'], ff['value']) == (0, 0xFF)
    for record in (zero, ff):
        assert (record['address'], record['width'], record['pc']) == (0x80500208, 2, 0x080D8EAA)
        assert record['proof']['keytone_request_write_ordinal'] == 55699
        assert record['proof']['keytone_request_sha256'] == zero['proof']['keytone_request_sha256']
        assert record['proof']['keytone_sleep_call_sha256'] == zero['proof']['keytone_sleep_call_sha256']
    assert (zero['proof']['kernel_clock'], ff['proof']['kernel_clock']) == (1895, 1896)
    assert zero['proof']['device_tick'] < ff['proof']['device_tick'] < tone['native_sleep_return']['device_tick']
    assert type(analog['mcu_keytone_cycle_outputs']) is int and analog['mcu_keytone_cycle_outputs'] == 2
    assert analog['captured_keytone_cycle_outputs'] == [zero, ff]
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert m.native_audio_programming_cycle.snapshot()['completed'] is True
    assert m.afe_pending_audio_start.snapshot()['pending_engine_request'] is True
    assert all(getattr(m, n).snapshot()['pending_notification'] is True for n in
        ('vbi_pending_audio_notification', 'vbi_second_audio_notification', 'vbi_third_audio_notification'))
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 2740


def test_original_capture_retains_one_million_no_input_admissions_and_released_up(evidence, homes):
    run = evidence['run']
    proof = json.loads((run/'home-proof.json').read_text())
    stable = json.loads((run/'continued-validation.json').read_text())
    assert proof['ready']['instructions'] == 199735092 and proof['ready']['pc'] == 0x0801C642
    assert all(value is True for value in proof['ready']['guards'].values())
    assert proof['accepted']['instructions'] == 199735093
    assert stable['extra_admissions'] == 1_000_000 and stable['no_new_contacts'] is stable['home'] is True
    assert stable['result'] == 'budget_exhausted' and stable['ring'] == [6, 6]
    assert homes['home-stable.ppst'].instruction_clock()-homes['home-return.ppst'].instruction_clock() == 1_000_000
    assert list(homes['home-stable.ppst'].native_key_events) == list(homes['home-return.ppst'].native_key_events)
    assert homes['home-stable.ppst'].keypad.snapshot() == homes['home-return.ppst'].keypad.snapshot()


@pytest.mark.parametrize('name', ARCHIVES)
def test_full_normal_archive_roundtrip_and_256_native_instructions_require_no_input(evidence, tmp_path, monkeypatch, name):
    def forbidden(*args, **kwargs): pytest.fail('native Home acceptance must not publish another contact')
    monkeypatch.setattr(OT208Machine, 'set_contact', forbidden)
    m = savestates.load_state(OT208Machine(evidence['firmware'], evidence['profile']), evidence['run']/name)
    original_contacts, original_events = deepcopy(m.keypad.snapshot()), deepcopy(list(m.native_key_events))
    original_budgets = budgets(m)
    target = tmp_path/'native-home-roundtrip.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(evidence['firmware'], m.profile), target)
    assert compare(m, restored)['equal']
    for machine in (m, restored):
        start = machine.instruction_clock()
        # A native timer deadline can end one run quantum before its admission
        # allowance. Resume the residual budget through the normal scheduler.
        for _ in range(256):
            remaining = start+256-machine.instruction_clock()
            if remaining == 0:
                break
            assert remaining > 0
            assert machine.run(1, quantum=remaining) == 'budget_exhausted'
        assert machine.instruction_clock() == start+256
        assert machine.keypad.snapshot() == original_contacts
        assert list(machine.native_key_events) == original_events and budgets(machine) == original_budgets
        assert machine.diagnostic_memory_read(0x712C6, 4) == bytes.fromhex('e536e536')
        assert sha256(machine.display.last_frame.raw).hexdigest() == RAW_SHA
    result = compare(m, restored)
    assert result['equal'], result['differences']
