"""External native ``*1`` transition and coherent warm-state continuation.

The final run resumed an already released internal digit contact. It supplies
no new contact, host key, RAM patch, synthetic message or reconstructed token.
Historical source identities are evidence, not a requirement to freeze future
implementation at those exact source files.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.lcd import decode_rgb565
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked
from phoneemu.savestates import load_state, save_state
from scripts.probe_ot208_key_transition import dark_body_pixels
from tests.ot208_state_comparison import compare, fingerprint


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = {
    'diagnostic.json': 'e8b68466b8846a8e720064a40429afc49c8a4765c1a3d6f9dfca161bd20d45c8',
    'execution-source-manifest.json': 'dc01ba85736faea4211ff36bf00b29822e940528914886fb79f7d0e278665526',
    'last-frame.png': '5120d7d8ee4ae9e3e6d0f2024225abc636365866243e347ad71e381f6655e396',
    'last-frame.rgb565': 'e6f19a1e1b4c69730e8483e353c724a1d8f409e73527eb2a1f6dee715306cf8d',
    'low-ram.bin': 'cfa296f76aa8832496d01534da5dd234014d1a3b7fc744b79472ed10678ff72a',
    'sram.bin': '5d2d230093559da169e5401021fe4eedd982c2fcfab18da526b9f524f9dc4a64',
    'star-one.ppst': '18191168fe1d1dea7aa37c24ed89ae6d1b2229c51bf0bd7d7f1d6777f9003973',
    'trace.jsonl': '01806c3b7a2cb56fdea5b12ac191c475c8ffe812539b02bfaf45689f814e30c8',
    'visible-transition.json': 'ba579191fa8ccfd3fbc9ae02b4f1ba1c77b8f1d43b1bb41bba5d1e3979205ddd',
}
RGB_SHA256 = '814362ade4a7e7d9d971a7b40783bfb3ca89abf81c1abbcd7e5f1f49a3cc8b2a'
EVENTS = [(18, 1, 0x08027EC1), (18, 0, 0x08065C6D),
          (1, 0, 0x08031C65), (1, 1, 0x08031C71)]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


@pytest.fixture(scope='module')
def evidence():
    directory = os.environ.get('OT208_NATIVE_STAR_ONE_RUN')
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not directory or not firmware:
        pytest.skip('OT208_NATIVE_STAR_ONE_RUN and external OT208_UNLOCKED_FIRMWARE are required')
    root = Path(directory).resolve()
    assert not root.is_relative_to(ROOT)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    return dict(root=root, firmware=Path(firmware), diagnostic=diagnostic,
                profile=OT208Profile(**diagnostic['settings']), image=image,
                low=(root / 'low-ram.bin').read_bytes(),
                sram=(root / 'sram.bin').read_bytes())


def restore(evidence, archive=None):
    # Use the captured policy selection, independent of later active defaults.
    machine = OT208Machine(evidence['firmware'], evidence['profile'])
    return load_state(machine, archive or evidence['root'] / 'star-one.ppst')


def budgets(machine):
    return dict(initial=machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
                first_stop=machine.virtual_wt_stop_service.snapshot()['issued_notifications'],
                first_tone=machine.virtual_keytone_start.snapshot()['issued_test_inputs'],
                second_stop=machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'],
                second_tone=machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'],
                receive=machine.virtual_receive_job_underflow.snapshot()['issued_test_words'],
                pending=machine.dsp_runtime_request.snapshot()['pending_request_count'],
                matrix_edges=machine.keypad.edge_count, native_keys=machine.native_key_event_count)


@pytest.mark.parametrize('name', ARTIFACTS)
def test_external_artifact_chain_is_exact(evidence, name):
    root = evidence['root']
    recorded = json.loads((root / 'capture-hashes.json').read_text())
    assert recorded == ARTIFACTS
    assert sha256((root / name).read_bytes()).hexdigest() == ARTIFACTS[name]
    assert (root / 'star-one.ppst').stat().st_size == 6719938


def test_capture_records_historical_sources_without_claiming_a_new_physical_key(evidence):
    root = evidence['root']
    manifest = json.loads((root / 'execution-source-manifest.json').read_text())
    assert manifest['result'] == 'native_star_one_visible' and manifest['error'] is None
    assert manifest['source_changes'] == []
    for field in ('guest_patches', 'starts_from_reset', 'reconstructed_history',
                  'desktop_automation', 'injected_new_contacts'):
        assert manifest[field] is False
    seed = Path(manifest['loaded_archive'])
    assert seed.name == 'next-boundary.ppst'
    assert seed.parent.name == 'second-keytone-zero-20261103-175828'
    assert sha256(seed.read_bytes()).hexdigest() == manifest['seed_sha256'] == (
        '90aceb5921b698e543f0f08a956e0ee6cf2dc4ab4b40fcbc9f884df06840e1da')
    # These identities describe that execution, not today's implementation.
    expected = {
        'src/ot208/analog_second_keytone_queued_ff.py': '2eafcd2ef5de1e4e35c5ec0d6cef07cbc5e65fa81a217f1cae2e40b251873ff4',
        'src/ot208/virtual_second_keytone_start.py': '85329f418a4de8c1baad7885043618dc38dd2a079040276ab52de5a8e96323c9',
        'src/ot208/machine.py': '65a999bdaf426f97b48f677daa676c26a521bb95b231cc12a79e8550da259670',
        'src/ot208/state.py': 'b92ed70729e4b1de7b982a82fb6f31b7e506f1caf12184034122ea28391cadc0',
    }
    for relative, identity in expected.items():
        assert manifest['sources'][relative]['sha256'] == identity
        assert manifest['sources'][relative]['bytes'] > 0
    transition = json.loads((root / 'visible-transition.json').read_text())
    assert transition['physical_keyboard_claim'] is False


def test_digit_callbacks_are_native_and_follow_the_released_matrix_history(evidence):
    d, low = evidence['diagnostic'], evidence['low']
    assert d['result'] == 'native_star_one_visible' and d['error'] is None
    assert (d['instruction_admissions'], d['device_clock_ticks']) == (199019062, 365609198)
    assert low[0x735C:0x7362] == bytes.fromhex('2a0031000000')
    assert struct.unpack_from('<HH', low, 0x712C6) == (0x36ED, 0x36ED)
    assert [(e['code'], e['kind'], e['handler']) for e in d['native_key_events']] == EVENTS
    assert [e['instruction'] for e in d['native_key_events'][-2:]] == [198658447, 198747353]
    keypad = d['keypad']
    assert keypad['pressed'] == [] and keypad['matrix'] == [0xFFFF] * 3
    assert keypad['edge_count'] == 6 and keypad['status'] == 0 and d['pending_contact_irq'] is False
    assert keypad['recent_edges'] == [dict(contact=c, pressed=p, sequence=n)
        for n, (c, p) in enumerate(((6, True), (6, False), (7, True), (7, False),
                                    (11, True), (11, False)), 1)]
    rows = [json.loads(line) for line in (evidence['root'] / 'trace.jsonl').read_text().splitlines()]
    keys = [(i, r) for i, r in enumerate(rows) if r.get('event') == 'native_ui_key_callback']
    assert [(r['code'], r['kind'], r['handler']) for _, r in keys] == EVENTS[-2:]
    changed = [(i, r) for i, r in enumerate(rows) if r.get('event') == 'native_frame'
               and r.get('canvas_sha256') == ARTIFACTS['last-frame.rgb565']]
    assert len(changed) == 1 and keys[-1][0] < changed[0][0]
    assert changed[0][1]['frame'] == 30 and changed[0][1]['native_key_event_count'] == 4
    assert not any(r.get('event') in ('host_scancode', 'matrix_contact', 'headless_probe_contact_pressed')
                   for r in rows)


def test_visible_pixels_are_native_ram_rgb565_and_match_the_exported_image(evidence):
    root, d, low = evidence['root'], evidence['diagnostic'], evidence['low']
    raw = (root / 'last-frame.rgb565').read_bytes()
    assert raw == low[0x59CE0:0x61CE0]
    rgb = decode_rgb565(raw, 128, 128)
    assert sha256(rgb).hexdigest() == RGB_SHA256
    with Image.open(root / 'last-frame.png') as exported:
        assert exported.size == (128, 128) and exported.convert('RGB').tobytes() == rgb
    frame = d['display']['last_frame']
    assert d['display']['frame_count'] == d['lcd']['completed_transfers'] == 30
    assert (frame['source_address'], frame['source_stride'], frame['control']) == (0x59CE0, 256, 0)
    assert frame['source_roi'] == dict(x=0, y=0, width=128, height=110)
    assert frame['native_sha256'] == frame['canvas_sha256'] == ARTIFACTS['last-frame.rgb565']
    assert frame['rgb_sha256'] == RGB_SHA256
    actual_dark = dark_body_pixels(rgb, 128, 128)
    assert actual_dark['count'] == 148 and actual_dark['bounding_box'] == [93, 80, 118, 102]
    transition = json.loads((root / 'visible-transition.json').read_text())
    assert transition['baseline_dark']['count'] == 64
    assert transition['visible']['dark_body'] == actual_dark
    assert transition['visible']['text_utf16'] == '2a0031000000'


def test_second_tone_reply_follows_the_real_wait_and_keeps_prior_budgets(evidence):
    d = evidence['diagnostic']
    tone = d['virtual_second_keytone_start']
    assert (tone['issued_idle_inputs'], tone['issued_start_replies'], tone['issued_test_inputs']) == (1, 1, 2)
    assert tone['recorded_native_requests'] == tone['initial_authored_polls'] == 1
    assert tone['invalidating_native_write'] is None
    assert tone['request']['write_ordinal'] == tone['start_reply']['request_write_ordinal'] == 55033
    assert tone['request']['value'] == tone['initial_authored_poll']['value'] == 1
    assert tone['native_sleep_call']['kernel_clock'] == 1868
    assert tone['native_sleep_return']['kernel_clock'] == tone['start_reply']['kernel_clock'] == 1870
    assert tone['start_reply']['value'] == 2 and tone['start_reply']['iteration'] == 1
    zero, ff = (d[k]['captured_request'] for k in
                ('analog_second_keytone_queued_zero', 'analog_second_keytone_queued_ff'))
    for record in (zero, ff):
        assert record['address'] == 0x80500208 and record['width'] == 2 and record['pc'] == 0x080D8EAA
        assert record['proof']['keytone_request_sha256'] == digest(tone['request'])
        assert record['proof']['keytone_sleep_call_sha256'] == digest(tone['native_sleep_call'])
        assert record['proof']['keytone_request_write_ordinal'] == 55033
    assert (zero['value'], ff['value']) == (0, 0xFF)
    assert ff['proof']['zero_request_sha256'] == digest(zero)
    assert ff['proof']['keytone_observed_write_count'] == 55060
    analog = d['analog_audio_power_request']
    assert analog['captured_second_keytone_zero'] == {k: v for k, v in zero.items() if k != 'proof'}
    assert analog['captured_second_keytone_ff'] == {k: v for k, v in ff.items() if k != 'proof'}
    assert analog['authored_configuration_word'] == 0xFF
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert [d[k]['issued_notifications'] for k in
            ('virtual_wt_stop_service', 'virtual_second_wt_stop_service')] == [7, 7]
    assert d['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    assert d['virtual_keytone_start']['issued_test_inputs'] == 2
    assert d['dsp_runtime_request']['pending_request_count'] == 2740
    assert d['virtual_receive_job_underflow']['issued_test_words'] == 8208


def test_normal_loader_restores_the_captured_complete_machine(evidence):
    m, d = restore(evidence), evidence['diagnostic']
    assert {key: m.profile.snapshot()[key] for key in d['settings']} == d['settings']
    additions = set(m.profile.snapshot()) - set(d['settings'])
    assert all(key.endswith('_policy') and m.profile.snapshot()[key] == 'strict' for key in additions)
    assert (m.instruction_clock(), m.device_clock()) == (199019062, 365609198)
    assert m.cpu.snapshot() == d['registers']
    assert m.diagnostic_memory_read(0, 0x100000) == evidence['low']
    assert m.diagnostic_memory_read(0x40000000, 0xA000) == evidence['sram']
    assert m.display.last_frame.raw == (evidence['root'] / 'last-frame.rgb565').read_bytes()
    assert not m.frame_events and not m.keypad.pressed and not m._pending_contact_irq
    assert [(e['code'], e['kind'], e['handler']) for e in m.native_key_events] == EVENTS
    assert budgets(m) == dict(initial=1, first_stop=7, first_tone=2, second_stop=7,
                              second_tone=2, receive=8208, pending=2740, matrix_edges=6, native_keys=4)


def test_complete_roundtrip_and_short_native_continuation_match_without_new_contacts(evidence, tmp_path):
    uninterrupted = restore(evidence)
    before = fingerprint(uninterrupted)
    archive = tmp_path / 'native-star-one-roundtrip.ppst'
    save_state(uninterrupted, archive)
    assert compare(before, uninterrupted)['equal']  # Save is observational.
    resumed = restore(evidence, archive)
    result = compare(uninterrupted, resumed)
    assert result['equal'], result['differences']
    initial_budgets = budgets(uninterrupted)
    initial_clock = uninterrupted.instruction_clock()
    assert uninterrupted.run(1, quantum=256) == resumed.run(1, quantum=256) == 'budget_exhausted'
    assert initial_clock < uninterrupted.instruction_clock() <= initial_clock + 256
    result = compare(uninterrupted, resumed)
    assert result['equal'], result['differences']
    assert budgets(uninterrupted) == budgets(resumed) == initial_budgets
    assert not uninterrupted.keypad.pressed and not resumed.keypad.pressed
