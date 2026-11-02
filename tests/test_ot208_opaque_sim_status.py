"""A dead SIM scalar does not become a physical status/clear response."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import opaque_sim_status as opaque
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    ram, sram = bytearray(0x100000), bytearray(0xA000)
    sp, tcb = 0x2471C, 0x24860
    struct.pack_into('<I', ram, sp + 4, 0x080F6EC9)
    struct.pack_into('<I', ram, sp + 0x34, 0x080F6B1D)
    struct.pack_into('<I', sram, 0x6594, tcb)
    for offset, value in ((0xC, 0x5441534B), (0x24, opaque.SIM_STACK),
            (0x30, opaque.SIM_STACK_SIZE), (0x5C, opaque.SIM_ENTRY)):
        struct.pack_into('<I', ram, tcb + offset, value)
    ram[tcb + 0x10:tcb + 0x14] = b'SIM\0'
    regs = [0x9D4, opaque.CONFIGURATION, 0x80, opaque.SIM_BASE, 0xFFFF,
            opaque.SIM_BASE, 4, 0x67CFC, 0, 0, opaque.SIM_STACK,
            opaque.SIM_STACK + opaque.SIM_STACK_SIZE - 4, 0x40001B75,
            sp, 0x080F6EC9, opaque.READ_PC]
    state = dict(base=opaque.SIM_BASE, access_width=2, irq_enable=0, disable_writes=1,
        last_write_pc=0x080F6EB4, accepted_active_commands=0,
        status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
        configuration=dict(enabled=True, address=opaque.CONFIGURATION, value=0,
            reads=1, writes=1, last_write_pc=0x0822C08C),
        baud_rate=dict(enabled=True, address=opaque.SIM_BASE + 8, value=0x05D1,
            writes=1, last_write_pc=0x0817F6C0),
        waiting_time=dict(enabled=True, address=opaque.SIM_BASE + 0x48, value=0x09D4,
            writes=1, reads=0, last_write_pc=0x0822C09A))
    reads = []
    def memory(address, size):
        reads.append((address, size))
        for base, data in ((0, ram), (0x40000000, sram), (0x08000000, image)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('guard attempted an unknown/device read')
    arguments = dict(memory_read=memory, sim_snapshot=lambda: deepcopy(state),
                     registers=lambda index: regs[index], enabled=True)
    model = opaque.OpaqueSIMStatusRead(image, **arguments)
    return dict(model=model, image=image, ram=ram, sram=sram, regs=regs, state=state,
                reads=reads, arguments=arguments, sp=sp, tcb=tcb)


def read(f, **changes):
    kwargs = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=f['sp'], r2=0x80)
    kwargs.update(changes)
    return f['model'].read_override(**kwargs)


def step(f, pc, **changes):
    f['regs'][15] = pc
    kwargs = dict(r0=0x9D4, r1=opaque.CONFIGURATION, r2=0x80, cpsr=0xA0000033, sp=f['sp'])
    kwargs.update(changes)
    f['model'].observe_instruction(pc, **kwargs)


def test_first_status_read_is_discarded_only_by_a_real_known_conf_reload(fixture):
    f = fixture
    before_ram, before_sram, before = bytes(f['ram']), bytes(f['sram']), deepcopy(f['state'])
    assert read(f) == 0
    f['regs'][3] = 0  # The actual native status LDRH has completed.
    step(f, opaque.RELOAD_PC)
    assert f['model'].sequence_pending
    f['state']['configuration']['reads'] += 1  # Only the actual next native CONF read can corroborate this.
    step(f, opaque.GATE_PC)
    state = f['model'].snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['admitted_reads'] == state['completed_discards'] == state['read_clear_strobes'] == 1
    assert state['physical_status_known_mask'] == 0
    assert 'UNKNOWN' in state['read_clear_scope']
    assert bytes(f['ram']) == before_ram and bytes(f['sram']) == before_sram
    before['configuration']['reads'] += 1
    assert f['state'] == before
    assert read(f) is None


def test_default_off_other_registers_and_repeated_status_reads_delegate_to_strict_owner(fixture):
    f = fixture
    model = opaque.OpaqueSIMStatusRead(f['image'], **dict(f['arguments'], enabled=False))
    assert model.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert f['model'].read_override(opaque.CONFIGURATION, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert not f['reads']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(pc=opaque.READ_PC - 2), dict(r2=0), dict(sp=0x2471D), dict(sp=0x40007974)])
def test_exact_first_halfword_pc_and_sim_frame_required(fixture, changes):
    with pytest.raises(Trap):
        read(fixture, **changes)
    assert not fixture['model'].snapshot()['issued']


@pytest.mark.parametrize('field,value', [('irq_enable', 8), ('disable_writes', 0),
    ('disable_writes', 2), ('accepted_active_commands', 1), ('accepted_active_commands', False),
    ('status_pending_atr_clock_completion_and_data', 'implemented'), ('last_write_pc', 0)])
def test_no_active_command_or_status_model_can_reuse_the_quiet_discard(fixture, field, value):
    fixture['state'][field] = value
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('section,field,value', [
    ('configuration', 'value', 0x80), ('configuration', 'enabled', False),
    ('configuration', 'reads', 0), ('configuration', 'writes', 0), ('configuration', 'last_write_pc', 0),
    ('baud_rate', 'value', None), ('baud_rate', 'value', 0x101), ('baud_rate', 'writes', 0),
    ('waiting_time', 'value', None), ('waiting_time', 'value', 0x983), ('waiting_time', 'writes', 0),
    ('waiting_time', 'last_write_pc', 0),
])
def test_authoritative_native_configuration_and_provenance_required(fixture, section, field, value):
    fixture['state'][section][field] = value
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('address', [0x2471C + 4, 0x2471C + 0x34, 0x24860 + 0xC,
    0x24860 + 0x10, 0x24860 + 0x24, 0x24860 + 0x30, 0x24860 + 0x5C])
def test_actual_sim_task_and_saved_native_callers_are_guarded(fixture, address):
    fixture['ram'][address] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('address,size', opaque.CODE_WINDOWS)
def test_all_helper_caller_and_literal_bytes_are_live_guarded(fixture, address, size):
    fixture['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('index', [0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 13, 14, 15])
def test_exact_native_timeout_programming_registers_required(fixture, index):
    fixture['regs'][index] ^= 1
    with pytest.raises(Trap):
        read(fixture)


def test_known_reload_cannot_be_replaced_by_a_cached_or_functional_host_read(fixture):
    read(fixture)
    fixture['regs'][3] = 0
    step(fixture, opaque.RELOAD_PC)
    with pytest.raises(Trap, match='actual known CONF reload'):
        step(fixture, opaque.GATE_PC)
    assert fixture['state']['configuration']['reads'] == 1
    assert fixture['model'].sequence_pending


@pytest.mark.parametrize('change', ['flags', 'scalar', 'register', 'frame', 'active', 'extra_read'])
def test_divergence_or_new_state_between_read_and_clobber_stays_diagnostic(fixture, change):
    f = fixture
    read(f)
    f['regs'][3] = 0
    step(f, opaque.RELOAD_PC)
    f['state']['configuration']['reads'] += 1
    kwargs = {}
    if change == 'flags': kwargs['cpsr'] = 0x20000033
    elif change == 'scalar': f['regs'][3] = 1
    elif change == 'register': f['regs'][8] = 1
    elif change == 'frame': f['ram'][f['sp']] ^= 1
    elif change == 'active': f['state']['accepted_active_commands'] = 1
    elif change == 'extra_read': f['state']['configuration']['reads'] += 1
    with pytest.raises(Trap):
        step(f, opaque.GATE_PC, **kwargs)


def test_board_preflight_and_global_observation_reject_any_native_store_before_scalar_discard(fixture):
    read(fixture)
    with pytest.raises(Trap, match='Board write'):
        fixture['model'].write_override(opaque.CONFIGURATION, 2, 0x80, pc=opaque.RELOAD_PC, sp=fixture['sp'])
    with pytest.raises(Trap, match='guest write'):
        fixture['model'].observe_guest_write(0x1000, 4, 0, pc=opaque.RELOAD_PC)
    assert fixture['state']['configuration']['value'] == 0


def test_unconditional_sequence_order_and_snapshot_isolation(fixture):
    read(fixture)
    fixture['regs'][3] = 0
    with pytest.raises(Trap):
        step(fixture, opaque.GATE_PC)
    state = fixture['model'].snapshot()
    state.update(physical_status_known_mask=0xFFFF, sequence_pending=False)
    assert fixture['model'].snapshot()['physical_status_known_mask'] == 0
    assert fixture['model'].sequence_pending


def test_image_callbacks_and_boolean_policy_validation(fixture):
    with pytest.raises(ValueError, match='identity'):
        opaque.OpaqueSIMStatusRead(fixture['image'][:-1], **fixture['arguments'])
    with pytest.raises(ValueError, match='authoritative SIM state'):
        opaque.OpaqueSIMStatusRead(fixture['image'], **dict(fixture['arguments'], sim_snapshot=None))
    with pytest.raises(ValueError, match='boolean'):
        opaque.OpaqueSIMStatusRead(fixture['image'], **dict(fixture['arguments'], enabled=1))


def test_external_all_65536_status_scalars_are_overwritten_without_flags_or_writes():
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
    cpu.mem_map(opaque.SIM_BASE, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, size, value, user: writes.append((address, size, value)))
    for index, register in enumerate(ids):
        cpu.reg_write(register, index * 0x101)
    cpu.reg_write(arm.UC_ARM_REG_R1, opaque.CONFIGURATION)
    cpu.mem_write(opaque.CONFIGURATION, b'\0\0')
    reference = None
    for value in range(0x10000):
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', value))
        cpu.reg_write(arm.UC_ARM_REG_R3, opaque.SIM_BASE)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xA0000033)
        cpu.emu_start(opaque.READ_PC | 1, opaque.GATE_PC, count=2)
        result = tuple(cpu.reg_read(register) for register in ids) + (
            cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC))
        if reference is None:
            reference = result
        assert result == reference
        assert cpu.reg_read(arm.UC_ARM_REG_R3) == 0
    assert not writes
    assert reference[-2:] == (0xA0000033, opaque.GATE_PC)


def test_external_native_discard_requires_real_sim_conf_reload_and_retains_unknown_generic_status(fixture, monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from ot208.sim_startup import SIMPassiveStartup, IRQ_ENABLE, BAUD_RATE, CONFIGURATION, WAITING_TIME
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image, _ = load_unlocked(path)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', image.sha256)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, data in ((0, fixture['ram']), (0x40000000, fixture['sram']), (0x08000000, image.data)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.mem_map(opaque.SIM_BASE, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, fixture['regs']):
        cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xA0000033)
    sim = SIMPassiveStartup(retain_baud_rate=True, retain_configuration=True, retain_wait_time=True)
    sim.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    sim.write_override(BAUD_RATE, 2, 0x05D1, pc=0x0817F6C0)
    sim.read_override(CONFIGURATION, 2)
    sim.write_override(CONFIGURATION, 2, 0, pc=0x0822C08C)
    sim.write_override(WAITING_TIME, 2, 0x09D4, pc=0x0822C09A)
    before = sim.snapshot()
    model = opaque.OpaqueSIMStatusRead(image.data, memory_read=cpu.mem_read, sim_snapshot=sim.snapshot,
        registers=lambda index: cpu.reg_read(ids[index]), enabled=True)
    reads, writes = [], []
    def instruction(cpu, address, size, user):
        if model.sequence_pending:
            model.observe_instruction(address, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if address == opaque.GATE_PC:
            cpu.emu_stop()
    def read_word(cpu, access, address, size, value, user):
        if address == opaque.ADDRESS:
            result = model.read_override(address, size, pc=cpu.reg_read(ids[15]),
                sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
        else:
            assert address == CONFIGURATION
            result = sim.read_override(address, size)
        cpu.mem_write(address, struct.pack('<H', result))
        reads.append((address, size))
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_READ, read_word)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, size, value, user: writes.append((address, size, value)))
    cpu.emu_start(opaque.READ_PC | 1, 0, count=4)
    assert model.snapshot()['completed']
    assert reads == [(opaque.ADDRESS, 2), (CONFIGURATION, 2)]
    assert not writes
    expected = deepcopy(before)
    expected['configuration']['reads'] += 1
    assert sim.snapshot() == expected
    assert model.snapshot()['physical_status_known_mask'] == 0
    with pytest.raises(Trap, match='SIM register'):
        sim.read_override(opaque.ADDRESS, 2)
