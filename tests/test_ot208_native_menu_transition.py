"""Real warm Home -> native Menu-opties through a released internal OK contact."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


HOME_SHA = 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
MENU_SHA = '54a3bb9f6b44c9cc762483252ffe3bc2913fa3fb2d5404acac47de6eca671163'
ARCHIVES = {
    'native-warm-home.ppst': '71fb0ddfcc44b21068e220e8dcbc23b48e0083be2f1a8440a4d910a43bbf8ffa',
    'native_menu_candidate.ppst': '188ed3ff8940193dba313785cf9480d9cfff02dc2288938ef58d76ba2d65aac3',
}


@pytest.fixture(scope='module')
def evidence():
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_NATIVE_MENU_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked image and genuine warm Home/Menu capture required')
    directory = Path(directory)
    for name, expected in ARCHIVES.items():
        assert sha256((directory / name).read_bytes()).hexdigest() == expected
    proof = json.loads((directory / 'proof.json').read_text())
    assert proof['result'] == 'native_menu_candidate' and proof['error'] is None
    assert proof['source_changes'] == [] and proof['archive_refusals'] == []
    assert all(proof[k] is False for k in ('guest_patches', 'history_reconstruction',
        'desktop_automation', 'physical_keyboard'))
    profile = OT208Profile(**json.loads((directory / 'native_menu_candidate-diagnostic.json').read_text())['settings'])
    return firmware, directory, profile, proof


def load(evidence, name):
    return load_state(OT208Machine(evidence[0], evidence[2]), evidence[1] / name)


def radio_history(m):
    requests = m.dsp_runtime_request.snapshot()
    return deepcopy((requests['requests'], requests['pending_request_count'],
        m.virtual_receive_job_underflow.snapshot(), m.virtual_receive_underflow.snapshot(),
        m.virtual_deferred_receive_underflow.snapshot()))


def test_real_menu_pixels_follow_the_original_ok_handlers_and_released_matrix(evidence):
    m = load(evidence, 'native_menu_candidate.ppst')
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (206854885, 470108112, 0x080B5C62)
    assert m.display.frame_count == 56 and struct.unpack('<2H', m.read(0x712C6, 4)) == (0x36E4, 0x36E4)
    assert m.display.last_frame.raw == (evidence[1] / 'native_menu_candidate.rgb565').read_bytes()
    assert sha256(m.display.last_frame.raw).hexdigest() == MENU_SHA
    assert Image.open(evidence[1] / 'native_menu_candidate.png').convert('RGB').tobytes() == m.display.last_frame.rgb
    assert m.native_key_event_count == 20
    assert [(e['sequence'], e['code'], e['kind'], e['handler'], e['pc']) for e in list(m.native_key_events)[-2:]] == [
        (19, 20, 0, 0x08080B9D, 0x0801F1B6), (20, 20, 1, 0x08080BCD, 0x0801F1B6)]
    assert not m.keypad.pressed and m.read(0x42E38, 2) == bytes((22, 22))
    contacts = [e for e in evidence[3]['events'] if e['name'] == 'internal_contact']
    assert [(e['contact'], e['pressed_input'], e['cpu']) for e in contacts] == [
        (15, True, 205770418), (15, False, 205773418)]
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 8208
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 2740


def test_real_menu_archive_roundtrips_and_runs_256_native_steps(evidence, tmp_path):
    m = load(evidence, 'native_menu_candidate.ppst')
    target = tmp_path / 'complete-native-menu.ppst'
    save_state(m, target)
    clone = load_state(OT208Machine(evidence[0], evidence[2]), target)
    assert compare(m, clone)['equal']
    for _ in range(256):
        assert m.run(1, quantum=1) == clone.run(1, quantum=1) == 'budget_exhausted'
    assert compare(m, clone)['equal']


def test_native_ok_replay_from_genuine_home_preserves_old_radio_budgets(evidence):
    m = load(evidence, 'native-warm-home.ppst')
    assert (m.instruction_clock(), m.device_clock()) == (205770418, 468408224)
    assert sha256(m.display.last_frame.raw).hexdigest() == HOME_SHA
    before = radio_history(m)
    ring = m.read(0x42E39, 1); released = None; start = m.instruction_clock()
    m.set_contact(15, True)
    while m.instruction_clock() - start < 4000000:
        assert m.run(1, quantum=1000) == 'budget_exhausted'
        if released is None and m.read(0x42E39, 1) != ring:
            m.set_contact(15, False); released = m.instruction_clock()
        if (released is not None and m.instruction_clock() - released > 200000
                and m.native_key_event_count > 18 and m.display.frame_count > 53
                and struct.unpack('<2H', m.read(0x712C6, 4)) != (0x36E5, 0x36E5)
                and sha256(m.display.last_frame.raw).hexdigest() != HOME_SHA):
            break
    else:
        pytest.fail('original released OK contact did not produce a native changed menu frame')
    assert released == 205773418 and (m.instruction_clock(), m.device_clock()) == (206854885, 470108112)
    assert sha256(m.display.last_frame.raw).hexdigest() == MENU_SHA
    assert not m.keypad.pressed and m.read(0x42E38, 2) == bytes((22, 22))
    assert radio_history(m) == before


def test_actual_settings_page_retains_native_ring_wrap_and_independent_audio_epochs(evidence):
    value = os.environ.get('OT208_NATIVE_SETTINGS_RUN')
    if not value:
        pytest.skip('external genuine native Settings continuation required')
    directory = Path(value); path = directory / 'native-settings-menu.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '4da29de35a2d7a9b1290cf4d3fe47e8c557875d6e3b53ab626e77257c399db41'
    proof = json.loads((directory / 'proof.json').read_text())
    assert proof['result'] == 'native_settings_candidate' and proof['error'] is None
    assert proof['source_changes'] == [] and proof['archive_refusals'] == []
    assert all(proof[k] is False for k in ('guest_patches', 'history_reconstruction',
        'desktop_automation', 'physical_keyboard'))
    m = load_state(OT208Machine(evidence[0], evidence[2]), path)
    assert (m.instruction_clock(), m.device_clock()) == (210263195, 485693224)
    assert struct.unpack('<2H', m.read(0x712C6, 4)) == (0x2329, 0x2329)
    assert m.display.frame_count == 77
    assert sha256(m.display.last_frame.raw).hexdigest() == '5431e42ccde39c251cbbe9c9857a0c88100328c352eae8334190dc1b284f0773'
    assert Image.open(directory / 'native-settings-menu.png').convert('RGB').tobytes() == m.display.last_frame.rgb
    assert [(e['code'], e['kind'], e['handler']) for e in list(m.native_key_events)[-6:]] == [
        *[(13, 0, 0x08068861)] * 4, (20, 0, 0x08080B9D), (20, 1, 0x0801BFA5)]
    assert m.native_key_event_count == 26 and m.read(0x42E38, 2) == bytes(2) and not m.keypad.pressed
    assert [(e['contact'], e['pressed']) for e in list(m.keypad.recent_edges)[-10:]] == [
        *[(3, True), (3, False)] * 4, (15, True), (15, False)]
    assert [row.serial for row in m.audio_runtime_epochs.epochs] == list(range(4, 17))
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 8208
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 2740
