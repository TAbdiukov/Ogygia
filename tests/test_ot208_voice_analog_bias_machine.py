"""Normal genuine headset states: original control writes, never ADC values."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    first = os.environ.get('OT208_HEADSET_BIAS_RUN')
    refresh = os.environ.get('OT208_HEADSET_BIAS_REFRESH_RUN')
    if not firmware or not first or not refresh:
        pytest.skip('external unlocked image and both genuine native headset bias boundaries required')
    first, refresh = Path(first), Path(refresh)
    seeds = ((first / 'pre-micbias-store.ppst', '9a067bd23762469d4fd957d6ce413b69130e7e36b3b81ab1afee6e47d8cacd9f'),
             (refresh / 'pre-bias-refresh.ppst', 'b35438ceb4f30938a8dd0840208deaf1199e3a33629542e496204a2efc05eb14'))
    for path, digest in seeds:
        assert sha256(path.read_bytes()).hexdigest() == digest
    profiles = tuple(OT208Profile(**json.loads((directory / 'diagnostic.json').read_text())['settings'])
                     for directory in (first, refresh))
    return firmware, tuple(path for path, _ in seeds), profiles


def phone(evidence, index=0, path=None):
    firmware, seeds, profiles = evidence
    return load_state(OT208Machine(firmware, profiles[index]), path or seeds[index])


def native_output(evidence, index, tmp_path):
    m = phone(evidence, index)
    pc = (0x08184634, 0x0818425E)[index]
    assert m.cpu.reg(15) == pc and len(m.voice_analog_bias_request._requests) == index
    old = deepcopy((m.voice_analog_bias_request.snapshot(), m.virtual_sim_card.snapshot(),
                    m.keypad.snapshot(), m.interrupts.snapshot()))
    ram, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    clocks = m.instruction_clock(), m.device_clock()
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == pc + 2 and m.board.config[0x8050010C] == 0x20
    assert (m.instruction_clock(), m.device_clock()) == (clocks[0] + 1, clocks[1] + 1)
    assert len(m.voice_analog_bias_request._requests) == index + 1
    assert m.virtual_sim_card.snapshot() == old[1] and m.keypad.snapshot() == old[2]
    assert m.interrupts.snapshot() == old[3]
    assert m.diagnostic_memory_read(0, len(ram)) == ram
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    path = tmp_path / ('bias-request.ppst' if index == 0 else 'bias-refresh.ppst')
    save_state(m, path)
    return m, path, old


@pytest.fixture(scope='module')
def first_output(evidence, tmp_path_factory):
    return native_output(evidence, 0, tmp_path_factory.mktemp('native-bias-first'))


def test_original_micbias_strh_retains_only_the_actual_request(first_output):
    m, _, _ = first_output
    row = m.voice_analog_bias_request._requests[0]
    assert row['pc'] == 0x08184634 and row['value'] == 0x20
    assert row['device_tick'] == 362746019 and not m.keypad.pressed
    assert len(row['headset']['events'][0]['acknowledgements']) == 2


def test_original_bias_state_roundtrips_with_real_sources_and_aliases(evidence, first_output):
    m, path, _ = first_output
    clone = phone(evidence, path=path)
    result = compare(m, clone)
    assert result['equal'], result['differences']
    assert clone.voice_analog_bias_request.backing is clone.board.config
    assert clone.voice_analog_bias_request._headset.__self__ is clone.virtual_headset


def test_current_archive_cannot_drop_an_authored_bias_request(evidence, first_output, tmp_path):
    _, path, _ = first_output
    def remove(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        owner = nodes[root['voice_analog_bias_request']['ref']]['attrs']
        nodes[owner['_requests']['ref']]['items'].clear()
    broken = tmp_path / 'missing-bias-request.ppst'
    rewrite(path, broken, remove)
    with pytest.raises(ValueError, match='active control word'):
        phone(evidence, path=broken)


def test_real_later_callback_completion_and_one_event_handler_refresh(evidence, tmp_path):
    m, path, old = native_output(evidence, 1, tmp_path)
    assert old[0]['captured_requests'][0] == m.voice_analog_bias_request._requests[0]
    assert m.virtual_headset.snapshot()['events'][0]['native_completion'] is not None
    assert m.virtual_headset.snapshot()['pending_event_ordinal'] is None
    row = m.voice_analog_bias_request._requests[1]
    assert row['pc'] == 0x0818425E and row['value'] == row['prior_authored_word'] == 0x20
    assert row['native_event_source']['task_header'][0] == 0x5441534B
    clone = phone(evidence, index=1, path=path)
    result = compare(m, clone)
    assert result['equal'], result['differences']
