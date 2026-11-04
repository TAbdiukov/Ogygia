"""Actual native MIDI state2 store with AM2; synthetic missing-proof negatives."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.wt_tone_off_completion import native_completion, validate_pending_tone_completion
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


@pytest.fixture(scope='module')
def source():
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_TONE_END_RUN')
    if not fw or not root:
        pytest.skip('external image and genuine pre-native-end-state2 archive required')
    root = Path(root); path = root / 'pre-native-end-state2.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '02fd5de8f966aa176ee461f82087f919c90220da8ee0b55c84b73e593ca240af'
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((root / 'pre-native-end-state2-diagnostic.json').read_text())['settings'])
    return fw, profile, path


@pytest.fixture(scope='module')
def complete(source):
    from unicorn import UC_HOOK_CODE
    fw, profile, path = source
    m = load_state(OT208Machine(fw, profile), path)
    stop = m.audio_runtime_epochs.active.stop
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (206913326, 470351744, 0x0813D328)
    assert m.diagnostic_memory_read(0x12748, 2) == b'\x05\0'
    assert stop._end_store is True and stop._native_state2 is False
    before = deepcopy(stop.snapshot())
    def freeze(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'actual_tone_midi_state2'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, freeze, begin=0x0813D32A, end=0x0813D32A)
    try:
        assert m.run(1, quantum=10) == 'actual_tone_midi_state2'
    finally: m.uc.hook_del(hook)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (206913327, 470351745, 0x0813D32A)
    assert m.diagnostic_memory_read(0x12748, 2) == b'\x02\0' and stop._native_state2 is True
    after = stop.snapshot(); before['native_state2_observed'] = True
    assert after == before
    assert after['captured_pending_vbi839'] is None
    assert m.diagnostic_memory_read(0x45BAC, 16) == bytes.fromhex('02000000000000001900000019000000')
    assert m.keypad.pressed == set() and m.native_key_event_count == 20
    return m


def test_actual_native_state2_preserves_independent_tone_and_full_archive(complete, tmp_path):
    from tests.ot208_state_comparison import compare
    m = complete; row = m.audio_runtime_epochs.active
    validate_pending_tone_completion(row.stop, row.off)
    target = tmp_path / 'native-tone-midi-state2.ppst'; save_state(m, target)
    clone = load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], m.profile), target)
    assert compare(m, clone)['equal']
    assert clone.audio_runtime_epochs.active.stop.snapshot()['native_state2_observed'] is True


@pytest.mark.parametrize('field,value', [('_completed', False), ('_board_store', False), ('_global_store', False),
    ('_request_hash', '0' * 64), ('_last_pc', 0x080D9788), ('_entry', None), ('_frame', b'\0' * 40),
    ('_parents_hash', 'g' * 64), ('_known_hash', None)])
def test_synthetic_native_state2_cannot_lose_own_completed_clear(complete, monkeypatch, field, value):
    row = complete.audio_runtime_epochs.active
    with monkeypatch.context() as patch:
        patch.setattr(row.off, field, value)
        with pytest.raises(ValueError, match='own completed opaque clear'):
            validate_pending_tone_completion(row.stop, row.off)


@pytest.mark.parametrize('kind', ['publication', 'counter', 'mask', 'am', 'flags', 'control', 'state-store', 'object'])
def test_synthetic_commit_cannot_infer_unobserved_tone_cleanup(complete, monkeypatch, kind):
    row = complete.audio_runtime_epochs.active; stop = row.stop
    authority = deepcopy(stop._sherif())
    original_read = stop._ordinary
    def ordinary(address, size):
        data = bytearray(original_read(address, size))
        if kind == 'am' and address == 0x45BAC: data[0] = 0
        if kind == 'flags' and address == 0x45B77: data[0] = 1
        if kind == 'object' and address == 0x12748: data[0] = 5
        return bytes(data)
    before = stop.snapshot()
    with monkeypatch.context() as patch:
        if kind == 'publication': authority['recent'] = [r for r in authority['recent'] if r.get('operation') != 'cycle_partial_audio_ctrl2_clear']
        elif kind == 'counter': authority['counts']['audio_ctrl2_cycle_clears'] -= 1
        elif kind == 'mask': authority['partial_words'][0x5800037E]['known_mask'] = 0xFFFF
        elif kind == 'state-store':
            pre = deepcopy(stop._pre); pre['pending_tone_on']['state_store'] = None; patch.setattr(stop, '_pre', pre)
        elif kind == 'control': patch.setattr(stop, '_known_control', lambda expected: (_ for _ in ()).throw(Trap('changed control')))
        patch.setattr(stop, '_sherif', lambda: authority); patch.setattr(stop, '_ordinary', ordinary)
        with pytest.raises(Trap): native_completion(stop)
    assert stop.snapshot() == before
