"""Native operation OR1 preserves unknown upper15, then clobbers them via CON1."""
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
from ot208.afe_config import AFEConfiguration
from ot208.opaque_afe_audio_operation_reassert import (OpaqueAFEAudioOperationReassert,
    OPERATION, CONFIGURATION, READ_PC, STORE_PC, CONFIG_READ_PC, CONFIG_STORE_PC, FRAME_SP, PATH)


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def operation_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SECOND_AFE_OPERATION_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete second AFE operation checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        json.loads((root / 'second-native-fir-snapshot.json').read_text()),
        json.loads((root / 'second-med-cycle-snapshot.json').read_text()),
        {int(k, 16): v for k, v in json.loads((root / 'board-config-authored.json').read_text()).items()})


@pytest.fixture
def operation_fixture(operation_evidence):
    image, diagnostic, low, sram, second, cycle, backing = operation_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        backing=copy.deepcopy(backing), second=copy.deepcopy(second), cycle=copy.deepcopy(cycle),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']), analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']), regs=diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], second_fir_snapshot=lambda: f.second,
        med_cycle_snapshot=lambda: f.cycle, afe_start_snapshot=lambda: f.afe,
        analog_power_snapshot=lambda: f.analog, wt_stop_snapshot=lambda: f.wt)
    f.owner = OpaqueAFEAudioOperationReassert(image, f.backing, **f.kwargs)
    return f


def admit(f):
    f.owner.enabled = True
    return f.owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP, r2=0x80000320)


def native_cpu(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    return cpu


def run_native(f, *, stop=PATH[-1], global_first=True, disable_at=None):
    cpu, reads, writes, path = native_cpu(f), [], [], []
    owner = OpaqueAFEAudioOperationReassert(f.image, f.backing, **dict(f.kwargs,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    def read(cpu, offset, width, user):
        address, pc = 0x80400000 + offset, cpu.reg_read(REGS[15])
        value = owner.read_override(address, width, pc=pc, sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
        assert value is not None
        reads.append((address, width, value, pc))
        return value
    def write(cpu, offset, width, value, user):
        address, pc = 0x80400000 + offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value, pc))
        if not global_first: owner.observe_guest_write(address, width, value, pc=pc)
    def global_write(cpu, access, address, width, value, user):
        if global_first: owner.observe_guest_write(address, width, value, pc=cpu.reg_read(REGS[15]))
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == disable_at:
            owner.enabled = False
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]), r2=cpu.reg_read(REGS[2]),
                cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == stop: cpu.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, global_write)
    cpu.emu_start(READ_PC | 1, 0, count=64)
    return cpu, owner, reads, writes, path


def test_default_and_early_startup_delegate_without_guest_inspection(operation_fixture):
    f = operation_fixture
    f.owner._read = lambda *a: pytest.fail('disabled owner read guest memory')
    f.owner._regs = lambda *a: pytest.fail('disabled owner read guest registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.cycle['completed'] = False
    assert f.owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert not f.owner.snapshot()['issued']


def test_only_documented_bit0_is_known_at_admission_and_no_pending_history_changes(operation_fixture):
    f = operation_fixture
    before = bytes(f.low), bytes(f.sram), dict(f.backing), copy.deepcopy((f.second, f.cycle, f.afe, f.analog, f.wt))
    assert admit(f) == 1
    state = f.owner.snapshot()
    assert state['known_mask'] == 1 and state['unknown_mask'] == 0xFFFE
    assert state['operation_partial_word'] is None
    assert (bytes(f.low), bytes(f.sram), f.backing, (f.second, f.cycle, f.afe, f.analog, f.wt)) == before


@pytest.mark.parametrize('kwargs', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(pc=READ_PC + 2), dict(sp=FRAME_SP + 4), dict(r2=True), dict(r2=0)])
def test_exact_first_read_context_and_width_are_required(operation_fixture, kwargs):
    f = operation_fixture
    f.owner.enabled = True
    arguments = dict(address=OPERATION, width=2, pc=READ_PC, sp=FRAME_SP, r2=0x80000320)
    arguments.update(kwargs)
    with pytest.raises(Trap): f.owner.read_override(**arguments)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('change', [
    lambda f: f.regs.__setitem__(0, 1), lambda f: f.regs.__setitem__(1, CONFIGURATION),
    lambda f: f.regs.__setitem__(4, 1), lambda f: f.regs.__setitem__(5, 3),
    lambda f: f.regs.__setitem__(14, 0), lambda f: f.regs.__setitem__(15, READ_PC + 2),
    lambda f: f.backing.__setitem__(OPERATION, 0), lambda f: f.backing.__setitem__(CONFIGURATION, 0x100),
    lambda f: f.cycle['captured_accesses'][0].update(value=0x100),
    lambda f: f.cycle.update(predecessor_history_sha256='0' * 64),
    lambda f: f.second['captured_writes'][0].update(value=0),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.afe['captured_start'].update(value=0),
    lambda f: f.wt['virtual_inputs'][0].update(device_tick=0),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.low.__setitem__(0x45B78, 1), lambda f: f.low.__setitem__(0x45BB8, 2),
    lambda f: f.low.__setitem__(0x45B80, 2), lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x24, 0),
    lambda f: f.sram.__setitem__(0x3220, f.sram[0x3220] ^ 1),
])
def test_actual_fresh_callback_and_preserved_parent_chain_are_required_before_input(operation_fixture, change):
    f = operation_fixture
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): admit(f)
    assert f.owner.snapshot() == dict(before, enabled=True)


@pytest.mark.parametrize('kind', ['register', 'flags', 'pc', 'frame', 'parent', 'code'])
def test_unknown_register_cannot_escape_through_changed_continuation(operation_fixture, kind):
    f = operation_fixture
    admit(f)
    f.regs[2], f.regs[15] = 1, PATH[0]
    pc, flags = PATH[0], 0x33
    if kind == 'register': f.regs[2] = 0
    elif kind == 'flags': flags = 0x40000033
    elif kind == 'pc': pc += 2
    elif kind == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    elif kind == 'parent': f.afe['captured_start']['pc'] += 2
    else:
        original = f.owner._read
        f.owner._read = lambda a, s: b'\0' * s if a == 0x0818458C else original(a, s)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2],
        cpsr=flags, sp=FRAME_SP)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('global_first', [True, False])
def test_actual_native_or1_echo_known_configuration_tail_and_return_preserve_original_history(operation_fixture, global_first):
    f = operation_fixture
    before = copy.deepcopy((f.second, f.cycle, f.afe, f.analog, f.wt)), dict(f.backing)
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH]
    assert reads == [(OPERATION, 2, 1, READ_PC), (CONFIGURATION, 2, 0x900, CONFIG_READ_PC)]
    assert writes == [(OPERATION, 2, 1, STORE_PC), (CONFIGURATION, 2, 0x900, CONFIG_STORE_PC)]
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert owner.snapshot()['operation_partial_word'] == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert cpu.reg_read(REGS[0]) == cpu.reg_read(REGS[2]) == 0x900
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x33
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert ((f.second, f.cycle, f.afe, f.analog, f.wt), f.backing) == before
    owner.enabled = False
    assert owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert not owner.write_override(OPERATION, 2, 0, pc=STORE_PC, sp=FRAME_SP)
    old = AFEPendingAudioStart(f.image, f.backing, memory_read=f.read, registers=lambda n: f.regs[n],
        fir_snapshot=lambda: f.diagnostic['dsp_upsample_fir_copy'], enabled=True)
    old._start, old._config_read, old._config_write = (copy.deepcopy(f.afe[k]) for k in
        ('captured_start', 'captured_configuration_read', 'captured_configuration_reassert'))
    assert old.snapshot() == f.afe
    passive = AFEConfiguration(f.backing)
    for action in (lambda: old.read_override(OPERATION, 2, pc=READ_PC),
                   lambda: old.write_override(OPERATION, 2, 1, pc=STORE_PC),
                   lambda: old.read_override(CONFIGURATION, 2, pc=CONFIG_READ_PC),
                   lambda: passive.read_override(OPERATION, 2),
                   lambda: passive.write_override(OPERATION, 2, 0)):
        with pytest.raises(Trap): action()
    assert old.snapshot() == f.afe and f.backing[OPERATION] == 1


def test_all32768_reserved_assignments_echo_only_to_the_same_word_and_converge(operation_fixture):
    f, source = operation_fixture, {'word': 1}
    cpu, paths, outcomes, path, writes = native_cpu(f), set(), set(), [], []
    def read(cpu, offset, width, user):
        assert width == 2 and offset in (0x20, 0x24)
        return source['word'] if offset == 0x20 else 0x900
    def write(cpu, offset, width, value, user):
        writes.append((offset, width, value, cpu.reg_read(REGS[15])))
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    for upper in range(32768):
        source['word'] = (upper << 1) | 1  # Mathematical uncertainty, not measured readback.
        path.clear()
        writes.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
        for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        assert writes == [(0x20, 2, source['word'], STORE_PC), (0x24, 2, 0x900, CONFIG_STORE_PC)]
        paths.add(tuple(path))
        outcomes.add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {tuple([READ_PC, *PATH])} and len(outcomes) == 1
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert not f.owner.snapshot()['issued'] and f.backing[OPERATION] == 1


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_same_word_echo_requires_both_store_observations_before_config_read(operation_fixture, missing):
    f = operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    if missing == 'Board': owner.observe_guest_write(OPERATION, 2, 1, pc=STORE_PC)
    else: assert owner.write_override(OPERATION, 2, 1, pc=STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], CONFIG_READ_PC)
    with pytest.raises(Trap, match='both Board and global'):
        owner.observe_instruction(CONFIG_READ_PC, r0=0, r1=OPERATION, r2=1, cpsr=0x33, sp=FRAME_SP)


@pytest.mark.parametrize('kind', ['ordinary', 'wrong-port', 'wrong-width', 'wrong-value', 'wrong-pc'])
def test_only_the_actual_same_word_store_can_publish_partial_authority(operation_fixture, kind):
    f = operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    address, width, value, pc = OPERATION, 2, 1, STORE_PC
    if kind == 'ordinary': address = 0x100
    elif kind == 'wrong-port': address += 8
    elif kind == 'wrong-width': width = 4
    elif kind == 'wrong-value': value = 0
    else: pc += 2
    before = owner.snapshot()
    with pytest.raises(Trap): owner.observe_guest_write(address, width, value, pc=pc)
    with pytest.raises(Trap): owner.write_override(address, width, value, pc=pc, sp=FRAME_SP)
    assert owner.snapshot() == before


@pytest.mark.parametrize('kwargs', [dict(address=OPERATION), dict(width=4), dict(pc=CONFIG_READ_PC + 2),
                                   dict(sp=FRAME_SP + 4), dict(r2=0)])
def test_only_known_config_read_can_clobber_the_pending_opaque_register(operation_fixture, kwargs):
    f = operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=CONFIG_READ_PC)
    args = dict(address=CONFIGURATION, width=2, pc=CONFIG_READ_PC, sp=FRAME_SP, r2=1)
    args.update(kwargs)
    before = owner.snapshot()
    with pytest.raises(Trap): owner.read_override(**args)
    assert owner.snapshot() == before


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_known_config_reassert_also_requires_both_accepted_store_observations(operation_fixture, missing):
    f = operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=CONFIG_STORE_PC)
    if missing == 'Board': owner.observe_guest_write(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC)
    else: assert owner.write_override(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], 0x081845B2)
    before = owner.snapshot()
    with pytest.raises(Trap, match='both accepted-store'):
        owner.observe_instruction(0x081845B2, r0=0x900, r1=OPERATION, r2=0x900, cpsr=0x33, sp=FRAME_SP)
    assert owner.snapshot() == before


def test_duplicate_config_read_or_store_cannot_expand_the_one_transaction(operation_fixture):
    f = operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=CONFIG_READ_PC)
    assert owner.read_override(CONFIGURATION, 2, pc=CONFIG_READ_PC, sp=FRAME_SP, r2=1) == 0x900
    before = owner.snapshot()
    with pytest.raises(Trap): owner.read_override(CONFIGURATION, 2, pc=CONFIG_READ_PC, sp=FRAME_SP, r2=1)
    assert owner.snapshot() == before
    cpu, owner, _, _, _ = run_native(f, stop=CONFIG_STORE_PC)
    assert owner.write_override(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC, sp=FRAME_SP)
    owner.observe_guest_write(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC)
    before = owner.snapshot()
    with pytest.raises(Trap): owner.write_override(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC, sp=FRAME_SP)
    with pytest.raises(Trap): owner.observe_guest_write(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC)
    assert owner.snapshot() == before


def test_disable_cannot_bypass_pending_exclusivity_or_turn_partial_word_into_readback(operation_fixture):
    f = operation_fixture
    cpu, owner, reads, writes, path = run_native(f, disable_at=PATH[0])
    assert owner.snapshot()['completed'] and not owner.enabled
    assert owner.snapshot()['operation_partial_word'] == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert len(reads) == len(writes) == 2
    assert owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert owner.read_override(CONFIGURATION, 2, pc=CONFIG_READ_PC, sp=FRAME_SP) is None


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(second_fir_snapshot=None), dict(med_cycle_snapshot=None), dict(afe_start_snapshot=None),
    dict(analog_power_snapshot=None), dict(wt_stop_snapshot=None)])
def test_constructor_requires_typed_and_complete_contract(operation_fixture, changes):
    f = operation_fixture
    with pytest.raises(ValueError): OpaqueAFEAudioOperationReassert(f.image, f.backing, **(f.kwargs | changes))


def test_other_ports_and_wrong_images_do_not_acquire_an_owner(operation_fixture):
    f = operation_fixture
    f.owner.enabled = True
    assert f.owner.read_override(CONFIGURATION, 2, pc=0) is None
    assert not f.owner.write_override(CONFIGURATION, 2, 0x900, pc=0)
    with pytest.raises(ValueError): OpaqueAFEAudioOperationReassert(b'not firmware', f.backing, **f.kwargs)
