"""FT17 byte lanes under controlled native writer inputs, not phone boot."""
from collections import deque
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG, UC_ARM_REG_CPSR

from ot756 import nor_byte_tail as tail_module
from ot756 import state as state_module
from ot756.flash import NorFlash
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library, enter  # noqa: F401
from test_ot756_flash_execute import until


PC, CODE_BASE, CODE_RAW, CODE_SIZE = 0x3C57A, 0x3C418, 0x7FF844, 0x54C
HEADER, TCB, STACK_BASE, STACK_SIZE = 0x3C408, 0x1DFC, 0x0314DB38, 0x3E8
S, TARGET = 0x0314DCD8, 0x02E30DBC
CALL_SITE, SAVED_LR = 0x03B70342, 0x03B70347


def architecture(machine):
    result = export_context(machine.cpu.save())
    result['cp15'] = {name: machine.uc.reg_read(UC_ARM_REG_CP_REG, reg) for name, reg in CP15.items()}
    return result


def seed(machine, *, sp=S, tcb=TCB, payload=0x7F):
    """Explicit synthetic ownership/data, without claiming native allocation."""
    image = machine.firmware
    machine.memory.write_code(CODE_BASE, image.data[CODE_RAW:CODE_RAW + CODE_SIZE])
    for address, value in ((0x3C404, HEADER), (HEADER, 0x8000055C),
        (HEADER+4, 0), (HEADER+8, 0x3C964), (HEADER+12, HEADER), (0x3C968, HEADER),
        (0x033C12E8, 0x3C419), (0x033C12E4, 0x3C463),
        (0x033C12EC, 0x3C501), (0x033C12F0, 0x3C901),
        (0x502C, 0x03B84E30), (0x660, 0x1A3C), (0x664, 50), (0x668, 0x40),
        (0x2D30, tcb), (0x2D34, 0x80000000)):
        machine.w32(address, value)
    machine.write(0x033C12F8, b'\0')
    machine.write(tcb, bytes(0x40))
    machine.w32(tcb + 0x18, STACK_BASE); machine.w32(tcb + 0x1C, STACK_SIZE)
    machine.w32(STACK_BASE, 0x03B6EFBD)
    machine.board.interrupts.initialization_control = 0
    buffer = sp + 0xC4
    machine.write(sp, b'\0' * 0xC8)
    words = {0x04: 1, 0x08: 1, 0x1C: TARGET, 0x24: buffer, 0x28: 1,
             0x2C: 0x3C501, 0x30: TARGET, 0x34: 0x0316154C, 0x38: buffer,
             0x3C: SAVED_LR, 0x40: 1, 0x44: 0x20000, 0x50: 1,
             0x54: 0x03B702B7, 0x60: 1, 0x64: 0x03B6DEC3}
    for offset, value in words.items(): machine.w32(sp + offset, value)
    machine.write(buffer, bytes([payload, 0xA3, 0xB4, 0xC5]))
    for reg, value in ((0, buffer+1), (1, 0), (2, 0), (3, 1), (4, 0xFFFF),
                       (5, TARGET), (6, 1), (7, 0), (8, 0), (9, 0),
                       (10, STACK_BASE), (11, 0), (12, 0x03B7BF29),
                       (13, sp), (14, SAVED_LR)):
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(PC | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return machine


@pytest.fixture
def setup(controlled_library):
    return seed(controlled_library)


def component(machine):
    return machine.nor_byte_tail


def protected(machine):
    sp = machine.cpu.reg(13)
    return (architecture(machine), machine.read(sp, 0xC8), machine.read(HEADER, 0x10),
            machine.read(CODE_BASE, CODE_SIZE), machine.read(0x033C12E0, 0x1C),
            deepcopy(component(machine).summary()), deepcopy(machine.rom_library.summary()),
            machine.flash.snapshot(), machine.device_transaction)


@pytest.mark.parametrize('sp,tcb,payload', ((S, TCB, 0x7F), (S-0x20, 0x1DBC, 0xF7)))
def test_dead_load_changes_only_temporary_and_pc_without_reading_neighboring_padding(
        controlled_library, monkeypatch, sp, tcb, payload):
    machine = seed(controlled_library, sp=sp, tcb=tcb, payload=payload)
    before = protected(machine)
    buffer, original_read = sp + 0xC4, machine.read
    reads = []
    def ownership_read(address, size):
        assert not (address < buffer+4 and buffer+1 < address+size), 'assist read unused operand/padding'
        reads.append((address, size))
        return original_read(address, size)
    def forbidden(*args, **kwargs): pytest.fail('dead load performed payload/cache/NOR work')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', ownership_read)
        patch.setattr(machine.cpu, 'memory_read', forbidden)
        patch.setattr(machine.memory, 'write', forbidden)
        patch.setattr(machine.memory, 'write_code', forbidden)
        patch.setattr(machine.uc, 'ctl_remove_cache', forbidden)
        patch.setattr(machine.flash, 'read', forbidden)
        patch.setattr(machine.flash, 'write', forbidden)
        prepared = component(machine).prepare(PC, 2)
        assert prepared is not None and architecture(machine) == before[0]
        assert component(machine).calls == 0 and not component(machine).history
        component(machine).apply(prepared)
    expected = deepcopy(before[0]); expected['shared'][0] = 0; expected['pc'] = PC+2
    assert architecture(machine) == expected
    assert machine.read(sp, 0xC8) == before[1]
    assert machine.read(HEADER, 0x10) == before[2]
    assert machine.read(CODE_BASE, CODE_SIZE) == before[3]
    assert machine.flash.snapshot() == before[7]
    assert machine.rom_library.summary() == before[6]
    assert component(machine).calls == 1 and len(component(machine).history) == 1
    assert component(machine).history[-1] == dict(kind='count1-tail-discard', family=tail_module.GENERAL_FAMILY,
        pc=PC, next_pc=PC+2, sp=sp, lr=SAVED_LR, cpsr=0x33, original_target=TARGET,
        target=TARGET, buffer=buffer, remaining=1, operand=buffer+1, program_mode=1,
        register=0, payload=None, result=0)
    assert reads
    component(machine).validate_state()
    json.dumps(component(machine).summary())


@pytest.mark.parametrize('hypothetical', (0, 0xA5, 0xC7A5, 0xFFFFFFFF))
def test_original_following_merge_erases_every_hypothetical_load_bit(controlled_library, hypothetical):
    """Manually enter after LDRH; original shifts/mask/stores execute, not boot."""
    machine = seed(controlled_library)
    machine.cpu.set_reg(0, hypothetical)
    machine.cpu.branch((PC+2) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xF0000033)
    before_flash = machine.flash.snapshot()
    until(machine, 0x3C5AA, budget=20, quantum=20)
    assert machine.cpu.reg(0) == 0xFF7F
    assert machine.cpu.reg(1) == S + 0xC6
    assert machine.u32(S + 0x28) == 0 and machine.u32(S + 0x24) == S + 0xC6
    assert machine.cpu.cpsr == 0x33
    assert component(machine).calls == 0
    after_flash = machine.flash.snapshot()
    assert {k: v for k, v in after_flash.items() if k != 'elapsed_ticks'} == {
        k: v for k, v in before_flash.items() if k != 'elapsed_ticks'}


@pytest.mark.parametrize('changed', ('mode', 'state', 'width', 'lr', 'operand', 'count',
    'r5-target', 'r6-mode', 'payload', 'writer-return', 'reader-return', 'outer-return',
    'buffer-pointer', 'selected-copy', 'copy-header', 'copy-head', 'copy-successor',
    'selected-pointer', 'selected-metadata', 'task', 'task-stack', 'profile', 'r10',
    'geometry', 'target-protected', 'copied-code', 'original-wrapper', 'image', 'lifetime',
    'foreign-transaction', 'nor-status', 'nor-phase', 'nor-pending', 'nor-owner'))
def test_generic_context_independence_and_true_hazards_are_atomic(setup, changed):
    machine = setup
    width = 2
    if changed == 'mode':
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)  # Ordinary Thumb IRQ bank.
        machine.cpu.set_reg(13, S); machine.cpu.set_reg(14, SAVED_LR)
    elif changed == 'state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'width': width = 4
    elif changed == 'lr': machine.cpu.set_reg(14, SAVED_LR+2)
    elif changed == 'operand': machine.cpu.set_reg(0, S+0xC5+2)
    elif changed == 'count': machine.w32(S+0x28, 2)
    elif changed == 'r5-target': machine.cpu.set_reg(5, TARGET+2)
    elif changed == 'r6-mode': machine.cpu.set_reg(6, 0)
    elif changed == 'payload': machine.write(S+0xC4, b'\x7E')
    elif changed in ('writer-return', 'reader-return', 'outer-return'):
        offset = {'writer-return': 0x3C, 'reader-return': 0x54, 'outer-return': 0x64}[changed]
        machine.w32(S+offset, machine.u32(S+offset)+2)
    elif changed == 'buffer-pointer': machine.w32(S+0x24, S+0xC3)
    elif changed == 'selected-copy': machine.w32(0x033C12EC, 0x3C503)
    elif changed == 'copy-header': machine.w32(HEADER, 0x55C)
    elif changed == 'copy-head': machine.w32(0x3C404, HEADER+4)
    elif changed == 'copy-successor': machine.w32(0x3C968, 0)
    elif changed == 'selected-pointer': machine.w32(0x033C12F0, 0x3C903)
    elif changed == 'selected-metadata': machine.memory.write_code(0x02FFF83C, bytes(4))
    elif changed == 'task': machine.w32(0x2D30, TCB+2)
    elif changed == 'task-stack': machine.w32(TCB+0x1C, 0x100)
    elif changed == 'profile': machine.memory.write_code(0x03B8496C, bytes(4))
    elif changed == 'r10': machine.cpu.set_reg(10, STACK_BASE+4)
    elif changed == 'geometry': machine.w32(0x502C, 0)
    elif changed == 'target-protected':
        machine.cpu.set_reg(5, 0x02EC0000)
        machine.w32(S+0x1C, 0x02EC0000); machine.w32(S+0x30, 0x02EC0000)
    elif changed == 'copied-code': machine.memory.write_code(0x3C590, b'\0\0')
    elif changed == 'original-wrapper': machine.memory.write_code(0x03B70342, bytes(4))
    elif changed == 'image':
        image = machine.firmware
        raw = image.file_data[:-1]+bytes([image.file_data[-1]^1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=image.sha256)
    elif changed == 'lifetime': machine.remapped = False
    elif changed == 'foreign-transaction': machine.device_transaction = (machine.board, TARGET, TARGET+2)
    elif changed == 'nor-status': machine.flash.write(TARGET, 2, 0x70)
    elif changed == 'nor-phase': machine.flash.write(TARGET, 2, 0x40)
    elif changed == 'nor-pending':
        machine.flash.pending = dict(kind='program', address=TARGET, value=0,
            remaining=3, suspended=True)
    elif changed == 'nor-owner': machine.flash.firmware_sha256 = '0'*64
    before = protected(machine)
    ordinary = {'mode', 'lr', 'count', 'r5-target', 'payload', 'writer-return',
                'reader-return', 'outer-return', 'task', 'task-stack', 'r10', 'geometry',
                'profile', 'original-wrapper', 'target-protected'}
    # General byte lanes admit the physical bank without authorizing writes.
    # The original protected-target writer returns its NOR error separately.
    if changed in ordinary:
        prepared = component(machine).prepare(PC, width)
        result = 0xA3 if changed == 'count' else 0
        assert prepared['record']['result'] == result
        component(machine).apply(prepared)
        expected = deepcopy(before[0]); expected['shared'][0] = result; expected['pc'] = PC+2
        after = protected(machine)
        assert after[0] == expected and after[1:5] == before[1:5] and after[6:] == before[6:]
        assert component(machine).calls == 1
        assert component(machine).history[-1]['family'] == tail_module.GENERAL_FAMILY
    else:
        with pytest.raises(Trap): component(machine).prepare(PC, width)
        assert protected(machine) == before


@pytest.mark.parametrize('changed', ('cpu', 'frame', 'payload', 'allocation', 'code', 'flash', 'nor-identity'))
def test_prepare_apply_revalidates_live_owner_and_code_before_mutating_cpu(setup, changed):
    machine = setup
    prepared = component(machine).prepare(PC, 2)
    if changed == 'cpu': machine.cpu.set_reg(7, 1)
    elif changed == 'frame': machine.w32(S+0x24, S+0xC3)
    elif changed == 'payload': machine.write(S+0xC4, b'\xF7')
    elif changed == 'allocation': machine.w32(HEADER+8, 0x3C968)
    elif changed == 'code': machine.memory.write_code(PC+2, b'\0\0')
    elif changed == 'flash': machine.flash.write(TARGET, 2, 0x70)
    else: machine.flash.firmware_sha256 = '0'*64
    before = protected(machine)
    if changed == 'payload':
        # Count1 discards the odd load completely, so this source byte is not read.
        component(machine).apply(prepared)
        expected = deepcopy(before[0]); expected['shared'][0] = 0; expected['pc'] = PC+2
        after = protected(machine)
        assert after[0] == expected and after[1:5] == before[1:5] and after[6:] == before[6:]
        assert component(machine).history[-1]['payload'] is None
    else:
        with pytest.raises(Trap): component(machine).apply(prepared)
        assert protected(machine) == before


def test_forged_float_packet_cannot_retire_a_malformed_journal_after_cpu_mutation(setup):
    machine = setup
    prepared = component(machine).prepare(PC, 2)
    prepared['record']['sp'] = float(prepared['record']['sp'])
    before = protected(machine)
    with pytest.raises(Trap): component(machine).apply(prepared)
    assert protected(machine) == before


def test_first_call_rejects_replaced_nor_owner_still_mapped_to_the_original_bus(setup):
    machine = setup
    mapped = machine.flash_execute._mapped_flash
    assert component(machine).firmware is None and mapped is machine.flash
    old = mapped.snapshot()
    replacement = NorFlash(machine.firmware.data, read_only=True, fresh=True)
    machine.flash = replacement
    before = protected(machine)
    with pytest.raises(Trap): component(machine).prepare(PC, 2)
    assert protected(machine) == before
    assert machine.flash_execute._mapped_flash is mapped and mapped.snapshot() == old
    assert machine.flash is replacement and component(machine).calls == 0


def test_unrelated_valid_import_history_cannot_authorize_or_block_the_owned_deadload(controlled_library):
    machine = controlled_library
    site = enter(machine, 'copy8', destination=0x50000, source=0x50100, count=3)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    seed(machine)
    unrelated = deepcopy(machine.rom_library.summary())
    component(machine).apply(component(machine).prepare(PC, 2))
    assert machine.rom_library.summary() == unrelated
    assert component(machine).calls == 1


def test_saved_unassisted_boundary_restores_current_ownership_and_reconstructs_host_cache(setup, tmp_path):
    machine = setup
    component(machine).prepare(PC, 2)  # Cache proof remains host-only, not a guest lease.
    before = protected(machine)
    path = tmp_path/'before-assist.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert component(clone).firmware is None and protected(clone) == before
    component(clone).apply(component(clone).prepare(PC, 2))
    assert component(clone).calls == 1 and clone.cpu.reg(15) == PC+2


def test_unrelated_odd_thumb_load_remains_under_shared_strict_policy(setup):
    machine = setup
    machine.cpu.branch(0x3C53B)  # Mode2's original opcode8800 is outside these four lanes.
    assert component(machine).prepare(0x3C53A, 2) is None
    before = component(machine).calls, machine.flash.snapshot()
    with pytest.raises(Trap, match='UNPREDICTABLE'): machine.cpu.run(1)
    assert (component(machine).calls, machine.flash.snapshot()) == before


def test_public_run_handoff_completes_one_assist_without_executing_following_merge(setup):
    machine = setup
    before = architecture(machine)
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    expected = deepcopy(before); expected['shared'][0] = 0; expected['pc'] = PC+2
    assert architecture(machine) == expected
    assert component(machine).calls == 1 and machine.pending is None
    assert machine.u32(S+0x24) == S+0xC4 and machine.u32(S+0x28) == 1
    assert machine.flash.completed_operations == 0 and machine.flash.pending is None


def test_pending_assist_cannot_be_saved_as_if_it_had_retired(setup, tmp_path):
    machine = setup
    before = architecture(machine)
    machine.cpu.run(1)
    assert machine.pending and machine.pending[0] == 'nor_byte_tail'
    assert architecture(machine) == before and component(machine).calls == 0
    with pytest.raises(ValueError): save_state(machine, tmp_path/'pending.ppst')


def test_original_nor_merge_and_command_stores_retain_native_locked_error_route(setup, monkeypatch):
    """Original bounded continuation through40/data; sector remains locked."""
    machine = setup
    prepared = component(machine).prepare(PC, 2); component(machine).apply(prepared)
    before = machine.flash._array(TARGET, 2)
    commands, write = [], machine.flash.write
    def captured(address, width, value):
        commands.append((address, width, value))
        return write(address, width, value)
    monkeypatch.setattr(machine.flash, 'write', captured)
    until(machine, 0x3C5CE, budget=100, quantum=20)
    assert commands == [(TARGET, 2, 0x40), (TARGET, 2, int.from_bytes(before, 'little') & 0xFF7F)]
    assert not machine.flash.unlocked and machine.flash.completed_operations == 0
    assert machine.flash.pending is None and machine.flash.phase is None
    assert machine.flash.mode == 'status' and machine.flash.status == 0x92
    assert machine.flash._array(TARGET, 2) == before and not machine.flash.path.exists()


def test_retired_history_never_reopens_expired_task_allocation_or_frame_lease(setup, monkeypatch, tmp_path):
    machine = setup
    component(machine).apply(component(machine).prepare(PC, 2))
    # Synthetic aged journal exercises bounded scalar retention, not40 native
    # operations: only the single completion above executed in this fixture.
    record = dict(component(machine).history[-1])
    component(machine).calls = 40
    component(machine).history = deque((dict(record) for _ in range(32)), maxlen=32)
    machine.write(S, b'\xCC'*0xC8)
    machine.w32(0x2D30, 0); machine.write(HEADER, bytes(16))
    def forbidden(*args): pytest.fail('retired deadload history reread guest ownership')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', forbidden)
        component(machine).validate_state()
    path = tmp_path/'retired.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert component(clone).summary() == component(machine).summary()
    assert component(clone).machine is clone
    component(clone).validate_state()


@pytest.mark.parametrize('changed', ('calls-bool', 'history-container', 'record-type', 'record-result'))
def test_history_state_requires_typed_bounded_scalar_retirements(setup, changed):
    machine = setup
    component(machine).apply(component(machine).prepare(PC, 2))
    tail = component(machine)
    if changed == 'calls-bool': tail.calls = True
    elif changed == 'history-container': tail.history = list(tail.history)
    else:
        record = dict(tail.history[-1])
        record['target' if changed == 'record-type' else 'result'] = float(TARGET) if changed == 'record-type' else 1
        tail.history = deque((record,), maxlen=32)
    before = deepcopy(tail.summary())
    with pytest.raises(ValueError): tail.validate_state()
    assert tail.summary() == before


def test_prior_tail_policy_rejects_before_constructing_or_adopting_replacement(setup, monkeypatch, tmp_path):
    machine = setup
    path = tmp_path/'old-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(tail_module, 'POLICY', 'ot756-obsolete-nor-byte-tail')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old tail policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_reset_discards_assist_counts_history_and_transient_proof(setup):
    machine = setup
    component(machine).apply(component(machine).prepare(PC, 2))
    reset = machine.reset()
    assert component(reset).calls == 0 and not component(reset).history
    assert component(reset).firmware is None
