"""Actual second-stop saved-state replay; never extra DSP or keyboard acceptance."""
import hashlib
import json
import os
from pathlib import Path
import struct
import zipfile

import pytest
from PIL import Image

from ot208.variant import load_unlocked


ROOT = Path(__file__).resolve().parents[1]
STAR_RAW_SHA256 = 'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
COMMITTED_SHA256 = 'eba6203df31b3063f971673a8ccdd4517aad804325eb84c41194b048929a2ad6'


@pytest.fixture(scope='module')
def capture():
    value = os.environ.get('OT208_SECOND_STOP_CAPTURE')
    if not value:
        pytest.skip('OT208_SECOND_STOP_CAPTURE must select the external released-key replay')
    root = Path(value).resolve()
    assert not root.is_relative_to(ROOT)
    def read(name):
        return json.loads((root / name).read_text(encoding='utf8'))
    return dict(root=root, manifest=read('execution-source-manifest.json'),
        diagnostic=read('diagnostic.json'), loaded=read('loaded-inspection.json'),
        released=read('released-inspection.json'), final=read('final-inspection.json'),
        iterations=read('native-wait-iterations.json'), hashes=read('capture-hashes.json'),
        rows=[json.loads(line) for line in (root / 'trace.jsonl').read_text().splitlines()],
        low=(root / 'low-ram.bin').read_bytes())


def test_genuine_seed_and_capture_identity_do_not_claim_a_reset_or_new_hardware_inputs(capture):
    c, manifest = capture, capture['manifest']
    assert manifest['starts_from_reset'] is False
    assert manifest['guest_patches'] is manifest['new_virtual_inputs'] is False
    assert manifest['desktop_or_cursor_automation'] is False and manifest['changes'] == []
    assert manifest['script_sha256_before'] == manifest['script_sha256_after']
    assert 'INTERNAL contact11 release' in manifest['inputs']
    seed = Path(manifest['loaded_genuine_state'])
    assert seed.name == 'committed.ppst' and not seed.resolve().is_relative_to(ROOT)
    assert zipfile.is_zipfile(seed)
    assert hashlib.sha256(seed.read_bytes()).hexdigest() == manifest['seed_sha256'] == COMMITTED_SHA256
    for name, digest in c['hashes'].items():
        assert hashlib.sha256((c['root'] / name).read_bytes()).hexdigest() == digest, name
    assert c['hashes']['diagnostic.json'] == \
        '3fe962948edd3f69ed9e5d128dc3c1f8a20911598aaf75f03fb6f95aa7735a08'


def test_parent_pre_store_and_commit_are_actual_distinct_architectural_boundaries(capture):
    parent = Path(capture['manifest']['loaded_genuine_state']).parent
    pre = json.loads((parent / 'pre-store.json').read_text())
    commit = json.loads((parent / 'committed.json').read_text())
    origin = json.loads((parent / 'execution-source-manifest.json').read_text())
    assert origin['changes'] == [] and origin['guest_patches'] is False
    assert origin['starts_from_reset'] is False
    assert origin['seed_sha256'] == '21e1ce340a0feddf560aad6b36b9f457e18604e8c13f667a6442c64f3254616c'
    assert pre['instructions'] == 198617031 and commit['instructions'] == 198617032
    assert pre['device_clock'] == 361375964 and commit['device_clock'] == 361375965
    assert pre['registers'][15] == 0x080E90CE and commit['registers'][15] == 0x080E90D0
    assert pre['registers'][13] == commit['registers'][13] == 0x27FE4
    assert pre['windows']['0x12748'].startswith('03000164')
    assert commit['windows']['0x12748'].startswith('03010164')
    assert commit['windows']['0x6b578'].startswith('0100000006000000')
    assert bytes.fromhex(commit['windows']['0x6b624'])[24:26] == b'\0\0'
    assert struct.unpack('<4I', bytes.fromhex(commit['windows']['0x45bac'])[:16]) == (0x10, 0, 3, 3)
    assert capture['loaded']['instructions'] == commit['instructions']
    assert capture['loaded']['device_clock'] == commit['device_clock']
    assert capture['loaded']['windows'] == commit['windows']


def test_all_two_hundred_native_wait_iterations_reach_the_original_assertion(capture):
    c, d, waits = capture, capture['diagnostic'], capture['iterations']
    assert len(waits) == c['manifest']['native_sleep_iterations'] == 200
    assert [item['count'] for item in waits] == list(range(200))
    assert all((item['pc'], item['width'], item['limit'], item['object'], item['state']) ==
               (0x0821AE76, 2, 200, 0x12748, '0301') for item in waits)
    assert [item['kernel_clock'] for item in waits] == list(range(1865, 2265, 2))
    assert waits[0]['instructions'] == 198620109 and waits[-1]['instructions'] == 199734140
    assert waits[0]['device_clock'] == 361379042 and waits[-1]['device_clock'] == 424910823
    assert all(a['instructions'] < b['instructions'] and a['device_clock'] < b['device_clock']
               for a, b in zip(waits, waits[1:]))
    registers = d['registers']['registers']
    assert registers[4] == registers[6] == 200 and registers[5] == 0x12748
    assert registers[15] == 0x081D3EAC and registers[14] == 0x0821AE77
    assert registers[:4] == [0, 0x082482D8, 2019, 1]
    assert d['instruction_admissions'] == 199739747 and d['device_clock_ticks'] == 425230834
    assert d['result'] == c['manifest']['result'] == 'exception'
    assert d['error'] == c['manifest']['error'] == \
        'Native firmware assertion at 0x081d3eac; lr=0x0821ae77, arguments=[0, 136610520, 2019, 1]'
    assertions = [row for row in c['rows'] if row['event'] == 'native_firmware_assertion']
    assert len(assertions) == 1 and assertions[0]['passed'] is False
    assert assertions[0]['arguments'] == registers[:4]


def test_actual_unlocked_binary_literal_identifies_jsmf_without_compiling_reference_c(capture):
    path = Path(os.environ.get('OT208_UNLOCKED_FIRMWARE') or capture['manifest']['external_firmware'])
    if not path.exists():
        pytest.skip('the external unlocked package is required for native literal verification')
    image, _ = load_unlocked(path)
    assert image.sha256 == capture['diagnostic']['firmware_sha256']
    literal = struct.unpack_from('<2I', image.data, 0x21AE88)
    assert literal == (2019, 0x082482D8)
    filename = image.data[0x2482D8:].split(b'\0', 1)[0].decode('ascii')
    assert filename == '..\\lc_6223\\l1audio\\jsmf.c'


def test_spent_first_stop_and_keytone_budgets_cannot_complete_the_second_stop(capture):
    c, d = capture, capture['diagnostic']
    for stage in ('loaded', 'released', 'final'):
        stop, tone = c[stage]['first_stop'], c[stage]['keytone']
        assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
        assert stop['recorded_native_stop_requests'] == 1 and len(stop['virtual_inputs']) == 7
        assert [item['ordinal'] for item in stop['virtual_inputs']] == list(range(1, 8))
        assert stop['native_state2_observed'] is True  # Earlier stop only, not this object state3.
        assert stop['next_deadline'] is None
        assert stop['invalidating_stop_write'] == dict(address=0x12749, width=1, value=1, pc=0x080E90CE)
        assert tone['issued_idle_inputs'] == tone['issued_start_replies'] == 1
        assert tone['issued_test_inputs'] == 2 and tone['recorded_native_requests'] == 1
    assert c['loaded']['first_stop'] == c['released']['first_stop'] == c['final']['first_stop']
    for field in ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call',
                  'native_sleep_return', 'start_reply'):
        assert c['loaded']['keytone'][field] == c['final']['keytone'][field]
    assert d['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    assert d['dsp_runtime_request']['pending_request_count'] == 2740
    assert not [row for row in c['rows'] if 'virtual_first_wt_stop' in row['event']
                or row['event'] == 'keytone_start_control_read']
    assert c['low'][0x12748:0x1274A] == b'\x03\x01'


def test_internal_release_stays_queued_and_does_not_relabel_old_star_dispatches(capture):
    c, d, low = capture, capture['diagnostic'], capture['low']
    assert c['loaded']['pressed'] == [11] and c['loaded']['edge_count'] == 5
    assert c['released']['pressed'] == c['final']['pressed'] == []
    assert c['released']['edge_count'] == c['final']['edge_count'] == 6
    assert d['keypad']['pressed'] == [] and d['keypad']['matrix'] == [0xFFFF] * 3
    assert d['keypad']['edge_count'] == 6 and low[0x42E38:0x42E3A] == bytes((3, 4))
    contacts = [row for row in c['rows'] if row['event'] == 'contact']
    assert [(row['contact'], row['pressed'], row['pc']) for row in contacts] == [(11, False, 0x080E90D0)]
    assert not [row for row in c['rows'] if row['event'] in ('host_scancode', 'native_ui_key_callback')]
    assert d['native_key_event_count'] == 2
    assert c['loaded']['native_ui_events'] == c['final']['native_ui_events'] == d['native_key_events']
    assert [(row['code'], row['kind'], row['handler']) for row in d['native_key_events']] == [
        (18, 1, 0x08027EC1), (18, 0, 0x08065C6D)]
    assert max(row['instruction'] for row in d['native_key_events']) < c['loaded']['instructions']
    assert struct.unpack_from('<2H', low, 0x712C6) == (0x36ED, 0x36ED)
    assert low[0x735C:0x7360] == b'*\0\0\0'
    assert c['loaded']['frame_count'] == c['final']['frame_count'] == d['display']['frame_count'] == 27
    frame = d['display']['last_frame']
    raw = (c['root'] / 'last-frame.rgb565').read_bytes()
    assert len(raw) == 32768 and low[frame['source_address']:frame['source_address'] + 32768] == raw
    assert hashlib.sha256(raw).hexdigest() == frame['native_sha256'] == frame['canvas_sha256'] == STAR_RAW_SHA256
    rgb = Image.open(c['root'] / 'last-frame.png').convert('RGB').tobytes()
    assert hashlib.sha256(rgb).hexdigest() == frame['rgb_sha256'] == \
        '1ae677e82fd4eb5d885b095747dead75f05bb421eea145427873b08f0f49c024'
