"""Second MED's native R/W configuration cycle never reports engine status."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.afe_pending_audio_start import AFEPendingAudioStart
from ot208.afe_med_configuration_cycle import AFEMEDConfigurationCycle, CONFIGURATION, OPERATION, FRAME_SP, STEPS, RETURN_PC


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def med_config_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SECOND_MED_AFE_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete second MED AFE checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        json.loads((root / 'second-native-fir-snapshot.json').read_text()),
        {int(k, 16): v for k, v in json.loads((root / 'board-config-authored.json').read_text()).items()})


@pytest.fixture
def med_config_fixture(med_config_evidence):
    image, diagnostic, low, sram, second, backing = med_config_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        backing=copy.deepcopy(backing), second=copy.deepcopy(second),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']), regs=diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], second_fir_snapshot=lambda: f.second,
        afe_start_snapshot=lambda: f.afe, analog_power_snapshot=lambda: f.analog, wt_stop_snapshot=lambda: f.wt)
    f.owner = AFEMEDConfigurationCycle(image, f.backing, **f.kwargs)
    return f


def prepare(f, stage):
    operands = ((0x0823709E, 0x681073D4), (0x100, 0xC00), (0x100, 0xC00), (0x900, 0x800))
    f.regs[0:3] = [CONFIGURATION, *operands[stage]]
    f.regs[15] = STEPS[stage][1]


def access(f, stage, **changes):
    direction, pc, value = STEPS[stage]
    args = dict(address=CONFIGURATION, width=2, pc=pc, sp=FRAME_SP)
    if direction == 'write': args['value'] = value
    args.update(changes)
    return getattr(f.owner, direction + '_override')(**args)


def test_intrinsic_default_and_earlier_copy_phase_delegate_without_guest_inspection(med_config_fixture):
    f = med_config_fixture
    f.owner._read = lambda *a: pytest.fail('disabled cycle inspected guest RAM')
    f.owner._regs = lambda *a: pytest.fail('disabled cycle inspected guest registers')
    before = f.owner.snapshot()
    assert access(f, 0) is None and access(f, 1) is False
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.second['mcu_copy_stores_complete'] = False
    assert access(f, 0) is None and access(f, 1) is False
    assert f.owner.snapshot()['captured_accesses'] == []


def test_exact_cycle_updates_only_shared_configuration_and_preserves_all_original_requests(med_config_fixture):
    f = med_config_fixture
    f.owner.enabled = True
    original = bytes(f.low), bytes(f.sram), copy.deepcopy((f.second, f.afe, f.analog, f.wt))
    backing = dict(f.backing)
    for stage, expected in enumerate((0x900, True, 0x100, True)):
        prepare(f, stage)
        assert access(f, stage) == expected
        assert f.backing == backing | {CONFIGURATION: 0x100 if stage in (1, 2) else 0x900}
        assert f.backing[OPERATION] == 1
    state = f.owner.snapshot()
    assert state['completed'] and state['mcu_configuration_reads'] == state['mcu_configuration_writes'] == 2
    assert [row['value'] for row in state['captured_accesses']] == [0x900, 0x100, 0x100, 0x900]
    assert (bytes(f.low), bytes(f.sram), (f.second, f.afe, f.analog, f.wt)) == original
    state['captured_accesses'][0]['value'] = 0
    assert f.owner.snapshot()['captured_accesses'][0]['value'] == 0x900
    assert access(f, 0) is None and access(f, 1) is False


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(pc=STEPS[0][1] + 2), dict(sp=FRAME_SP + 4), dict(r2=True), dict(r2=0)])
def test_exact_read_width_pc_frame_and_real_operands_are_required(med_config_fixture, changes):
    f = med_config_fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): access(f, 0, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(value=0),
    dict(value=0x900), dict(value=True), dict(address=OPERATION), dict(pc=STEPS[1][1] + 2), dict(sp=FRAME_SP + 4)])
def test_exact_first_write_and_value_are_required_before_mutation(med_config_fixture, changes):
    f = med_config_fixture
    f.owner.enabled = True
    assert access(f, 0) == 0x900
    prepare(f, 1)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): access(f, 1, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 13, 14, 15])
def test_actual_native_second_copy_endpoints_and_caller_arguments_are_required(med_config_fixture, register):
    f = med_config_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap): access(f, 0)


@pytest.mark.parametrize('change', [
    lambda f: f.second['captured_writes'][0].update(value=0),
    lambda f: f.second['captured_writes'][0].update(width=True),
    lambda f: f.second.update(captured_halfwords=15),
    lambda f: f.second.update(first_copy_and_predecessor_history_sha256=None),
    lambda f: f.second.update(source_sha256='0' * 64),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.afe['captured_configuration_reassert'].update(pc=0x080D8FF0),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.wt.update(issued_notifications=8),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.wt['captured_pending_vbi839'].update(value=0x838),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.analog['captured_request'].update(value=0),
    lambda f: f.analog['captured_partial_low2_clear'].update(unknown_mask=0),
    lambda f: f.backing.__setitem__(CONFIGURATION, 0x100),
    lambda f: f.backing.__setitem__(OPERATION, 0),
    lambda f: f.backing.__setitem__(0x80500208, 0),
    lambda f: f.low.__setitem__(0x12749, 1),
    lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.low.__setitem__(0x45B80, 2),
    lambda f: f.low.__setitem__(FRAME_SP + 0x8C, 0),
])
def test_changed_parent_shared_latch_or_native_request_cannot_grant_readback(med_config_fixture, change):
    f = med_config_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): access(f, 0)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('kind', ['replay', 'skip', 'wrong-stage-read', 'parent', 'backing', 'code'])
def test_no_replayed_or_changed_followup_can_advance_token(med_config_fixture, kind):
    f = med_config_fixture
    f.owner.enabled = True
    assert access(f, 0) == 0x900
    prepare(f, 1)
    stage = 1
    if kind == 'replay': stage = 0
    elif kind == 'skip': stage = 3
    elif kind == 'wrong-stage-read': stage = 2
    elif kind == 'parent': f.wt['virtual_inputs'][0]['device_tick'] += 1
    elif kind == 'backing': f.backing[CONFIGURATION] = 0x100
    else:
        original = f.owner._read
        f.owner._read = lambda a, s: b'\0' * s if a == 0x080D8FDC else original(a, s)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): access(f, stage)
    assert (f.owner.snapshot(), f.backing) == before


def test_original_pending_start_still_retires_operation_and_future_configuration(med_config_fixture):
    f = med_config_fixture
    f.owner.enabled = True
    old = AFEPendingAudioStart(f.image, f.backing, memory_read=f.read, registers=lambda n: f.regs[n],
        fir_snapshot=lambda: f.diagnostic['dsp_upsample_fir_copy'], enabled=True)
    old._start = copy.deepcopy(f.afe['captured_start'])
    old._config_read = copy.deepcopy(f.afe['captured_configuration_read'])
    old._config_write = copy.deepcopy(f.afe['captured_configuration_reassert'])
    before = old.snapshot()
    for stage in range(4):
        prepare(f, stage)
        access(f, stage)
        assert old.snapshot() == before
    f.owner.enabled = False
    assert f.owner.read_override(OPERATION, 2, pc=0, sp=FRAME_SP) is None
    assert not f.owner.write_override(OPERATION, 2, 0, pc=0, sp=FRAME_SP)
    for action in (lambda: old.read_override(OPERATION, 2, pc=0),
                   lambda: old.write_override(OPERATION, 2, 0, pc=0),
                   lambda: old.read_override(CONFIGURATION, 2, pc=STEPS[0][1]),
                   lambda: old.write_override(CONFIGURATION, 2, 0x100, pc=STEPS[1][1])):
        with pytest.raises(Trap): action()
    assert old.snapshot() == before and f.backing[OPERATION] == 1 and f.backing[CONFIGURATION] == 0x900


def test_actual_native_leaf_helper_executes_two_reads_two_writes_and_returns_without_other_io(med_config_fixture):
    f = med_config_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = AFEMEDConfigurationCycle(f.image, f.backing, **dict(f.kwargs, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    before = copy.deepcopy((f.second, f.afe, f.analog, f.wt)), dict(f.backing)
    accesses, ordinary_writes = [], []
    def read(cpu, offset, width, user):
        address, pc = 0x80400000 + offset, cpu.reg_read(REGS[15])
        value = owner.read_override(address, width, pc=pc, sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
        assert value is not None
        accesses.append(('read', address, width, value, pc))
        return value
    def write(cpu, offset, width, value, user):
        address, pc = 0x80400000 + offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        accesses.append(('write', address, width, value, pc))
    def code(cpu, pc, width, user):
        if pc == RETURN_PC: cpu.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, mode, a, w, v, u: ordinary_writes.append((a, w, v)) if a < 0x50000000 else None)
    cpu.emu_start(STEPS[0][1] | 1, 0, count=64)
    assert cpu.reg_read(REGS[15]) == RETURN_PC
    assert accesses == [(direction, CONFIGURATION, 2, value, pc) for direction, pc, value in STEPS]
    assert ordinary_writes == [] and owner.snapshot()['completed']
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.second, f.afe, f.analog, f.wt) == before[0] and f.backing == before[1]


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(second_fir_snapshot=None), dict(afe_start_snapshot=None), dict(analog_power_snapshot=None), dict(wt_stop_snapshot=None)])
def test_typed_constructor_and_predecessor_callbacks_are_required(med_config_fixture, changes):
    f = med_config_fixture
    with pytest.raises(ValueError): AFEMEDConfigurationCycle(f.image, f.backing, **(f.kwargs | changes))


def test_other_ports_delegate_and_external_image_identity_is_required(med_config_fixture):
    f = med_config_fixture
    f.owner.enabled = True
    assert f.owner.read_override(OPERATION, 2, pc=0) is None
    assert not f.owner.write_override(0x80500208, 2, 0, pc=0)
    with pytest.raises(ValueError): AFEMEDConfigurationCycle(b'not firmware', f.backing, **f.kwargs)
