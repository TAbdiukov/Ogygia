"""Headless key replay from the real unlocked TEST SIM main menu."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.wt_cycle_object import REPLACEMENT_PLAY, _replacement_shape
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


MENU_FRAME = '9e214749b17508f852d46171eb71d2b6e0c3a9e3f4393410b1d0bb693ec34d80'
FM_SELECTION_FRAME = 'bb545fd157b22a9117ffb6a4e1b42830f2b8c1088d73a9eef89c040ed1c38f16'


def frame_hash(machine):
    return sha256(machine.display.last_frame.raw).hexdigest()


@pytest.fixture(scope='module')
def menu():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    saved = os.environ.get('OT208_SIM_MENU_GRID_STATE')
    if not firmware or not saved:
        pytest.skip('external unlocked firmware and genuine TEST SIM main-menu save required')
    archive = Path(saved)
    settings = json.loads((archive.parent / 'diagnostic.json').read_bytes())['settings']
    machine = load_state(OT208Machine(firmware, OT208Profile(**settings)), archive)
    assert frame_hash(machine) == MENU_FRAME
    assert machine.read(0x42E38, 2) == b'\x06\x06'
    assert not machine.keypad.pressed
    manager = machine.audio_runtime_epochs
    assert len(manager.epochs) == 1 and manager.active.stop._pre is None
    assert manager.active.stop._request is None
    # Enable the existing profile before the first replacement request. The
    # historical archive has the strict policy and contains no spent credit for it.
    machine.profile = replace(machine.profile, audio_cycle_policy='virtual-request-cycles')
    manager.enabled = manager.active.stop.enabled = manager.active.tone.enabled = True
    return firmware, machine


def test_up_moves_from_messages_to_fm_with_test_sim_and_restores(menu, tmp_path):
    firmware, machine = menu
    card_before = machine.virtual_sim_card.snapshot()
    assert card_before['t0_commands'] == 139
    machine.set_contact(16, True)
    try:
        for _ in range(200):
            assert machine.run(1, quantum=512) == 'budget_exhausted'
            if machine.read(0x42E39, 1) != b'\x06':
                break
        else:
            pytest.fail('native menu Up press did not enter the key ring')
    finally:
        machine.set_contact(16, False)
    for _ in range(300):
        assert machine.run(1, quantum=4096) == 'budget_exhausted'
        if machine.read(0x42E38, 2) == b'\x08\x08' and frame_hash(machine) == FM_SELECTION_FRAME:
            break
    else:
        pytest.fail('native FM selection frame did not follow the released Up contact')
    assert machine.read(0x712C6, 4) == b'\x02\0\x02\0'
    assert [(e['contact'], e['pressed']) for e in list(machine.keypad.recent_edges)[-2:]] == [
        (16, True), (16, False)]
    assert machine.virtual_sim_card.snapshot() == card_before
    stop = machine.audio_runtime_epochs.epochs[0].stop
    receipt = stop._pre[REPLACEMENT_PLAY]
    packet, parameter, frame = (bytes.fromhex(receipt[k]) for k in ('packet', 'parameter', 'frame'))
    assert _replacement_shape(packet, parameter, frame)
    assert not _replacement_shape(packet[:4] + b'\x7c' + packet[5:], parameter, frame)
    assert not _replacement_shape(packet, parameter[:8] + bytes(4) + parameter[12:], frame)
    assert not _replacement_shape(packet, parameter, frame[:0x5C] + bytes(4) + frame[0x60:])
    assert stop.snapshot()['issued_notifications'] == 7
    assert stop.snapshot()['native_state2_observed']
    assert not machine.keypad.pressed
    path = tmp_path / 'sim-menu-up.ppst'
    save_state(machine, path)
    restored = load_state(OT208Machine(firmware, machine.profile), path)
    assert compare(machine, restored)['equal']
