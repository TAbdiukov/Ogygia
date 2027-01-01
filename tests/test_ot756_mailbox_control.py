"""Original012B enqueue under general demand storage; no DSP-success claim.

Task, queue and frame inputs are controlled native-fragment prerequisites.
They do not grant permission to read or store the understood demand register.
The retained initializer witness stays immutable on the ordinary Board route.
"""
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import interrupt_setup as irq_setup_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_interrupt_setup import complete as complete_initializer
from test_ot756_flash_execute import until


# Independent binary/actual033 constants, not copied from a runtime summary.
GATE, CONTROL = 0x06004008, 0x06006010
READ, WRITE, LR = 0x03B726C6, 0x03B726CE, 0x03B726B9
TCB, STACK, SIZE, ENTRY, S = 0x1FFC, 0x0314E948, 0xC80, 0x03CD66DB, 0x0314F558
K, END, META = 0x03166B30, 0x03166E28, 0x03166E28
PROFILE = 0x03B8499C
FRAME_WORDS = (0, 4, 8, 0xC, 0x10, 0x24, 0x64)
CONSUMED_FRAME = tuple((S+offset, S+offset+4) for offset in FRAME_WORDS) + ((S+0x38, S+0x3A),)


def at(machine, *, write=False):
    for register, value in ((1, 0x06004000), (2, 0 if write else 1),
            (3, 0xFFFFFFFE if write else 0x0400E769),
            (4, K), (5, 0x03166E30), (6, 0x03166DF0), (7, K+2),
            (10, STACK), (13, S), (14, LR)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch((WRITE if write else READ) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000033)
    machine.board.interrupts.depth = 1


def seed(machine):
    """Explicit installer/task/ring ownership, never a naturally captured task."""
    irq = machine.board.interrupts
    irq.initialization_control = 0
    for source, value in {0: 11, 1: 19, 3: 14, 6: 17, 7: 18}.items():
        irq.configuration[source] = value
        irq.mask &= ~(1 << source)
    irq.depth = irq.causes = 0
    machine.write(0x2A3C, bytes(8)); machine.w32(0x2A40, 0x03B48DA1)
    for address, pointer in ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
            (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85)):
        machine.w32(address, pointer)
    complete_initializer(machine)
    for address, value in ((0x660, 0x1A3C), (0x664, 50), (0x668, 0x40),
                           (0x2D30, TCB), (0x2D34, 1)):
        machine.w32(address, value)
    machine.write(TCB, bytes(0x40)); machine.w32(TCB+0x18, STACK)
    machine.w32(TCB+0x1C, SIZE); machine.w32(STACK, ENTRY)
    machine.write(S, b'\xA5'*0x68)
    for offset, value in {0: 2, 4: K+2, 8: END, 0xC: S+0x38, 0x10: 1,
            0x14: 0, 0x18: 1, 0x1C: 0x03162BD4, 0x20: 0,
            0x24: 0x03CD671F, 0x64: 0x03B80EF3}.items():
        machine.w32(S+offset, value)
    machine.write(S+0x38, b'\x2B\x01')
    machine.write(K-2, b'\x6A\xB7\x2B\x01\xD4\xE9')
    for address, value in ((META, K+2), (META+4, K), (META+8, K+2), (META+12, END)):
        machine.w32(address, value)
    machine.write(META+16, b'\x01\0')
    machine.write(0x03166B22, b'\x20')
    at(machine)
    return machine


@pytest.fixture
def mailbox(controlled_library):
    return seed(controlled_library)


def architecture(machine):
    value = export_context(machine.cpu.save())
    value['cp15'] = {name: machine.uc.reg_read(UC_ARM_REG_CP_REG, reg) for name, reg in CP15.items()}
    return value


def fields(component):
    return deepcopy({key: value for key, value in vars(component).items()
                     if key not in ('machine', 'firmware')})


def protected(machine):
    return (architecture(machine), fields(machine.board.interrupt_setup),
            machine.read(S, 0x68), machine.read(META, 0x12), machine.read(K-2, 6),
            machine.read(TCB, 0x40), machine.board.interrupts.snapshot(),
            machine.read(0x03166B22, 1), machine.board.requested_clock_mask,
            machine.flash.snapshot(), machine.device_transaction,
            fields(machine.board.dsp_mailbox))


def read_gate(machine):
    at(machine)
    return machine.board.read(GATE, 2)


def write_gate(machine, value=0):
    at(machine, write=True)
    machine.board.write(GATE, 2, value)


def native_pending(machine):
    """Retire the original LDRH; it creates no caller/frame ownership lease."""
    at(machine)
    until(machine, READ+2, budget=20)
    assert machine.cpu.reg(15) == READ+2 and machine.cpu.reg(2) == 1
    assert machine.board.interrupt_setup.mailbox_phase == 'idle'
    assert machine.board.dsp_mailbox.demand_word is None
    machine.board.dsp_mailbox.validate_state()


def test_shared_stored_gate_preserves_initializer_without_ready_irq_or_ram_side_effect(mailbox):
    machine = mailbox; component = machine.board.interrupt_setup
    assert component.configuration == {CONTROL: 0x60, GATE: 1}
    initial = protected(machine)
    assert read_gate(machine) == 1 and read_gate(machine) == 1
    assert protected(machine) == initial
    at(machine, write=True); before_write = protected(machine)
    machine.board.write(GATE, 2, 0)
    expected = deepcopy(before_write[-1]); expected['demand_word'] = 0
    assert protected(machine) == (*before_write[:-1], expected)
    assert component.mailbox_phase == 'idle' and component.mailbox_owner is None
    assert component.mailbox_record is None and component.configuration[GATE] == 1
    assert machine.board.read(GATE, 2) == 0
    json.dumps(machine.board.dsp_mailbox.summary())
    machine.board.dsp_mailbox.validate_state(); component.validate_state()


@pytest.mark.parametrize('which', ('width1', 'width4', 'neighbor', 'control-read',
    'other-pc', 'arm', 'irq-mode', 'lr', 'gate', 'sp', 'saved-return',
    'trampoline', 'tcb-pool', 'tcb-stack', 'r10', 'ring', 'payload', 'command',
    'count', 'wrong-image', 'code', 'initializer-not-complete'))
def test_gate_storage_has_no_caller_task_frame_or_queue_permission(mailbox, which):
    machine = mailbox; width, address = 2, GATE
    if which == 'width1': width = 1
    elif which == 'width4': width = 4
    elif which == 'neighbor': address += 2
    elif which == 'control-read': address = CONTROL
    elif which == 'other-pc': machine.cpu.branch((READ+2) | 1)
    elif which == 'arm': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000013)
    elif which == 'irq-mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000032)
    elif which == 'lr': machine.cpu.set_reg(14, LR+2)
    elif which == 'gate': machine.board.interrupts.depth = 0
    elif which == 'sp': machine.cpu.set_reg(13, S+4)
    elif which == 'saved-return': machine.w32(S+0x24, 0x03CD6721)
    elif which == 'trampoline': machine.w32(S+0x64, 0x03B80EF1)
    elif which == 'tcb-pool': machine.w32(0x668, 0x44)
    elif which == 'tcb-stack': machine.w32(TCB+0x1C, SIZE-4)
    elif which == 'r10': machine.cpu.set_reg(10, STACK+4)
    elif which == 'ring': machine.w32(META+8, K+4)
    elif which == 'payload': machine.write(K, b'\x2C\x01')
    elif which == 'command': machine.write(S+0x38, b'\x2C\x01')
    elif which == 'count': machine.w32(S+0x10, 2)
    elif which == 'code': machine.memory.write_code(READ, b'\0\0')
    elif which == 'wrong-image':
        from types import SimpleNamespace
        image = machine.firmware
        raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=image.sha256)
    else: machine.board.interrupt_setup.step = 1
    before = protected(machine)
    if which in ('width1', 'width4', 'neighbor', 'control-read', 'wrong-image'):
        with pytest.raises(Trap): machine.board.read(address, width)
    else:
        assert machine.board.read(address, width) == 1
    assert protected(machine) == before


@pytest.mark.parametrize('which', ('skip-read', 'repeat-read', 'repeat-complete',
    'write-one', 'source', 'mask', 'frame-toc', 'metadata-toc', 'payload-toc'))
def test_storage_rmw_does_not_reopen_a_software_producer_lease(mailbox, which):
    machine = mailbox
    if which != 'skip-read': assert read_gate(machine) == 1
    if which == 'repeat-complete': write_gate(machine)
    if which == 'repeat-read':
        before = protected(machine)
        assert machine.board.read(GATE, 2) == 1 and protected(machine) == before
        return
    at(machine, write=True); value = 0
    if which == 'write-one': value = 1
    elif which == 'source': machine.cpu.set_reg(2, 1)
    elif which == 'mask': machine.cpu.set_reg(3, 0xFFFFFFFC)
    elif which == 'frame-toc': machine.w32(S+0x24, 0x03CD6721)
    elif which == 'metadata-toc': machine.write(META+17, b'\1')
    elif which == 'payload-toc': machine.write(K, b'\x2C\x01')
    before = protected(machine)
    machine.board.write(GATE, 2, value)
    expected = deepcopy(before[-1]); expected['demand_word'] = value
    assert protected(machine) == (*before[:-1], expected)
    assert machine.board.read(GATE, 2) == value


@pytest.mark.parametrize('which', ('foreign-device', 'board-wrong-start', 'board-wrong-end',
    'list', 'float-bound', 'read-owned-lease', 'validate-owned-lease'))
def test_only_exact_current_board_halfword_write_lease_can_be_shared(mailbox, which):
    machine = mailbox
    at(machine, write=True)
    lease = (machine.board, GATE, GATE+2)
    if which == 'foreign-device': lease = (machine.flash, GATE, GATE+2)
    elif which == 'board-wrong-start': lease = (machine.board, GATE-2, GATE)
    elif which == 'board-wrong-end': lease = (machine.board, GATE, GATE+4)
    elif which == 'list': lease = list(lease)
    elif which == 'float-bound': lease = (machine.board, float(GATE), GATE+2)
    machine.device_transaction = lease
    if which == 'read-owned-lease': at(machine)
    before = protected(machine)
    if which == 'validate-owned-lease':
        with pytest.raises(ValueError): machine.board.dsp_mailbox.validate_state()
    else:
        with pytest.raises(Trap):
            if which == 'read-owned-lease': machine.board.read(GATE, 2)
            else: machine.board.write(GATE, 2, 0)
    # Canonical native leases project a fresh tuple; foreign representations
    # still preserve their exact scalar types and owner across rejection.
    actual = machine.device_transaction
    assert type(actual) is type(lease) and actual[0] is lease[0] and actual[1:] == lease[1:]
    assert tuple(type(value) for value in actual) == tuple(type(value) for value in lease)
    if type(lease) is not tuple or any(type(bound) is not int for bound in lease[1:]):
        assert actual is lease
    assert protected(machine) == before


@pytest.mark.parametrize('point', ('read', 'done'))
def test_native_rmw_archive_resumes_without_expired_frame_ownership(mailbox, tmp_path, monkeypatch, point):
    machine = mailbox; native_pending(machine)
    if point == 'done':
        until(machine, 0x03B726D0, budget=20)
        assert machine.cpu.reg(2) == 0 and machine.cpu.reg(3) == 0xFFFFFFFE
        machine.write(S, b'R'*0x68); machine.write(META, b'M'*0x12)
        machine.write(K, b'\0\0')
    before = protected(machine)
    path = tmp_path/f'{point}.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before
    if point == 'read':
        until(restored, 0x03B726D0, budget=20)
        assert restored.cpu.reg(2) == 0 and restored.cpu.reg(3) == 0xFFFFFFFE
        assert restored.board.dsp_mailbox.demand_word == 0
        assert restored.board.interrupt_setup.mailbox_phase == 'idle'
        assert restored.board.interrupt_setup.configuration[GATE] == 1
        assert restored.read(0x03166B22, 1) == b'\x20'  # Native OR4 has not run yet.
    else:
        def no_expired_read(*args): raise AssertionError('retired native memory reread')
        monkeypatch.setattr(restored, 'read', no_expired_read)
        restored.board.dsp_mailbox.validate_state()
    reset = machine.reset()
    assert reset.board.dsp_mailbox.demand_word is None
    assert reset.board.interrupt_setup.mailbox_phase == 'idle'
    assert reset.board.interrupt_setup.mailbox_owner is None
    assert reset.board.interrupt_setup.mailbox_record is None


def test_v1_policy_archive_is_rejected_before_adopting_graph_or_ram(mailbox, tmp_path, monkeypatch):
    machine = mailbox; current = irq_setup_module.POLICY
    monkeypatch.setattr(irq_setup_module, 'POLICY', 'ot756-native-interrupt-setup-write-pair-v1')
    path = tmp_path/'old-policy.ppst'; save_state(machine, path)
    monkeypatch.setattr(irq_setup_module, 'POLICY', current)
    adopted = []
    monkeypatch.setattr(state_module, 'after_load', lambda *args: adopted.append(True))
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before and adopted == []


@pytest.mark.parametrize('which', ('bool-word', 'float-word', 'negative-word', 'wide-word', 'bank-size', 'extra-field'))
def test_current_saved_demand_schema_rejects_malformed_storage(mailbox, which):
    machine = mailbox; component = machine.board.dsp_mailbox
    native_pending(machine)
    if which == 'bool-word': component.demand_word = True
    elif which == 'float-word': component.demand_word = 1.0
    elif which == 'negative-word': component.demand_word = -1
    elif which == 'wide-word': component.demand_word = 0x10000
    elif which == 'bank-size': component.bank = (0,)*126
    else: component.unexpected_field = 0
    before = protected(machine)
    with pytest.raises(ValueError): component.validate_state()
    assert protected(machine) == before


def test_gate_read_and_store_do_not_inspect_even_initialized_caller_padding(mailbox, monkeypatch):
    machine = mailbox
    machine.write(S, b'\xD7'*0x68)
    before = protected(machine)
    def no_ram_read(*args): raise AssertionError('stored gate inspected guest RAM')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', no_ram_read)
        assert machine.board.read(GATE, 2) == 1
        machine.board.write(GATE, 2, 0)
        assert machine.board.read(GATE, 2) == 0
    expected = deepcopy(before[-1]); expected['demand_word'] = 0
    assert protected(machine) == (*before[:-1], expected)


@pytest.mark.parametrize('which', ('pre-read-pc', 'after-write-pc', 'current-tcb', 'gate'))
def test_retired_read_has_no_continuing_caller_permission(mailbox, which):
    machine = mailbox; native_pending(machine)
    if which == 'pre-read-pc': machine.cpu.branch(READ | 1)
    elif which == 'after-write-pc': machine.cpu.branch(0x03B726D1)
    elif which == 'current-tcb': machine.w32(0x2D30, TCB-0x40)
    else: machine.board.interrupts.depth = 0
    before = protected(machine)
    assert machine.board.read(GATE, 2) == 1
    machine.board.dsp_mailbox.validate_state()
    assert protected(machine) == before


def test_original_command_construction_ring_copy_and_gate_rmw_with_synthetic_owners(mailbox):
    """Original CD670E..671E instructions; no DSP consumption or boot claim."""
    machine = mailbox; component = machine.board.interrupt_setup
    original = fields(component)
    for address in (META, META+4, META+8): machine.w32(address, K)
    machine.w32(META+12, END); machine.write(META+16, b'\0\0')
    machine.write(K-2, b'\x6A\xB7\xD3\xC7\xD4\xE9')
    machine.write(S+0x38, b'\xA5\x5A')
    for register, value in ((4, 0), (5, 1), (6, 0x03162BD4), (7, 0),
            (10, STACK), (13, S+0x28)):
        machine.cpu.set_reg(register, value)
    machine.board.interrupts.depth = 0
    machine.cpu.branch(0x03CD670F); machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    before_irq = machine.irq_entries
    before_flash = machine.flash.snapshot(); before_clock = machine.board.requested_clock_mask
    until(machine, 0x03CD671E, budget=1000)
    assert fields(component) == original and machine.board.dsp_mailbox.demand_word == 0
    assert machine.read(S+0x38, 2) == machine.read(K, 2) == b'\x2B\x01'
    assert machine.read(K-2, 2) == b'\x6A\xB7' and machine.read(K+2, 2) == b'\xD4\xE9'
    assert machine.u32(META) == machine.u32(META+8) == K+2
    assert machine.read(META+16, 2) == b'\x01\0'
    assert machine.read(0x03166B22, 1) == b'\x24'  # Original OR4, not the endpoint.
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S+0x28
    assert machine.irq_entries == before_irq and machine.board.interrupts.depth == 0
    assert machine.board.requested_clock_mask == before_clock
    assert machine.board.dsp_mailbox.ready_generation == 0  # This fixture leaves the virtual provider disabled.
    after_flash = machine.flash.snapshot()
    elapsed = after_flash.pop('elapsed_ticks'); assert elapsed > before_flash.pop('elapsed_ticks')
    assert after_flash == before_flash
