"""Actual approved second-stop evidence; no hardware, UI or completion inference.

The external run resumes a genuine Star archive, observes another native stop,
uses the separately approved seven notifications, then stops before an unknown
SHERIF read. These tests inspect captures and legitimate archives only. Routing
doubles below are explicitly host-only and never provide live device input.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace
import zipfile

import pytest

from ot208.machine import OT208Board
from ot208.profile import OT208Profile
from ot208_board_helpers import board_machine


@pytest.fixture(scope='module')
def approved_run():
    value = os.environ.get('OT208_SECOND_WT_APPROVED_RUN')
    if not value:
        pytest.skip('external approved second-WT run is required')
    root = Path(value)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    digests = {
        'boundary-diagnostic.json': '42ce7f7f321c7a3a88cd2336b930755f6461467fe1aac62a96ec85dbc3276f4d',
        'diagnostic.json': '089978b0ed90ac26f5a4c72b29ec455dfa5749aa9fc2431b53f2a018775b4287',
        'fresh-commit-observation.json': '83f8b8426e3f035bb5bf1a3c803d16e09239a2236330fc182ab3deeafb8d8d38',
        'next-boundary.ppst': '476f4e2f71a974563402be368a11b52bc2b642fc5bcc902e4fde2e67738e22e5',
        'selected-before-request.ppst': '6f88726c1d9a98897ebf8ef57e57f3ccd3d2af8e8bf416a752b042d46f03b5b0',
    }
    for name, digest in digests.items():
        assert sha256((root / name).read_bytes()).hexdigest() == digest, name
    load = lambda name: json.loads((root / name).read_text(encoding='utf8'))
    return SimpleNamespace(root=root, boundary=load('boundary-diagnostic.json'), diagnostic=load('diagnostic.json'),
        commit=load('fresh-commit-observation.json'), manifest=load('execution-source-manifest.json'),
        low=(root / 'low-ram.bin').read_bytes(),
        rows=[json.loads(line) for line in (root / 'trace.jsonl').read_text().splitlines()])


def test_actual_seven_notifications_have_exactly_42_guarded_halfword_reads(approved_run):
    f = approved_run
    state = f.boundary['virtual_second_wt_stop_service']
    irqs = [row for row in f.rows if row['event'] == 'virtual_second_wt_stop_irq']
    reads = [row for row in f.rows if row['event'] == 'virtual_second_wt_stop_read']
    assert len(irqs) == 7 and all((row['logical_source'], row['hardware_line']) == (31, 31) for row in irqs)
    assert len(reads) == 42
    for event in range(1, 8):
        group = [row for row in reads if row['issued_notifications'] == event]
        assert [row['event_stage'] for row in group] == [1, 2, 3, 5, 6, 7]
        assert all(row['completed_native_tick_events'] == event - 1 for row in group)
    assert state['issued_notifications'] == state['completed_native_tick_events'] == 7
    assert state['event_stage'] == 7 and state['next_deadline'] is None
    assert [(row['ordinal'], row['notification'], row['control']) for row in state['virtual_inputs']] == [
        (ordinal, 19, 2 if ordinal < 7 else 0) for ordinal in range(1, 8)]
    assert all(row['logical_source'] == 31 and row['mailbox'] == 0x58000008 for row in state['virtual_inputs'])
    assert state['captured_native_control3'] == dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)
    words = json.loads((f.root / 'sherif-authored-words.json').read_text())
    assert words['0x5800041c'] == 3  # Actual MCU store; virtual control0 did not overwrite it.


def test_fresh_native_request_and_old_spent_histories_are_preserved(approved_run):
    f = approved_run
    committed = f.commit['state']
    final = f.boundary['virtual_second_wt_stop_service']
    token = committed['request']
    assert committed['recorded_native_stop_requests'] == 1
    assert committed['issued_notifications'] == 0 and committed['virtual_inputs'] == []
    assert token['source'] == 'continuously-observed-second-native-store'
    assert (token['address'], token['width'], token['value'], token['pc'], token['frame_sp']) == (
        0x12749, 1, 1, 0x080E90CE, 0x27FE4)
    assert token['store_device_tick'] == 361379026 and token['commit_device_tick'] == 361379027
    assert f.commit['instructions'] == 198620094 and final['request'] == token
    assert final['invalidating_stop_write'] is None
    assert final['captured_native_stop_clear'] == dict(address=0x12749, width=1, value=0, pc=0x0813D390)
    first, tone = f.boundary['virtual_wt_stop_service'], f.boundary['virtual_keytone_start']
    assert first['issued_notifications'] == first['completed_native_tick_events'] == len(first['virtual_inputs']) == 7
    assert first['native_state2_observed'] is True
    assert first['request']['commit_device_tick'] < token['store_device_tick']
    assert tone['issued_idle_inputs'] == tone['issued_start_replies'] == 1 and tone['issued_test_inputs'] == 2
    assert tone['request']['source'] == 'continuously-observed-new-native-store'
    assert tone['invalidating_native_write'] == final['captured_native_control3']
    assert f.manifest['guest_patches'] is f.manifest['reconstructed_request_history'] is f.manifest['desktop_automation'] is False
    assert f.manifest['selected_policy'] == 'virtual-second-stop' and not f.manifest['changes']
    assert f.manifest['selection_full_roundtrip']['equal'] and not f.manifest['selection_full_roundtrip']['differences']


def test_actual_shutdown_output_keeps_unknown_bits_and_stops_before_state2(approved_run):
    f, d = approved_run, approved_run.boundary
    new = d['virtual_second_wt_stop_service']
    assert new['captured_pending_vbi839'] == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert struct.unpack_from('<4I', f.low, 0x45BAC) == (0, 0, 4, 4)
    assert f.low[0x45BD4:0x45BDC] == bytes.fromhex('f5970d0800000000')
    assert f.low[0x12748:0x1274A] == b'\x05\0' and new['native_state2_observed'] is False
    assert d['registers']['registers'][15] == 0x080D9856 and d['instruction_admissions'] == 198629057
    partial = d['known_mcu_sherif']['partial_words'][str(0x5800037E)]
    assert partial == dict(representative=0, known_mask=3, unknown_mask=0xFFFC)
    # The original opaque owner is complete. It cannot silently issue again.
    assert d['opaque_audio_off_control']['completed'] and d['opaque_audio_off_control']['known_mask'] == 3
    failed = f.diagnostic
    assert failed['registers']['registers'][15] == 0x080D9856
    assert 'consume unknown bits at 0x5800037e; known_mask=0x0003' in failed['error']
    assert failed['virtual_second_wt_stop_service'] == new
    assert failed['keypad']['pressed'] == [] and failed['keypad']['matrix'] == [0xFFFF] * 3
    assert failed['keypad']['edge_count'] == 6 and failed['keypad']['recent_edges'][-2:] == [
        dict(contact=11, pressed=True, sequence=5), dict(contact=11, pressed=False, sequence=6)]
    assert failed['native_key_event_count'] == 2 and failed['display']['frame_count'] == 27
    assert failed['display']['last_frame']['canvas_sha256'] == \
        'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
    assert not [row for row in f.rows if row['event'] in ('native_ui_key_callback', 'native_frame', 'host_scancode')]


def decode_graph_value(manifest, value):
    """Inspect safe JSON scalar containers only; never hydrate model objects."""
    if not isinstance(value, dict) or set(value) != {'ref'}:
        return value
    node = manifest['graph']['nodes'][value['ref']]
    if node['kind'] == 'dict':
        return {decode_graph_value(manifest, key): decode_graph_value(manifest, item) for key, item in node['items']}
    assert node['kind'] in ('list', 'tuple')
    values = [decode_graph_value(manifest, item) for item in node['items']]
    return tuple(values) if node['kind'] == 'tuple' else values


def test_genuine_active_archives_retain_empty_then_spent_separate_owner(approved_run):
    f = approved_run
    manifests = []
    for name in ('selected-before-request.ppst', 'next-boundary.ppst'):
        with zipfile.ZipFile(f.root / name) as archive:
            manifest = json.loads(archive.read('manifest.json'))
        manifests.append(manifest)
        assert manifest['identity']['machine'] == 'alcatel-ot208'
        node = next(node for node in manifest['graph']['nodes']
                    if node.get('cls') == 'ot208.virtual_second_wt_stop_service.VirtualSecondWTStopService')
        assert node['attrs']['enabled'] is True
        if name.startswith('selected'):
            assert node['attrs']['_request'] is None and node['attrs']['_event'] == 0
            assert decode_graph_value(manifest, node['attrs']['_inputs']) == []
        else:
            token = decode_graph_value(manifest, node['attrs']['_request'])
            assert token == f.boundary['virtual_second_wt_stop_service']['request']
            assert node['attrs']['_event'] == node['attrs']['_completed'] == 7
            assert node['attrs']['_native_state2'] is False
            assert len(decode_graph_value(manifest, node['attrs']['_inputs'])) == 7
            root = manifest['graph']['nodes'][manifest['graph']['root']['ref']]
            assert decode_graph_value(manifest, root['attrs']['pending']) == ('stop', 'second_audio_off_read_boundary')
    assert manifests[0]['identity'] == manifests[1]['identity']
    assert f.boundary['settings']['second_wt_stop_policy'] == 'virtual-second-stop'


def test_actual_active_boundary_archive_load_preserves_all_spent_histories(approved_run):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external unlocked firmware is required for a real archive load')
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import load_state
    source = Path(__file__).resolve().parents[1]
    profile = load_profile(source / 'profiles/ot208-unlocked.toml')
    assert profile.second_wt_stop_policy == 'virtual-second-stop'
    fresh = OT208Machine(firmware, profile)
    m = load_state(fresh, approved_run.root / 'next-boundary.ppst')
    assert m.cpu.reg(15) == 0x080D9856 and m.instruction_clock() == 198629057
    # The current display label says approved; the historical snapshot retains
    # its preparation label. Every actual state/provenance field must agree.
    actual = {k: v for k, v in m.virtual_second_wt_stop_service.snapshot().items() if k != 'policy'}
    recorded = {k: v for k, v in approved_run.boundary['virtual_second_wt_stop_service'].items() if k != 'policy'}
    assert actual == recorded
    assert m.virtual_wt_stop_service.snapshot() == approved_run.boundary['virtual_wt_stop_service']
    # Diagnostic JSON represents the retained native register tuples as lists.
    assert json.loads(json.dumps(m.virtual_keytone_start.snapshot())) == approved_run.boundary['virtual_keytone_start']
    assert m.board.sherif.word_known_mask(0x5800037E) == 3
    assert m.opaque_audio_off_control.snapshot() == approved_run.boundary['opaque_audio_off_control']
    assert not m.opaque_second_audio_off_control.snapshot()['issued']
    assert m.keypad.pressed == set() and m.native_key_event_count == 2
    # No read is executed and no saved stop/request history is reconstructed.


@pytest.mark.parametrize('width,pc,claimed', [(2, 0x080D9844, True), (1, 0x080D9844, False),
                                           (4, 0x080D9844, False), (2, 0x080D9846, False)])
def test_claimed_second_shutdown_output_precedes_retired_vbi_provider(width, pc, claimed):
    """Synthetic host-dispatch doubles; no external/native inputs are supplied."""
    calls = []
    class Candidate:
        def preflight_native_control_output(self, *args, **kwargs): return False
        def write_override(self, address, actual_width, value, **context):
            calls.append(('new', address, actual_width, value, context['pc']))
            return (address, actual_width, value, context['pc']) == (0x80320004, 2, 0x839, 0x080D9844)
        def snapshot(self): return {'fixture': 'host routing only'}
    class Retired:
        def write_override(self, *args, **kwargs):
            calls.append(('retired',))
            raise ValueError('retired VBI remains diagnostic')
    host = board_machine(OT208Profile(), registers=lambda n: pc if n == 15 else 0x40005C34)
    host.virtual_second_wt_stop_service = Candidate()
    host.vbi_second_audio_notification = Retired()
    board = OT208Board.__new__(OT208Board)
    board.machine = host
    board.access = lambda *args: None
    if claimed:
        board.write(0x80320004, width, 0x839)
        assert len(calls) == 1 and calls[0][0] == 'new'
    else:
        with pytest.raises(ValueError, match='retired VBI remains diagnostic'):
            board.write(0x80320004, width, 0x839)
        assert calls[-1] == ('retired',)
