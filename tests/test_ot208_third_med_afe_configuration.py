"""Actual third-MED R/W leaf replay; no new hardware input or engine execution.

The positive fixture reads the complete external ROM/RAM/SRAM capture. Negative
fixtures deliberately corrupt individual fields and are never runtime evidence.
Only the native four-access configuration leaf executes in the isolated CPU.
"""
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.afe_med_configuration_cycle import CONFIGURATION, OPERATION, FRAME_SP, STEPS, RETURN_PC
from ot208.afe_pending_audio_start import AFEPendingAudioStart
from ot208.afe_third_med_configuration_cycle import AFEThirdMEDConfigurationCycle
from ot208.variant import load_unlocked, UNLOCKED_IMAGE_SHA256
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
PARENTS = ('third', 'previous', 'analog', 'low2', 'wt', 'afe')


@pytest.fixture(scope='module')
def third_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    location = os.environ.get('OT208_THIRD_MED_AFE_CHECKPOINT')
    if not firmware or not location:
        pytest.skip('external unlocked image and complete third MED AFE checkpoint are required')
    root = Path(location)
    encoded = (root / 'boundary-diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == 'cb29fa8dd47f934810229de2943d96b4e0fb014310d2cf2ca58687120ed0dc4f'
    diagnostic = json.loads(encoded)
    assert diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    # Boundary archive precedes the failed read's pre-instruction admission;
    # diagnostic.json records the later attempted access one admission ahead.
    assert diagnostic['instruction_admissions'] == 198644527
    assert diagnostic['device_clock_ticks'] == 361560149
    assert diagnostic['registers']['registers'][15] == STEPS[0][1]
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert sha256(low).hexdigest() == 'f695ea9dc043c7c8bd413a8e54b72ae6f3fdf57a9e2fb53427c78254b53146fc'
    assert sha256(sram).hexdigest() == 'b5a2aef394b4a0ceeef670ab0d495aeac0b40735aa8a3921370bc04229ce7f8f'
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == UNLOCKED_IMAGE_SHA256
    return image, diagnostic, low, sram


@pytest.fixture
def third_fixture(third_evidence):
    image, diagnostic, low, sram = third_evidence
    backing = {int(address, 16): value for address, value in diagnostic['afe_configuration']['registers'].items()}
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        backing=backing, regs=diagnostic['registers']['registers'][:],
        third=copy.deepcopy(diagnostic['dsp_third_upsample_fir_copy']),
        previous=copy.deepcopy(diagnostic['afe_med_configuration_cycle']),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        low2=copy.deepcopy(diagnostic['opaque_second_analog_audio_power_low2_clear']),
        wt=copy.deepcopy(diagnostic['virtual_second_wt_stop_service']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']))

    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            offset = address - 0x08000000
            return image[offset:offset + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])

    def previous():
        # The real old owner views this SAME latch. Only its live derived word
        # follows the new MCU stores; its historical four records stay frozen.
        return copy.deepcopy(f.previous) | {'shared_configuration_word': f.backing[CONFIGURATION]}

    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], third_fir_snapshot=lambda: f.third,
        previous_cycle_snapshot=previous, analog_power_snapshot=lambda: f.analog,
        second_low2_snapshot=lambda: f.low2, second_wt_snapshot=lambda: f.wt,
        afe_start_snapshot=lambda: f.afe)
    f.owner = AFEThirdMEDConfigurationCycle(image, f.backing, **f.kwargs)
    return f


def prepare(f, stage):
    operands = ((0x0823709E, 0x681073D4), (0x100, 0xC00), (0x100, 0xC00), (0x900, 0x800))
    f.regs[:3] = [CONFIGURATION, *operands[stage]]
    f.regs[15] = STEPS[stage][1]


def access(f, stage, **changes):
    direction, pc, value = STEPS[stage]
    kwargs = dict(address=CONFIGURATION, width=2, pc=pc, sp=FRAME_SP)
    if direction == 'write':
        kwargs['value'] = value
    kwargs.update(changes)
    return getattr(f.owner, direction + '_override')(**kwargs)


def parents(f):
    return copy.deepcopy(tuple(getattr(f, name) for name in PARENTS))


def test_intrinsic_disabled_and_incomplete_copy_delegate_without_guest_inspection(third_fixture):
    f = third_fixture
    f.owner._read = lambda *args: pytest.fail('disabled or early owner inspected guest memory')
    f.owner._regs = lambda *args: pytest.fail('disabled or early owner inspected CPU operands')
    before = f.owner.snapshot(), dict(f.backing)
    assert access(f, 0) is None and access(f, 1) is False
    assert (f.owner.snapshot(), f.backing) == before
    f.owner.enabled = True
    f.third['mcu_copy_stores_complete'] = False
    assert access(f, 0) is None and access(f, 1) is False
    assert f.owner.snapshot()['captured_accesses'] == []


def test_exact_third_cycle_only_changes_live_configuration_then_retires(third_fixture):
    f = third_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), parents(f), dict(f.backing)
    for stage, expected in enumerate((0x900, True, 0x100, True)):
        prepare(f, stage)
        assert access(f, stage) == expected
        assert f.backing == before[3] | {CONFIGURATION: 0x100 if stage in (1, 2) else 0x900}
        assert f.kwargs['previous_cycle_snapshot']()['shared_configuration_word'] == f.backing[CONFIGURATION]
    state = f.owner.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['mcu_configuration_reads'] == state['mcu_configuration_writes'] == 2
    assert state['captured_accesses'] == [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
                                         for d, p, v in STEPS]
    assert (bytes(f.low), bytes(f.sram), parents(f), f.backing) == before
    assert f.backing[OPERATION] == 1 and f.backing[0x80500208] == 0x1C
    state['captured_accesses'][0]['value'] = 0
    assert f.owner.snapshot()['captured_accesses'][0]['value'] == 0x900
    assert access(f, 0) is None and access(f, 1) is False


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(pc=STEPS[0][1] + 2), dict(sp=FRAME_SP + 4), dict(r2=True), dict(r2=0)])
def test_read_width_pc_frame_and_real_operand_guards_are_atomic(third_fixture, changes):
    f = third_fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, 0, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(value=0x900), dict(value=0),
    dict(value=True), dict(address=OPERATION), dict(pc=STEPS[1][1] + 2), dict(sp=FRAME_SP + 4)])
def test_first_write_shape_and_value_are_required_before_mutation(third_fixture, changes):
    f = third_fixture
    f.owner.enabled = True
    assert access(f, 0) == 0x900
    prepare(f, 1)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, 1, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 13, 14, 15])
def test_actual_third_copy_endpoints_and_med_operands_are_required(third_fixture, register):
    f = third_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, 0)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('change', [
    lambda f: f.third['captured_writes'][0].update(value=0),
    lambda f: f.third.update(captured_halfwords=15),
    lambda f: f.third.update(predecessor_history_sha256=None),
    lambda f: f.third.update(source_sha256='0' * 64),
    lambda f: f.previous['captured_accesses'][0].update(value=0x100),
    lambda f: f.previous.update(predecessor_history_sha256=None),
    lambda f: f.previous['pending_analog_ff_before_cleanup'].update(unknown_mask=0),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.analog['captured_second_shutdown_low2_clear'].update(unknown_mask=0),
    lambda f: f.wt['request'].update(source='reconstructed-from-flag'),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.low2.update(global_store_observed=False),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.backing.__setitem__(OPERATION, 0),
    lambda f: f.analog.update(mcu_second_queued_zero_requests=1),
])
def test_changed_history_uncertainty_or_pending_operation_cannot_grant_readback(third_fixture, change):
    f = third_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, 0)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('address', [FRAME_SP + 0x8C, 0x12749, 0x1C9EC, 0x1C54C + 8,
    0x45B74 + 3, 0x45B7C, 0x45B7C + 4, 0x45BAC + 8, 0x45BAC + 12])
def test_changed_native_frame_asset_or_consumed_queue_remains_diagnostic(third_fixture, address):
    f = third_fixture
    f.owner.enabled = True
    f.low[address] ^= 1  # Negative fixture only: changed producer/consumer/flag/parent byte.
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, 0)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('kind', ['replay', 'skip', 'wrong-direction', 'parent', 'backing', 'code'])
def test_replay_reordering_and_changed_followups_do_not_advance_credit(third_fixture, kind):
    f = third_fixture
    f.owner.enabled = True
    assert access(f, 0) == 0x900
    stage = {'replay': 0, 'skip': 3, 'wrong-direction': 2}.get(kind, 1)
    prepare(f, stage)
    if kind == 'parent':
        f.previous['pending_analog_ff_before_cleanup']['original_analog_snapshot_sha256'] = 'a' * 64
    elif kind == 'backing':
        f.backing[CONFIGURATION] = 0x100
    elif kind == 'code':
        ordinary = f.owner._read
        f.owner._read = lambda a, n: bytes(n) if a == 0x080D8FDC else ordinary(a, n)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, stage)
    assert (f.owner.snapshot(), f.backing) == before


def test_original_pending_owner_still_rejects_operation_and_future_configuration(third_fixture):
    f = third_fixture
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
    assert f.owner.read_override(OPERATION, 2, pc=0) is None
    assert not f.owner.write_override(OPERATION, 2, 0, pc=0)
    for action in (lambda: old.read_override(OPERATION, 2, pc=0),
                   lambda: old.write_override(OPERATION, 2, 0, pc=0),
                   lambda: old.read_override(CONFIGURATION, 2, pc=STEPS[0][1]),
                   lambda: old.write_override(CONFIGURATION, 2, 0x100, pc=STEPS[1][1])):
        with pytest.raises(Trap):
            action()
    assert old.snapshot() == before and f.backing[OPERATION] == 1


def test_actual_native_third_leaf_executes_four_accesses_and_no_other_io(third_fixture):
    f = third_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for register, value in zip(REGS, f.regs):
        cpu.reg_write(register, value)
    owner = AFEThirdMEDConfigurationCycle(f.image, f.backing, **(f.kwargs | dict(
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before = parents(f), dict(f.backing)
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

    def boundary(cpu, pc, width, user):
        if pc == RETURN_PC:
            cpu.emu_stop()

    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, boundary)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, mode, a, w, v, user:
        ordinary_writes.append((a, w, v)) if a < 0x50000000 else None)
    cpu.emu_start(STEPS[0][1] | 1, 0, count=64)
    assert cpu.reg_read(REGS[15]) == RETURN_PC
    assert accesses == [(direction, CONFIGURATION, 2, value, pc) for direction, pc, value in STEPS]
    assert owner.snapshot()['completed'] and ordinary_writes == []
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert bytes(cpu.mem_read(0x08000000, len(f.image))) == f.image
    assert (parents(f), f.backing) == before
    assert (f.wt['issued_notifications'], f.diagnostic['virtual_wt_stop_service']['issued_notifications'],
            f.diagnostic['virtual_keytone_start']['issued_test_inputs']) == (7, 7, 2)
    assert f.analog['partial_control_word'] == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
    assert int.from_bytes(f.low[0x45B7C:0x45B80], 'little') == 3
    assert int.from_bytes(f.low[0x45B80:0x45B84], 'little') == 2


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(third_fir_snapshot=None), dict(previous_cycle_snapshot=None), dict(analog_power_snapshot=None),
    dict(second_low2_snapshot=None), dict(second_wt_snapshot=None), dict(afe_start_snapshot=None)])
def test_constructor_requires_typed_enable_and_actual_predecessor_callbacks(third_fixture, changes):
    f = third_fixture
    with pytest.raises(ValueError):
        AFEThirdMEDConfigurationCycle(f.image, f.backing, **(f.kwargs | changes))


def test_other_ports_delegate_and_external_image_identity_is_required(third_fixture):
    f = third_fixture
    f.owner.enabled = True
    assert f.owner.read_override(OPERATION, 2, pc=0) is None
    assert not f.owner.write_override(0x80500208, 2, 0, pc=0)
    with pytest.raises(ValueError):
        AFEThirdMEDConfigurationCycle(b'not firmware', f.backing, **f.kwargs)
