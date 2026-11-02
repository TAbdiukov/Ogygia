"""SIMON/CSTOP reset bits do not establish WO/reserved full-word readback."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import opaque_sim_control as opaque
from ot208 import opaque_sim_status as base
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', digest)
    ram, sram = bytearray(0x100000), bytearray(0xA000)
    sp, tcb = 0x246BC, 0x24860
    for offset, value in ((0x24, 0x0817F1E7), (0x64, 0x080F6EE1), (0x94, 0x080F6B1D)):
        struct.pack_into('<I', ram, sp + offset, value)
    struct.pack_into('<I', sram, 0x6594, tcb)
    for offset, value in ((0xC, 0x5441534B), (0x24, opaque.SIM_STACK),
            (0x30, opaque.SIM_STACK_SIZE), (0x5C, opaque.SIM_ENTRY)):
        struct.pack_into('<I', ram, tcb + offset, value)
    ram[tcb + 0x10:tcb + 0x14] = b'SIM\0'
    regs = [0, opaque.ADDRESS + 0x20, 2, 0xFFFFFFF8, 0x67CAC, 0x67CBC,
            opaque.ADDRESS, 4, 0, 0, opaque.SIM_STACK,
            opaque.SIM_STACK + opaque.SIM_STACK_SIZE - 4, 0x40003D8D,
            sp, 0x0817F1E7, opaque.READ_PC]
    state = dict(base=opaque.ADDRESS, access_width=2, irq_enable=0, disable_writes=1,
        last_write_pc=0x080F6EB4, accepted_active_commands=1,
        status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
        control_knowledge=dict(address=opaque.ADDRESS, known_mask=3, known_value=0, accepted_writes=0),
        configuration=dict(enabled=True, address=opaque.ADDRESS + 4, value=0x80,
            reads=2, writes=2, last_write_pc=0x0822C0AA),
        timeout_request=dict(enabled=True, requests=1, last_write_pc=0x0822C0AA,
            waiting_time=0x9D4, pending_execution_unimplemented=True),
        fifo=dict(enabled=True, address=opaque.ADDRESS + 0x34, count=0,
            flush_writes=1, reads=0, last_write_pc=0x0817F1D2),
        baud_rate=dict(enabled=True, value=0x05D1, writes=1),
        waiting_time=dict(enabled=True, value=0x09D4, writes=1))
    reads = []
    def memory(address, size):
        reads.append((address, size))
        for start, data in ((0, ram), (0x40000000, sram), (0x08000000, image)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('guard attempted an unknown or device memory read')
    arguments = dict(memory_read=memory, sim_snapshot=lambda: deepcopy(state),
                     registers=lambda index: regs[index], enabled=True)
    model = opaque.OpaqueSIMControlRead(image, **arguments)
    return dict(model=model, image=image, ram=ram, sram=sram, regs=regs, state=state,
                reads=reads, arguments=arguments, sp=sp, tcb=tcb)


def read(f, **changes):
    kwargs = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=f['sp'], r2=2)
    kwargs.update(changes)
    return f['model'].read_override(**kwargs)


def step(f, pc, **changes):
    f['regs'][15] = pc
    kwargs = dict(r0=0, r1=opaque.ADDRESS + 0x20, r2=2, sp=f['sp'],
                  cpsr=0x60000033 if pc == opaque.SHIFT_PC else 0x40000033)
    kwargs.update(changes)
    f['model'].observe_instruction(pc, **kwargs)


@pytest.mark.parametrize('initial_flags', [0, 0x10000000, 0x60000000, 0xF0000000])
def test_native_shift_discards_only_unknown_lanes_and_preserves_v_without_state_changes(fixture, initial_flags):
    f = fixture
    before = bytes(f['ram']), bytes(f['sram']), deepcopy(f['state'])
    assert read(f) == 0
    step(f, opaque.SHIFT_PC, cpsr=initial_flags | 0x33)
    assert f['model'].sequence_pending
    step(f, opaque.GATE_PC, cpsr=(initial_flags & 0x10000000) | 0x40000033)
    state = f['model'].snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['physical_control_known_mask'] == 3
    assert state['physical_control_unknown_mask'] == 0xFFFC
    assert before == (bytes(f['ram']), bytes(f['sram']), f['state'])
    assert read(f) is None


def test_disabled_and_unrelated_reads_leave_the_generic_controller_owner_strict(fixture):
    f = fixture
    model = opaque.OpaqueSIMControlRead(f['image'], **dict(f['arguments'], enabled=False))
    assert model.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert f['model'].read_override(opaque.ADDRESS + 4, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert f['model'].snapshot()['physical_control_known_mask'] is None
    assert not f['reads']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(pc=opaque.READ_PC + 2),
    dict(address=float(opaque.ADDRESS)), dict(sp=0x246BD), dict(sp=0x40007974), dict(r2=0)])
def test_only_exact_first_native_halfword_frame_and_register_view_are_supported(fixture, changes):
    with pytest.raises(Trap):
        read(fixture, **changes)


@pytest.mark.parametrize('field,value', [('known_mask', 1), ('known_mask', 0xFFFF),
    ('known_value', 1), ('known_value', 2), ('accepted_writes', 1), ('accepted_writes', False)])
def test_both_known_rw_bits_and_no_controller_writes_are_essential_proof(fixture, field, value):
    fixture['state']['control_knowledge'][field] = value
    with pytest.raises(Trap, match='SIMON/CSTOP'):
        read(fixture)


@pytest.mark.parametrize('section,field,value', [
    (None, 'irq_enable', 8), (None, 'accepted_active_commands', 0),
    ('timeout_request', 'requests', 0), ('timeout_request', 'pending_execution_unimplemented', False),
    ('configuration', 'value', 0), ('configuration', 'reads', 3),
    ('fifo', 'flush_writes', 0), ('fifo', 'last_write_pc', 0), ('fifo', 'count', None),
    ('fifo', 'reads', 1), ('baud_rate', 'value', 0x101), ('waiting_time', 'value', 0x983)])
def test_actual_timeout_request_and_fifo_prefix_are_authoritative_not_card_or_status_results(fixture, section, field, value):
    state = fixture['state'] if section is None else fixture['state'][section]
    state[field] = value
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('address', [0x246BC + 0x24, 0x246BC + 0x64, 0x246BC + 0x94,
    0x24860 + 0xC, 0x24860 + 0x10, 0x24860 + 0x24, 0x24860 + 0x30, 0x24860 + 0x5C])
def test_actual_sim_task_and_all_saved_callers_are_live_guarded(fixture, address):
    fixture['ram'][address] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('address,size', opaque.CODE_WINDOWS)
def test_helper_caller_and_literal_identity_required(fixture, address, size):
    fixture['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('index', [0, 1, 4, 5, 6, 7, 10, 11, 13, 14, 15])
def test_native_register_context_cannot_be_relocated_or_substituted(fixture, index):
    fixture['regs'][index] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('change', ['carry', 'zero', 'negative', 'overflow', 'scalar', 'register', 'frame', 'state'])
def test_no_unknown_scalar_flag_or_state_can_escape_before_branch(fixture, change):
    f = fixture
    read(f)
    step(f, opaque.SHIFT_PC)
    kwargs = {}
    if change == 'carry': kwargs['cpsr'] = 0x60000033
    elif change == 'zero': kwargs['cpsr'] = 0x33
    elif change == 'negative': kwargs['cpsr'] = 0xC0000033
    elif change == 'overflow': kwargs['cpsr'] = 0x50000033
    elif change == 'scalar': kwargs['r0'] = 1
    elif change == 'register': f['regs'][3] = 0
    elif change == 'frame': f['ram'][f['sp']] ^= 1
    elif change == 'state': f['state']['control_knowledge']['accepted_writes'] = 1
    with pytest.raises(Trap):
        step(f, opaque.GATE_PC, **kwargs)


def test_store_preflight_stays_strict_and_gate_cannot_skip_the_native_shift(fixture):
    read(fixture)
    with pytest.raises(Trap, match='Board write'):
        fixture['model'].write_override(opaque.ADDRESS, 2, 0, pc=opaque.SHIFT_PC, sp=fixture['sp'])
    with pytest.raises(Trap, match='guest write'):
        fixture['model'].observe_guest_write(0x1000, 4, 0, pc=opaque.SHIFT_PC)
    with pytest.raises(Trap):
        step(fixture, opaque.GATE_PC)


def test_external_all_16384_unknown_lane_values_converge_and_low_bit_counterexamples_do_not():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_map(opaque.ADDRESS, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    for index, register in enumerate(ids):
        cpu.reg_write(register, index * 0x101)
    cpu.reg_write(arm.UC_ARM_REG_R6, opaque.ADDRESS)
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, size, value, user: writes.append((address, size, value)))
    def run(word, flags=0x60000033):
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', word))
        cpu.reg_write(arm.UC_ARM_REG_CPSR, flags)
        cpu.emu_start(opaque.READ_PC | 1, opaque.GATE_PC, count=2)
        return tuple(cpu.reg_read(register) for register in ids) + (
            cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC))
    reference = run(0)
    for word in range(0, 0x10000, 4):
        assert run(word) == reference
    assert reference[0] == 0 and reference[-2:] == (0x40000033, opaque.GATE_PC)
    for flags in range(16):
        expected = None
        for word in (0, 4, 0x8000, 0xFFFC):
            result = run(word, flags << 28 | 0x33)
            assert result[-2] == (flags & 1) << 28 | 0x40000033
            if expected is None:
                expected = result
            assert result == expected
    assert run(1)[0] == 0x80000000  # Unknown SIMON would change the branch.
    assert run(2)[-2] == 0x60000033  # Unknown CSTOP would leak through carry.
    assert not writes


def test_external_native_mask_uses_real_owner_partial_knowledge_without_controller_or_status_reply(fixture, monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from ot208.sim_startup import SIMPassiveStartup, IRQ_ENABLE, BAUD_RATE, CONFIGURATION, WAITING_TIME, FIFO_COUNT
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image, _ = load_unlocked(path)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', image.sha256)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', image.sha256)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for start, data in ((0, fixture['ram']), (0x40000000, fixture['sram']), (0x08000000, image.data)):
        cpu.mem_map(start, len(data))
        cpu.mem_write(start, bytes(data))
    cpu.mem_map(opaque.ADDRESS, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, fixture['regs']):
        cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x60000033)
    proof = dict(enabled=True, firmware_sha256=image.sha256, issued=True, sequence_pending=False,
        completed=True, admitted_reads=1, completed_discards=1, address=opaque.ADDRESS + 0x14,
        read_pc=0x0822C0A4, clobber_gate=0x0822C0A8, physical_status_known_mask=0, read_clear_strobes=1)
    sim = SIMPassiveStartup(retain_baud_rate=True, retain_configuration=True, retain_wait_time=True,
        capture_timeout_request=True, status_discard_snapshot=lambda: dict(proof), retain_fifo_flush=True)
    sim.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    sim.write_override(BAUD_RATE, 2, 0x05D1, pc=0x0817F6C0)
    sim.read_override(CONFIGURATION, 2)
    sim.write_override(CONFIGURATION, 2, 0, pc=0x0822C08C)
    sim.write_override(WAITING_TIME, 2, 0x09D4, pc=0x0822C09A)
    sim.read_override(CONFIGURATION, 2)
    sim.write_override(CONFIGURATION, 2, 0x80, pc=0x0822C0AA)
    sim.write_override(FIFO_COUNT, 2, 1, pc=0x0817F1D2)
    before = sim.snapshot()
    model = opaque.OpaqueSIMControlRead(image.data, memory_read=cpu.mem_read, sim_snapshot=sim.snapshot,
        registers=lambda index: cpu.reg_read(ids[index]), enabled=True)
    reads, writes = [], []
    def instruction(cpu, address, size, user):
        if model.sequence_pending:
            model.observe_instruction(address, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if address == opaque.GATE_PC:
            cpu.emu_stop()
    def read_word(cpu, access, address, width, value, user):
        assert address == opaque.ADDRESS
        result = model.read_override(address, width, pc=cpu.reg_read(ids[15]),
            sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
        cpu.mem_write(address, struct.pack('<H', result))
        reads.append((address, width))
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_READ, read_word)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, width, value, user: writes.append((address, width, value)))
    cpu.emu_start(opaque.READ_PC | 1, 0, count=4)
    assert model.snapshot()['completed']
    assert reads == [(opaque.ADDRESS, 2)] and not writes
    assert sim.snapshot() == before
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x40000033
    assert model.snapshot()['physical_control_known_mask'] == 3
    assert model.snapshot()['physical_control_unknown_mask'] == 0xFFFC
    for address in (opaque.ADDRESS, opaque.ADDRESS + 0x14):
        with pytest.raises(Trap, match='SIM register'):
            sim.read_override(address, 2)
