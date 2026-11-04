"""The real prompt-tone MCU request, with no synthetic engine completion."""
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
    directory = os.environ.get('OT208_VOICE_AFE_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine native prompt-tone pre-store state required')
    root = Path(directory)
    path = root / 'pre-voice.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '8a7574c7e22b5318897f4f91af57ad5be9c2cce78bf3161f52e308065fe80108'
    settings = json.loads((root / 'diagnostic.json').read_text())['settings']
    return firmware, OT208Profile(**settings), path


def phone(evidence, path=None):
    return load_state(OT208Machine(evidence[0], evidence[1]), path or evidence[2])


@pytest.fixture(scope='module')
def requested(evidence, tmp_path_factory):
    m = phone(evidence)
    assert m.cpu.reg(15) == 0x080D91A2 and not m.voice_afe_requests._voice_requests
    low = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    irq = deepcopy(m.interrupts.snapshot())
    old = deepcopy((m.virtual_wt_stop_service.snapshot(), m.virtual_second_wt_stop_service.snapshot(),
                    m.virtual_keytone_start.snapshot(), m.keypad.snapshot()))
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == 0x080D91A4
    assert m.board.config[0x80400000] == 1
    assert len(m.voice_afe_requests._voice_requests) == 1
    assert m.diagnostic_memory_read(0, len(low)) == low
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert m.interrupts.snapshot() == irq
    assert (m.virtual_wt_stop_service.snapshot(), m.virtual_second_wt_stop_service.snapshot(),
            m.virtual_keytone_start.snapshot(), m.keypad.snapshot()) == old
    path = tmp_path_factory.mktemp('voice-afe-native') / 'requested.ppst'
    save_state(m, path)
    return m, path


def test_original_native_strh_is_retained_without_irq_or_memory_patch(requested):
    m, _ = requested
    record = m.voice_afe_requests._voice_requests[0]
    assert record['pc'] == 0x080D91A2 and record['width'] == 2 and record['value'] == 1
    assert record['device_tick'] == 470189150  # Accepted MMIO follows this native admission.
    assert (m.instruction_clock(), m.device_clock()) == (206907333, 470189150)
    assert m.audio_runtime_epochs.active.stop.snapshot()['issued_notifications'] == 7
    assert not m.keypad.pressed


def test_requested_voice_state_roundtrips_all_native_histories(evidence, requested):
    m, path = requested
    clone = phone(evidence, path)
    result = compare(m, clone)
    assert result['equal'], result['differences']
    assert clone.voice_afe_requests.backing is clone.board.config
    assert clone.voice_afe_requests._read.__self__ is clone


def test_current_archive_cannot_drop_the_voice_request(evidence, requested, tmp_path):
    _, path = requested
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        owner = nodes[root['voice_afe_requests']['ref']]['attrs']
        nodes[owner['_voice_requests']['ref']]['items'].clear()
    broken = tmp_path / 'missing-voice-request.ppst'
    rewrite(path, broken, change)
    with pytest.raises(ValueError, match='active control word'):
        phone(evidence, broken)
