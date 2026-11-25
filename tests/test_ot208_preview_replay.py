"""Native OT-208 catalog preview and stop replay using external state."""
from dataclasses import replace
import json
import os
from pathlib import Path

import pytest

from ot208 import native_audio_bridge as audio
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.wt_cycle_object import has_preview_stop
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.mark.parametrize('exit_preview', [False, True], ids=['other-track', 'back'])
def test_native_catalog_preview_starts_and_retires_on_next_key(tmp_path, exit_preview):
    firmware, state = (os.environ.get(key) for key in
                       ('OT208_UNLOCKED_FIRMWARE', 'OT208_RINGTONE_PREVIEW_STATE'))
    if not firmware or not state:
        pytest.skip('external unlocked firmware and native ringtone state are required')
    archive = Path(state)
    profile = OT208Profile(**json.loads(archive.with_name('diagnostic.json').read_bytes())['settings'])
    machine = load_state(OT208Machine(firmware, profile), archive)
    if exit_preview:
        # Select the one virtual idle input before the native stop request.
        profile = replace(profile, voice_audio_off_policy='virtual-preview-end-idle')
        machine.profile = profile
        machine.virtual_voice_audio_off_zero.enabled = True
        machine.opaque_voice_afe_off_clear.enabled = True
    audio.configure_host(machine, dict(playback=False, output_directory=tmp_path))
    read = machine.diagnostic_memory_read

    def history():
        return audio.host_snapshot(machine)['bridge']['history']

    def until(predicate, *, quantum, limit):
        for _ in range(limit):
            if predicate():
                return
            assert machine.run(1, quantum=quantum) == 'budget_exhausted'
        pytest.fail('native ringtone milestone did not occur before the bounded run ended')

    try:
        until(lambda: machine.virtual_keytone_epoch.snapshot()['issued_start_replies'] == 1
              and len(history()) >= 2, quantum=4096, limit=160)
        first = history()[1]
        assert first['event'] == 'start' and first['size'] == 934
        assert first['payload_sha256'] == 'f1daa3917477356e08f46f2d1e4c76d24a037c01b8597896b8d7da3d4ffd0486'
        assert first['host_submitted'] and first['rendered']['rendered_frames'] == 90205
        assert read(0x712C6, 4) == bytes.fromhex('95569556')

        ring = read(0x42E39, 1)
        contact = 24 if exit_preview else 16
        machine.set_contact(contact, True)
        try:
            until(lambda: read(0x42E39, 1) != ring, quantum=512, limit=150)
        finally:
            machine.set_contact(contact, False)
        until(lambda: len(history()) >= 4, quantum=256, limit=4000)
        stop, following = history()[2:4]
        assert stop['event'] == 'stop' and stop['active_request_sha256'] == first['request_sha256']
        assert following['event'] == 'start' and following['size'] == 132
        assert 0 < stop['device_tick'] - first['device_tick'] < 10_000_000

        until(lambda: has_preview_stop(machine.virtual_wt_stop_cycle.snapshot()), quantum=256, limit=5000)
        assert history()[-1]['event'] == 'stop'
        assert history()[-1]['active_request_sha256'] == following['request_sha256']
        if exit_preview:
            old_frame = machine.display.last_frame.raw
            until(lambda: machine.opaque_voice_afe_off_clear.snapshot()['completed']
                  and read(0x712C6, 4) == bytes.fromhex('94569456')
                  and machine.display.last_frame.raw != old_frame, quantum=2048, limit=1000)
            assert audio.host_snapshot(machine)['bridge']['active'] is None
        assert not audio.host_snapshot(machine)['errors']
        target = tmp_path / 'preview-stop.ppst'
        save_state(machine, target)
        restored = load_state(OT208Machine(firmware, profile), target)
        assert compare(machine, restored)['equal']
        assert audio.host_snapshot(restored) is None
    finally:
        audio.close_host(machine)
