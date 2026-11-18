"""Exercise the native speakerphone cancellation tail from its saved boundary."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_service import _digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def completed(tmp_path_factory):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_VOICE_AFE_OFF_RUN')
    if not firmware or not capture:
        pytest.skip('external unlocked image and native pre-clear state required')
    root = Path(capture)
    profile = OT208Profile(**json.loads((root / 'proof.json').read_text(encoding='utf-8'))['selected_profile'])
    seed = root / 'pre-native-afe-operation-read.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '9bed0eeeff46fbdbbe6fddbbc5288709ca3887f0dcaec0f9251e2cb7544e008b'
    machine = load_state(OT208Machine(firmware, profile), seed)
    previous_input = machine.virtual_voice_audio_off_zero.snapshot()
    previous_analog = machine.analog_audio_power_request.snapshot()

    def stop_at_clear(cpu, address, width, data):
        if machine.pending is None and machine.opaque_voice_afe_off_clear._completed:
            machine.pending = ('stop', 'native_afe_clear_done')
            cpu.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop_at_clear, begin=0x080D978A, end=0x080D978A)
    try:
        assert machine.run(1, quantum=32) == 'native_afe_clear_done'
    finally:
        machine.uc.hook_del(hook)
    assert (machine.instruction_clock(), machine.device_clock()) == (215908260, 610989084)
    assert machine.virtual_voice_audio_off_zero.snapshot() == previous_input
    assert machine.analog_audio_power_request.snapshot() == previous_analog
    assert machine.diagnostic_memory_read(0x45B78, 1) == b'\x00'
    afe = machine.board.afe
    receipt = afe.snapshot()['voice_audio_off_clear']
    assert (receipt['representative'], receipt['known_mask'], receipt['unknown_mask']) == (0, 1, 0xFFFE)
    assert afe.backing[0x80400020] == 0
    with pytest.raises(Trap, match='upper15'):
        afe.read_override(0x80400020, 2)
    state = tmp_path_factory.mktemp('speaker-on-return') / 'actual-clear.ppst'
    save_state(machine, state)
    assert compare(machine, load_state(OT208Machine(firmware, profile), state))['equal']
    return firmware, profile, state


def test_native_speakerphone_cancel_returns_to_home(completed, tmp_path):
    firmware, profile, state = completed
    machine = load_state(OT208Machine(firmware, profile), state)
    read = machine.diagnostic_memory_read
    for _ in range(100):
        assert machine.run(1, quantum=20000) == 'budget_exhausted'
        if machine.display.frame_count == 69 and read(0xA030C, 4) == bytes.fromhex('651e0508'):
            break
    else:
        pytest.fail('native NoSIM Home frame and SOS handler did not return')
    assert read(0x712C6, 4) == bytes.fromhex('e536e536')
    assert read(0x712D0, 8) == bytes.fromhex('3dc5010895190208')
    assert read(0xA0300, 4) == bytes.fromhex('59c20108')
    assert read(0x96012, 2) == read(0x9807A, 2) == bytes(2)
    assert read(0x42E38, 2) == bytes([28, 28])
    assert machine.native_key_event_count == 26 and machine.keypad.edge_count == 30
    assert not machine.keypad.pressed and not machine._pending_contact_irq
    assert machine.virtual_sim_card is None
    frame = machine.display.last_frame
    assert read(frame.metadata['source_address'], len(frame.raw)) == frame.raw
    target = tmp_path / 'home.ppst'
    save_state(machine, target)
    assert compare(machine, load_state(OT208Machine(firmware, profile), target))['equal']


@pytest.mark.parametrize('damage', ['publication-type', 'latch-type', 'erased-input', 'med-source'])
def test_save_requires_real_clear_and_original_programming_history(completed, tmp_path, damage):
    firmware, profile, state = completed
    machine = load_state(OT208Machine(firmware, profile), state)
    if damage == 'publication-type':
        machine.board.afe._voice_audio_off_clear['value'] = False
    elif damage == 'latch-type':
        machine.board.config[0x80400020] = False
    elif damage == 'erased-input':
        machine.virtual_voice_audio_off_zero._request = None
    else:
        request_hash = machine.voice_dac_route_requests._route['proof']['tone_request_sha256']
        program, = (row.program for row in machine.audio_runtime_epochs.epochs
                    if row.tone._request is not None and _digest(row.tone._request) == request_hash)
        assert program._notification is not None
        program._notification['proof']['med_sha256'] = '0' * 64
    with pytest.raises((Trap, ValueError)):
        save_state(machine, tmp_path / 'invalid.ppst')
