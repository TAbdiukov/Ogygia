"""Resume the real TEST SIM digit-2 release and render 112 without new input."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.programming_epoch_request import KEY
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


def test_released_digit_two_drains_native_ring_and_renders_112(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    checkpoint = os.environ.get('OT208_ANALOG_SHUTDOWN_OWNED_FOLLOWUP_STATE')
    if not firmware or not checkpoint:
        pytest.skip('external image and genuine released digit-2 checkpoint required')
    path = Path(checkpoint)
    assert sha256(path.read_bytes()).hexdigest() == 'b298abad41b1cb55ec2e8be609545b3bc6241d62191550552c36d2a2bc617723'
    profile = OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    read = machine.diagnostic_memory_read
    assert not machine.keypad.pressed and read(0x42E38, 2) == bytes([9, 10])
    assert read(0x735C, 6) == '11\0'.encode('utf-16le')
    initial_keypad = machine.keypad.snapshot()
    initial_card = machine.virtual_sim_card.snapshot()
    initial_dma = machine.sim_dma.snapshot()['accepted_starts']
    assert initial_dma == initial_card['t0_commands'] == 139
    for _ in range(600):
        assert machine.run(1, quantum=1000) == 'budget_exhausted'
        if machine.display.frame_count >= 85 and machine.native_key_event_count == 11:
            break
    else:
        pytest.fail('digit-2 UP and native 112 redraw did not complete')

    assert read(0x42E38, 2) == bytes([10, 10])
    assert read(0x735C, 8) == '112\0'.encode('utf-16le')
    assert machine.keypad.snapshot() == initial_keypad
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == initial_card['t0_commands']
    assert machine.sim_dma.snapshot()['accepted_starts'] == initial_dma
    assert [(key['code'], key['kind'], key['handler']) for key in list(machine.native_key_events)[-2:]] == [
        (2, 0, 0x08031C7D), (2, 1, 0x08031C89)]
    frame = machine.display.last_frame
    assert sha256(frame.raw).hexdigest() == '38c31cf34b7d934e24321eda1e33bbd71cdac87b703c97b333f8d62491f44f66'
    assert read(frame.metadata['source_address'], len(frame.raw)) == frame.raw
    owner = machine.native_audio_programming_epoch
    request = owner.snapshot()['captured_native_request'][KEY]
    assert request['cycle_serial'] == 6 and request['request_words'][7] >> 16 == 6
    assert machine.virtual_keytone_epoch.snapshot()['issued_test_inputs'] == 2
    assert machine.keytone_power_output_epoch.snapshot()['completed']
    target = tmp_path / 'native-112.ppst'
    save_state(machine, target)
    assert compare(machine, load_state(OT208Machine(firmware, profile), target))['equal']
