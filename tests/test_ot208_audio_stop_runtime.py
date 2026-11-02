"""Read-only checks of complete actual native commanded-stop captures.

No CPU/RAM state is synthesized, replayed or changed. These acceptance records
prove native software progress under the approved virtual policy, not physical
DSP execution, sound or a host-key UI transition.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked


OBJECT, CONTROL, PARTIAL = 0x12748, 0x5800041C, 0x5800037E


@pytest.fixture(scope='module')
def audio_stop():
    path = os.environ.get('OT208_AUDIO_STOP_CHECKPOINT')
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path or not firmware:
        pytest.skip('external unlocked image and complete native state2 checkpoint are required')
    root = Path(path)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    expected_hashes = {
        'diagnostic.json': 'b789e297da4f431090fcf189b77d27577f5586afe5f79094a15e00db27cefa75',
        'low-ram.bin': '910f3626d17df123100db64f1252b67f430285046ae186ea02cc3a430ea30e2d',
        'sram.bin': '6dcd4f651fb982d9b1a86d7beab3e37b2d9384f62f9952be42ee4a518c21c3ec',
        'native-stop-cleanup-observations.json': '52729c4bb10d8fc256ac15f914d576364f229ec254ad4422d738e419575e9932',
        'sherif-authored-words.json': 'e7d0a546ff8e68525a78e80da3adbb79aec0265537b597dfa1b90368c2afc342',
    }
    encoded = {name: (root / name).read_bytes() for name in expected_hashes}
    assert {name: sha256(data).hexdigest() for name, data in encoded.items()} == expected_hashes
    d = json.loads(encoded['diagnostic.json'])
    assert d['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == UNLOCKED_IMAGE_SHA256
    low, sram = encoded['low-ram.bin'], encoded['sram.bin']
    assert len(low) == 0x100000 and len(sram) == 0xA000
    observations = json.loads(encoded['native-stop-cleanup-observations.json'])
    words = {int(address, 16): value for address, value in
             json.loads(encoded['sherif-authored-words.json']).items()}
    return root, d, image, low, sram, observations, words


def test_actual_native_end_handler_authors_state2_with_one_recorded_byte_store(audio_stop):
    _, d, image, low, _, observations, _ = audio_stop
    assert d['result'] == 'native_commanded_audio_stop_state2' and d['error'] is None
    assert d['instruction_admissions'] == 195362037 and d['device_clock_ticks'] == 221871611
    assert d['registers']['registers'][15] == 0x0813D32A
    assert [row['pc'] for row in observations] == [0x081CA3AE, 0x081CA420, 0x0813D328, 0x0813D32A]
    before, after = observations[-2:]
    assert (before['instruction'], after['instruction']) == (195362036, 195362037)
    assert (before['device_tick'], after['device_tick']) == (221871610, 221871611)
    assert before['registers'][4] == OBJECT and before['registers'][6] == 2
    assert before['registers'][14] == 0x081CA423
    assert after['registers'][:-1] == before['registers'][:-1]
    assert after['registers'] == d['registers']['registers']
    # Raw STRB R6,[R4], then the native branch to its epilogue. The recorded
    # pre-object is evidence, not a fabricated pre-RAM snapshot or replay.
    assert image[0x13D328:0x13D32C] == b'\x26\x70\xF8\xE7'
    old, new = bytes.fromhex(before['audio_object']), bytes.fromhex(after['audio_object'])
    assert old[:2] == b'\x05\0' and new[:2] == b'\x02\0'
    assert len(old) == len(new) == 52
    assert [index for index, pair in enumerate(zip(old, new)) if pair[0] != pair[1]] == [0]
    assert low[OBJECT:OBJECT + 52] == new
    assert observations[1]['registers'][0:2] == [OBJECT, 0x0813D2F9]


def test_one_genuine_stop_request_uses_only_the_approved_seven_notification_budget(audio_stop):
    root, d, _, _, _, _, words = audio_stop
    policy = d['virtual_wt_stop_service']
    request = policy['request']
    assert d['settings']['wt_stop_policy'] == 'virtual-first-stop'
    assert policy['recorded_native_stop_requests'] == 1 and policy['invalidating_stop_write'] is None
    assert request['source'] == 'continuously-observed-native-store'
    assert (request['address'], request['width'], request['value'], request['pc'], request['frame_sp']) == (
        OBJECT + 1, 1, 1, 0x080E90CE, 0x27FE4)
    assert (request['store_device_tick'], request['commit_device_tick']) == (221858119, 221858120)
    activation = json.loads((root / 'approved-stop-policy-activation.json').read_text())
    assert activation['native_stop_request'] == request
    assert activation['activated_at_device_tick'] == request['commit_device_tick']
    assert activation['cpu_ram_clocks_and_request_history_unchanged'] is True
    assert policy['issued_notifications'] == policy['completed_native_tick_events'] == policy['event_stage'] == 7
    inputs = policy['virtual_inputs']
    assert len(inputs) == 7 and [row['ordinal'] for row in inputs] == list(range(1, 8))
    assert [row['control'] for row in inputs] == [2] * 6 + [0]
    assert all(row['logical_source'] == 31 and row['mailbox'] == 0x58000008
               and row['notification'] == 19 for row in inputs)
    assert [row['device_tick'] for row in inputs] == sorted({row['device_tick'] for row in inputs})
    assert inputs[0]['device_tick'] == request['commit_device_tick'] + 1
    with (root / 'trace.jsonl').open(encoding='utf8') as stream:
        reads = [json.loads(line) for line in stream if '"virtual_first_wt_stop_read"' in line]
    assert len(reads) == 42
    assert [(row['issued_notifications'], row['event_stage']) for row in reads] == [
        (event, stage) for event in range(1, 8) for stage in (1, 2, 3, 5, 6, 7)]
    assert all(row['request'] == request and row['invalidating_stop_write'] is None for row in reads)
    assert policy['next_deadline'] is None and policy['native_state2_observed'] is True
    control3 = dict(address=CONTROL, width=2, value=3, pc=0x080DCCA8)
    assert policy['captured_native_control3'] == control3 and words[CONTROL] == 3
    initial = d['virtual_initial_playback_ack']
    assert initial['issued_test_inputs'] == 1 and initial['invalidating_native_write'] == control3
    assert initial['request']['source'] == 'observed-native-store'


def test_actual_frame_queue_cleanup_retains_unknown_bits_instead_of_known_zero(audio_stop):
    _, d, _, low, _, observations, words = audio_stop
    policy, opaque = d['virtual_wt_stop_service'], d['opaque_audio_off_control']
    expected_am = struct.pack('<8I', 0, 0, 2, 2, 0x08184AF9, 0x20040, 0x080D97F5, 0)
    assert low[0x45BAC:0x45BCC] == expected_am
    assert all(bytes.fromhex(row['audio_manager']) == expected_am for row in observations)
    assert low[0x45B77:0x45B79] == b'\x01\x01'
    assert policy['captured_pending_vbi839'] == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert policy['captured_native_stop_clear'] == dict(address=OBJECT + 1, width=1, value=0, pc=0x0813D390)
    assert low[0x6B63C:0x6B63E] == b'\x04\x04'
    assert low[0x6B578:0x6B580] == struct.pack('<4H', 0, 0, 6, 0)
    assert struct.unpack_from('<H', low, 0xFC90) == (0,)  # Native WT registration retired.
    assert opaque['issued'] and opaque['completed'] and not opaque['sequence_pending']
    assert opaque['board_store_validated'] and opaque['global_store_observed']
    assert (opaque['known_mask'], opaque['unknown_mask']) == (3, 0xFFFC)
    assert d['known_mcu_sherif']['partial_words'][str(PARTIAL)] == dict(
        representative=0, known_mask=3, unknown_mask=0xFFFC)
    assert PARTIAL not in words


def test_native_software_stop_does_not_claim_physical_completion_or_host_key_acceptance(audio_stop):
    _, d, _, low, _, observations, _ = audio_stop
    assert d['dsp_runtime_request']['request_count'] == d['dsp_runtime_request']['pending_request_count'] == 2740
    assert d['virtual_receive_job_underflow']['issued_test_words'] == 8208
    assert d['virtual_receive_job_underflow']['next_logical_serial'] == 2741
    assert d['afe_pending_audio_start']['pending_engine_request'] is True
    assert d['afe_pending_audio_start']['shared_operation_bus_word'] == 1
    assert d['vbi_pending_audio_notification']['pending_notification'] is True
    assert d['analog_audio_power_request']['pending_analog_power_request'] is True
    assert d['analog_audio_power_request']['authored_configuration_word'] == 0xFF
    assert d['native_key_event_count'] == 0 and all(row['native_key_events'] == 0 for row in observations)
    assert d['keypad']['pressed'] == [7]
    assert d['keypad']['recent_edges'] == [dict(contact=6, pressed=True, sequence=1),
        dict(contact=6, pressed=False, sequence=2), dict(contact=7, pressed=True, sequence=3)]
    assert d['display']['last_frame']['canvas_sha256'] == 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    assert struct.unpack_from('<HH', low, 0x712C6) == (0x36E5, 0x36E5)
