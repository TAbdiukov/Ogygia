"""No-SIM menu regressions against unmodified unlocked firmware.

The supplied archives are native, released checkpoints immediately before the
last contact. They and the original firmware remain outside the repository.
"""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state


CASES = (
    ('game', 'menu0/pre-05-left_soft', 'c2b0c2b0', 'c3b0c3b0',
        '2eae4b02eca98efbbc8a22ac7fd9fd146c4e8202753bd3163e5f43e99901a9e6', 6),
    ('score', 'score0/pre-04-left_soft', '5fb05fb0', 'fe2afe2a',
        '0423df34afe5dbff82f9b7bedb8fa18fb181f02f45d592e6a8cc990c38c6a5e0', 8),
    ('agenda', 'agenda-title/pre-04-left_soft', 'f213f213', 'f313f313',
        '80da33cb830f06c81cd60dd850b5437beba011ef8f393b4f2b87c1a4398a1068', 11),
    ('profile', 'profile0/pre-05-left_soft', '87568756', 'fe2afe2a',
        '5ac26325438a14eeb32b978f4b531abae5d5f71676c3bf9a377f41c151f4851c', 6),
    ('profile-alt', 'profile-alt/pre-03-left_soft', '87568756', 'fe2afe2a',
        '5ac26325438a14eeb32b978f4b531abae5d5f71676c3bf9a377f41c151f4851c', 7),
    ('sos-cold', 'sos-cold-direct/pre-02-left_soft', 'ee36ee36', '22272227',
        'e292f96eac93802060df0801f533e13fe04f0bf21fa6f51276a8615e1e5a7f77', 4),
    ('sos-warm', 'sos-obs/pre-03-left_soft', 'ee36ee36', '22272227',
        'e292f96eac93802060df0801f533e13fe04f0bf21fa6f51276a8615e1e5a7f77', 4),
)


def _advance(machine, ticks):
    deadline = machine.device_clock() + ticks
    while machine.device_clock() < deadline:
        assert machine.run(1, quantum=2048) == 'budget_exhausted'


@pytest.mark.parametrize('route,checkpoint,before,after,pixels,serial', CASES, ids=[r[0] for r in CASES])
def test_no_sim_menu_contact_drains_and_renders_native_pixels(route, checkpoint, before, after, pixels, serial, tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NO_SIM_MENU_TRAPS_RUN')
    if not firmware or not directory:
        pytest.skip('unlocked firmware and no-SIM menu replay checkpoints required')
    seed = Path(directory) / checkpoint
    profile = OT208Profile(**json.loads(seed.with_suffix('.json').read_bytes()))
    machine = load_state(OT208Machine(firmware, profile), seed.with_suffix('.ppst'))
    assert machine.virtual_sim_card is None
    assert not machine.keypad.pressed
    assert machine.read(0x712C6, 4).hex() == before
    last_frame = machine.display.frame_count
    machine.set_contact(18, True)
    _advance(machine, 500000)
    machine.set_contact(18, False)
    _advance(machine, 6000000)
    frame = machine.display.last_frame
    assert machine.display.frame_count > last_frame
    assert machine.read(0x712C6, 4).hex() == after
    assert sha256(frame.raw).hexdigest() == pixels
    ring = machine.read(0x42E38, 2)
    assert ring[0] == ring[1] and not machine.keypad.pressed
    active = machine.audio_runtime_epochs.active
    assert active.serial == serial

    if route == 'game':
        assert active.stop._native_state2 and active.stop._completed == 7
        assert machine.virtual_voice_audio_off_zero.snapshot()['captured_input']['tag'] == 'virtual-game-start-audio-idle-v1'
    elif route == 'score':
        assert active.stop._native_state2 and active.stop._request['address'] == 0x12749
        assert 'native_call_stop_sha256' in active.stop._request
    elif route == 'agenda':
        assert active.stop._native_state2 and active.program.snapshot()['completed']
        assert 'owned_replacement_play_sha256' in active.stop._request
        assert machine.read(0x6B624, 4) == (0x12748).to_bytes(4, 'little')
    elif route.startswith('profile'):
        assert [active.power._zero['value'], active.power._ff['value']] == [0, 0xFF]
        assert machine.analog_audio_power_request.snapshot()['mcu_keytone_cycle_outputs'] == 2 * (serial - 2)
    else:
        stop = machine.virtual_third_wt_stop_service
        assert stop._native_state2 and stop._completed == 7
        padding = '00' if route == 'sos-cold' else '01'
        assert stop._pre['native_call_stop']['native_packet']['parameter'] == '0100060000' + padding
    target = tmp_path / 'post-menu.ppst'
    save_state(machine, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    assert restored.display.last_frame.raw == frame.raw
    assert restored.read(0x42E38, 2) == ring


def test_no_sim_sos_early_confirm_waits_for_the_already_queued_voice_on(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NO_SIM_MENU_TRAPS_RUN')
    if not firmware or not directory:
        pytest.skip('unlocked firmware and rapid no-SIM SOS confirmation checkpoint required')
    seed = Path(directory) / 'sos-cold-quick/pre-02-left_soft'
    profile = OT208Profile(**json.loads(seed.with_suffix('.json').read_bytes()))
    machine = load_state(OT208Machine(firmware, profile), seed.with_suffix('.ppst'))
    assert machine.virtual_sim_card is None and not machine.keypad.pressed
    assert machine.read(0x712C6, 4).hex() == 'ee36ee36'
    # The screen ID changed, but the confirmation prompt has not drawn yet.
    home = machine.display.last_frame.raw
    assert sha256(home).hexdigest() == 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    machine.set_contact(18, True)
    _advance(machine, 500000)
    machine.set_contact(18, False)
    _advance(machine, 15000000)

    stop = machine.virtual_second_wt_stop_service.snapshot()
    data = stop['request']
    assert data['pending_sos_voice_on']['am_queue_hex'].startswith('10000000000000000400000003000000')
    assert data['sos_voice_stop']['cursor'] == 4
    voice = machine.analog_audio_power_request.snapshot()['captured_voice_dac_route_request']['proof']
    assert data['commit_device_tick'] < voice['device_tick'] < stop['virtual_inputs'][0]['device_tick']
    assert stop['completed_native_tick_events'] == 7 and stop['native_state2_observed']
    assert machine.virtual_third_wt_stop_service.snapshot()['native_state2_observed']
    assert machine.read(0x712C6, 4).hex() == '22272227'
    assert machine.display.last_frame.raw != home
    assert machine.read(0x42E38, 2) == b'\x04\x04'
    target = tmp_path / 'rapid-sos-complete.ppst'
    save_state(machine, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    assert restored.display.last_frame.raw == machine.display.last_frame.raw

def test_f1_sound_on_renders_native_midi_after_game_start(monkeypatch, tmp_path):
    from ot208.native_audio_bridge import configure_host, host_snapshot, service_host
    from phoneemu.audio import HostAudio

    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NO_SIM_MENU_TRAPS_RUN')
    if not firmware or not directory:
        pytest.skip('unlocked firmware and no-SIM menu replay checkpoints required')
    seed = Path(directory) / 'menu0/pre-05-left_soft'
    if not seed.with_suffix('.ppst').is_file():
        pytest.skip('native F1 Race start-menu checkpoint required')
    profile = OT208Profile(**json.loads(seed.with_suffix('.json').read_bytes()))
    machine = load_state(OT208Machine(firmware, profile), seed.with_suffix('.ppst'))
    clips = []

    def accept_clip(self, pcm, sample_rate, *, channel, level):
        clips.append((pcm, sample_rate, channel))
        return True

    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip', accept_clip)
    configure_host(machine, {'enabled': False, 'output_directory': tmp_path})
    assert machine.read(0x712C6, 4) == bytes.fromhex('c2b0c2b0')
    machine.set_contact(18, True)
    _advance(machine, 500000)
    machine.set_contact(18, False)
    _advance(machine, 24000000)
    service_host(machine)

    row = machine.audio_runtime_epochs.active
    assert machine.read(0x712C6, 4) == bytes.fromhex('c3b0c3b0')
    assert row.program.snapshot()['completed']
    assert row.tone.snapshot()['issued_start_replies'] == 1
    analog = machine.analog_audio_power_request.snapshot()
    assert analog['captured_shutdown_zero']['value'] == 0
    assert analog['captured_game_midi_power']['value'] == 0xFF
    assert row.power._zero is None and row.power._ff is None
    host = host_snapshot(machine)
    assert not host['errors'] and not host['bridge']['errors']
    track = host['bridge']['history'][-1]
    assert track['address'] == 0x08268B04 and track['size'] == 0x9AF
    assert track['payload_sha256'] == sha256(machine.read(0x08268B04, 0x9AF)).hexdigest()
    assert track['host_submitted'] and clips and any(clips[-1][0])
    assert sha256(clips[-1][0]).hexdigest() == track['rendered']['pcm_sha256']
    rendered_count = len(clips)
    assert machine.read(0x42E38, 2) == b'\x0a\x0a' and not machine.keypad.pressed

    target = tmp_path / 'f1-game-music.ppst'
    save_state(machine, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    assert restored.display.last_frame.raw == machine.display.last_frame.raw
    assert restored.analog_audio_power_request.snapshot() == analog
    configure_host(restored, {'enabled': False, 'output_directory': tmp_path})
    service_host(restored)
    assert len(clips) == rendered_count


def test_f1_rapid_steering_then_exit_stops_the_registered_game_midi(tmp_path):
    from ot208.game_midi_request import MENU_KEY, is_exit_stop, record
    from ot208.shared_window import UNLOCKED_CONTACTS

    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NO_SIM_MENU_TRAPS_RUN')
    if not firmware or not directory:
        pytest.skip('unlocked firmware and no-SIM menu replay checkpoints required')
    seed = Path(directory) / 'menu0/pre-05-left_soft'
    if not seed.with_suffix('.ppst').is_file():
        pytest.skip('native F1 Race start-menu checkpoint required')
    profile = OT208Profile(**json.loads(seed.with_suffix('.json').read_bytes()))
    machine = load_state(OT208Machine(firmware, profile), seed.with_suffix('.ppst'))

    def tap(key, wait):
        contact = UNLOCKED_CONTACTS[key]
        machine.set_contact(contact, True)
        _advance(machine, 500_000)
        machine.set_contact(contact, False)
        _advance(machine, wait)

    tap('left_soft', 30_000_000)
    playback = machine.audio_runtime_epochs.active
    midi = record(playback.program)
    assert midi is not None and playback.tone._reply is not None
    assert machine.read(0x712C6, 4).hex() == 'c3b0c3b0'
    gameplay_frame = machine.display.frame_count
    first_event = machine.native_key_event_count
    for key in ('left', 'right') * 4:
        tap(key, 1_000_000)
    assert [event['handler'] for event in machine.native_key_events if event['sequence'] > first_event] == [
        0x08022661, 0x08022681, 0x08022699, 0x080226B9,
    ] * 4
    assert machine.display.frame_count > gameplay_frame
    assert machine.read(0x712C6, 4).hex() == 'c3b0c3b0'
    tap('right_soft', 6_000_000)

    row = machine.audio_runtime_epochs.active
    stop = row.stop.snapshot()
    assert row.serial == playback.serial + 1
    assert is_exit_stop(stop)
    request = stop['request']
    assert (request['address'], request['width'], request['value'], request['pc']) == (
        midi['player'] + 1, 1, 1, 0x080E90CE)
    assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
    assert stop['native_state2_observed'] and row.off._completed and row.shutdown._low2_done
    assert machine.f1_exit_zero._request['proof']['purpose'] == 'native-f1-exit'
    assert machine.f1_exit_idle._request['tag'] == 'virtual-f1-exit-audio-idle-v1'
    assert machine.f1_exit_clear._completed and machine.board.config[0x80400020] == 0
    assert machine.read(0x712C6, 4).hex() == 'c2b0c2b0'
    assert sha256(machine.display.last_frame.raw).hexdigest() == (
        '125642f35127bba0dbbc247901fa1f16e653a7a880ca8022b80b5d0d1edad9d1')
    ring = machine.read(0x42E38, 2)
    assert ring[0] == ring[1] and not machine.keypad.pressed

    target = tmp_path / 'f1-exit.ppst'
    save_state(machine, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    _advance(restored, 2_000_000)
    assert restored.read(0x712C6, 4).hex() == 'c2b0c2b0'
    assert restored.read(0x42E38, 2) == ring
    assert restored.f1_exit_clear._receipt == machine.f1_exit_clear._receipt

    machine = restored
    exit_frame = machine.display.last_frame.raw
    idle_receipt = machine.f1_exit_idle.snapshot()
    analog = machine.analog_audio_power_request.snapshot()
    first_event = machine.native_key_event_count
    tap('down', 6_000_000)
    first_down = machine.display.last_frame.raw
    menu_epoch = machine.audio_runtime_epochs.active
    assert menu_epoch.serial == row.serial
    assert menu_epoch.tone._reply and menu_epoch.program._request[MENU_KEY]['menu'] is True
    assert menu_epoch.power._game_gain['value'] == 0x44
    published = machine.analog_audio_power_request.snapshot()
    power = published['captured_post_f1_keytone_ff']
    assert (power['address'], power['width'], power['value'], power['pc']) == (0x80500208, 2, 0xFF, 0x080D8EAA)
    assert published['captured_keytone_cycle_outputs'] == analog['captured_keytone_cycle_outputs']
    assert published['captured_game_exit_zero'] == analog['captured_game_exit_zero']

    tap('down', 6_000_000)
    second_down = machine.display.last_frame.raw
    assert len({exit_frame, first_down, second_down}) == 3
    tap('up', 6_000_000)
    assert machine.display.last_frame.raw == first_down
    tap('up', 6_000_000)
    assert machine.display.last_frame.raw == exit_frame
    current = machine.audio_runtime_epochs.active
    assert current.serial == row.serial + 3 and current.tone._reply
    assert [event['code'] for event in machine.native_key_events if event['sequence'] > first_event] == [13, 13, 12, 12]
    assert machine.read(0x712C6, 4).hex() == 'c2b0c2b0'
    ring = machine.read(0x42E38, 2)
    assert ring[0] == ring[1] and not machine.keypad.pressed
    assert machine.f1_exit_idle.snapshot() == idle_receipt

    target = tmp_path / 'f1-menu-navigation.ppst'
    save_state(machine, target)
    machine = load_state(OT208Machine(firmware, profile), target)
    assert machine.display.last_frame.raw == exit_frame
    tap('down', 6_000_000)
    assert machine.display.last_frame.raw == first_down
    assert machine.audio_runtime_epochs.active.serial == current.serial + 1
    tap('down', 6_000_000)
    tap('left_soft', 6_000_000)
    assert machine.read(0x712C6, 4).hex() == 'c5b0c5b0'
    assert sha256(machine.display.last_frame.raw).hexdigest() == (
        '085cf1ac433b960ec5927e1f675394b37aead394f99e5af7277f60f69f3886c6')
    tap('right_soft', 6_000_000)
    assert machine.read(0x712C6, 4).hex() == 'c2b0c2b0'
    assert machine.display.last_frame.raw == second_down
    ring = machine.read(0x42E38, 2)
    assert ring[0] == ring[1] and not machine.keypad.pressed
    tap('down', 6_000_000)
    help_selection = machine.display.last_frame.raw
    tap('left_soft', 6_000_000)
    assert machine.read(0x712C6, 4).hex() == 'c6b0c6b0'
    tap('right_soft', 6_000_000)
    assert machine.read(0x712C6, 4).hex() == 'c2b0c2b0'
    assert machine.display.last_frame.raw == help_selection
