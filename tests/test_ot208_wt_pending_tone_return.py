"""Real limiter gate to ToneOn return; malformed frames are unit negatives."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import wt_pending_tone as tone
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


@pytest.fixture(scope='module')
def actual():
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_LIMITER_GATE_RUN')
    if not fw or not root:
        pytest.skip('external image and genuine limiter-gate archive required')
    root = Path(root)
    path = root / 'limiter-gate.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'e1734dbee173d7f2a38fc1ebc712546a0b5859d73617b636512771855bbd3fd6'
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((root / 'limiter-gate-diagnostic.json').read_text())['settings'])
    return fw, profile, path


def test_actual_blx_saved_return_and_tone_state_store_execute_unchanged(actual, tmp_path):
    from tests.ot208_state_comparison import compare
    from unicorn import UC_HOOK_CODE
    fw, profile, path = actual
    m = load_state(OT208Machine(fw, profile), path)
    owner = m.audio_runtime_epochs.active.stop
    before = owner.snapshot()
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (206907343, 470189160, 0x08184E56)
    assert m.diagnostic_memory_read(0x080D977C, 2) == b'\x88\x47'  # BLX R1.
    assert m.diagnostic_memory_read(m.cpu.reg(13) + 16, 8) == struct.pack('<2I', tone.AM, tone.CALLBACK_RETURN)
    assert before['pending_native_tone_on']['state_store'] is None
    assert m.opaque_voice_limiter_bit0.snapshot()['completed'] is True
    def stop(uc, pc, width, user):
        if m.pending is None:
            m.pending = ('stop', 'native_tone_state_return')
            uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=tone.STATE_RETURN, end=tone.STATE_RETURN)
    try:
        assert m.run(1, quantum=20) == 'native_tone_state_return'
    finally:
        m.uc.hook_del(hook)
    after = owner.snapshot()
    row = after['pending_native_tone_on']
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (206907345, 470189162, tone.STATE_RETURN)
    assert row['state_store']['pc'] == tone.STATE_STORE and row['state_store']['value'] == 0x12
    assert row['state_commit']['pc'] == tone.STATE_RETURN and row['state_commit']['value'] == 0x12
    assert m.diagnostic_memory_read(tone.AM, 2) == b'\x12\0'
    for key in ('request', 'virtual_inputs', 'native_shutdown_enqueue', 'native_shutdown_stores'):
        assert after[key] == before[key]
    assert after['issued_notifications'] == after['completed_native_tick_events'] == 7
    assert after['captured_pending_vbi839'] is None and after['native_state2_observed'] is False
    assert m.native_key_event_count == 20 and not m.keypad.pressed
    target = tmp_path / 'native-tone-state-return.ppst'
    save_state(m, target)
    clone = load_state(OT208Machine(fw, profile), target)
    assert compare(m, clone)['equal']


@pytest.mark.parametrize('saved_return', [0x080D977D, 0x080D9781])
def test_synthetic_wrong_saved_callback_return_cannot_create_receipt(actual, saved_return):
    fw, profile, path = actual
    m = load_state(OT208Machine(fw, profile), path)
    owner = m.audio_runtime_epochs.active.stop
    original_read, original_regs = owner._ordinary, owner._regs
    registers = [m.cpu.reg(n) for n in range(16)]
    registers[0], registers[15] = 0x12, tone.STATE_STORE
    def ordinary(address, size):
        if (address, size) == (registers[13] + 16, 8):
            return struct.pack('<2I', tone.AM, saved_return)
        return original_read(address, size)
    before = deepcopy(owner.snapshot())
    owner._ordinary, owner._regs = ordinary, lambda n: registers[n]
    try:
        with pytest.raises(Trap, match='real dequeued callback/caller'):
            tone.observe_store(owner, tone.AM, 2, 0x12, tone.STATE_STORE, registers[13])
    finally:
        owner._ordinary, owner._regs = original_read, original_regs
    assert owner.snapshot() == before
