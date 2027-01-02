"""Real first-SELECT logger; opaque scalars never become SIM status knowledge."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as a

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_sim_t0_diagnostics import (
    OpaqueSIMT0Diagnostics, BASE, STATUS_PC, DEBUG_PC, GATE_PC, FRAME_SP, PATH, UNKNOWN_OFFSETS)
from ot208.opaque_sim_diagnostics import _same
from ot208.sim_dma import live_dma_snapshot
from ot208.virtual_sim_card import live_card_snapshot
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare

REGS = [getattr(a, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [a.UC_ARM_REG_SP, a.UC_ARM_REG_LR, a.UC_ARM_REG_PC]


@pytest.fixture(scope='module')
def actual():
    image, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SIM_T0_DIAGNOSTIC_STATE')
    if not image or not archive:
        pytest.skip('external unlocked image and coherent first T0 diagnostic archive required')
    archive = Path(archive)
    diagnostic = json.loads((archive.parent / 'diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(image, profile), archive)
    assert machine.cpu.reg(15) == STATUS_PC and machine.instruction_clock() == 86030330
    assert machine.device_clock() == 97555412
    return SimpleNamespace(machine=machine, firmware=image, archive=archive, profile=profile)


def test_live_sim_proofs_are_fresh_and_full_public_snapshots_stay_detached(actual):
    card, dma = actual.machine.virtual_sim_card, actual.machine.sim_dma
    card_before, dma_before = card.snapshot(), dma.snapshot()
    assert _same(live_card_snapshot(card.snapshot), card_before)
    assert _same(live_dma_snapshot(dma.snapshot), dma_before)
    assert live_dma_snapshot(dma.snapshot)['captured_writes'] is dma._records
    assert card_before['recent'][0] is not card._history[0]
    assert dma_before['captured_writes'][0] is not dma._records[0]

    # Mutating an isolated capture's actual owner must invalidate the cached
    # entry proof even when Python's ordinary scalar equality would accept it.
    row = dma._records[0]
    width = row['width']
    try:
        row['width'] = float(width)
        assert not _same(live_dma_snapshot(dma.snapshot), dma_before)
    finally:
        row['width'] = width
    assert _same(live_dma_snapshot(dma.snapshot), dma_before)

    alternate = {'custom': True}
    assert live_dma_snapshot(lambda: alternate) is alternate
    assert live_card_snapshot(lambda: alternate) is alternate


@pytest.fixture
def f(actual):
    m = actual.machine
    f = SimpleNamespace(image=bytearray(m.firmware.data),
        low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr,
        card=deepcopy(m.virtual_sim_card.snapshot()), dma=deepcopy(m.sim_dma.snapshot()))
    def read(address, size):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address-base:address-base+size])
        pytest.fail('opaque guard attempted an MMIO source read')
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        card_snapshot=lambda: f.card, dma_snapshot=lambda: f.dma)
    f.owner = OpaqueSIMT0Diagnostics(f.image, enabled=True, **f.kwargs)
    return f


def issue(f, **changes):
    return f.owner.read_override(**(dict(address=BASE+0x74, width=2, pc=STATUS_PC, sp=FRAME_SP) | changes))


def native(f, *, persistent_first=False, varying=None):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, f.low), (0x40000000, 0xA000, f.sram),
        (0x08000000, 0x400000, f.image), (BASE, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size)
        cpu.mem_write(base, bytes(data))
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    cpu.reg_write(a.UC_ARM_REG_CPSR, f.cpsr)
    owner = OpaqueSIMT0Diagnostics(f.image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), card_snapshot=lambda: f.card,
        dma_snapshot=lambda: f.dma, enabled=True)
    f.cpu, f.owner, f.path, f.mmio, f.writes = cpu, owner, [], [], []
    def code(uc, pc, size, _):
        f.path.append(pc)
        if varying is None:
            owner.check_code_fetch(pc, size)
            if owner.sequence_pending:
                owner.observe_instruction(pc, sp=uc.reg_read(REGS[13]), cpsr=uc.reg_read(a.UC_ARM_REG_CPSR))
        if pc == GATE_PC: uc.emu_stop()
    def read(uc, access, address, size, value, _):
        if BASE <= address < BASE+0x1000:
            pc = uc.reg_read(REGS[15])
            if varying is None:
                value = owner.read_override(address, size, pc=pc, sp=uc.reg_read(REGS[13]))
                assert value is not None
            else:
                assert size == 2 and address in (BASE+0x74, BASE+0x70)
                value = varying[0 if address == BASE+0x74 else 1]
            f.mmio.append((pc, address, size, value))
            uc.mem_write(address, value.to_bytes(size, 'little'))
        elif varying is None: owner.check_guest_read(address, size)
    def write(uc, access, address, size, value, _):
        pc = uc.reg_read(REGS[15])
        f.writes.append((pc, address, size, value))
        if varying is None:
            if persistent_first: owner.observe_persistent_write(address, size, value, pc=pc)
            owner.observe_guest_write(address, size, value, pc=pc)
            if not persistent_first: owner.observe_persistent_write(address, size, value, pc=pc)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(STATUS_PC | 1, 0, count=200)
    return f


def test_intrinsic_disabled_does_not_inspect_or_create_knowledge(f):
    def forbidden(*args): pytest.fail('disabled owner inspected native state')
    owner = OpaqueSIMT0Diagnostics(f.image, memory_read=forbidden, registers=forbidden,
        card_snapshot=forbidden, dma_snapshot=forbidden)
    before = owner.snapshot()
    assert owner.read_override(BASE+0x74, 2, pc=STATUS_PC, sp=FRAME_SP) is None
    assert not owner.write_override(BASE+0x74, 2, 0, pc=STATUS_PC)
    assert owner.snapshot() == before
    with pytest.raises(AttributeError): owner.enabled = True


def test_admission_is_atomic_and_only_actual_stores_create_stack_uncertainty(f):
    before = bytes(f.low), bytes(f.sram), deepcopy(f.card), deepcopy(f.dma)
    assert issue(f) == 0
    assert f.owner.snapshot()['unknown_bytes'] == []
    assert before == (bytes(f.low), bytes(f.sram), f.card, f.dma)
    with pytest.raises(Trap): f.owner.write_override(BASE, 2, 1, pc=STATUS_PC)


@pytest.mark.parametrize('persistent_first', [False, True])
def test_actual_original_logger_converges_but_keeps_five_unknown_stack_halfwords(f, persistent_first):
    before = deepcopy((f.card, f.dma))
    native(f, persistent_first=persistent_first)
    state = f.owner.snapshot()
    assert f.path == [STATUS_PC, *PATH]
    assert f.mmio == [(STATUS_PC, BASE+0x74, 2, 0), (DEBUG_PC, BASE+0x70, 2, 0)]
    assert state['completed'] and state['stack_writes_observed'] == state['expected_stack_writes'] == 26
    assert state['unknown_bytes'] == sorted(FRAME_SP+n+b for n in UNKNOWN_OFFSETS for b in (0, 1))
    assert before == (f.card, f.dma)
    assert bytes(f.cpu.mem_read(0x08000000, 0x400000)) == bytes(f.image)
    for offset in UNKNOWN_OFFSETS:
        for check in (f.owner.check_guest_read, f.owner.check_functional_read, f.owner.check_code_fetch):
            with pytest.raises(Trap): check(FRAME_SP+offset, 2)
            check(FRAME_SP+offset+2, 2)
    assert f.owner.read_override(BASE+0x74, 2, pc=0x081A94B0, sp=FRAME_SP) is None
    f.owner.validate_state()


@pytest.mark.parametrize('changes', [dict(width=4), dict(width=True), dict(sp=FRAME_SP+4)])
def test_bad_access_cannot_begin(f, changes):
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f, **changes)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address', [FRAME_SP+8, FRAME_SP+0x10, FRAME_SP+0x28, FRAME_SP+0x54,
    FRAME_SP+0x9C, 0x2476D, 0x24860+0x10, 0x6532D, 0x081A91A0, 0x081A9482, 0x0812812C])
def test_actual_payload_caller_task_filter_and_code_are_required(f, address):
    if address >= 0x08000000: f.image[address-0x08000000] ^= 2
    else: f.low[address] ^= 2
    with pytest.raises(Trap): issue(f)
    assert not f.owner.sequence_pending and not f.owner.snapshot()['issued']


def test_captured_cold_sim_startup_reaches_second_activation(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_PERSISTED_SIM_FIRST_SELECT_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked firmware and persisted SIM SELECT checkpoint required')
    path = Path(archive)
    diagnostic = json.loads((path.parent / 'pre-read' / 'diagnostic.json').read_bytes())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    assert machine.cpu.reg(15) == STATUS_PC
    assert int.from_bytes(machine.diagnostic_memory_read(FRAME_SP+0x74, 4), 'little') == 0x40003E05
    assert machine.run(1, quantum=84) == 'budget_exhausted'
    assert machine.opaque_sim_t0_diagnostics.snapshot()['admitted_opaque_reads'] == 2
    assert machine.opaque_sim_t0_diagnostics.snapshot()['stack_writes_observed'] == 26
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == 0
    assert machine.sim_dma.snapshot()['accepted_starts'] == 0

    def before_post_reset_select(uc, pc, width, user):
        if machine.virtual_sim_card.snapshot()['t0_commands'] == 2:
            machine.pending = ('stop', 'before_post_reset_select')
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, before_post_reset_select, begin=STATUS_PC, end=STATUS_PC)
    try:
        assert machine.run(6000, quantum=4096) == 'before_post_reset_select'
    finally:
        machine.uc.hook_del(hook)
    card = machine.virtual_sim_card.snapshot()
    assert (card['t0_commands'], card['atr_events'], card['deactivations']) == (2, 2, 1)
    assert machine.opaque_published_sim_dma_irq_fence.snapshot()['admitted_reads'] == 1
    assert machine.native_key_event_count == 0
    assert machine.opaque_retired_sim_dma_irq_fence.snapshot()['admitted_reads'] >= 2
    saved = tmp_path / 'post-reset-first-select.ppst'
    save_state(machine, saved)
    clone = load_state(OT208Machine(firmware, profile), saved)
    assert compare(machine, clone)['equal']


@pytest.mark.parametrize('target,key,value', [('card','atr_events',0), ('card','data_reads',True),
    ('card','data_writes',4), ('card','tx',[0xA0,0xA4,0,0,3]), ('card','irq_asserted',True),
    ('card','pending_kind','t0'), ('card','t0_commands',1), ('dma','configured',False),
    ('dma','accepted_starts',1), ('dma','captured_configuration_writes',2)])
def test_cold_atr_header_and_unstarted_dma_proof_cannot_be_fabricated(f, target, key, value):
    getattr(f,target)[key] = value
    with pytest.raises(Trap): issue(f)
    assert not f.owner.snapshot()['issued']


def test_missing_store_divergence_and_unauthorized_unknown_copy_trap(f):
    issue(f)
    with pytest.raises(Trap): f.owner.observe_instruction(0x18)
    f.regs[15] = PATH[0]
    f.owner.observe_instruction(PATH[0])
    f.regs[15] = PATH[1]
    with pytest.raises(Trap): f.owner.observe_instruction(PATH[1])
    assert not f.owner.snapshot()['completed']


def test_later_known_byte_overwrite_releases_only_that_byte(f):
    native(f)
    address = FRAME_SP-100
    f.owner.observe_persistent_write(address,1,0x12,pc=0x08000000)
    f.owner.check_functional_read(address,1)
    with pytest.raises(Trap): f.owner.check_functional_read(address,2)
    assert len(f.owner.snapshot()['unknown_bytes']) == 9
    with pytest.raises(ValueError): f.owner.configure_repeated_epochs(enabled=True)
    f.owner.validate_state()


def test_persistent_state_cannot_drop_unknown_bytes_without_actual_overwrites(f):
    native(f)
    f.owner._unknown.clear()
    with pytest.raises(Trap): f.owner.validate_state()


def test_native_differential_proves_register_flags_and_only_five_saved_unknown_halfwords(f, actual):
    # Explicit isolated differential inputs, not runtime/physical SIM values.
    results = []
    for values in ((0,0),(0xFFFF,0),(0,0xFFFF),(0x1256,0xB69A)):
        run = SimpleNamespace(**vars(f))
        native(run,varying=values)
        results.append((run.path,tuple(run.cpu.reg_read(r) for r in REGS),
            run.cpu.reg_read(a.UC_ARM_REG_CPSR),bytes(run.cpu.mem_read(0,0x100000))))
    for run in results[1:]:
        assert run[:3] == results[0][:3]
        changed = {n for n,(left,right) in enumerate(zip(results[0][3],run[3])) if left != right}
        assert changed <= {FRAME_SP+n+b for n in UNKNOWN_OFFSETS for b in (0,1)}


def test_normal_machine_actual_logger_full_state_roundtrip_keeps_unknown_memory_authority(actual,tmp_path):
    m = load_state(OT208Machine(actual.firmware,actual.profile),actual.archive)
    before = deepcopy((m.virtual_sim_card.snapshot(),m.sim_dma.snapshot()))
    m.run(1,quantum=83)
    assert m.cpu.reg(15) == GATE_PC and m.pending is None
    # The code gate itself must execute as a boundary before a complete save.
    m.run(1,quantum=1)
    assert m.opaque_sim_t0_diagnostics.snapshot()['completed']
    assert before == (m.virtual_sim_card.snapshot(),m.sim_dma.snapshot())
    assert m.virtual_sim_card.snapshot()['t0_commands'] == 0 and m.sim_dma.snapshot()['accepted_starts'] == 0
    with pytest.raises(Trap): m.read(FRAME_SP,2)
    state = tmp_path/'opaque-sim-t0.ppst'
    save_state(m,state)
    clone = load_state(OT208Machine(actual.firmware,actual.profile),state)
    assert compare(m,clone)['equal']
    with pytest.raises(Trap): clone.read(FRAME_SP-100,2)
    assert clone.opaque_sim_t0_diagnostics.snapshot() == m.opaque_sim_t0_diagnostics.snapshot()
