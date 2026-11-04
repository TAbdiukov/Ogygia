"""Actual thirteenth Wood program; malformed source fixtures are synthetic."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.native_audio_programming_epoch import NativeAudioProgrammingEpoch
from ot208.program_pending_tone import KEY, source
from ot208.audio_programming_cycle import FIR_PC, SOURCE, DESTINATION, MED_SP
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


@pytest.fixture(scope='module')
def actual():
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_TONE_PROGRAM_RUN')
    if not fw or not root:
        pytest.skip('external unlocked image and genuine pending-tone first-FIR archive required')
    root = Path(root); path = root/'pre-next-fir.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '2c65ca323eb7ef57b437f4bd1844def8cb754e28992751a636ca4285b859c246'
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((root/'pre-next-fir-diagnostic.json').read_text())['settings'])
    return fw, profile, path, load_state(OT208Machine(fw, profile), path)


@pytest.fixture
def f(actual):
    m = actual[3]; original = m.audio_runtime_epochs.active.program
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        stop=deepcopy(original._wt()), off=deepcopy(original._off()), shutdown=deepcopy(original._shutdown()),
        analog=deepcopy(original._analog()), afe=deepcopy(original._afe()), previous=deepcopy(original._previous()),
        backing=deepcopy(m.board.config))
    def read(address, size):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= address < address+size <= base+len(data): return bytes(data[address-base:address-base+size])
        pytest.fail('ordinary source proof attempted MMIO')
    f.owner = NativeAudioProgrammingEpoch(f.image, f.backing, cycle_serial=13, memory_read=read,
        registers=lambda n: f.regs[n], previous_programming_snapshots=lambda: f.previous,
        third_wt_snapshot=lambda: f.stop, third_audio_off_snapshot=lambda: f.off,
        analog_shutdown_snapshot=lambda: f.shutdown, analog_power_snapshot=lambda: f.analog,
        afe_start_snapshot=lambda: f.afe, sherif_snapshot=original._sherif, sherif_words=original._words,
        sherif_write_count=original._write_count, device_clock=original._clock, enabled=True)
    return f


def first(f):
    value = int.from_bytes(f.image[SOURCE-0x08000000:SOURCE-0x08000000+2], 'little')
    return f.owner.write_override(DESTINATION, 2, value, pc=FIR_PC, sp=MED_SP)


def test_disabled_program_cannot_read_guest_or_capture_pending_tone(f):
    f.owner.enabled = False
    f.owner._read = lambda *args: pytest.fail('disabled actor read guest RAM')
    assert first(f) is False and f.owner._request is None and f.owner._fir._writes == []


@pytest.mark.parametrize('kind', ['native2', 'tone-state', 'fresh-open', 'off', 'off-request', 'shutdown',
    'analog', 'mask', 'low2-ledger', 'power-ledger', 'am', 'queue', 'voice-word', 'configuration',
    'code', 'med', 'frame', 'operand'])
def test_synthetic_missing_native_source_cannot_issue_first_copy(f, kind):
    if kind == 'native2': f.stop['native_state2_observed'] = False
    elif kind == 'tone-state': f.stop['pending_native_tone_on']['state_commit'] = None
    elif kind == 'fresh-open': f.stop['invalidating_stop_write'] = None
    elif kind == 'off': f.off['completed'] = False
    elif kind == 'off-request': f.off['stop_request_sha256'] = '0'*64
    elif kind == 'shutdown': f.shutdown['nonzero_read']['issued'] = True
    elif kind == 'analog': f.analog['authored_configuration_word'] = 0x1C
    elif kind == 'mask': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    elif kind == 'low2-ledger': f.analog['captured_shutdown_cycle_low2'].append({})
    elif kind == 'power-ledger': f.analog['captured_keytone_cycle_outputs'].pop()
    elif kind == 'am': f.low[0x45BAC] = 0
    elif kind == 'queue': f.low[0x45B7C] += 1
    elif kind == 'voice-word': f.backing[0x80400000] = 0
    elif kind == 'configuration': f.backing[0x80400024] = 0x900
    elif kind == 'code': f.image = f.image[:0xD97B4] + bytes([f.image[0xD97B4]^1]) + f.image[0xD97B5:]
    elif kind == 'med': f.low[0x127E0] ^= 1
    elif kind == 'frame': f.low[MED_SP+0xA4] ^= 4
    else: f.regs[2] += 2
    before = deepcopy(f.backing)
    try: accepted = first(f)
    except Trap: pass
    else: assert accepted is False
    assert f.owner._request is None and f.owner._fir._writes == [] and f.backing == before


def run_to(m, pc, name):
    from unicorn import UC_HOOK_CODE
    def stop(uc, address, width, user):
        if m.pending is None: m.pending = ('stop', name); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=pc, end=pc)
    try: return m.run(1, quantum=1000)
    finally: m.uc.hook_del(hook)


def test_installed_native16_then_actual_med_preserve_tone_ff_and_all_old_budgets(actual, tmp_path, monkeypatch):
    from tests.ot208_state_comparison import compare
    fw, profile, path, _ = actual
    m = load_state(OT208Machine(fw, profile), path); row = m.audio_runtime_epochs.active
    old = deepcopy((row.stop.snapshot(), row.off.snapshot(), row.shutdown.snapshot(), m.analog_audio_power_request.snapshot()))
    assert run_to(m, 0x080D97CC, 'native_fir13_complete') == 'native_fir13_complete'
    owner = row.program
    assert len(owner._fir._writes) == 16 and owner._phase == 'med'
    assert owner._request[KEY] == source(owner) and owner._request[KEY]['cycle_serial'] == 13
    owner.validate_state()
    fir_state = tmp_path/'native-fir13.ppst'; save_state(m, fir_state)
    clone = load_state(OT208Machine(fw, profile), fir_state)
    assert compare(m, clone)['equal']
    with monkeypatch.context() as patch:
        missing = deepcopy(owner._request); missing.pop(KEY)
        patch.setattr(owner, '_request', missing)
        with pytest.raises((Trap, ValueError)):
            save_state(m, tmp_path/'missing-first-FIR-seal.ppst')
    assert run_to(m, 0x080D97D2, 'native_med13_complete') == 'native_med13_complete'
    assert [r['value'] for r in owner._med_records] == [0x93C, 0x13C, 0x13C, 0x93C]
    assert owner._phase == 'await-enqueue' and m.board.config[0x80400024] == 0x93C
    assert (row.stop.snapshot(), row.off.snapshot(), row.shutdown.snapshot(), m.analog_audio_power_request.snapshot()) == old
    assert m.board.config[0x80500208] == 0xFF and m.board.sherif.word_known_mask(0x5800037E) == 3
    assert m.native_key_event_count == 20 and not m.keypad.pressed
    med_state = tmp_path/'native-med13.ppst'; save_state(m, med_state)
    clone = load_state(OT208Machine(fw, profile), med_state)
    assert compare(m, clone)['equal']


@pytest.mark.parametrize('kind', ['missing', 'hash', 'baseline'])
def test_synthetic_partial_program_cannot_drop_first_store_seal(f, kind):
    assert first(f) is True
    if kind == 'missing': f.owner._request.pop(KEY)
    elif kind == 'hash': f.owner._request[KEY]['completed_off_sha256'] = '0'*64
    else: f.owner._request[KEY]['am_before_hex'] = '00'*80
    with pytest.raises(Trap): f.owner.validate_state()
