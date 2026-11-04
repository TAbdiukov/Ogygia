"""Actual program13 operation path and all32768 odd source-word values."""
from copy import copy, deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_afe_audio_operation_reassert import OPERATION, CONFIGURATION, READ_PC, PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from zipfile import ZipFile, ZIP_DEFLATED

REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_TONE_PROGRAM_OP_RUN')
    if not fw or not root:
        pytest.skip('external unlocked image and genuine pending-tone pre-operation archive required')
    root = Path(root); path = root/'pre-operation13.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '5acdecad0426d664580a1e9db866eb037d1be2c7b259567e3fc8c225f6f5db5a'
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((root/'pre-operation13-diagnostic.json').read_text())['settings'])
    return fw, profile, path, load_state(OT208Machine(fw, profile), path)


def test_all32768_odd_values_converge_through_real_known93c_clobber(actual):
    m = actual[3]; cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    for base, data in ((0, low), (0x40000000, sram), (0x08000000, m.firmware.data), (0x80400000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, data)
    entry = [m.cpu.reg(n) for n in range(16)]; final = None
    for value in range(1, 65536, 2):
        cpu.mem_write(OPERATION, value.to_bytes(2, 'little'))
        cpu.mem_write(CONFIGURATION, b'\x3c\x09')
        cpu.reg_write(arm.UC_ARM_REG_CPSR, m.cpu.cpsr)
        for reg, word in zip(REGS, entry): cpu.reg_write(reg, word)
        cpu.emu_start(READ_PC | 1, PATH[-1], count=30)
        current = tuple(cpu.reg_read(reg) for reg in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)
        if final is None: final = current
        assert current == final
        assert bytes(cpu.mem_read(OPERATION, 2)) == value.to_bytes(2, 'little')
        assert bytes(cpu.mem_read(CONFIGURATION, 2)) == b'\x3c\x09'
    assert final[0][0] == final[0][2] == 0x93C and final[1] == 0x33
    assert bytes(cpu.mem_read(0, len(low))) == low and bytes(cpu.mem_read(0x40000000, len(sram))) == sram


def test_actual_installed_operation_and_config_dual_stores_keep_unknown15(actual, tmp_path):
    from tests.ot208_state_comparison import compare
    from unicorn import UC_HOOK_CODE
    fw, profile, path, _ = actual
    m = load_state(OT208Machine(fw, profile), path); row = m.audio_runtime_epochs.active
    old = deepcopy((row.stop.snapshot(), row.off.snapshot(), row.shutdown.snapshot(), m.analog_audio_power_request.snapshot()))
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'native_operation13_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=PATH[-1], end=PATH[-1])
    try: assert m.run(1, quantum=50) == 'native_operation13_complete'
    finally: m.uc.hook_del(hook)
    state = row.program._operation.snapshot()
    assert state['completed'] is True and row.program._phase == 'prefix'
    assert state['operation_partial_word'] == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert all(state[k] is True for k in ('operation_board_store_validated', 'operation_global_store_observed',
        'configuration_read_verified', 'configuration_board_store_validated', 'configuration_global_store_observed'))
    assert m.board.config[OPERATION] == 1 and m.board.config[CONFIGURATION] == 0x93C
    assert (row.stop.snapshot(), row.off.snapshot(), row.shutdown.snapshot(), m.analog_audio_power_request.snapshot()) == old
    assert m.native_key_event_count == 20 and not m.keypad.pressed
    target = tmp_path/'native-operation13.ppst'; save_state(m, target)
    clone = load_state(OT208Machine(fw, profile), target)
    assert compare(m, clone)['equal']


@pytest.mark.parametrize('kind', ['width', 'register', 'configuration', 'seal', 'frame', 'med', 'dequeue'])
def test_synthetic_changed_source_cannot_supply_opaque_operation(actual, kind):
    m = actual[3]; original = m.audio_runtime_epochs.active.program
    program = copy(original); operation = copy(original._operation)
    program._request = deepcopy(original._request); program._med_records = deepcopy(original._med_records)
    program._dequeue = deepcopy(original._dequeue); program.backing = deepcopy(original.backing)
    regs = [m.cpu.reg(n) for n in range(16)]
    program._regs = operation._regs = lambda n: regs[n]
    operation._program = program; operation.backing = program.backing
    operation._frame = None; program._operation = operation
    original_read = program._ordinary
    if kind == 'register': regs[2] ^= 4
    elif kind == 'configuration': program.backing[CONFIGURATION] = 0x900
    elif kind == 'seal': program._request.pop('pending_native_tone_source')
    elif kind == 'frame':
        program._fir = copy(original._fir)
        program._fir._read = lambda a, n: b'\0'*n if a == 0x40005C28 else original._read(a, n)
    elif kind == 'med': program._med_records[1]['value'] = 0x100
    elif kind == 'dequeue': program._dequeue['cursor'] = 0
    # The malformed frame callback is a detached proof-source negative only.
    args = dict(address=OPERATION, width=4 if kind == 'width' else 2, pc=READ_PC, sp=regs[13], r2=regs[2])
    before = operation.snapshot()
    with pytest.raises(Trap): operation.read_override(**args)
    assert operation.snapshot() == before


def test_actual_one_vbi_retains_seal_after_completion_and_archive_rejects_missing_seal(tmp_path, monkeypatch):
    from tests.ot208_state_comparison import compare
    from unicorn import UC_HOOK_CODE
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_TONE_PROGRAM_VBI_RUN')
    if not fw or not root:
        pytest.skip('external unlocked image and genuine pending-tone pre-VBI archive required')
    root = Path(root); path = root/'pre-vbi13.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '009449c44d15e4098d60ca44f32d2afd6ccbb667e3790c7c63c11a21d2b35d24'
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((root/'pre-vbi13-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), path); row = m.audio_runtime_epochs.active
    owner = row.program; old = deepcopy((row.stop.snapshot(), row.off.snapshot(), row.shutdown.snapshot()))
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'actual_program13_vbi'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x08184B88, end=0x08184B88)
    try: assert m.run(1, quantum=10) == 'actual_program13_vbi'
    finally: m.uc.hook_del(hook)
    assert (m.instruction_clock(), m.device_clock()) == (206925422, 470509280)
    assert owner._phase == 'complete' and len(owner._prefix_records) == 9
    assert owner._notification['value'] == 0x838 and owner._notification['pc'] == 0x08184B86
    assert (row.stop.snapshot(), row.off.snapshot(), row.shutdown.snapshot()) == old
    assert m.diagnostic_memory_read(0, 0x100000) == low and m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    assert m.native_key_event_count == 20 and not m.keypad.pressed
    with monkeypatch.context() as patch:
        patch.setattr(owner, '_analog', lambda: pytest.fail('completed source reread a later analog epoch'))
        patch.setattr(owner, '_read', lambda *args: pytest.fail('completed source reread freed MED/RAM'))
        owner.validate_state()
    archive = tmp_path/'actual-program13-vbi.ppst'; save_state(m, archive)
    clone = load_state(OT208Machine(fw, profile), archive)
    assert compare(m, clone)['equal']
    corrupted = tmp_path/'missing-program13-seal.ppst'
    with ZipFile(archive) as source_zip, ZipFile(corrupted, 'w', compression=ZIP_DEFLATED) as out:
        for info in source_zip.infolist():
            data = source_zip.read(info.filename)
            if info.filename == 'manifest.json':
                manifest = json.loads(data); nodes = manifest['graph']['nodes']
                program = next(n for n in nodes if n.get('cls') == 'ot208.native_audio_programming_epoch.NativeAudioProgrammingEpoch'
                    and n['attrs']['cycle_serial'] == 13)
                request = nodes[program['attrs']['_request']['ref']]
                assert any(item[0] == 'pending_native_tone_source' for item in request['items'])
                request['items'] = [item for item in request['items'] if item[0] != 'pending_native_tone_source']
                data = json.dumps(manifest, separators=(',', ':')).encode()
            out.writestr(info.filename, data)
    with pytest.raises((Trap, ValueError)):
        load_state(OT208Machine(fw, profile), corrupted)
