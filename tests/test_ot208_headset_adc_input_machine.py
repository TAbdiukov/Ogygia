"""Source-bound native headset getters from external complete-state evidence."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


def wired_sos_phone():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_WIRED_SOS_OUTGOING_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and genuine wired outgoing state required')
    root = Path(value)
    seed = root / 'native-outgoing.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '77ce9c83aaf711a3f17ffd75f6f91dbf506597e23e4e7a9fc21fd61de4d38cf5'
    profile = OT208Profile(**json.loads((root / 'diagnostic.json').read_text())['settings'])
    return firmware, profile, load_state(OT208Machine(firmware, profile), seed)


def test_held_headset_resamples_with_a_fresh_native_epoch_during_sos(tmp_path):
    firmware, profile, machine = wired_sos_phone()
    provider = machine.virtual_headset_adc_input
    before = provider.snapshot()
    clock = machine.device_clock()
    assert before['captured_request']['adc_epoch'] == 15 and len(before['sample_reads']) == 1
    for _ in range(320):
        assert machine.run(1, quantum=2048) == 'budget_exhausted'
        if provider._request['adc_epoch'] == 17 and provider._sample_reads:
            break
    else:
        pytest.fail('native held-headset resample did not reach its fresh getter')

    current = provider.snapshot()
    request = current['captured_request']
    assert request['previous_adc_epoch'] == 16 and request['adc_epoch'] == 17
    assert request['prior_conversions'] == [dict(request=before['captured_request'],
        publication=before['publication'], sample_reads=before['sample_reads'])]
    assert current['publication']['value'] == current['sample_reads'][0]['value'] == 400
    assert clock < request['device_tick'] < current['publication']['device_tick']
    assert machine.diagnostic_memory_read(0x9807A, 2) == b'\x01\x01'
    assert machine.keypad.edge_count == 12 and not machine.keypad.pressed
    path = tmp_path / 'wired-after-resample.ppst'
    save_state(machine, path)
    clone = load_state(OT208Machine(firmware, profile), path)
    assert compare(machine, clone)['equal']
    history = clone.virtual_headset_adc_input._request.pop('prior_conversions')
    try:
        with pytest.raises(ValueError, match='conversion history is missing'):
            clone.virtual_headset_adc_input.validate_state()
    finally:
        clone.virtual_headset_adc_input._request['prior_conversions'] = history


@pytest.mark.parametrize('speaker', [False, True])
def test_wired_sos_controls_are_native_after_the_headset_resample(speaker):
    _, _, machine = wired_sos_phone()
    read = machine.diagnostic_memory_read
    contact, handler_address, handler = ((18, 0xA0300, 0x08031129)
        if speaker else (24, 0xA030C, 0x0800E319))
    assert int.from_bytes(read(handler_address, 4), 'little') == handler
    assert read(0x42E38, 2) == b'\x0A\x0A'
    machine.set_contact(contact, True)
    try:
        for _ in range(400):
            assert machine.run(1, quantum=512) == 'budget_exhausted'
            if read(0x42E38, 2) != b'\x0A\x0A':
                break
        else:
            pytest.fail('SOS softkey press did not reach the native ring')
    finally:
        machine.set_contact(contact, False)

    screen, pixels = ((b'\x2F\x27', '9d70226d517915f461a229b29c794a8ad714ed89bb0f0b347027c37a566f8353')
        if speaker else (b'\x2E\x27', 'ad4b4104c59af0a49a550753d2dffa51163df864f64ffe291c569f621bd8f6b2'))
    for _ in range(1800):
        assert machine.run(1, quantum=2048) == 'budget_exhausted'
        if read(0x712C6, 2) == screen and sha256(machine.display.last_frame.raw).hexdigest() == pixels:
            break
    else:
        pytest.fail('native SOS softkey did not produce its expected visible frame')
    assert read(0x42E38, 2) == b'\x0C\x0C' and not machine.keypad.pressed
    assert read(0x96012, 2) == int(speaker).to_bytes(2, 'little')
    assert read(0x9807A, 2) == bytes([2 if speaker else 1, 1])
    assert machine.virtual_headset_adc_input._request['adc_epoch'] == 17
    if speaker:
        return

    for _ in range(4200):
        assert machine.run(1, quantum=6000) == 'budget_exhausted'
        if read(0x712C6, 4) == bytes.fromhex('e536e536') and machine.display.frame_count >= 46:
            break
    else:
        pytest.fail('native wired SOS cancel did not return to Home')
    assert read(0x42E38, 2) == b'\x0C\x0C' and read(0x9807A, 2) == b'\x01\x01'
    assert sha256(machine.display.last_frame.raw).hexdigest() == '68e4367c78d4919b2f142f32391de543c7e1a123bfeffc2fe750cac30008daf0'


@pytest.fixture(scope='module')
def consumed(tmp_path_factory):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_HEADSET_ADC_GETTER_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and genuine pre-getter state required')
    root = Path(value); path = root/'pre-getter.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'e29382643bb8e8e9b55c909afa75381754ed508880e23c2160bd461f7bb458c3'
    profile = OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    assert profile.headset_adc_policy == 'virtual-headset-raw400'
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (208573425, 364591619, 0x08108C44)
    owner = m.virtual_headset_adc_input
    assert owner._publication['value'] == 400 and owner._publication['getter_attempt'] is None
    assert owner._sample_reads == [] and m.board.auxadc._samples == {2: 400}
    parents = (m.virtual_sim_card, m.keypad, m.virtual_headset,
               m.voice_analog_bias_request, m.headset_route_analog_ff_request,
               m.analog_audio_power_request)
    old = deepcopy(tuple(p.snapshot() for p in parents))
    counts = dict(m.board.auxadc.virtual_counts)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert tuple(p.snapshot() for p in parents) == old
    assert m.board.auxadc.virtual_counts == dict(counts, sample_reads=counts['sample_reads']+1)
    saved = tmp_path_factory.mktemp('headset-native-getter')/'after-getter.ppst'
    save_state(m, saved)
    return firmware, profile, m, saved


def test_actual_ldrh_consumes_one_virtual_sample_without_other_inputs(consumed):
    _, _, m, _ = consumed
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15), m.cpu.reg(7)) == (
        208573426, 364591620, 0x08108C46, 400)
    read, = m.virtual_headset_adc_input._sample_reads
    assert (read['address'], read['width'], read['value'], read['pc']) == (
        0x80270018, 2, 400, 0x08108C44)
    assert read['registers'][0] == 0x80270008 and read['registers'][4] == 0x1040C
    assert m.virtual_headset_adc_input._publication['getter_attempt'] is None
    assert dict(m.board.auxadc._raw_samples) == {0: 294, 6: 684}


def test_consumed_sample_complete_state_and_host_owner_restore(consumed):
    firmware, profile, m, saved = consumed
    clone = load_state(OT208Machine(firmware, profile), saved)
    assert compare(m, clone)['equal']
    assert clone.board.auxadc._headset_inputs is clone.virtual_headset_adc_input
    assert clone.virtual_headset_adc_input._route.__self__ is clone.headset_route_analog_ff_request
    assert clone.virtual_headset_adc_input._sample_reads == m.virtual_headset_adc_input._sample_reads


def test_native_converter_message_and_classifier_select_id2(consumed):
    value = os.environ.get('OT208_HEADSET_ADC_INPUT_RUN')
    if not value:
        pytest.skip('external native conversion/classifier archive required')
    firmware, profile, _, _ = consumed
    path = Path(value)/'pre-classifier.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'bfd64d983531662c4b83b4d606f7e3d248583018e74bada24bbccbb633e7b4c4'
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (
        208578401, 364596595, 0x081B720C)
    assert m.cpu.reg(1) == 4
    assert int.from_bytes(m.read(m.cpu.reg(2)+8, 4), 'little') == 1116400
    assert int.from_bytes(m.read(m.cpu.reg(0), 4), 'little') == 0
    def stop(uc, pc, size, unused):
        m.pending = ('stop', 'native_classification_before_dispatch'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x081B728A, end=0x081B728A)
    try:
        assert m.run(1, quantum=256) == 'native_classification_before_dispatch'
    finally:
        m.uc.hook_del(hook)
    assert (m.cpu.reg(4), m.cpu.reg(0)) == (2, 1116400)
    assert len(m.virtual_headset_adc_input._sample_reads) == 1
    assert m.virtual_headset_adc_input._publication['getter_attempt'] is None
