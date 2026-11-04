"""Actual native unknown-word confinement and complete ownership restoration."""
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
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_VOICE_LIMITER_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and actual pre-limiter native state required')
    root = Path(directory)
    path = root / 'pre-limiter.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'cb65bd30afbfb5d73313f3cadf605f525b68f921360ea74007d8a51b2bb0d425'
    profile = OT208Profile(**json.loads((root / 'diagnostic.json').read_text())['settings'])
    return firmware, profile, path


def phone(evidence, path=None):
    return load_state(OT208Machine(evidence[0], evidence[1]), path or evidence[2])


@pytest.fixture(scope='module')
def confined(evidence, tmp_path_factory):
    m = phone(evidence)
    owner = m.opaque_voice_limiter_bit0
    low = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    before = deepcopy((m.voice_afe_requests.snapshot(), m.virtual_wt_stop_service.snapshot(),
        m.virtual_second_wt_stop_service.snapshot(), m.keypad.snapshot()))
    known_hash = m.board.sherif.snapshot()['full_known_words_sha256']
    def stop(uc, pc, size, user):
        if owner._completed and m._active_opaque_control is None:
            m.pending = ('stop', 'native_voice_limiter_confined')
            uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x08184E56, end=0x08184E56)
    try:
        assert m.run(1, quantum=128) == 'native_voice_limiter_confined'
    finally:
        m.uc.hook_del(hook)
    assert m.diagnostic_memory_read(0, len(low)) == low
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.voice_afe_requests.snapshot(), m.virtual_wt_stop_service.snapshot(),
            m.virtual_second_wt_stop_service.snapshot(), m.keypad.snapshot()) == before
    assert owner._published and owner._global_store and owner._board_store and owner._completed
    assert m.board.sherif.word_known_mask(0x580003B6) == 1
    assert m.board.sherif.snapshot()['full_known_words_sha256'] == known_hash
    assert m.cpu.reg(0) == 0x10 and m.cpu.reg(1) == 2
    assert m.audio_runtime_epochs.active.stop.snapshot()['pending_native_tone_on']['state_store'] is None
    path = tmp_path_factory.mktemp('voice-limiter-native') / 'confined.ppst'
    save_state(m, path)
    return m, path


def test_native_path_disposes_unknown_registers_and_preserves_upper_bits_as_unknown(confined):
    m, _ = confined
    row = m.board.sherif.snapshot()['partial_words'][0x580003B6]
    assert row == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert not m.opaque_voice_limiter_bit0.sequence_pending
    assert m.cpu.reg(15) == 0x08184E56


def test_complete_state_keeps_the_original_stop_and_partial_word(evidence, confined):
    m, path = confined
    clone = phone(evidence, path)
    result = compare(m, clone)
    assert result['equal'], result['differences']
    assert clone.opaque_voice_limiter_bit0._wt.__self__ is clone
    assert clone.opaque_voice_limiter_bit0._record.__self__ is clone.board.sherif


def test_legacy_state_cannot_import_a_partial_word_without_its_new_owner(evidence, confined, tmp_path):
    _, path = confined
    def change(manifest):
        nodes = manifest['graph']['nodes']
        attrs = nodes[manifest['graph']['root']['ref']]['attrs']
        owner = nodes[attrs['opaque_voice_limiter_bit0']['ref']]['attrs']
        for flag in ('_issued', '_completed', '_board_store', '_global_store', '_published'):
            owner[flag] = False
        for field in ('_step', '_entry', '_flags', '_frame', '_source', '_known_hash', '_last_pc'):
            owner[field] = None
    broken = tmp_path / 'lost-confinement.ppst'
    rewrite(path, broken, change)
    with pytest.raises(ValueError, match='partial (control word|output)'):
        phone(evidence, broken)
