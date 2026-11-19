"""Replay the genuine SIM SOS Send and the following native audio cleanup."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.headset_route_ff_context import SIM_EDITOR_TAG
from ot208.opaque_sim_t0_diagnostics import GATE_PC as SIM_DIAGNOSTIC_GATE, STATUS_PC as SIM_STATUS_PC
from ot208.sim_call_audio_idle import POLICY, TAG
from ot208.wt_cycle_object import STRING_STOP
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


def replay_seed(variable, name, digest):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    path = os.environ.get(variable)
    if not firmware or not path:
        pytest.skip('external unlocked image and native SOS state required')
    directory = Path(path)
    archive = directory / name
    assert sha256(archive.read_bytes()).hexdigest() == digest
    profile = OT208Profile(**json.loads((directory / 'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    machine = load_state(OT208Machine(firmware, profile), archive)
    return firmware, profile, machine


def run_until(machine, predicate, *, quanta, quantum):
    for _ in range(quanta):
        if predicate():
            return
        assert machine.run(1, quantum=quantum) == 'budget_exhausted'
    pytest.fail('native milestone did not occur within the bounded run')


def test_test_sim_112_accepts_wired_headset_through_native_route_and_adc(tmp_path):
    firmware, profile, machine = replay_seed('OT208_SIM_CALL_EDITOR_RUN', 'visible-112.ppst',
        '466eb77595be6a90af921db48a9a40e176bba9acbcfbed4bf8f85840178e9bb8')
    assert profile.headset_adc_policy == 'strict'
    profile = replace(profile, headset_adc_policy='virtual-headset-raw400')
    machine.profile = profile
    machine.virtual_headset_adc_input.enabled = True
    read = machine.diagnostic_memory_read
    number = '112\0'.encode('utf-16le')
    card, dma = machine.virtual_sim_card.snapshot(), machine.sim_dma.snapshot()
    assert read(0x735C, 8) == number and read(0x42E38, 2) == b'\x0A\x0A'
    machine.set_headset_connected(True)
    run_until(machine, lambda: machine.display.frame_count >= 87 and read(0x9807A, 2) == b'\x01\x01',
        quanta=1800, quantum=5000)

    assert read(0x712C6, 4) == bytes.fromhex('fe2afe2a')
    assert sha256(machine.display.last_frame.raw).hexdigest() == '2ee540dfb4a8d2dcca7302ecc29aab12a3f1641cb84e1b884ac9e364f2e7e5df'
    assert read(0x735C, 8) == number and read(0x42E38, 2) == b'\x0A\x0A' and not machine.keypad.pressed
    assert machine.virtual_sim_card.snapshot() == card and machine.sim_dma.snapshot() == dma
    routed = machine.headset_route_analog_ff_request.snapshot()
    first, second = (routed[name]['proof'] for name in ('captured_request', 'captured_followup_request'))
    assert first['native_queue_protocol'] == second['native_queue_protocol'] == SIM_EDITOR_TAG
    assert first['native_register_queue'][:2] == (12, 12) and second['native_register_queue'][:2] == (13, 13)
    assert len(machine.virtual_headset_adc_input._sample_reads) == 1
    assert machine.virtual_headset_adc_input._sample_reads[0]['value'] == 400
    target = tmp_path / 'native-112-wired.ppst'
    save_state(machine, target)
    assert compare(machine, load_state(OT208Machine(firmware, profile), target))['equal']


def test_wired_sim_send_replaces_the_native_editor_tone_and_keeps_voice(tmp_path):
    firmware, profile, machine = replay_seed('OT208_WIRED_SIM_STOP_RUN', 'pre-stop157a.ppst',
        'd0a9f23e4ac0a9e905f382c2ef01314623046392be230c9a44267befd5e113ac')
    read = machine.diagnostic_memory_read
    assert read(0x42E38, 2) == b'\x0B\x0C' and not machine.keypad.pressed
    previous = machine.virtual_wt_stop_cycle
    prior_request = previous.snapshot()['request']

    run_until(machine, lambda: machine.virtual_wt_stop_cycle is not previous
        and machine.virtual_wt_stop_cycle._native_state2, quanta=80, quantum=4096)

    stop = machine.virtual_wt_stop_cycle.snapshot()
    assert stop['cycle_serial'] == 6 and stop['native_state2_observed']
    assert stop['request']['address'] == 0x127D9 and stop['request']['frame_sp'] == 0x27FE4
    assert stop['native_call_stop']['native_play_packet']['ilm'][8:16] == '7a150100'
    assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
    assert stop['captured_pending_vbi839'] is None
    assert previous.snapshot()['request'] == prior_request and previous.snapshot()['issued_notifications'] == 7
    assert read(0x45BAC, 2) == b'\x02\0' and read(0x9807A, 2) == b'\x01\x01'
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 139
    audio_off = machine.audio_runtime_epochs.active.off.snapshot()
    assert audio_off['completed'] and audio_off['known_mask'] == 3 and audio_off['unknown_mask'] == 0xFFFC
    archive = tmp_path / 'wired-sim-send-editor-stop.ppst'
    save_state(machine, archive)
    replay = load_state(OT208Machine(firmware, profile), archive)
    assert compare(machine, replay)['equal']
    reader = replay.opaque_voice_analog_nonzero_read
    run_until(replay, lambda: reader.snapshot()['completed'], quanta=40, quantum=128)
    assert reader.snapshot()['known_mask'] == 0x1F and reader.snapshot()['unknown_mask'] == 0xFFE0
    assert replay.virtual_wt_stop_cycle.snapshot()['request'] == stop['request']


def test_wired_sim_send_release_and_select_logger_keep_native_histories():
    _, _, machine = replay_seed('OT208_WIRED_SIM_PRE_SELECT_RUN', 'pre-select.ppst',
        '9f8bee137a77a05a0b46b87982453575378ff9bdf9f604ba8227cb067a6d1795')
    read = machine.diagnostic_memory_read
    assert machine.cpu.reg(15) == SIM_STATUS_PC and machine.cpu.reg(12) == 0x40001D81
    assert read(0x42E38, 2) == b'\x0C\x0C' and not machine.keypad.pressed
    assert read(0x9807A, 2) == b'\x01\x01'
    release = machine.native_key_events[-1]
    assert (release['code'], release['kind'], release['handler']) == (16, 1, 0x0802CC81)
    program = machine.audio_runtime_epochs.active.program.snapshot()
    assert program['cycle_serial'] == 7 and program['completed']
    assert program['native_queue_baseline']['am_words'][:4] == [2, 0, 13, 13]
    card, dma = machine.virtual_sim_card.snapshot(), machine.sim_dma.snapshot()
    assert card['t0_commands'] == dma['accepted_starts'] == 139
    assert card['tx'] == [0xA0, 0xA4, 0, 0, 2]
    logger = machine.opaque_sim_t0_diagnostics
    before = logger.trace_snapshot()

    def after_logger(cpu, pc, size, data):
        if logger._epoch_id == 139 and logger._completed:
            machine.pending = ('stop', 'wired_sim_select_logger_retired')
            cpu.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, after_logger, begin=SIM_DIAGNOSTIC_GATE, end=SIM_DIAGNOSTIC_GATE)
    try:
        assert machine.run(1, quantum=200) == 'wired_sim_select_logger_retired'
    finally:
        machine.uc.hook_del(hook)

    after = logger.trace_snapshot()
    assert after['current_command_epoch'] == 139 and after['completed']
    assert after['admitted_opaque_reads'] == before['admitted_opaque_reads'] + 2
    assert after['stack_writes_observed'] == before['stack_writes_observed'] + 26
    assert len(after['unknown_bytes']) == 10 and machine.cpu.reg(12) == 0x40001D81
    assert machine.virtual_sim_card.snapshot() == card and machine.sim_dma.snapshot() == dma


def test_wired_sim_stop_by_string_renders_native_sos_with_released_keys(tmp_path):
    firmware, profile, machine = replay_seed('OT208_WIRED_SIM_PRE_SELECT_RUN', 'pre-select.ppst',
        '9f8bee137a77a05a0b46b87982453575378ff9bdf9f604ba8227cb067a6d1795')
    read = machine.diagnostic_memory_read
    original_events = tuple(machine.native_key_events)
    run_until(machine, lambda: machine.display.frame_count >= 90 and read(0x712C6, 4) == b'\x22\x27\x22\x27',
        quanta=660, quantum=6000)

    frame = machine.display.last_frame
    assert sha256(frame.raw).hexdigest() == '5bea7a2e8c00153365851c3828d00500a2a81242a242ec5349e111f432e9c5e2'
    assert read(0x42E38, 2) == b'\x0C\x0C' and not machine.keypad.pressed
    assert read(0x9807A, 2) == b'\x01\x01' and read(0x96012, 1) == b'\0'
    assert tuple(machine.native_key_events) == original_events
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 143
    stop = machine.virtual_wt_stop_cycle.snapshot()
    assert stop['cycle_serial'] == 7 and stop['native_state2_observed'] and stop['issued_notifications'] == 7
    assert stop['native_call_stop']['native_packet']['parameter'] == '010006000001'
    reads = machine.opaque_voice_analog_nonzero_read.snapshot()['captured_source']
    assert reads['cycle_serial'] == 6 and reads['repeated_reads'][-1]['source']['cycle_serial'] == 7
    archive = tmp_path / 'wired-sim-outgoing.ppst'
    save_state(machine, archive)
    assert compare(machine, load_state(OT208Machine(firmware, profile), archive))['equal']


def test_wired_sim_failure_can_render_after_fresh_headset_timer_sample(tmp_path):
    firmware, profile, machine = replay_seed('OT208_WIRED_SIM_HELD_ADC_RUN', 'before-selector.ppst',
        'd9e2fac075fbf83bea1613fdeea6a1c52858f24c0d6aa02c24fa8f8b00d16d3d')
    read = machine.diagnostic_memory_read
    owner = machine.virtual_headset_adc_input
    previous = owner.snapshot()['captured_request']
    assert previous['registers'][6] == 0x0DA30000 and machine.cpu.reg(6) == 0x0DA20000
    assert read(0x9807A, 2) == b'\x01\x01' and read(0x42E38, 2) == b'\x0C\x0C'
    run_until(machine, lambda: machine.display.frame_count >= 91 and len(owner._sample_reads) == 1,
        quanta=320, quantum=4000)

    assert read(0x712C6, 4) == bytes.fromhex('32273227')
    assert sha256(machine.display.last_frame.raw).hexdigest() == '5d3b65b0a91599cdbcf01b435cae42e28edcbeb0aec6fddd89734de237192e48'
    current = owner.snapshot()
    restored_prior, = current['captured_request']['prior_conversions']
    assert restored_prior['request'] == previous
    assert current['captured_request']['descriptor_words'] == previous['descriptor_words']
    assert current['sample_reads'][0]['value'] == 400
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 143
    assert read(0x42E38, 2) == b'\x0C\x0C' and not machine.keypad.pressed
    archive = tmp_path / 'wired-sim-no-service.ppst'
    save_state(machine, archive)
    assert compare(machine, load_state(OT208Machine(firmware, profile), archive))['equal']


def test_send_release_completes_owned_native_stop_and_stores_zero():
    _, _, machine = replay_seed('OT208_SIM_CALL_EDITOR_RUN', 'visible-112.ppst',
        '466eb77595be6a90af921db48a9a40e176bba9acbcfbed4bf8f85840178e9bb8')
    read = machine.diagnostic_memory_read
    assert read(0x735C, 8) == '112\0'.encode('utf-16le')
    assert read(0x42E38, 2) == bytes([10, 10])
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 139

    machine.set_contact(8, True)
    try:
        run_until(machine, lambda: read(0x42E38, 2) == bytes([11, 11]), quanta=400, quantum=256)
    finally:
        machine.set_contact(8, False)

    def before_idle(cpu, address, width, data):
        if machine.pending is None and machine.analog_shutdown_queued_zero._request is not None:
            machine.pending = ('stop', 'actual_pre_idle_read')
            cpu.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, before_idle, begin=0x080D8EE8, end=0x080D8EE8)
    try:
        for _ in range(1200):
            result = machine.run(1, quantum=2048)
            if result != 'budget_exhausted':
                break
        assert result == 'actual_pre_idle_read'
    finally:
        machine.uc.hook_del(hook)

    stop = machine.virtual_wt_stop_cycle
    assert stop.cycle_serial == 7 and STRING_STOP in stop._pre and stop._native_state2
    assert stop.snapshot()['issued_notifications'] == 7
    assert machine.opaque_audio_off_cycle.snapshot()['completed']
    assert machine.analog_shutdown_epoch.snapshot()['low2_clear']['completed']
    assert machine.analog_shutdown_queued_zero.snapshot()['representative'] == 0
    assert read(0x712C6, 4) == bytes.fromhex('22272227')
    assert read(0x42E38, 2) == bytes([12, 12]) and not machine.keypad.pressed
    event = machine.native_key_events[-1]
    assert (event['code'], event['kind'], event['handler']) == (16, 1, 0x0802CC81)
    assert machine.keypad.edge_count == 14 and machine.native_key_event_count == 12
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 143


def test_selected_idle_read_renders_native_outgoing_screen_and_restores(tmp_path):
    firmware, profile, machine = replay_seed('OT208_SIM_CALL_PRE_IDLE_RUN', 'pre-off-read.ppst',
        '39ac9493579fd2a4ec3c09e4d0b998ce3b40896b94f8e1a037da631901b2ba20')
    assert profile.voice_audio_off_policy == 'strict' and machine.cpu.reg(15) == 0x080D8EE8
    selected = replace(profile, voice_audio_off_policy=POLICY)
    machine.profile = selected
    machine.virtual_voice_audio_off_zero.enabled = True
    before = machine.analog_audio_power_request.snapshot()
    run_until(machine, lambda: machine.display.frame_count == 86, quanta=1000, quantum=5000)
    assert machine.analog_audio_power_request.snapshot() == before
    request = machine.virtual_voice_audio_off_zero.snapshot()['captured_input']
    assert (request['tag'], request['address'], request['width'], request['value']) == (TAG, 0x80500208, 2, 0)
    assert machine.opaque_voice_afe_off_clear.snapshot()['completed']
    assert machine.board.afe.snapshot()['voice_audio_off_clear']['unknown_mask'] == 0xFFFE
    frame = machine.display.last_frame
    assert sha256(frame.raw).hexdigest() == 'f99b1e3597ef07c439c616f5a5c61b07a6745c8b32315708c75725067a3d4fee'
    assert machine.diagnostic_memory_read(frame.metadata['source_address'], len(frame.raw)) == frame.raw
    path = tmp_path / 'outgoing-sos.ppst'
    save_state(machine, path)
    restored = load_state(OT208Machine(firmware, selected), path)
    assert compare(machine, restored)['equal']
    restored.virtual_voice_audio_off_zero._request = None
    with pytest.raises((Trap, ValueError)):
        save_state(restored, tmp_path / 'missing-idle-input.ppst')


def test_strict_sim_call_leaves_full_word_read_diagnostic():
    _, _, machine = replay_seed('OT208_SIM_CALL_PRE_IDLE_RUN', 'pre-off-read.ppst',
        '39ac9493579fd2a4ec3c09e4d0b998ce3b40896b94f8e1a037da631901b2ba20')
    with pytest.raises(Trap, match='full-word power readback'):
        machine.run(1, quantum=1)
    assert machine.virtual_voice_audio_off_zero.snapshot()['captured_input'] is None
