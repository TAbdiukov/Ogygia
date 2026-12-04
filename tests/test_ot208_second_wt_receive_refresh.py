"""Replay the second fixed WT stop while a periodic receive scan is active."""
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_menu_audio import STOP_KEY
from ot208.state import dispose
from phoneemu.savestates import load_state, save_state


def advance(machine, until):
    while machine.device_clock() < until:
        assert machine.run(1, quantum=min(4000, until - machine.device_clock())) == 'budget_exhausted'


def test_menu_down_continues_through_second_off_and_pending_play(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    run = os.environ.get('OT208_SECOND_WT_RECEIVE_RUN')
    if not firmware or not run:
        pytest.skip('external unlocked image and periodic second-WT receive replay are required')
    path = Path(run)
    profile = OT208Profile(**json.loads((path / 'near-second-off.json').read_bytes()))

    def restore(archive):
        seed = OT208Machine(firmware, profile)
        try:
            return load_state(seed, archive)
        finally:
            dispose(seed)

    machine = restore(path / 'near-pre-second-838.ppst')
    try:
        advance(machine, 948408224)
        menu_frame = machine.display.last_frame.raw
        assert machine.read(0x712C6, 4) == bytes.fromhex('e436e436')
        assert machine.native_key_event_count == 2
        first_stop = machine.virtual_wt_stop_service.snapshot()
        receive = machine.dsp_runtime_request_epoch
        machine.set_contact(3, True)

        advance(machine, 948428595)
        assert receive._input_latest['pc'] == 0x0818365E
        assert receive._input_latest['width'] == 2 and receive._input_latest['value'] == 0
        queued_prefix = receive._input_triplet[STOP_KEY]
        assert machine.read(0x45BAC, 16) == bytes.fromhex('10000000000000000400000003000000')
        second_stop = machine.virtual_second_wt_stop_service.snapshot()
        assert second_stop['issued_notifications'] == 7
        assert second_stop['native_state2_observed'] is False

        advance(machine, 948589445)
        assert receive._input_triplet[STOP_KEY] == queued_prefix
        assert receive._input_triplet['audio_marker_omitted'] is True
        assert machine.virtual_second_wt_stop_service.snapshot()['native_state2_observed'] is True
        advance(machine, 948748661)
        assert receive._input_latest['coexisting_pending_mcu_audio_request'] is True

        advance(machine, 948908224)
        machine.set_contact(3, False)
        advance(machine, 954968224)
        assert machine.virtual_wt_stop_service.snapshot() == first_stop
        assert machine.virtual_second_wt_stop_service.snapshot()['virtual_inputs'] == second_stop['virtual_inputs']
        assert machine.virtual_third_wt_stop_service.snapshot()['issued_notifications'] == 0
        assert machine.virtual_second_keytone_start.snapshot()['issued_start_replies'] == 1
        previous = machine.vbi_second_audio_notification.snapshot()['captured_request']['proof']
        playback = machine.vbi_third_audio_notification.snapshot()['captured_request']['proof']
        assert previous['audio_map_sha256'] == playback['audio_map_sha256']
        assert previous['sherif_known_words_sha256'] != playback['sherif_known_words_sha256']
        zero = machine.analog_second_keytone_queued_zero.snapshot()['captured_request']['proof']
        ff = machine.analog_second_keytone_queued_ff.snapshot()['captured_request']['proof']
        assert zero['keytone_request_write_ordinal'] < zero['keytone_observed_write_count']
        assert zero['keytone_observed_write_count'] <= ff['keytone_observed_write_count']
        assert [(event['code'], event['kind']) for event in machine.native_key_events] == [(20, 0), (20, 1), (13, 0)]
        assert machine.display.last_frame.raw != menu_frame
        assert machine.display.last_frame.metadata['native_key_event_count'] == 3
        assert receive._input_serial > 860

        archive = tmp_path / 'after-down.ppst'
        save_state(machine, archive)
        restored = restore(archive)
        try:
            assert restored.display.last_frame.raw == machine.display.last_frame.raw
            assert restored.dsp_runtime_request_epoch._input_latest == receive._input_latest
            assert restored.virtual_second_keytone_start.snapshot() == machine.virtual_second_keytone_start.snapshot()
        finally:
            dispose(restored)
    finally:
        dispose(machine)
