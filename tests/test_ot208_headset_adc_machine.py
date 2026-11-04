"""Real native selector/timing evidence; no headset sample in strict mode."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_HEADSET_ADC_REQUEST_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and genuine pre-ADC2 selector archive required')
    root = Path(value); path = root/'pre-adc2-request.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'e4f5ff932ef3fe76940262eadd2e30371b410f0b94bec6c2b8071dfe74b73eb1'
    profile = OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    assert profile.headset_adc_policy == 'strict'
    return firmware, profile, path


@pytest.fixture(scope='module')
def requested(evidence, tmp_path_factory):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    assert m.virtual_headset_adc_input._request is None
    old = deepcopy((m.virtual_headset.snapshot(), m.voice_analog_bias_request.snapshot(),
                    m.headset_route_analog_ff_request.snapshot(), m.analog_audio_power_request.snapshot()))
    counts = dict(m.board.auxadc.virtual_counts)
    def stop(uc, pc, width, unused):
        if m.pending is None:
            m.pending = ('stop', 'after_actual_headset_selector'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x08108B72, end=0x08108B72)
    try:
        assert m.run(1, quantum=8) == 'after_actual_headset_selector'
    finally:
        m.uc.hook_del(hook)
    assert (m.instruction_clock(), m.device_clock()) == (208568261, 364431772)
    assert m.board.auxadc._epoch_id == 15 and m.board.auxadc._request['value'] == 4
    assert (m.virtual_headset.snapshot(), m.voice_analog_bias_request.snapshot(),
            m.headset_route_analog_ff_request.snapshot(), m.analog_audio_power_request.snapshot()) == old
    assert m.board.auxadc.virtual_counts == dict(counts, request_epochs=counts['request_epochs']+1)
    path = tmp_path_factory.mktemp('native-headset-adc')/'after-selector.ppst'
    save_state(m, path)
    return m, path


def test_actual_selector_keeps_fresh_request_without_any_test_input(requested):
    m, path = requested; owner = m.virtual_headset_adc_input
    assert not owner.enabled and owner._publication is None and owner._sample_reads == []
    assert owner._request['previous_adc_epoch'] == 14 and owner._request['adc_epoch'] == 15
    assert owner._request['timing']['last_instruction'] == 364431772
    assert not m.board.auxadc._samples and not m.board.auxadc._virtual_complete
    assert dict(m.board.auxadc._raw_samples) == {0: 294, 6: 684}


def test_actual_request_whole_state_and_host_binding_restore(evidence, requested):
    original, path = requested
    clone = load_state(OT208Machine(evidence[0], evidence[1]), path)
    assert compare(original, clone)['equal']
    assert clone.board.auxadc._headset_inputs is clone.virtual_headset_adc_input
    assert clone.virtual_headset_adc_input._route.__self__ is clone.headset_route_analog_ff_request


def test_pending_actual_selector_cannot_omit_its_request_history(requested, monkeypatch, tmp_path):
    m, path = requested
    with monkeypatch.context() as patch:
        patch.setattr(m.virtual_headset_adc_input, '_request', None)
        with pytest.raises(ValueError, match='captured native request'):
            save_state(m, tmp_path/'missing-headset-request.ppst')


def test_strict_input_stops_at_actual_fresh_auxev1_without_data(evidence, requested):
    m = load_state(OT208Machine(evidence[0], evidence[1]), requested[1])
    with pytest.raises(Trap, match='headset ADC'):
        m.run(100, quantum=10000)
    assert (m.instruction_clock(), m.device_clock()) == (208569687, 364469600)
    assert m.virtual_headset_adc_input._publication is None and m.virtual_headset_adc_input._sample_reads == []
    assert not m.board.auxadc._samples and not m.board.auxadc._virtual_complete
    assert m.board.config[0x80270000] == 4 and dict(m.board.auxadc._raw_samples) == {0: 294, 6: 684}
