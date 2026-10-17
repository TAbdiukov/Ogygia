"""Original012B enqueue fragments with synthetic owners; no boot evidence."""
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import interrupt_setup as irq_setup_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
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
    return export_context(machine.cpu.save(), machine.cpu)


def protected(machine):
    component = machine.board.interrupt_setup
    return (architecture(machine), deepcopy({k: v for k, v in vars(component).items()
            if k not in ('machine', 'firmware')}), machine.read(S, 0x68),
            machine.read(META, 0x12), machine.read(K-2, 6), machine.read(TCB, 0x40),
            machine.board.interrupts.snapshot(), machine.read(0x03166B22, 1),
            machine.board.requested_clock_mask, machine.flash.snapshot(),
            machine.device_transaction)


def read_gate(machine):
    """Component-only unretired LDRH fixture; never serialize at READ itself."""
    at(machine)
    assert machine.board.read(GATE, 2) == 1


def write_gate(machine):
    at(machine, write=True)
    machine.board.write(GATE, 2, 0)


def native_pending(machine):
    """Execute the actual LDRH, stopping before its original MOVS successor."""
    at(machine)
    until(machine, READ+2, budget=20)
    assert machine.cpu.reg(15) == READ+2 and machine.cpu.reg(2) == 1
    assert machine.board.interrupt_setup.mailbox_phase == 'read'
    machine.board.interrupt_setup.validate_state()


def sparse_frame(machine):
    frame = bytearray(0x68)
    for start, end in CONSUMED_FRAME:
        frame[start-S:end-S] = machine.read(start, end-start)
    return bytes(frame)


def test_shared_stored_gate_is_native_rmw_only_with_no_ready_irq_or_ram_side_effect(mailbox):
    machine = mailbox; component = machine.board.interrupt_setup
    assert component.configuration == {CONTROL: 0x60, GATE: 1}
    initial = protected(machine)
    read_gate(machine)
    assert component.mailbox_phase == 'read' and component.configuration[GATE] == 1
    owner = component.mailbox_owner
    assert owner['sp'] == S and owner['tcb'] == TCB
    assert owner['frame'] == sparse_frame(machine)
    assert owner['metadata'] == machine.read(META, 0x12)
    assert owner['payload'] == b'\x2B\x01'
    # CPU LDRH effects and following native software flags are not injected.
    after_read = protected(machine)
    assert after_read[0] == initial[0] and after_read[2:] == initial[2:]
    write_gate(machine)
    assert component.mailbox_phase == 'done' and component.mailbox_owner is None
    assert component.configuration == {CONTROL: 0x60, GATE: 0}
    assert component.mailbox_record['command'] == 0x12B
    assert component.mailbox_record['old'] == 1 and component.mailbox_record['new'] == 0
    assert protected(machine)[2:] == initial[2:]
    json.dumps(component.summary()); component.validate_state()


@pytest.mark.parametrize('which', ('width1', 'width4', 'neighbor', 'control-read',
    'other-pc', 'arm', 'irq-mode', 'lr', 'gate', 'sp', 'saved-return',
    'trampoline', 'tcb-pool', 'tcb-stack', 'r10', 'ring', 'payload', 'command',
    'count', 'wrong-image', 'code', 'initializer-not-complete'))
def test_mailbox_read_is_owned_command_not_a_generic_gate_or_status_read(mailbox, which):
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
    with pytest.raises(Trap): machine.board.read(address, width)
    assert protected(machine) == before


@pytest.mark.parametrize('which', ('skip-read', 'repeat-read', 'repeat-complete',
    'write-one', 'source', 'mask', 'frame-toc', 'metadata-toc', 'payload-toc'))
def test_exact_pending_rmw_rechecks_live_owner_and_preserves_state_on_rejection(mailbox, which):
    machine = mailbox
    if which != 'skip-read': read_gate(machine)
    if which == 'repeat-complete': write_gate(machine)
    if which == 'repeat-read':
        before = protected(machine)
        with pytest.raises(Trap): machine.board.read(GATE, 2)
        assert protected(machine) == before
        return
    at(machine, write=True); value = 0
    if which == 'write-one': value = 1
    elif which == 'source': machine.cpu.set_reg(2, 1)
    elif which == 'mask': machine.cpu.set_reg(3, 0xFFFFFFFC)
    elif which == 'frame-toc': machine.w32(S+0x24, 0x03CD6721)
    elif which == 'metadata-toc': machine.write(META+17, b'\1')
    elif which == 'payload-toc': machine.write(K, b'\x2C\x01')
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(GATE, 2, value)
    assert protected(machine) == before


@pytest.mark.parametrize('which', ('foreign-device', 'board-wrong-start', 'board-wrong-end',
    'list', 'float-bound', 'read-owned-lease', 'validate-owned-lease'))
def test_only_exact_current_board_halfword_write_lease_can_be_shared(mailbox, which):
    machine = mailbox
    if which not in ('read-owned-lease',): read_gate(machine)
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
        with pytest.raises(ValueError): machine.board.interrupt_setup.validate_state()
    else:
        with pytest.raises(Trap):
            if which == 'read-owned-lease': machine.board.read(GATE, 2)
            else: machine.board.write(GATE, 2, 0)
    assert protected(machine) == before and machine.device_transaction is lease


@pytest.mark.parametrize('point', ('read', 'done'))
def test_pending_and_retired_state_roundtrip_does_not_make_expired_frame_live(mailbox, tmp_path, monkeypatch, point):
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
        # Continue actual MOVS/MVNS/ANDS/STRH after restoring the retired LDRH.
        # No host PC/register repair or direct endpoint write is performed.
        until(restored, 0x03B726D0, budget=20)
        assert restored.cpu.reg(2) == 0 and restored.cpu.reg(3) == 0xFFFFFFFE
        assert restored.board.interrupt_setup.mailbox_phase == 'done'
        assert restored.board.interrupt_setup.configuration[GATE] == 0
        assert restored.read(0x03166B22, 1) == b'\x20'  # Native OR4 has not run yet.
    else:
        def no_expired_read(*args): raise AssertionError('retired native memory reread')
        monkeypatch.setattr(restored, 'read', no_expired_read)
        restored.board.interrupt_setup.validate_state()
    reset = machine.reset()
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


@pytest.mark.parametrize('which', ('pending-sp-type', 'pending-metadata-size',
    'phase-type', 'retired-command-type', 'done-old-gate', 'pending-new-gate'))
def test_new_saved_mailbox_schema_rejects_malformed_or_impossible_ownership(mailbox, which):
    machine = mailbox; component = machine.board.interrupt_setup
    native_pending(machine)
    if which in ('retired-command-type', 'done-old-gate'):
        until(machine, 0x03B726D0, budget=20)
    if which == 'pending-sp-type': component.mailbox_owner['sp'] = True
    elif which == 'pending-metadata-size': component.mailbox_owner['metadata'] = bytes(17)
    elif which == 'phase-type': component.mailbox_phase = True
    elif which == 'retired-command-type': component.mailbox_record['command'] = float(0x12B)
    elif which == 'done-old-gate': component.configuration[GATE] = 1
    else: component.configuration[GATE] = 0
    before = protected(machine)
    with pytest.raises(ValueError): component.validate_state()
    assert protected(machine) == before


def test_sparse_frame_ignores_poisoned_padding_and_never_reads_it(mailbox, monkeypatch):
    machine = mailbox; component = machine.board.interrupt_setup
    allowed = {address for start, end in CONSUMED_FRAME for address in range(start, end)}
    ignored = [address for address in range(S, S+0x68) if address not in allowed]
    for address in ignored: machine.write(address, b'\xD7')
    expected = sparse_frame(machine)
    original_read, seen = machine.read, []
    def bounded_read(address, size):
        if address < S+0x68 and S < address+size:
            assert all(byte in allowed for byte in range(max(address, S), min(address+size, S+0x68)))
            seen.append((address, size))
        return original_read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', bounded_read)
        read_gate(machine)
        assert component.mailbox_owner['frame'] == expected
        # Unconsumed native locals/saved registers do not become an RMW lease.
        for address in ignored: machine.write(address, b'\x6C')
        write_gate(machine)
    assert seen and component.mailbox_phase == 'done'
    assert all(machine.read(address, 1) == b'\x6C' for address in ignored)


@pytest.mark.parametrize('which', ('pre-read-pc', 'after-write-pc', 'current-tcb', 'gate'))
def test_pending_state_requires_retired_read_and_exact_current_native_context(mailbox, tmp_path, which):
    machine = mailbox; native_pending(machine)
    if which == 'pre-read-pc': machine.cpu.branch(READ | 1)
    elif which == 'after-write-pc': machine.cpu.branch(0x03B726D1)
    elif which == 'current-tcb': machine.w32(0x2D30, TCB-0x40)
    else: machine.board.interrupts.depth = 0
    before = protected(machine)
    with pytest.raises(ValueError): machine.board.interrupt_setup.validate_state()
    # Generic capture does not validate every component. Its restoration
    # boundary must reject this deliberately malformed pending CPU owner.
    path = tmp_path/'invalid-context.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_original_command_construction_ring_copy_and_gate_rmw_with_synthetic_owners(mailbox):
    """Original CD670E..671E instructions; no endpoint consumption or boot claim."""
    machine = mailbox; component = machine.board.interrupt_setup
    # Restore the BEFORE-enqueue ring, not the model's post-copy admission view.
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
    assert component.mailbox_phase == 'done' and component.configuration[GATE] == 0
    assert machine.read(S+0x38, 2) == machine.read(K, 2) == b'\x2B\x01'
    assert machine.read(K-2, 2) == b'\x6A\xB7' and machine.read(K+2, 2) == b'\xD4\xE9'
    assert machine.u32(META) == machine.u32(META+8) == K+2
    assert machine.read(META+16, 2) == b'\x01\0'
    assert machine.read(0x03166B22, 1) == b'\x24'  # Original OR4, not the endpoint.
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S+0x28
    assert machine.irq_entries == before_irq and machine.board.interrupts.depth == 0
    assert machine.board.requested_clock_mask == before_clock
    after_flash = machine.flash.snapshot()
    elapsed = after_flash.pop('elapsed_ticks'); assert elapsed > before_flash.pop('elapsed_ticks')
    assert after_flash == before_flash
