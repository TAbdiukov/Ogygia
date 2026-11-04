"""Actual NoSIM first headset FF; no new ADC or output credit."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.headset_route_analog_ff_request import PORT, STORE_PC
from ot208.headset_route_ff_context import TAG, REG_QUEUE, AM_QUEUE, FOLLOWUP_QUEUE, followup_queue_proof


@pytest.fixture(scope='module')
def genuine_cycle3_ff(tmp_path_factory):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NOSIM_HEADSET_FF_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and genuine NoSIM3d8c pre-FF archive required')
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state, save_state
    root = Path(directory); seed = root / 'pre-headset-ff.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '3d8cc635dd243cecef2acac0d68b2b1b46bdd0f232ea3a75f7d34115a49503b2'
    profile = OT208Profile(**json.loads((root / 'pre-ff-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), seed)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (201062875, 452109061, STORE_PC)
    owner = m.headset_route_analog_ff_request
    assert owner._request is owner._followup_request is None
    old_owners = (m.analog_audio_power_request, m.voice_analog_bias_request,
        m.virtual_headset, m.virtual_headset_adc_input, m.keytone_power_output_cycle,
        m.keypad, m.interrupts)
    assert m.virtual_sim_card is None
    old = deepcopy(tuple(o.snapshot() for o in old_owners))
    keys = m.native_key_event_count
    ram = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    assert owner.claims_pending_native_output(PORT, 2, 0xFF, pc=STORE_PC, sp=m.cpu.reg(13))
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == STORE_PC + 2
    assert tuple(o.snapshot() for o in old_owners) == old
    assert m.native_key_event_count == keys
    assert m.diagnostic_memory_read(0, len(ram)) == ram
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    owner.validate_state()
    path = tmp_path_factory.mktemp('nosim-headset-first-ff') / 'after-ff.ppst'
    save_state(m, path)
    return firmware, profile, m, path


def test_genuine_first_ff_preserves_cycle3_and_single_unspent_adc(genuine_cycle3_ff):
    _, _, m, _ = genuine_cycle3_ff
    owner = m.headset_route_analog_ff_request; row = owner._request
    assert (m.instruction_clock(), m.device_clock()) == (201062876, 452109062)
    assert {k: row[k] for k in ('address', 'width', 'value', 'pc')} == dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
    assert row['proof']['native_queue_protocol'] == TAG
    assert row['proof']['native_register_queue'] == REG_QUEUE
    assert row['proof']['native_am_queue'] == AM_QUEUE
    assert owner._followup_request is None
    assert not owner.claims_pending_native_output(PORT, 2, 0xFF, pc=STORE_PC)
    analog = m.analog_audio_power_request.snapshot()
    assert analog['mcu_keytone_cycle_outputs'] == 2
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert m.virtual_headset_adc_input._request is None
    assert m.virtual_headset_adc_input._publication is None
    assert m.virtual_headset_adc_input._sample_reads == []
    assert len(m.voice_analog_bias_request._requests) == 2
    assert not m.keypad.pressed


def test_genuine_first_ff_complete_state_and_host_sources(genuine_cycle3_ff):
    from ot208.machine import OT208Machine
    from phoneemu.savestates import load_state
    from tests.ot208_state_comparison import compare
    firmware, profile, m, path = genuine_cycle3_ff
    clone = load_state(OT208Machine(firmware, profile), path)
    comparison = compare(m, clone)
    assert comparison['equal'], comparison['differences']
    owner = clone.headset_route_analog_ff_request
    assert owner._bias.__self__ is clone.voice_analog_bias_request
    assert owner._headset.__self__ is clone.virtual_headset
    assert owner._analog.__self__ is clone.analog_audio_power_request
    assert clone.virtual_headset_adc_input._route.__self__ is owner


def test_genuine_first_ff_tag_cannot_be_removed(genuine_cycle3_ff):
    from ot208.machine import OT208Machine
    from phoneemu.savestates import load_state
    firmware, profile, _, path = genuine_cycle3_ff
    clone = load_state(OT208Machine(firmware, profile), path)
    del clone.headset_route_analog_ff_request._request['proof']['native_queue_protocol']
    with pytest.raises(ValueError):
        clone.headset_route_analog_ff_request.validate_state()


@pytest.fixture(scope='module')
def genuine_cycle3_followup(tmp_path_factory):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NOSIM_HEADSET_FOLLOWUP_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and genuine NoSIM2d1b pre-second-FF archive required')
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state, save_state
    root = Path(directory); seed = root / 'pre-second-headset-ff.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '2d1bc4b35baffc9ae7d7431f2f0258e2dee8f6600e39b0e5c4d349ac38be10aa'
    profile = OT208Profile(**json.loads((root / 'pre-second-ff-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), seed)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (201412484, 454029053, STORE_PC)
    owner = m.headset_route_analog_ff_request
    first = deepcopy(owner._request)
    assert first['proof']['native_queue_protocol'] == TAG and owner._followup_request is None
    owners = (m.analog_audio_power_request, m.voice_analog_bias_request,
        m.virtual_headset, m.virtual_headset_adc_input, m.keytone_power_output_cycle,
        m.keypad, m.interrupts)
    old = deepcopy(tuple(o.snapshot() for o in owners))
    keys = m.native_key_event_count
    ram, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    assert owner.claims_pending_native_output(PORT, 2, 0xFF, pc=STORE_PC, sp=m.cpu.reg(13))
    assert m.run(1, quantum=1) == 'budget_exhausted' and m.cpu.reg(15) == STORE_PC + 2
    assert owner._request == first
    assert tuple(o.snapshot() for o in owners) == old
    assert m.native_key_event_count == keys and m.virtual_sim_card is None
    assert m.diagnostic_memory_read(0, len(ram)) == ram
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    owner.validate_state()
    path = tmp_path_factory.mktemp('nosim-headset-second-ff') / 'after-second-ff.ppst'
    save_state(m, path)
    return firmware, profile, m, path


def test_genuine_followup8_preserves_first_adc1_and_bias3(genuine_cycle3_followup):
    _, _, m, _ = genuine_cycle3_followup
    owner = m.headset_route_analog_ff_request
    assert (m.instruction_clock(), m.device_clock()) == (201412485, 454029054)
    assert followup_queue_proof(owner._followup_request['proof'], owner._image)
    assert owner._followup_request['proof']['native_register_queue'] == FOLLOWUP_QUEUE
    assert owner._followup_request['proof']['native_am_queue'] == AM_QUEUE
    assert [r['value'] for r in m.voice_analog_bias_request._requests] == [0x20, 0x20, 0]
    assert len(m.virtual_headset_adc_input._sample_reads) == 1
    assert m.virtual_headset_adc_input._publication['value'] == 400
    assert m.diagnostic_memory_read(0x2A424, 1) == b'\x02'
    assert not owner.claims_pending_native_output(PORT, 2, 0xFF, pc=STORE_PC)
    assert not m.keypad.pressed


def test_genuine_followup8_complete_state_preserves_bindings(genuine_cycle3_followup):
    from ot208.machine import OT208Machine
    from phoneemu.savestates import load_state
    from tests.ot208_state_comparison import compare
    firmware, profile, m, path = genuine_cycle3_followup
    clone = load_state(OT208Machine(firmware, profile), path)
    comparison = compare(m, clone)
    assert comparison['equal'], comparison['differences']
    assert clone.headset_route_analog_ff_request._bias.__self__ is clone.voice_analog_bias_request
    assert clone.virtual_headset_adc_input._route.__self__ is clone.headset_route_analog_ff_request


def test_genuine_followup8_loses_no_native_classifier_seal(genuine_cycle3_followup):
    from ot208.machine import OT208Machine
    from phoneemu.savestates import load_state
    firmware, profile, _, path = genuine_cycle3_followup
    clone = load_state(OT208Machine(firmware, profile), path)
    clone.headset_route_analog_ff_request._followup_request['proof']['native_accessory_id'] = 3
    with pytest.raises(ValueError):
        clone.headset_route_analog_ff_request.validate_state()


def test_genuine_nosim_headset_popup_pixels_and_exact_input_budget(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_NOSIM_HEADSET_POPUP_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and genuine NoSIM native connected-headset popup required')
    from PIL import Image
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state, save_state
    from tests.ot208_state_comparison import compare
    root = Path(directory); path = root / 'next-boundary.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '6706f4ea0ec320300746bf1d4b41c01684972b436a39888dbdf2292f07f41236'
    diagnostic = json.loads((root / 'next-frontier-diagnostic.json').read_text())
    proof = json.loads((root / 'next-frontier.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['seen'] == []
    assert proof['archive']['roundtrip']['equal'] is True
    profile = OT208Profile(**diagnostic['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.display.frame_count) == (202105639, 454722208, 33)
    frame = m.display.last_frame
    assert (frame.width, frame.height) == (128, 128)
    assert frame.metadata['source_address'] == 0x59CE0
    assert frame.metadata['native_key_event_count'] == m.native_key_event_count == 5
    assert sha256(frame.raw).hexdigest() == 'ab18fdad2066c387337597466ce5fe0d43602caaef1f91f6a576041499a59da3'
    assert sha256(frame.rgb).hexdigest() == '311eabea8d11774ed85864becd4d7b418cab9ad7622075709a5824d5545686a9'
    assert m.read(0x59CE0, len(frame.raw)) == frame.raw == (root / 'native-frame.raw').read_bytes()
    assert Image.open(root / 'native-frame.png').convert('RGB').tobytes() == frame.rgb
    assert m.virtual_sim_card is None and not m.keypad.pressed and m.keypad.edge_count == 8
    assert [r['value'] for r in m.voice_analog_bias_request._requests] == [0x20, 0x20, 0]
    assert len(m.virtual_headset_adc_input._sample_reads) == 1
    assert m.virtual_headset_adc_input._publication['value'] == 400
    assert m.headset_route_analog_ff_request._followup_request is not None
    headset = m.virtual_headset.snapshot()
    assert headset['requested_connected'] is headset['virtual_connected'] is True
    assert len(headset['host_actions']) == len(headset['events']) == 1
    assert headset['events'][0]['native_completion'] is not None
    path = tmp_path / 'nosim-headset-popup.ppst'; save_state(m, path)
    clone = load_state(OT208Machine(firmware, profile), path)
    assert compare(m, clone)['equal']
    before = deepcopy((m.virtual_headset_adc_input.snapshot(), m.keypad.snapshot(), headset))
    assert m.run(1, quantum=256) == clone.run(1, quantum=256) == 'budget_exhausted'
    assert compare(m, clone)['equal']
    assert (m.virtual_headset_adc_input.snapshot(), m.keypad.snapshot(), m.virtual_headset.snapshot()) == before
