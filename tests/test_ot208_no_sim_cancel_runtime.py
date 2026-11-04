"""Native Cancel UI and the separately captured next output boundary."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest


def capture(name):
    value = os.environ.get(name)
    if not value:
        pytest.skip(name + ' external native capture required')
    root = Path(value)
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    return root, proof


def test_native_cancel_uses_released_rsk_and_renders_firmware_confirmation():
    root, proof = capture('OT208_NOSIM_CANCEL_RUN')
    assert proof['result'] == 'cancel_native_frame'
    assert proof['native_keys'] == 26 and proof['frame_count'] == 68
    assert proof['current_matrix']['pressed'] == [] and proof['current_matrix']['edge_count'] == 30
    assert proof['current_matrix']['recent_edges'][-2:] == [
        dict(contact=24, pressed=True, sequence=29), dict(contact=24, pressed=False, sequence=30)]
    events = [e for e in proof['events'] if e['name'] == 'actual_cancel_callback_entry']
    assert len(events) == 1 and events[0]['pc'] == 0x0800E318
    assert events[0]['cpu'] == 212622660
    assert all(c['equal'] for c in proof['fullgraph_comparisons'])
    assert sha256((root/'cancel_native_frame.ppst').read_bytes()).hexdigest() == 'e5918eb7160cb52f9585a0d268472f65a88ce2e41e79b519ee59155d0fe63de8'
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    assert [(e['code'], e['kind'], e['handler']) for e in diagnostic['native_key_events'][-2:]] == [
        (11, 0, 0x080B24B9), (11, 1, 0x080B24E5)]
    assert struct.unpack_from('<2H', (root/'low-ram.bin').read_bytes(), 0x712C6) == (0x272E, 0x272E)
    from PIL import Image
    assert Image.open(root/'last-frame.png').convert('RGB').tobytes() == (root/'last-frame.rgb').read_bytes()


def test_cancel_cleanup_boundary_keeps_all_keys_released_and_does_not_claim_home():
    root, proof = capture('OT208_CANCEL_PRE_PROFILE0_RUN')
    assert proof['result'] == 'native_cancel_profile0_pre_store'
    assert (proof['cpu'], proof['device'], proof['pc']) == (215593299, 610674123, '0x81854fc')
    assert proof['new_contacts'] is False and proof['keys_unchanged'] is True
    assert proof['keypad']['pressed'] == [] and proof['keypad']['edge_count'] == 30
    assert proof['screen'] == [0x272E, 0x272E]
    assert proof['fullgraph']['equal'] and proof['fullgraph']['graph_nodes_a'] == 24477
    assert sha256((root/'pre-profile0-store.ppst').read_bytes()).hexdigest() == '8829e74fa255cd24fe36669d986a2b06b453036e20cf8d729adf2b3d5dc1452c'
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    registers = diagnostic['registers']['registers']
    assert registers[:4] == [0x62490, 0x626AA, 0, 0x68107E94]
    memory = (root/'low-ram.bin').read_bytes()
    assert struct.unpack_from('<3I', memory, registers[13]) == (0, 0, 0)
    assert struct.unpack_from('<I', memory, registers[13] + 0x4C)[0] == 0x081B5437
