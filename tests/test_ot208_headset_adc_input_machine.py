"""One source-bound native headset getter; external complete-state evidence only."""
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
