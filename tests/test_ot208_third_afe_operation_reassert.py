"""Third native OP echo: genuine archive tail and complete opaque-bit proof."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.opaque_third_afe_audio_operation_reassert import OpaqueThirdAFEAudioOperationReassert
from ot208.opaque_afe_audio_operation_reassert import (
    OPERATION, CONFIGURATION, READ_PC, STORE_PC, CONFIG_READ_PC, CONFIG_STORE_PC, FRAME_SP, PATH)
from test_ot208_opaque_afe_audio_operation_reassert import REGS, native_cpu


@pytest.fixture(scope='module')
def third_operation_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    checkpoint = os.environ.get('OT208_THIRD_AFE_OPERATION_CHECKPOINT')
    if not firmware or not checkpoint:
        pytest.skip('external firmware and complete third-operation checkpoint are required')
    root = Path(checkpoint).resolve()
    assert not root.is_relative_to(Path(__file__).resolve().parents[1])
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return SimpleNamespace(root=root, firmware=firmware, image=load_unlocked(firmware)[0].data,
        diagnostic=json.loads((root / 'boundary-diagnostic.json').read_text()),
        low=(root / 'low-ram.bin').read_bytes(), sram=(root / 'sram.bin').read_bytes())


@pytest.fixture
def third_operation_fixture(third_operation_evidence):
    e = third_operation_evidence
    d = e.diagnostic
    f = SimpleNamespace(evidence=e, image=e.image, diagnostic=d,
        low=bytearray(e.low), sram=bytearray(e.sram), regs=d['registers']['registers'][:],
        third=copy.deepcopy(d['dsp_third_upsample_fir_copy']),
        cycle=copy.deepcopy(d['afe_third_med_configuration_cycle']),
        previous=copy.deepcopy(d['afe_med_configuration_cycle']),
        low2=copy.deepcopy(d['opaque_second_analog_audio_power_low2_clear']),
        wt=copy.deepcopy(d['virtual_second_wt_stop_service']),
        afe=copy.deepcopy(d['afe_pending_audio_start']),
        analog=copy.deepcopy(d['analog_audio_power_request']),
        oldop=copy.deepcopy(d['opaque_afe_audio_operation_reassert']),
        backing={int(a, 16): v for a, v in d['afe_configuration']['registers'].items()})
    def read(address, size):
        if 0x08000000 <= address < address + size <= 0x08400000:
            return f.image[address - 0x08000000:address - 0x08000000 + size]
        if 0 <= address < address + size <= len(f.low): return bytes(f.low[address:address + size])
        if 0x40000000 <= address < address + size <= 0x4000A000:
            return bytes(f.sram[address - 0x40000000:address - 0x40000000 + size])
        raise AssertionError('guard requested a device value')
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        third_fir_snapshot=lambda: f.third, third_med_snapshot=lambda: f.cycle,
        previous_cycle_snapshot=lambda: f.previous, second_low2_snapshot=lambda: f.low2,
        second_wt_snapshot=lambda: f.wt, previous_operation_snapshot=lambda: f.oldop,
        afe_start_snapshot=lambda: f.afe, analog_power_snapshot=lambda: f.analog)
    f.owner = OpaqueThirdAFEAudioOperationReassert(f.image, f.backing, **f.kwargs)
    return f


def admit(f, **changes):
    f.owner.enabled = True
    args = dict(address=OPERATION, width=2, pc=READ_PC, sp=FRAME_SP, r2=0x80000320)
    args.update(changes)
    return f.owner.read_override(**args)


def parents(f):
    return copy.deepcopy((f.third, f.cycle, f.previous, f.low2, f.wt, f.afe, f.analog, f.oldop))


def run_native(f, *, stop=PATH[-1], global_first=True, disable_at=None):
    cpu, reads, writes, path = native_cpu(f), [], [], []
    owner = OpaqueThirdAFEAudioOperationReassert(f.image, f.backing, **dict(f.kwargs,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    def read(uc, offset, width, user):
        address, pc = 0x80400000 + offset, uc.reg_read(REGS[15])
        value = owner.read_override(address, width, pc=pc, sp=uc.reg_read(REGS[13]), r2=uc.reg_read(REGS[2]))
        assert value is not None
        reads.append((address, width, value, pc))
        return value
    def write(uc, offset, width, value, user):
        address, pc = 0x80400000 + offset, uc.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=uc.reg_read(REGS[13]))
        writes.append((address, width, value, pc))
        if not global_first: owner.observe_guest_write(address, width, value, pc=pc)
    def global_write(uc, access, address, width, value, user):
        if global_first: owner.observe_guest_write(address, width, value, pc=uc.reg_read(REGS[15]))
    def code(uc, pc, size, user):
        path.append(pc)
        if pc == disable_at: owner.enabled = False
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=uc.reg_read(REGS[0]), r1=uc.reg_read(REGS[1]),
                r2=uc.reg_read(REGS[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(REGS[13]))
        if pc == stop: uc.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, global_write)
    cpu.emu_start(READ_PC | 1, 0, count=64)
    return cpu, owner, reads, writes, path


def test_default_and_earlier_phases_delegate_without_guest_inspection(third_operation_fixture):
    f = third_operation_fixture
    f.owner._read = lambda *a: pytest.fail('early phase inspected memory')
    f.owner._regs = lambda *a: pytest.fail('early phase inspected registers')
    assert f.owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
    f.owner.enabled = True
    for state, key in ((f.third, 'mcu_copy_stores_complete'), (f.cycle, 'completed')):
        state[key] = False
        assert f.owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
        state[key] = True
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('global_first', [True, False])
def test_actual_native_third_or1_and_configuration_tail_preserve_all_previous_histories(third_operation_fixture, global_first):
    f = third_operation_fixture
    before = parents(f), dict(f.backing)
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH]
    assert reads == [(OPERATION, 2, 1, READ_PC), (CONFIGURATION, 2, 0x900, CONFIG_READ_PC)]
    assert writes == [(OPERATION, 2, 1, STORE_PC), (CONFIGURATION, 2, 0x900, CONFIG_STORE_PC)]
    state = owner.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['operation_partial_word'] == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert state['predecessor_history_sha256'] and not state.get('pending_analog_ff_before_cleanup')
    assert (parents(f), f.backing) == before
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert cpu.reg_read(REGS[0]) == cpu.reg_read(REGS[2]) == 0x900
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x33
    owner.enabled = False
    assert owner.read_override(OPERATION, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert not owner.write_override(OPERATION, 2, 1, pc=STORE_PC, sp=FRAME_SP)


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(pc=READ_PC + 2), dict(sp=FRAME_SP + 4), dict(r2=True), dict(r2=0)])
def test_only_exact_new_native_operation_read_may_start(third_operation_fixture, changes):
    f = third_operation_fixture
    with pytest.raises(Trap): admit(f, **changes)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_exact_callback_operands_and_native_frame_remain_required(third_operation_fixture, register):
    f = third_operation_fixture
    f.regs[register] ^= 1
    with pytest.raises(Trap): admit(f)


@pytest.mark.parametrize('change', [
    lambda f: f.backing.__setitem__(OPERATION, 0),
    lambda f: f.backing.__setitem__(CONFIGURATION, 0x100),
    lambda f: f.third['captured_writes'][0].update(value=0),
    lambda f: f.third.update(predecessor_history_sha256=None),
    lambda f: f.cycle.update(predecessor_history_sha256='0' * 64),
    lambda f: f.cycle['captured_accesses'][0].update(value=0x100),
    lambda f: f.previous['captured_accesses'][0].update(width=True),
    lambda f: f.low2.update(unknown_mask=0),
    lambda f: f.wt['request'].update(source='reconstructed history'),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.analog.update(mcu_second_queued_zero_requests=1),
    lambda f: f.oldop.update(completed=False),
    lambda f: f.oldop['operation_partial_word'].update(known_mask=0xFFFF),
    lambda f: f.low.__setitem__(0x45B78, 1),
    lambda f: f.low.__setitem__(0x45BB4, 4),
    lambda f: f.low.__setitem__(0x45BB8, 4),
    lambda f: f.low.__setitem__(0x45B80, 3),
    lambda f: f.low.__setitem__(0x45BE0, 1),
    lambda f: f.low.__setitem__(0x12749, 1),
    lambda f: f.low.__setitem__(0x1C9F0, 0),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x24, 0),
    lambda f: f.sram.__setitem__(0x3250, f.sram[0x3250] ^ 1),
])
def test_actual_fifth_packet_and_third_copy_cycle_parents_are_required(third_operation_fixture, change):
    f = third_operation_fixture
    change(f)
    with pytest.raises(Trap): admit(f)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('kind', ['register', 'flags', 'pc', 'frame', 'parent', 'code'])
def test_unknown_operation_register_cannot_escape_unproved_continuation(third_operation_fixture, kind):
    f = third_operation_fixture
    assert admit(f) == 1
    f.regs[2], f.regs[15] = 1, PATH[0]
    pc, flags = PATH[0], 0x33
    if kind == 'register': f.regs[2] = 0
    elif kind == 'flags': flags = 0x40000033
    elif kind == 'pc': pc += 2
    elif kind == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    elif kind == 'parent': f.oldop['effects'] += ' changed'
    else:
        original = f.owner._read
        f.owner._read = lambda a, n: b'\0' * n if a == 0x0818458C else original(a, n)
    with pytest.raises(Trap):
        f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2], cpsr=flags, sp=FRAME_SP)


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_operation_echo_requires_both_observers_before_configuration_clobber(third_operation_fixture, missing):
    f = third_operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    if missing == 'Board': owner.observe_guest_write(OPERATION, 2, 1, pc=STORE_PC)
    else: assert owner.write_override(OPERATION, 2, 1, pc=STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], CONFIG_READ_PC)
    with pytest.raises(Trap, match='both Board and global'):
        owner.observe_instruction(CONFIG_READ_PC, r0=0, r1=OPERATION, r2=1, cpsr=0x33, sp=FRAME_SP)


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_configuration_reassert_requires_both_observers_before_return(third_operation_fixture, missing):
    f = third_operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=CONFIG_STORE_PC)
    if missing == 'Board': owner.observe_guest_write(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC)
    else: assert owner.write_override(CONFIGURATION, 2, 0x900, pc=CONFIG_STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], 0x081845B2)
    with pytest.raises(Trap, match='both accepted-store'):
        owner.observe_instruction(0x081845B2, r0=0x900, r1=OPERATION, r2=0x900, cpsr=0x33, sp=FRAME_SP)


@pytest.mark.parametrize('disable_at', [PATH[0], CONFIG_READ_PC])
def test_disabling_does_not_release_pending_confinement(third_operation_fixture, disable_at):
    cpu, owner, _, _, _ = run_native(third_operation_fixture, disable_at=disable_at)
    assert owner.snapshot()['completed'] and owner.enabled is False


def test_all32768_upper15_assignments_echo_only_to_sameword_and_converge(third_operation_fixture):
    """Unchanged actual instructions; assignments enumerate uncertainty, not inputs."""
    f, source = third_operation_fixture, {'word': 1}
    cpu, paths, outcomes, path, writes = native_cpu(f), set(), set(), [], []
    def read(uc, offset, width, user):
        assert width == 2 and offset in (0x20, 0x24)
        return source['word'] if offset == 0x20 else 0x900
    def write(uc, offset, width, value, user):
        writes.append((offset, width, value, uc.reg_read(REGS[15])))
    def code(uc, pc, size, user):
        path.append(pc)
        if pc == PATH[-1]: uc.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    for upper in range(32768):
        source['word'] = (upper << 1) | 1
        path.clear()
        writes.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
        for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        assert writes == [(0x20, 2, source['word'], STORE_PC), (0x24, 2, 0x900, CONFIG_STORE_PC)]
        paths.add(tuple(path))
        outcomes.add((tuple(cpu.reg_read(reg) for reg in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {tuple([READ_PC, *PATH])} and len(outcomes) == 1
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert not f.owner.snapshot()['issued'] and f.backing[OPERATION] == 1


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(third_fir_snapshot=None),
    dict(third_med_snapshot=None), dict(previous_cycle_snapshot=None), dict(second_low2_snapshot=None),
    dict(second_wt_snapshot=None), dict(previous_operation_snapshot=None), dict(afe_start_snapshot=None),
    dict(analog_power_snapshot=None), dict(memory_read=None), dict(registers=None)])
def test_constructor_rejects_missing_actual_proof_callbacks(third_operation_fixture, changes):
    f = third_operation_fixture
    with pytest.raises(ValueError): OpaqueThirdAFEAudioOperationReassert(f.image, f.backing, **(f.kwargs | changes))


def test_actual_coherent_third_med_archive_native_tail_preserves_old_operation_and_spent_budgets(third_operation_fixture):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    f = third_operation_fixture
    machine = load_state(OT208Machine(f.evidence.firmware, OT208Profile(**f.evidence.diagnostic['settings'])),
                         f.evidence.root / 'next-boundary.ppst')
    assert machine.cpu.reg(15) == READ_PC
    assert machine.diagnostic_memory_read(0, 0x100000) == bytes(f.low)
    assert machine.diagnostic_memory_read(0x40000000, 0xA000) == bytes(f.sram)
    f.third = machine.dsp_third_upsample_fir_copy.snapshot()
    f.cycle = machine.afe_third_med_configuration_cycle.snapshot()
    f.previous = machine.afe_med_configuration_cycle.snapshot()
    f.low2 = machine.opaque_second_analog_audio_power_low2_clear.snapshot()
    f.wt = machine.virtual_second_wt_stop_service.snapshot()
    f.afe = machine.afe_pending_audio_start.snapshot()
    f.analog = machine.analog_audio_power_request.snapshot()
    f.oldop = machine.opaque_afe_audio_operation_reassert.snapshot()
    # The AFE diagnostic contains its owned subset; the real shared dictionary
    # also retains other Board registers. Use the loader's complete map here.
    assert all(machine.board.afe.backing.get(a) == v for a, v in f.backing.items())
    f.backing = dict(machine.board.afe.backing)
    old = parents(f)
    cpu, owner, reads, writes, _ = run_native(f)
    assert owner.snapshot()['completed']
    assert len(reads) == len(writes) == 2 and cpu.reg_read(REGS[15]) == PATH[-1]
    assert parents(f) == old and machine.opaque_afe_audio_operation_reassert.snapshot() == f.oldop
    assert machine.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert machine.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    assert machine.cpu.reg(15) == READ_PC  # Isolated replay never advances the archived Machine.
