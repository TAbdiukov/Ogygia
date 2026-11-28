"""Installed actual native call-origin stop; no contacts or injected history."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.opaque_voice_bias_reassert import GATE_PC, OpaqueVoiceBiasReassert
from ot208.program_pending_tone import KEY as PROGRAM_SOURCE, VOICE_TAG
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_service import READ_SEQUENCE
from ot208.wt_call_stop_context import FIELD, WIRED_TAG
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from phoneemu.trace import Trace


@pytest.fixture(scope='module')
def evidence():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_CALL_STOP_RUN')
    if not fw or not run:pytest.skip('external firmware and genuine pre-call-stop archive required')
    run=Path(run);path=run/'pre-stop13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='f63e456f174ad5da4a6fb07d51d32a84e9504c1a6199b07c350e744f614b1381'
    proof=json.loads((run/'proof.json').read_text());assert proof['error']is None and proof['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'pre-stop13-diagnostic.json').read_text())['settings'])
    return fw,profile,path


def phone(evidence,trace=None):
    fw,profile,path=evidence;return load_state(OT208Machine(fw,profile,trace=trace),path)


def run_to(m,pc,name):
    def boundary(uc,address,width,user):
        if m.pending is None:m.pending=('stop',name);uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=pc,end=pc)
    try:
        for _ in range(100):
            result=m.run(1,quantum=10000)
            if result!='budget_exhausted':return result
        pytest.fail('actual native continuation exhausted its bounded budget')
    finally:m.uc.hook_del(hook)


def test_wired_home_rsk_opens_native_sos_confirmation_with_voice_held(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_WIRED_NOSIM_HOME_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked firmware and wired NoSIM Home archive required')
    run = Path(directory)
    seed = run / 'next-boundary.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '9f5beaaae8b040701c2123be81b297ed2d9cf049338ebd4043a6531e5ba5a5df'
    profile = OT208Profile(**json.loads((run / 'next-frontier-diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), seed)
    row = machine.audio_runtime_epochs.active
    assert not row.stop.enabled and row.stop._pre is None
    assert row.stop._request is None and row.stop._event == 0
    profile = replace(profile, audio_cycle_policy='virtual-request-cycles')
    machine.profile = profile
    machine.audio_runtime_epochs.enabled = row.stop.enabled = row.tone.enabled = True
    read = machine.diagnostic_memory_read
    assert read(0x9807A, 2) == b'\x01\x01'
    assert read(0x42E38, 2) == b'\x06\x06'
    voice = machine.voice_dac_route_requests.snapshot()
    machine.set_contact(24, True)
    try:
        for _ in range(500):
            assert machine.run(1, quantum=512) == 'budget_exhausted'
            if read(0x42E38, 2) != b'\x06\x06':
                break
        else:
            pytest.fail('wired NoSIM RSK press never entered the native ring')
    finally:
        machine.set_contact(24, False)

    assert run_to(machine, 0x080D97C4, 'next_native_programming') == 'next_native_programming'
    stop = row.stop.snapshot()
    assert stop[FIELD]['tag'] == WIRED_TAG
    assert stop['native_state2_observed'] and stop['issued_notifications'] == 7
    assert stop['completed_native_tick_events'] == 7 and stop['captured_pending_vbi839'] is None
    assert row.off.snapshot()['completed']
    assert read(0x45BAC, 16) == bytes.fromhex('02000000000000000900000009000000')
    assert read(0x42E38, 2) == b'\x07\x08' and not machine.keypad.pressed
    assert machine.voice_dac_route_requests.snapshot() == voice
    opaque = machine.opaque_voice_analog_nonzero_read.snapshot()
    assert opaque['completed'] and not opaque['sequence_pending']
    assert (opaque['representative'], opaque['known_mask'], opaque['unknown_mask']) == (0x13, 0x1F, 0xFFE0)

    from tests.ot208_state_comparison import compare
    target = tmp_path / 'wired-before-programming.ppst'
    save_state(machine, target)
    clone = load_state(OT208Machine(firmware, profile), target)
    assert compare(machine, clone)['equal']
    receipt = clone.virtual_wt_stop_cycle._pre.pop(FIELD)
    try:
        with pytest.raises(Trap, match='lost its actual call-origin admission'):
            clone.virtual_wt_stop_cycle.validate_state()
    finally:
        clone.virtual_wt_stop_cycle._pre[FIELD] = receipt

    assert run_to(clone, 0x081880E6, 'next_native_tone_idle') == 'next_native_tone_idle'
    row = clone.audio_runtime_epochs.active
    program = row.program.snapshot()
    assert program['cycle_serial'] == 5 and program['phase'] == 'complete'
    assert program['captured_native_request'][PROGRAM_SOURCE]['tag'] == VOICE_TAG
    assert program['fir']['captured_halfwords'] == 16 and len(program['med']['captured_accesses']) == 4
    assert program['operation']['completed'] and program['captured_am_dequeue']['consumer_after'] == 10
    assert program['captured_notification']['value'] == 0x838
    assert row.tone._idle is None

    for _ in range(1500):
        assert clone.run(1, quantum=2048) == 'budget_exhausted'
        if clone.display.frame_count >= 38:
            break
    else:
        pytest.fail('wired SOS confirmation did not produce its native LCD frame')
    read = clone.diagnostic_memory_read
    assert read(0x712C6, 4) == bytes.fromhex('ee36ee36')
    assert read(0x735C, 8) == '112\0'.encode('utf-16le')
    assert sha256(clone.display.last_frame.raw).hexdigest() == 'ce07fedb13cbafb1a3a12c3db34e53715c27bd6f856080f58e68c59b240503b0'
    assert read(0x9807A, 2) == b'\x01\x01' and read(0x96012, 2) == bytes(2)
    assert not clone.keypad.pressed and read(0x42E38, 2) == b'\x08\x08'
    assert clone.native_key_events[-1]['code'] == 11 and clone.native_key_events[-1]['kind'] == 1
    assert clone.native_key_events[-1]['handler'] == 0x080B24E5
    tone = row.tone.snapshot()
    assert tone['issued_test_inputs'] == 2 and tone['recorded_native_requests'] == 1
    assert tone['native_sleep_call']['kernel_clock'] + 2 == tone['native_sleep_return']['kernel_clock']
    assert clone.voice_dac_route_requests.snapshot() == voice
    target = tmp_path / 'wired-native-confirm.ppst'
    save_state(clone, target)
    assert compare(clone, load_state(OT208Machine(firmware, profile), target))['equal']


def test_wired_yes_opens_native_sos_setup_through_fresh_audio_requests(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_WIRED_SOS_CONFIRM_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked firmware and wired NoSIM SOS confirmation archive required')
    run = Path(directory)
    seed = run / 'native-confirm.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '74f88ba8c0759421b2196674d6a45849b35f25367ab83788d5fc3bac6c8e17ca'
    profile = OT208Profile(**json.loads((run / 'diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), seed)
    read = machine.diagnostic_memory_read
    assert read(0x42E38, 2) == b'\x08\x08' and not machine.keypad.pressed
    assert read(0x712C6, 4) == bytes.fromhex('ee36ee36')
    source = machine.virtual_wt_stop_cycle.snapshot()['request']
    voice = machine.voice_dac_route_requests.snapshot()
    machine.set_contact(18, True)
    try:
        for _ in range(400):
            assert machine.run(1, quantum=512) == 'budget_exhausted'
            if read(0x42E38, 2) != b'\x08\x08':
                break
        else:
            pytest.fail('wired NoSIM Yes press never entered the native ring')
    finally:
        machine.set_contact(18, False)

    assert run_to(machine, 0x0818462E, 'native_microphone_bias_read') == 'native_microphone_bias_read'
    stops = machine.audio_runtime_epochs.epochs
    assert [row.serial for row in stops] == [4, 5]
    assert stops[0].stop.snapshot()['request'] == source
    stop = stops[1].stop.snapshot()
    assert stop[FIELD]['tag'] == WIRED_TAG and stop['request'] != source
    assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
    assert stop['native_state2_observed'] and stops[1].off.snapshot()['completed']
    assert [row.tone.snapshot()['issued_test_inputs'] for row in stops] == [2, 2]
    assert stops[1].program.snapshot()['phase'] == 'complete'
    proof = machine.opaque_voice_analog_nonzero_read.snapshot()['captured_source']
    assert proof['cycle_serial'] == 4
    assert [row['source']['cycle_serial'] for row in proof['repeated_reads']] == [5]
    assert proof['stop_request_sha256'] != proof['repeated_reads'][0]['source']['stop_request_sha256']
    assert machine.voice_dac_route_requests.snapshot() == voice
    assert not machine.keypad.pressed and read(0x42E38, 2) == b'\x0A\x0A'
    release = machine.native_key_events[-1]
    assert (release['code'], release['kind'], release['handler']) == (10, 1, 0x08080BCD)

    from tests.ot208_state_comparison import compare
    target = tmp_path / 'wired-pre-bias-read.ppst'
    save_state(machine, target)
    clone = load_state(OT208Machine(firmware, profile), target)
    assert compare(machine, clone)['equal']
    repeated = clone.opaque_voice_analog_nonzero_read._receipt['repeated_reads'][0]
    recorded = repeated['source']['stop_request_sha256']
    repeated['source']['stop_request_sha256'] = proof['stop_request_sha256']
    try:
        with pytest.raises(ValueError, match='lost its own native stop source'):
            clone.opaque_voice_analog_nonzero_read.validate_state()
    finally:
        repeated['source']['stop_request_sha256'] = recorded

    observed = []

    def during_echo(cpu, address, width, data):
        control = clone._active_opaque_control
        assert isinstance(control, OpaqueVoiceBiasReassert) and control.sequence_pending
        with pytest.raises(ValueError, match='opaque'):
            save_state(clone, tmp_path / 'invalid-live-bias.ppst')
        observed.append(control)

    hook = clone.uc.hook_add(UC_HOOK_CODE, during_echo, begin=0x08184630, end=0x08184630)
    try:
        assert run_to(clone, GATE_PC, 'bias_r1_overwritten') == 'bias_r1_overwritten'
    finally:
        clone.uc.hook_del(hook)
    control, = observed
    assert clone._active_opaque_control is None
    assert control.board_store and control.global_store and control.timer_read
    assert clone.vapdn_authored_word() == (0x24, 0x3F)
    assert clone.voice_dac_route_requests.snapshot() == voice

    for _ in range(1200):
        assert clone.run(1, quantum=2048) == 'budget_exhausted'
        if clone.display.frame_count >= 41:
            break
    else:
        pytest.fail('wired outgoing SOS did not produce its native LCD frame')
    read = clone.diagnostic_memory_read
    assert read(0x712C6, 4) == bytes.fromhex('22272227')
    assert read(0x42E38, 2) == b'\x0A\x0A' and not clone.keypad.pressed
    assert read(0x9807A, 2) == b'\x01\x01' and read(0x96012, 2) == bytes(2)
    assert sha256(clone.display.last_frame.raw).hexdigest() == 'f5b2c4e0670cdad3d98b6b2dfce3ad75b01b26d782090f2191496a20467819a3'
    stops = clone.audio_runtime_epochs.epochs
    assert [row.serial for row in stops] == [4, 5, 6]
    assert all(row.stop.snapshot()['issued_notifications'] == 7 for row in stops)
    assert stops[-1].stop.snapshot()[FIELD]['native_packet']['parameter'] == '010006000001'
    proof = clone.opaque_voice_analog_nonzero_read.snapshot()['captured_source']
    assert [row['source']['cycle_serial'] for row in proof['repeated_reads']] == [5] + [6] * 8
    target = tmp_path / 'wired-native-outgoing.ppst'
    save_state(clone, target)
    assert compare(clone, load_state(OT208Machine(firmware, profile), target))['equal']


def budgets(m):
    stops=(m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service,
        *(r.stop for r in m.audio_runtime_epochs.epochs))
    starts=(m.virtual_keytone_start,m.virtual_second_keytone_start,m.virtual_keytone_cycle,
        *(r.tone for r in m.audio_runtime_epochs.epochs))
    return deepcopy(([{k:s.snapshot().get(k)for k in('request','issued_notifications','virtual_inputs',
        'completed_native_tick_events','native_state2_observed')}for s in stops],
        [{k:t.snapshot().get(k)for k in('request','idle_input','native_sleep_call','native_sleep_return',
            'start_reply','issued_test_inputs')}for t in starts]))


def test_actual_native_pre_store_commit_preserves_the_normal_deadline_archive_gate(evidence,tmp_path):
    from tests.ot208_state_comparison import compare
    m=phone(evidence);prior=budgets(m);voice=deepcopy(m.voice_dac_route_requests.snapshot())
    assert run_to(m,0x080E90D0,'actual_call_stop_commit')=='actual_call_stop_commit'
    o=m.audio_runtime_epochs.active.stop
    assert o.cycle_serial==13 and o._request['frame_sp']==0x27FEC and o._saw_store
    assert o._event==0 and m.diagnostic_memory_read(0x12748,2)==b'\x03\x01'
    assert o._request['native_call_stop_sha256']is not None and o._pre['native_call_stop']['packet_hex']=='252441007c150000ec09010000000000'
    with pytest.raises(ValueError,match='deadline_gate'):save_state(m,tmp_path/'unsupported-armed.ppst')
    for _ in range(16):
        if not m.deadline_gate.active:break
        assert m.run(1,quantum=1)=='budget_exhausted'
    else:pytest.fail('native scheduling did not retire its armed transition')
    assert o._event==1 and o._stage==0 and m.native_key_event_count==22 and not m.keypad.pressed
    after=budgets(m)
    assert after[0][:-1]==prior[0]and after[1][:-1]==prior[1]
    assert m.voice_dac_route_requests.snapshot()==voice
    target=tmp_path/'scheduled-call-stop.ppst';save_state(m,target)
    clone=load_state(OT208Machine(evidence[0],evidence[1]),target);assert compare(m,clone)['equal']


@pytest.fixture(scope='module')
def pre_off(evidence,tmp_path_factory):
    output=tmp_path_factory.mktemp('native-call-stop-trace');trace=Trace(output,categories='mmio')
    m=phone(evidence,trace);prior=budgets(m);analog=deepcopy(m.analog_audio_power_request.snapshot())
    voice=deepcopy(m.voice_dac_route_requests.snapshot())
    assert run_to(m,0x080D9856,'actual_call_stop_pre_off')=='actual_call_stop_pre_off'
    trace.close()
    rows=[json.loads(line)for line in(output/'trace.jsonl').read_text().splitlines()]
    reads=[(r['address'],r['pc'],r['width'],r['value'])for r in rows if r.get('category')=='mmio'
        and r.get('event')=='access'and r.get('direction')=='read'
        and(r.get('address'),r.get('pc'))in[(a,pc)for a,pc,v in READ_SEQUENCE]]
    assert reads==[(a,pc,2,(2 if event<6 else 0)if value is None else value)
        for event in range(7)for a,pc,value in READ_SEQUENCE]
    return m,prior,analog,voice


def test_actual_seven_notifications_and42_reads_reach_retained_am2_without_fake839(pre_off,evidence,tmp_path):
    from tests.ot208_state_comparison import compare
    m,prior,analog,voice=pre_off;o=m.audio_runtime_epochs.active.stop
    assert o._event==o._completed==o._stage==7 and len(o._inputs)==7
    assert [r['control']for r in o._inputs]==[2]*6+[0]
    assert o._request is not None and o._native_clear is not None and o._control_stop is not None
    assert o._vbi_stop is None and o._native_state2 is False and not m.audio_runtime_epochs.active.off._issued
    assert m.diagnostic_memory_read(0x45BAC,16)==bytes.fromhex('02000000000000001b0000001b000000')
    assert m.diagnostic_memory_read(0x45B7C,8)==bytes.fromhex('1800000017000000')
    assert m.diagnostic_memory_read(0x45B9C,8)==bytes.fromhex('0802508013000000')
    assert m.analog_audio_power_request.snapshot()==analog and m.voice_dac_route_requests.snapshot()==voice
    after=budgets(m);assert after[0][:-1]==prior[0]and after[1][:-1]==prior[1]
    assert not m.keypad.pressed and m.native_key_event_count==22 and m.display.frame_count==58
    assert m.board.sherif.word_known_mask(0x5800037E)==3
    target=tmp_path/'actual-call-pre-off.ppst';save_state(m,target)
    clone=load_state(OT208Machine(evidence[0],evidence[1]),target);assert compare(m,clone)['equal']


@pytest.mark.parametrize('kind',['receipt','tag','queue','request','authority'])
def test_installed_creator_rejects_lost_or_changed_call_provenance(pre_off,tmp_path,monkeypatch,kind):
    m=pre_off[0];o=m.audio_runtime_epochs.active.stop
    if kind=='authority':
        field=m.analog_audio_power_request._voice_dac_route
        record=deepcopy(field);record['proof']['tone_request_sha256']='0'*64
        monkeypatch.setattr(m.analog_audio_power_request,'_voice_dac_route',record)
    elif kind=='request':
        record=deepcopy(o._request);record['native_call_stop_sha256']='0'*64;monkeypatch.setattr(o,'_request',record)
    else:
        record=deepcopy(o._pre)
        if kind=='receipt':record.pop('native_call_stop')
        elif kind=='tag':record['native_call_stop']['tag']='unowned'
        else:record['native_call_stop']['register_queue_before_hex']='00'*40
        monkeypatch.setattr(o,'_pre',record)
    with pytest.raises((Trap,ValueError)):save_state(m,tmp_path/(kind+'.ppst'))


PROMPT_PIXELS = '4a82a43dba42ec3ef125f954c27af2401b7464c9fa1f241eb46ca432e65fca55'
EARLY_SOS_SEEDS = {
    2: ('no-control', 'b1db3c2f0df8eba04aaec3353736d590419c8f34d70f192084deddc0a96fa24f'),
    3: ('yes-control', '0d32949058303fd117275983e681b594e122290472debfb230ba95113f8ccd17'),
}


@pytest.mark.parametrize('serial,yes', [(2, False), (2, True), (3, True)])
def test_early_no_sim_sos_choices_execute_native_handlers_and_restore(serial, yes, tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    evidence_root = os.environ.get('OT208_EARLY_NOSIM_SOS_RUN')
    if not firmware or not evidence_root:
        pytest.skip('external unlocked firmware and genuine early SOS confirmation saves required')
    directory, digest = EARLY_SOS_SEEDS[serial]
    run = Path(evidence_root) / directory
    seed = run / 'prompt.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == digest
    profile = OT208Profile(**json.loads((run / 'prompt-settings.json').read_text()))
    machine = load_state(OT208Machine(firmware, profile), seed)
    source = machine.opaque_voice_analog_nonzero_read
    assert machine.virtual_sim_card is None and not machine.keypad.pressed
    assert machine.read(0x712C6, 4) == bytes.fromhex('ee36ee36')
    assert machine.read(0x735C, 8) == '112\0'.encode('utf-16le')
    assert sha256(machine.display.last_frame.raw).hexdigest() == PROMPT_PIXELS
    assert source._receipt is None
    assert machine.audio_runtime_epochs.active.stop._request is None
    before = len(machine.native_key_events)

    contact, screen, pixels = (
        (18, bytes.fromhex('22272227'), '7e08ba524c7e4bec0410e72ac35f64fe0c1884a5a795b3e721607e38b65ead2b')
        if yes else
        (24, bytes.fromhex('e536e536'), 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'))
    tick = machine.device_clock()
    machine.set_contact(contact, True)
    released = False
    for _ in range(16000):
        assert machine.run(1, quantum=512) == 'budget_exhausted'
        if not released and machine.device_clock() - tick >= 640000:
            machine.set_contact(contact, False)
            released = True
        if (released and machine.read(0x712C6, 4) == screen
                and sha256(machine.display.last_frame.raw).hexdigest() == pixels):
            break
    else:
        pytest.fail('the native SOS choice did not reach its expected rendered screen')
    ring = machine.read(0x42E38, 2)
    assert ring[0] == ring[1]
    handler = 0x08080B9D if yes else 0x080B24B9
    events = list(machine.native_key_events)[before:]
    assert [(row['code'], row['kind'], row['handler']) for row in events] == [
        (10 if yes else 11, 0, handler), (10 if yes else 11, 1, handler + (0x30 if yes else 0x2C))]
    receipt = source.snapshot()['captured_source']
    assert receipt['cycle_serial'] == serial
    assert [row['stage'] for row in receipt['early_keytone']] == [
        'idle', 'pre', 'store', 'poll', 'sleep', 'wake', 'reply']
    assert len(receipt['early_fir_writes']) == 16 and len(receipt['early_med_writes']) == 2
    first_stop = (machine.virtual_second_wt_stop_service if serial == 2 else machine.virtual_third_wt_stop_service)
    tested = [first_stop]
    if yes:
        assert receipt['repeated_reads'][-1]['source']['cycle_serial'] == serial + 1
        tested.append(machine.virtual_third_wt_stop_service if serial == 2
                      else machine.audio_runtime_epochs.active.stop)
    for stop in tested:
        state = stop.snapshot()
        assert state['native_state2_observed'] and state['completed_native_tick_events'] == 7
        assert state['captured_pending_vbi839'] is None
    archive = tmp_path / 'early-sos.ppst'
    save_state(machine, archive)
    restored = load_state(OT208Machine(firmware, profile), archive)
    assert restored.read(0x712C6, 4) == screen
    assert sha256(restored.display.last_frame.raw).hexdigest() == pixels
    assert restored.opaque_voice_analog_nonzero_read.snapshot() == source.snapshot()
