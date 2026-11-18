"""Genuine NoSIM headset VoiceOn callback ancestry; no new input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from phoneemu.errors import Trap
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.voice_dac_route_requests import VAPDN, ROUTE_PC
from ot208 import voice_dac_standalone as standalone
from ot208.virtual_wt_stop_service import _digest
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_voice_dac_standalone import f, route


@pytest.fixture(scope='module')
def actual():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_HEADSET_VOICE24_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and genuine7957 NoSIM headset pre24 required')
    root = Path(directory); path = root / 'pre-vapdn24.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '7957d65ff6182d7a9686fa2a7904e54f52c64ad447d5c3f9d5cb9faa9cdd1627'
    proof = json.loads((root / 'pre-vapdn24.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    assert proof['archive']['roundtrip']['equal'] is True
    profile = OT208Profile(**json.loads((root / 'pre-vapdn24-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (202328073, 454991488, ROUTE_PC)
    return m


def test_real_headset_callback_consumer8_derives_its_owned_frame(f):
    before = deepcopy(f.sources), deepcopy(f.analog)
    proof, request, ancestry = standalone.identities(f.image, f.sources)
    assert ancestry['am_queue_words'][2:4] == [8, 8]
    assert request['registers'][3] == 4
    expected = (0, 0x08184E05, 8, 4, 0x45BAC, 0x080D977F)
    assert f.sources['limiter']['captured_source']['frame_sha256'] == sha256(struct.pack('<6I', *expected)).hexdigest()
    assert proof['tag'] == standalone.TAG
    assert route(f)
    assert f.owner._route['proof'][standalone.KEY] == proof
    assert f.owner._route['proof']['register_queue'][:2] == (9, 8)
    assert f.owner._route['proof']['am_queue'][:4] == (0x12, 0, 8, 8)
    assert f.backing[VAPDN] == 0x24 and f.owner._analog_request is None
    assert (f.sources, f.analog) == before
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['old4-seal', 'wrong-r3', 'wrong-r4', 'counter', 'counter-bool',
    'callback', 'argument', 'ancestry-seal', 'frame-sp', 'frame-code', 'extra-source'])
def test_headset_callback_cannot_borrow_another_consumed_frame(f, bad):
    source = f.sources['limiter']['captured_source']; ancestry = source[standalone.KEY]
    request = f.sources['voice']['captured_requests'][0]
    if bad == 'old4-seal': source['frame_sha256'] = sha256(struct.pack('<6I', 0, 0x08184E05, 4, 4, 0x45BAC, 0x080D977F)).hexdigest()
    elif bad in ('wrong-r3', 'wrong-r4'):
        regs = list(request['registers']); regs[3 if bad == 'wrong-r3' else 4] ^= 1
        request['registers'] = tuple(regs)
        source['voice_request_sha256'] = ancestry['voice_request_sha256'] = _digest(request)
        ancestry['evidence_sha256'] = _digest({k: v for k, v in ancestry.items() if k != 'evidence_sha256'})
    elif bad == 'counter': ancestry['am_queue_words'][2:4] = [7, 7]
    elif bad == 'counter-bool': ancestry['am_queue_words'][2:4] = [True, True]
    elif bad == 'callback': ancestry['am_queue_words'][18] ^= 2
    elif bad == 'argument': ancestry['am_queue_words'][19] = 1
    elif bad == 'ancestry-seal': ancestry['evidence_sha256'] = '0' * 64
    elif bad == 'frame-sp': source['frame_sp'] += 4
    elif bad == 'frame-code': source['native_code_sha256'][0] = '0' * 64
    else: f.sources['stop'] = {}
    old = deepcopy(f.backing)
    with pytest.raises((Trap, ValueError)): route(f)
    assert f.backing == old and f.owner._route is None


def test_retained_headset_frame_is_not_reread_after_callback_return(f):
    assert route(f); before = f.owner.snapshot()
    f.owner._read = lambda *args: pytest.fail('retained route reread expired callback data')
    f.owner.validate_state()
    view = f.owner.snapshot(); view['captured_route']['proof']['native_frame'] = ()
    assert f.owner.snapshot() == before


def test_installed_native_headset24_and_complete_state(actual, tmp_path):
    m = actual
    owners = (m.analog_audio_power_request, m.voice_analog_bias_request, m.voice_afe_requests,
        m.opaque_voice_limiter_bit0, m.virtual_headset, m.virtual_headset_adc_input, m.keypad)
    before = deepcopy(tuple(o.snapshot() for o in owners))
    ram = m.diagnostic_memory_read(0, 0x100000) + m.diagnostic_memory_read(0x40000000, 0xA000)
    keys = m.native_key_event_count
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (202328074, 454991489, ROUTE_PC + 2)
    assert tuple(o.snapshot() for o in owners) == before
    assert m.native_key_event_count == keys and m.virtual_sim_card is None
    assert ram == m.diagnostic_memory_read(0, 0x100000) + m.diagnostic_memory_read(0x40000000, 0xA000)
    assert m.board.config[VAPDN] == 0x24
    assert m.voice_dac_route_requests._analog_request is None
    path = tmp_path / 'headset24.ppst'; save_state(m, path)
    clone = load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], m.profile), path)
    comparison = compare(m, clone)
    assert comparison['equal'], comparison['differences']
    assert clone.voice_dac_route_requests._source.__self__ is clone
    assert clone.voice_dac_route_requests._analog.__self__ is clone.analog_audio_power_request


def test_native_wired_nosim_home_pixels_handlers_and_full_state(tmp_path):
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WIRED_NOSIM_HOME_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and genuine native wired NoSIM Home capture required')
    from PIL import Image
    root = Path(directory); path = root / 'next-boundary.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '9f5beaaae8b040701c2123be81b297ed2d9cf049338ebd4043a6531e5ba5a5df'
    proof = json.loads((root / 'next-frontier.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    assert proof['result'] == 'native_no_sim_wired_home'
    assert proof['keypad_unchanged'] is proof['native_keys_unchanged'] is True
    assert proof['ready_seen'] == [dict(pc=0x0801C642, cpu=203672982, device=489249559)]
    assert proof['archive']['roundtrip']['equal'] is True
    profile = OT208Profile(**json.loads((root / 'next-frontier-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.display.frame_count) == (203673087, 489249664, 34)
    assert m.diagnostic_memory_read(0x712C6, 4) == bytes.fromhex('e536e536')
    assert struct.unpack('<2I', m.diagnostic_memory_read(0x712D0, 8)) == (0x0801C53D, 0x08021995)
    assert int.from_bytes(m.diagnostic_memory_read(0xA0300, 4), 'little') == 0x0801C259
    assert int.from_bytes(m.diagnostic_memory_read(0xA030C, 4), 'little') == 0x08051E65
    assert m.diagnostic_memory_read(0x42E38, 2) == bytes([6, 6]) and not m._pending_contact_irq
    assert m.virtual_sim_card is None and not m.keypad.pressed
    assert m.native_key_event_count == 5 and m.keypad.edge_count == 8
    assert m.diagnostic_memory_read(0x96012, 2) == bytes(2)
    frame = m.display.last_frame
    assert frame.metadata['source_address'] == 0x59CE0 and frame.metadata['native_key_event_count'] == 5
    assert sha256(frame.raw).hexdigest() == '68e4367c78d4919b2f142f32391de543c7e1a123bfeffc2fe750cac30008daf0'
    assert sha256(frame.rgb).hexdigest() == '06c8cc8320e4427a03fd9066df7a94e0ed5a4fa3a7911f1e2f0e2a66443bc44a'
    assert m.diagnostic_memory_read(0x59CE0, len(frame.raw)) == frame.raw == (root / 'native-frame.raw').read_bytes()
    assert Image.open(root / 'native-frame.png').convert('RGB').tobytes() == frame.rgb
    assert len(m.virtual_headset_adc_input._sample_reads) == 1
    assert m.virtual_headset_adc_input._publication['value'] == 400
    assert [r['value'] for r in m.voice_analog_bias_request._requests] == [0x20, 0x20, 0]
    headset = m.virtual_headset.snapshot()
    assert headset['requested_connected'] is headset['virtual_connected'] is True
    assert len(headset['host_actions']) == len(headset['events']) == 1
    assert headset['events'][0]['native_completion'] is not None
    route = m.voice_dac_route_requests.snapshot()
    assert route['mcu_vapdn_requests'] == route['mcu_analog_requests'] == 1
    assert m.analog_audio_power_request.snapshot()['partial_control_word'] == dict(representative=0x13, known_mask=0x1F, unknown_mask=0xFFE0)
    path = tmp_path / 'wired-home.ppst'; save_state(m, path)
    clone = load_state(OT208Machine(firmware, profile), path)
    assert compare(m, clone)['equal']
    for phone in (m, clone):
        start = phone.instruction_clock()
        while phone.instruction_clock() - start < 256:
            assert phone.run(1, quantum=256 - (phone.instruction_clock() - start)) == 'budget_exhausted'
        assert phone.instruction_clock() == start + 256
        assert len(phone.virtual_headset_adc_input._sample_reads) == 1
        assert phone.keypad.edge_count == 8 and not phone.keypad.pressed
    assert compare(m, clone)['equal']
