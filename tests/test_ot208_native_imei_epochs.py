"""Genuine native *#06# response and five independently retained audio epochs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import zipfile

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


def test_six_and_final_hash_display_imei_with_live_application_timer():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    saved = os.environ.get('OT208_NATIVE_IMEI_BEFORE_SIX_STATE')
    if not firmware or not saved:
        pytest.skip('external firmware and a native pre-6 editor state are required')
    path = Path(saved)
    settings = json.loads(path.with_name('before-six-settings.json').read_bytes())
    machine = load_state(OT208Machine(firmware, OT208Profile(**settings)), path)
    assert not machine.keypad.pressed
    assert machine.diagnostic_memory_read(0x735C, 8) == '*#0\0'.encode('utf-16le')
    assert machine.read(0x42E38, 2) == b'\x06\x06'
    start = machine.device_clock()
    edges = [(0, 22, True), (640000, 22, False),
             (7040000, 21, True), (7680000, 21, False)]
    edge = 0
    frame_hash = '03f7e5f075252e0607db0e458d2aaae1fd492a73217433928da489316375d9f1'
    for _ in range(12000):
        if edge < len(edges):
            delay, contact, pressed = edges[edge]
            if machine.device_clock() - start >= delay:
                machine.set_contact(contact, pressed)
                edge += 1
        assert machine.run(1, quantum=512) == 'budget_exhausted'
        if (edge == len(edges) and machine.read(0x42E38, 2) == b'\x0a\x0a'
                and sha256(machine.display.last_frame.raw).hexdigest() == frame_hash):
            break
    else:
        pytest.fail('native IMEI frame did not follow the released 6 and Hash contacts')

    assert not machine.keypad.pressed
    assert machine.diagnostic_memory_read(0x735C, 12) == '*#06#\0'.encode('utf-16le')
    epoch = machine.audio_runtime_epochs.epochs[0]
    ff = epoch.power.ff_snapshot()['captured_request']
    assert ff['proof']['native_timer_entry'] == 0x2F5DC
    assert epoch.tone.snapshot()['issued_start_replies'] == 1


@pytest.fixture(scope='module')
def actual():
    fw,path,seed=(os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE','OT208_NATIVE_IMEI_STATE','OT208_NATIVE_HASH_PRIOR_STATE'))
    if not all((fw,path,seed)):pytest.skip('external image, genuine IMEI response state and original Hash seed required')
    p=Path(path);proof=json.loads(p.with_name('proof.json').read_text())
    assert proof['accepted'] is True and proof['result']=='native_imei_response_return'
    assert proof['source_changes']==[] and proof['guest_patches'] is False and proof['history_reconstruction'] is False
    assert proof['desktop_automation'] is False and proof['physical_keyboard'] is False
    assert proof['seed_sha256']==sha256(Path(seed).read_bytes()).hexdigest()
    d=json.loads(p.with_name('hash-final-diagnostic.json').read_text());profile=OT208Profile(**d['settings'])
    m=load_state(OT208Machine(fw,profile),p)
    return fw,p,proof,m


def test_actual_native_imei_handlers_rendered_payload_and_released_internal_matrix(actual):
    _,p,proof,m=actual
    assert m.cpu.reg(15)==0x080690AA and m.instruction_clock()==203979993 and m.device_clock()==465100744
    assert [(row['event'],row['pc']) for row in proof['events']]==[
        ('native_secret_06_handler',0x0804395C),('native_imei_response',0x08069020),('native_imei_response_return',0x080690AA)]
    assert [(row['label'],row['contact']) for row in proof['contacts']]==[('zero',0),('six',22),('hash-final',21)]
    assert not m.keypad.pressed
    assert m.diagnostic_memory_read(0x735C,12)=='*#06#\0'.encode('utf-16le')
    text='IMEI:135790246811222\nSVN:010 01\0'.encode('utf-16le')
    assert m.diagnostic_memory_read(0x7147C,len(text))==text
    assert m.display.frame_count==47 and m.display.last_frame.raw==(p.parent/'lcd.rgb565').read_bytes()


def test_actual_five_audio_epochs_retain_separate_budgets_masks_and_ordered_authority(actual):
    _,_,proof,m=actual
    manager=m.audio_runtime_epochs
    assert proof['epochs']==5 and [row.serial for row in manager.epochs]==[4,5,6,7,8]
    ordinals=[];requests=[]
    for row in manager.epochs:
        stop,tone=row.stop.snapshot(),row.tone.snapshot()
        assert stop['issued_notifications']==stop['completed_native_tick_events']==7
        assert [event['control'] for event in stop['virtual_inputs']]==[2]*6+[0]
        assert stop['native_state2_observed'] is True
        assert row.off._completed and row.shutdown._low2_done and row.program._phase=='complete'
        assert tone['issued_idle_inputs']==tone['issued_start_replies']==1 and tone['issued_test_inputs']==2
        assert tone['request']['cycle_serial']==row.serial and row.program.cycle_serial==row.serial+1
        ordinals.append(tone['request']['write_ordinal']);requests.append(tone['request']['frame_sha256']+str(ordinals[-1]))
    assert ordinals==sorted(set(ordinals)) and len(set(requests))==5
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs']==1
    assert all(owner.snapshot()['issued_notifications']==7 for owner in
        (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service))
    assert all(owner.snapshot()['issued_test_inputs']==2 for owner in
        (m.virtual_keytone_start,m.virtual_second_keytone_start,m.virtual_keytone_cycle))
    analog=m.analog_audio_power_request.snapshot()
    assert [row['cycle_serial'] for row in analog['captured_shutdown_cycle_low2']]==list(range(3,9))
    assert [row['proof']['cycle_serial'] for row in analog['captured_keytone_cycle_outputs']]==[n for n in range(3,9) for _ in range(2)]
    assert analog['partial_control_word']==dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
    assert m.board.sherif.word_known_mask(0x5800037E)==3
    assert m.dsp_runtime_request.snapshot()['pending_request_count']==2740
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==8208


def test_actual_five_epoch_imei_whole_state_roundtrips_and_preserves_explicit_bpi_unknown(actual,tmp_path):
    fw,_,_,m=actual
    assert m.bpi.output is None  # Old archive omission remains UNKNOWN, never reconstructed.
    target=tmp_path/'native-imei-complete.ppst';save_state(m,target)
    with zipfile.ZipFile(target) as archive:
        manifest=json.loads(archive.read('manifest.json'))
    node=next(node for node in manifest['graph']['nodes'] if node.get('cls')=='ot208.bpi.BPIRegisters')
    assert 'output' in node['attrs'] and node['attrs']['output'] is None
    restored=load_state(OT208Machine(fw,m.profile),target)
    result=compare(m,restored)
    assert result['equal'],result['differences']
    assert len(restored.audio_runtime_epochs.epochs)==5 and restored.bpi.output is None
