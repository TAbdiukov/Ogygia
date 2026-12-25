"""Headless key replays from the real unlocked TEST SIM and no-SIM menus."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.audio_programming_cycle import live_programming_snapshot
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile, load_profile
from ot208.programming_epoch_request import KEY as OWNED_PROGRAM
from ot208.sim_call_audio_idle import GAME_POLICY, GAME_TAG
from ot208.virtual_keytone_epoch import live_keytone_snapshot
from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle, live_stop_snapshot
from ot208.virtual_wt_stop_service import READ_SEQUENCE
from ot208.wt_cycle_object import REPLACEMENT_PLAY, STRING_STOP, _replacement_shape, _string_packet_shape
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


MENU_FRAME = '9e214749b17508f852d46171eb71d2b6e0c3a9e3f4393410b1d0bb693ec34d80'
FM_SELECTION_FRAME = 'bb545fd157b22a9117ffb6a4e1b42830f2b8c1088d73a9eef89c040ed1c38f16'
GAMES_TOOLS_FRAME = '5c6523cc6032b5720cc7b74bfb9f651882ef8cc1e8db134cf42c4143bc5cfb7a'
GAMES_LIST_FRAME = '63b1bf4c2baca31c3b1bdce4a2e49e16843088846395b66c2995e3ebded666f6'
INBOX_SELECTION_FRAME = 'bf1a637a9cbb894978b1fdbb25759bea5c6b4777e2e2e4e1536a1c40d7286509'
EMPTY_INBOX_FRAME = 'b89ab03008374c53f20e893975ddaba474def243a4189163be37c3b2f754b55f'
SMS_EDITOR_FRAME = '49e6c125f365eb1b011bc8753e8f6d229b8cce2bbc78ce6cda6f4051e1ff85c2'


def frame_hash(machine):
    return sha256(machine.display.last_frame.raw).hexdigest()


def load_checkpoint(variable):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    saved = os.environ.get(variable)
    if not firmware or not saved:
        pytest.skip(f'external unlocked firmware and genuine TEST SIM save in {variable} required')
    archive = Path(saved)
    settings = json.loads((archive.parent / 'diagnostic.json').read_bytes())['settings']
    return firmware, load_state(OT208Machine(firmware, OT208Profile(**settings)), archive)


@pytest.fixture(scope='module')
def menu():
    firmware, machine = load_checkpoint('OT208_SIM_MENU_GRID_STATE')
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


def released_key_to_frame(machine, contact, target_ring, target_frame, *, quanta=300, hold_ticks=0):
    edge = machine.read(0x42E39, 1)
    start = machine.device_clock()
    machine.set_contact(contact, True)
    try:
        for _ in range(200):
            assert machine.run(1, quantum=512) == 'budget_exhausted'
            if (machine.read(0x42E39, 1) != edge
                    and machine.device_clock() - start >= hold_ticks):
                break
        else:
            pytest.fail(f'native contact {contact} press did not enter the key ring')
    finally:
        machine.set_contact(contact, False)
    for _ in range(quanta):
        assert machine.run(1, quantum=4096) == 'budget_exhausted'
        if machine.read(0x42E38, 2) == target_ring and frame_hash(machine) == target_frame:
            return
    pytest.fail(f'expected native frame did not follow released contact {contact}')


def test_first_ok_from_cold_boot_searching_renders_main_grid():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    slot = os.environ.get('OT208_COLD_OK_STATE')
    if not firmware or not slot:
        pytest.skip('external unlocked firmware and cold-boot OK save state required')
    profile = load_profile(Path('profiles/ot208-unlocked.toml'), [], sim_inserted=True)
    machine = load_state(OT208Machine(firmware, profile), Path(slot))
    assert machine.read(0x712C6, 4) == b'\xf9\x2a\xf9\x2a'
    assert not machine.keypad.pressed and machine.display.frame_count == 61
    assert machine.analog_queued_zero_request.snapshot()['mcu_zero_requests'] == 0
    first_tick = machine.device_clock()

    machine.set_contact(15, True)
    try:
        for _ in range(100):
            assert machine.run(1, quantum=10000) == 'budget_exhausted'
            if machine.device_clock() - first_tick >= 450000:
                break
        else:
            pytest.fail('native OK hold did not elapse')
    finally:
        machine.set_contact(15, False)

    for _ in range(500):
        assert machine.run(1, quantum=10000) == 'budget_exhausted'
        ring = machine.read(0x42E38, 2)
        if machine.display.frame_count > 61 and ring[0] == ring[1] and frame_hash(machine) == MENU_FRAME:
            break
    else:
        pytest.fail('native main menu did not render with the released OK contact')

    assert machine.read(0x712C6, 4) == b'\x02\0\x02\0'
    assert not machine.keypad.pressed
    assert any(event['code'] == 20 and event['kind'] == 1 for event in machine.native_key_events)
    assert machine.analog_queued_zero_request.snapshot()['mcu_zero_requests'] == 1
    assert machine.analog_third_queued_ff_request.snapshot()['mcu_ff_requests'] == 1
    assert machine.analog_audio_power_request.snapshot()['partial_control_word']['unknown_mask'] == 0xFFE0


def test_up_and_down_after_first_ok_render_both_menu_selections(tmp_path):
    firmware, machine = load_checkpoint('OT208_COLD_MENU_UP_STATE')
    assert frame_hash(machine) == MENU_FRAME
    assert machine.read(0x42E38, 2) == b'\x02\x02' and not machine.keypad.pressed
    zero = machine.analog_second_keytone_queued_zero
    ff = machine.analog_second_keytone_queued_ff
    assert zero.snapshot()['mcu_zero_requests'] == ff.snapshot()['mcu_ff_requests'] == 0
    card_before = machine.virtual_sim_card.snapshot()

    released_key_to_frame(machine, 16, b'\x04\x04', FM_SELECTION_FRAME, hold_ticks=360000)

    assert machine.read(0x712C6, 4) == b'\x02\0\x02\0' and not machine.keypad.pressed
    assert (machine.native_key_events[-1]['code'], machine.native_key_events[-1]['kind']) == (12, 0)
    assert zero.snapshot()['mcu_zero_requests'] == ff.snapshot()['mcu_ff_requests'] == 1
    assert machine.virtual_second_keytone_start.snapshot()['issued_start_replies'] == 1
    assert machine.analog_audio_power_request.snapshot()['partial_control_word']['unknown_mask'] == 0xFFE0

    cycle = machine.keytone_power_output_cycle
    assert cycle.zero_snapshot()['captured_request'] is None
    released_key_to_frame(machine, 3, b'\x06\x06', MENU_FRAME, hold_ticks=360000)

    assert machine.read(0x712C6, 4) == b'\x02\0\x02\0' and not machine.keypad.pressed
    assert (machine.native_key_events[-1]['code'], machine.native_key_events[-1]['kind']) == (13, 0)
    assert cycle.zero_snapshot()['captured_request']['value'] == 0
    assert cycle.ff_snapshot()['captured_request']['value'] == 0xFF
    assert machine.virtual_keytone_cycle.snapshot()['issued_start_replies'] == 1
    assert machine.analog_audio_power_request.snapshot()['partial_control_word']['unknown_mask'] == 0xFFE0
    assert machine.virtual_sim_card.snapshot() == card_before
    archive = tmp_path / 'first-menu-up-down.ppst'
    save_state(machine, archive)
    restored = load_state(OT208Machine(firmware, machine.profile), archive)
    assert compare(machine, restored)['equal']


def test_second_up_without_sim_accepts_mmi_base_timer_neighbor():
    _, machine = load_checkpoint('OT208_NO_SIM_SECOND_UP_STATE')
    assert machine.virtual_sim_card is None and not machine.keypad.pressed
    assert machine.read(0x42E38, 2) == b'\x04\x04'
    assert frame_hash(machine) == '70b046c984ae77633b07ec3f0a0d0874ef29e9a9bfc5217285152fcfa2cb4d4c'
    cycle = machine.keytone_power_output_cycle
    assert cycle.zero_snapshot()['captured_request'] is None

    released_key_to_frame(machine, 16, b'\x06\x06',
        '560f640a452d3c9ef9517a07ef631578bb309fb8e68d91494f28f21e3fee535e', hold_ticks=360000)

    assert machine.read(0x712C6, 4) == b'\xe4\x36\xe4\x36'
    assert not machine.keypad.pressed and machine.native_key_events[-1]['code'] == 12
    assert cycle.zero_snapshot()['captured_request']['value'] == 0
    assert cycle.ff_snapshot()['captured_request']['value'] == 0xFF
    assert machine.virtual_keytone_cycle.snapshot()['issued_start_replies'] == 1


def test_rapid_up_without_sim_completes_five_fresh_audio_cycles(monkeypatch):
    _, machine = load_checkpoint('OT208_NO_SIM_RAPID_UP_STATE')
    assert machine.profile.audio_cycle_policy == 'virtual-request-cycles'
    assert machine.virtual_sim_card is None and not machine.keypad.pressed
    assert machine.read(0x42E38, 2) == b'\x06\x06'
    manager = machine.audio_runtime_epochs
    assert manager.active.stop.snapshot()['recorded_native_stop_requests'] == 0
    read_override = VirtualWTStopCycle.read_override
    first_address, first_pc, _ = READ_SEQUENCE[0]
    checked = False

    def read_with_changed_history(owner, address, width, *, pc, sp=None, r2=None):
        nonlocal checked
        if not checked and (address, pc, owner._event, owner._stage) == (first_address, first_pc, 1, 0):
            start = owner._previous_starts[0].__self__
            old_digest = start._request['frame_sha256']
            with monkeypatch.context() as patch:
                patch.setitem(start._request, 'frame_sha256', '0' * 64)
                assert old_digest != start._request['frame_sha256']
                with pytest.raises(Trap, match='provenance changed'):
                    read_override(owner, address, width, pc=pc, sp=sp, r2=r2)
            with monkeypatch.context() as patch:
                patch.setattr(start, '_observed_total', start._observed_total - 1)
                with pytest.raises(Trap, match='continuous cursor changed'):
                    read_override(owner, address, width, pc=pc, sp=sp, r2=r2)
            assert owner._stage == 0
            checked = True
        return read_override(owner, address, width, pc=pc, sp=sp, r2=r2)

    monkeypatch.setattr(VirtualWTStopCycle, 'read_override', read_with_changed_history)
    first_tick, first_event = machine.device_clock(), machine.native_key_event_count
    edges = [(4_000_000 * turn + delay, pressed)
             for turn in range(5) for delay, pressed in ((0, True), (400_000, False))]
    edge = 0
    for _ in range(26000):
        if edge < len(edges) and machine.device_clock() - first_tick >= edges[edge][0]:
            machine.set_contact(16, edges[edge][1])
            edge += 1
        assert machine.run(1, quantum=512) == 'budget_exhausted'
        if (edge == len(edges) and machine.native_key_event_count == first_event + 5
                and machine.read(0x42E38, 2) == b'\x10\x10'):
            break
    else:
        pytest.fail('five released Up contacts did not finish their native menu callbacks')

    assert checked and not machine.keypad.pressed and machine.read(0x712C6, 4) == b'\xe4\x36\xe4\x36'
    assert [event['code'] for event in list(machine.native_key_events)[-5:]] == [12] * 5
    assert [(row.serial, row.stop.snapshot()['issued_notifications'],
             row.tone.snapshot()['issued_start_replies']) for row in manager.epochs] == [
        (serial, 7, 1) for serial in range(4, 9)]

    assert_audio_snapshots_are_detached(manager.active)


def assert_audio_snapshots_are_detached(epoch):
    # The proof path borrows live records. Callers of the public snapshot can
    # edit their detached copies without changing a subsequent proof.
    for owner, view, field in (
        (epoch.stop, live_stop_snapshot, 'request'),
        (epoch.program, live_programming_snapshot, 'captured_native_request'),
        (epoch.tone, live_keytone_snapshot, 'request'),
    ):
        detached = owner.snapshot()
        live = view(owner.snapshot)
        assert live == detached
        assert live[field] is owner._request
        detached[field]['width'] = 8
        assert view(owner.snapshot)[field]['width'] != 8


def test_up_moves_from_messages_to_fm_with_test_sim_and_restores(menu, tmp_path):
    firmware, machine = menu
    card_before = machine.virtual_sim_card.snapshot()
    assert card_before['t0_commands'] == 139
    released_key_to_frame(machine, 16, b'\x08\x08', FM_SELECTION_FRAME)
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


def test_games_list_preserves_native_program8_and_restores(tmp_path):
    firmware, machine = load_checkpoint('OT208_SIM_GAMES_TOOLS_STATE')
    assert frame_hash(machine) == GAMES_TOOLS_FRAME
    assert machine.read(0x42E38, 2) == b'\x0c\x0c' and not machine.keypad.pressed
    card_before = machine.virtual_sim_card.snapshot()
    assert card_before['t0_commands'] == 139
    released_key_to_frame(machine, 15, b'\x0e\x0e', GAMES_LIST_FRAME)
    assert machine.read(0x712C6, 4) == b'\x5e\xb0\x5e\xb0'
    assert machine.virtual_sim_card.snapshot() == card_before
    assert not machine.keypad.pressed
    row = machine.audio_runtime_epochs.active
    assert row.serial == 7 and row.program.cycle_serial == 8
    prior = row.stop.snapshot()['request']
    assert prior['frame_sp'] == 0x27FE4 and prior['address'] == 0x127D9
    program = row.program.snapshot()
    assert program['completed'] and program['captured_native_request'][OWNED_PROGRAM]['cycle_serial'] == 8
    assert row.tone.snapshot()['issued_test_inputs'] == 2
    path = tmp_path / 'sim-games-list.ppst'
    save_state(machine, path)
    restored = load_state(OT208Machine(firmware, machine.profile), path)
    assert compare(machine, restored)['equal']


def test_messages_accepts_later_native_audio_replacement_and_opens_empty_inbox(tmp_path):
    firmware, machine = load_checkpoint('OT208_SIM_MESSAGES_STATE')
    card_before = machine.virtual_sim_card.snapshot()
    assert card_before['t0_commands'] == 139
    assert machine.read(0x712C6, 4) == b'\x40\x17\x40\x17'
    assert machine.read(0x42E38, 2) == b'\x08\x08' and not machine.keypad.pressed

    released_key_to_frame(machine, 3, b'\x0a\x0a', INBOX_SELECTION_FRAME)
    stop = machine.audio_runtime_epochs.active.stop
    assert stop.cycle_serial == 5 and stop._native_state2
    receipt = stop._pre[REPLACEMENT_PLAY]
    packet, parameter, frame = (bytes.fromhex(receipt[key]) for key in ('packet', 'parameter', 'frame'))
    assert _replacement_shape(packet, parameter, frame)
    assert not _replacement_shape(packet[:8] + bytes(4) + packet[12:], parameter, frame)

    released_key_to_frame(machine, 15, b'\x0c\x0c', EMPTY_INBOX_FRAME, quanta=640)
    assert machine.read(0x712C6, 4) == b'\xfe\x2a\xfe\x2a'
    assert machine.virtual_sim_card.snapshot() == card_before
    assert not machine.keypad.pressed
    archive = tmp_path / 'empty-inbox.ppst'
    save_state(machine, archive)
    restored = load_state(OT208Machine(firmware, machine.profile), archive)
    assert compare(machine, restored)['equal']


def test_sms_editor_opens_after_two_replacements_keep_native_voice_on(tmp_path):
    firmware, machine = load_checkpoint('OT208_SIM_INBOX_RETURN_STATE')
    assert machine.read(0x712C6, 4) == b'\x40\x17\x40\x17'
    assert machine.read(0x42E38, 2) == b'\x0c\x0c'
    assert machine.analog_audio_power_request.snapshot()['authored_configuration_word'] == 0x13
    card_before = machine.virtual_sim_card.snapshot()

    released_key_to_frame(machine, 16, b'\x0e\x0e', INBOX_SELECTION_FRAME)
    first = machine.audio_runtime_epochs.active.stop.snapshot()
    released_key_to_frame(machine, 15, b'\x10\x10', SMS_EDITOR_FRAME, quanta=1200)
    second = machine.audio_runtime_epochs.active.stop.snapshot()
    assert machine.read(0x712C6, 4) == b'\x43\x17\x43\x17'
    assert (first['cycle_serial'], second['cycle_serial']) == (7, 8)
    for stop in (first, second):
        assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
        assert stop['native_state2_observed']
        assert stop['captured_pending_vbi839'] is None
        assert stop['native_call_stop']['completed_analog_shutdowns'] == 4
    assert first['native_call_stop']['voice_analog_request_sha256'] == second['native_call_stop']['voice_analog_request_sha256']
    assert first['request']['native_call_stop_sha256'] != second['request']['native_call_stop_sha256']
    assert machine.virtual_sim_card.snapshot() == card_before
    assert not machine.keypad.pressed

    archive = tmp_path / 'sms-editor.ppst'
    save_state(machine, archive)
    restored = load_state(OT208Machine(firmware, machine.profile), archive)
    assert compare(machine, restored)['equal']


@pytest.mark.parametrize(('variable', 'pixels', 'ring'), [
    ('OT208_SIM_F1_PLAY_STATE', 'f5a494c32dfa303b7ce0fa0aee0faddd0ebbb7d39dec91c5632f24129c45547d', 18),
    ('OT208_SIM_COPTER_PLAY_STATE', 'fecb668c26dc2645528f0b3bf0610c66f07d9caea49a2d14fc768dab382074f6', 20),
])
def test_native_first_gameplay_frame_and_idle_receipt_restore(variable, pixels, ring, tmp_path):
    firmware, machine = load_checkpoint(variable)
    assert machine.profile.voice_audio_off_policy == GAME_POLICY
    assert frame_hash(machine) == pixels and machine.read(0x712C6, 4) == b'\xc3\xb0\xc3\xb0'
    assert machine.read(0x42E38, 2) == bytes([ring]) * 2 and not machine.keypad.pressed
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 139
    assert machine.sim_dma.snapshot()['accepted_starts'] == 139
    idle = machine.virtual_voice_audio_off_zero.snapshot()
    receipt = idle['captured_input']
    assert idle['supplied_virtual_inputs'] == 1 and receipt['tag'] == GAME_TAG
    assert (receipt['pc'], receipt['width'], receipt['value']) == (0x080D8EE8, 2, 0)
    analog = machine.analog_audio_power_request.snapshot()
    assert analog['partial_control_word'] == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
    assert machine.opaque_voice_afe_off_clear.snapshot()['completed']
    stop = machine.audio_runtime_epochs.active.stop._pre[STRING_STOP]
    packet, parameter, frame = (bytes.fromhex(stop[k]) for k in ('packet_hex', 'parameter_hex', 'frame_hex'))
    assert _string_packet_shape(packet[:6] + b'\x02\0' + packet[8:], parameter, frame)
    assert not _string_packet_shape(packet[:4] + b'\x7d' + packet[5:], parameter, frame)
    path = tmp_path / 'gameplay.ppst'
    save_state(machine, path)
    restored = load_state(OT208Machine(firmware, machine.profile), path)
    assert compare(machine, restored)['equal']


def test_f1_steering_drained_both_native_callbacks():
    _, machine = load_checkpoint('OT208_SIM_F1_STEERING_STATE')
    assert frame_hash(machine) == '3074a1408ef3e03e7bc6161287901589a41103bb01fc50113a6ad437dec03f21'
    assert machine.read(0xB7AF5, 1) == b'\0'
    assert machine.read(0x42E38, 2) == b'\x14\x14' and not machine.keypad.pressed
    assert [(e['code'], e['kind'], e['handler']) for e in list(machine.native_key_events)[-2:]] == [
        (14, 0, 0x08022661), (14, 1, 0x08022681)]
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 139


def test_copter_audio_off_controls_drained_both_native_callbacks():
    _, machine = load_checkpoint('OT208_SIM_COPTER_CONTROL_STATE')
    assert frame_hash(machine) == '91a0ebf0c793439af4b3a2b00eaf00fe921cc3436c5b91180a7d4ed4cc5585ee'
    assert machine.read(0xB2A71, 1) == machine.read(0xD786, 1) == b'\0'
    assert machine.read(0x42E38, 2) == b'\x04\x04' and not machine.keypad.pressed
    assert [(e['code'], e['kind'], e['handler']) for e in list(machine.native_key_events)[-2:]] == [
        (5, 0, 0x0808B5F9), (5, 1, 0x0808B651)]
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 139

@pytest.mark.parametrize(('checkpoint','keys','expected_screen','expected_ring','pixels'), [
    ('direct-dir/pre-02-left_soft', (18,), 'ed03ed03', '0404',
        'e3d7bcda2f12355d277d05b17a42659e5eac77c0566d8485bb83cf7400ba111c'),
    ('direct-fm/pre-04-select', (15,), '02000200', '0808', FM_SELECTION_FRAME),
    ('later-fm/pre-01-select', (15,), '02000200', '0c0c', FM_SELECTION_FRAME),
    ('third-fm-v2/pre-02-select', (15,), '02000200', '0c0c', FM_SELECTION_FRAME),
])
def test_sim_directory_options_and_second_fm_ok(checkpoint, keys, expected_screen, expected_ring, pixels, tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_SIM_MENU_TRAPS_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked image and SIM menu trap checkpoints required')
    seed = Path(directory) / checkpoint
    profile = OT208Profile(**json.loads(seed.with_suffix('.json').read_bytes()))
    machine = load_state(OT208Machine(firmware, profile), seed.with_suffix('.ppst'))
    card_before = machine.virtual_sim_card.snapshot()

    for contact in keys:
        start = machine.device_clock()
        machine.set_contact(contact, True)
        while machine.device_clock() < start + 500000:
            assert machine.run(1, quantum=4096) == 'budget_exhausted'
        machine.set_contact(contact, False)
        end = machine.device_clock() + 6000000
        while machine.device_clock() < end:
            assert machine.run(1, quantum=4096) == 'budget_exhausted'

    assert machine.read(0x712C6, 4).hex() == expected_screen
    assert frame_hash(machine) == pixels
    assert machine.read(0x42E38, 2).hex() == expected_ring and not machine.keypad.pressed
    assert machine.virtual_sim_card.snapshot() == card_before
    if checkpoint.startswith('direct-dir'):
        descriptor = machine.dsp_third_upsample_fir_copy.snapshot()['initial_followup_request']
        assert descriptor['ilm_words'][1] == 0x157A
    else:
        row = machine.audio_runtime_epochs.active
        assert row.stop._native_state2 and row.stop._completed == 7
        assert row.program.snapshot()['completed'] and row.tone.snapshot()['issued_start_replies'] == 1
    saved = tmp_path / 'sim-menu-result.ppst'
    save_state(machine, saved)
    restored = load_state(OT208Machine(firmware, profile), saved)
    assert compare(machine, restored)['equal']
