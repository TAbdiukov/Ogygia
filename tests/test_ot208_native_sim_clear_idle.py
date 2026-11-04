"""Released native Clear returns SIM-present editor to Idle; no new contact."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


HOME_RGB = frozenset((
    '91b11c6b488ecd3d9810782cc6f0a87af6459961f1167924db52932e53db5d6d',
    '6ae403673aee7e5761c7f4a8987fa4d2a721b02bfaf0f2ee38f6a133cf7f8eb8',
    'ee2a9511437e2b085742f0b7e0405ece33f8229a67bae4883b1460a9e1b3440c',
    'e4040aa257662ce21ec4ac6621e27f197813c0147ab05ef172728fb0d2f74158'))


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_SIM_CLEAR_IDLE_RUN')
    reply = os.environ.get('OT208_SIM_SECOND_REPLY_RUN')
    if not firmware or not value or not reply:
        pytest.skip('external image and genuine postreply/Clear-to-Idle captures required')
    root, start = Path(value), Path(reply)
    assert sha256((root/'bounded_normal.ppst').read_bytes()).hexdigest() == 'c96ac22745da5959352610cadcd537688a3c7aff03ed7c327c6903bb0bdf155e'
    assert sha256((start/'after_start_reply.ppst').read_bytes()).hexdigest() == 'c23a56e71fcad2fef16a18f3426c550170f86d5c5c43219cff0d089ab3f6fa2e'
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    return firmware, root, start


def test_actual_captured_pixels_key_edges_and_native_idle_are_consistent(evidence):
    firmware, root, start = evidence
    from PIL import Image
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    low = (root/'low-ram.bin').read_bytes()
    assert struct.unpack_from('<2H', low, 0x712C6) == (0x2AF9, 0x2AF9)
    assert low[0x42E38:0x42E3A] == bytes.fromhex('0404') and low[0x735C:0x735E] == bytes(2)
    frame = diagnostic['display']['last_frame']
    assert frame['frame'] == 73 and frame['native_key_event_count'] == 4
    assert sha256(low[0x59CE0:0x59CE0+32768]).hexdigest() == frame['native_sha256'] == '01c009a3b7e02ffaad772415e3a40564301ae3232d177cc27ca259041a82ff46'
    assert sha256(Image.open(root/'last-frame.png').convert('RGB').tobytes()).hexdigest() == frame['rgb_sha256'] == 'e4040aa257662ce21ec4ac6621e27f197813c0147ab05ef172728fb0d2f74158'
    assert diagnostic['keypad']['pressed'] == [] and diagnostic['keypad']['edge_count'] == 6
    assert diagnostic['virtual_sim_card']['t0_commands'] == diagnostic['sim_dma']['accepted_starts'] == 139
    assert [(r['code'],r['kind'],r['handler']) for r in diagnostic['native_key_events'][-2:]] == [
        (11,0,0x080B24B9),(11,1,0x080B24E5)]


def test_normal_postreply_continuation_drains_release_and_renders_idle_without_input(evidence, tmp_path):
    firmware, root, start = evidence
    diagnostic = json.loads((start/'diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(firmware, profile), start/'after_start_reply.ppst')
    initial = machine.instruction_clock()
    assert machine.keypad.pressed == set() and machine.keypad.snapshot()['edge_count'] == 6
    for _ in range(1200):
        assert machine.run(1, quantum=10000) == 'budget_exhausted'
        frame = machine.display.last_frame
        if (machine._active_opaque_control is None and frame.metadata['frame'] >= 62
                and machine.native_key_event_count == 4
                and machine.diagnostic_memory_read(0x42E38, 2) == bytes.fromhex('0404')
                and machine.diagnostic_memory_read(0x712C6, 4) == bytes.fromhex('f92af92a')):
            break
        assert machine.instruction_clock()-initial < 1000000
    else:
        pytest.fail('native Clear release did not reach a coherent rendered Idle boundary')
    assert frame.metadata['rgb_sha256'] in HOME_RGB
    assert machine.diagnostic_memory_read(0x735C, 2) == bytes(2)
    assert machine.keypad.pressed == set() and machine.keypad.snapshot()['edge_count'] == 6
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 139
    assert machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'] == 2
    assert machine.virtual_third_wt_stop_service.snapshot()['issued_notifications'] == 0
    saved = tmp_path/'released-native-idle.ppst'
    save_state(machine, saved)
    restored = load_state(OT208Machine(firmware, profile), saved)
    result = compare(machine, restored)
    assert result['equal'], result['differences']
