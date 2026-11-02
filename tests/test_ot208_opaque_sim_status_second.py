"""The second read strobe preserves partial status knowledge and discards data."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import opaque_sim_status_second as opaque
from ot208 import opaque_sim_status as base
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', digest)
    ram, sram = bytearray(0x100000), bytearray(0xA000)
    sp, tcb = 0x246D4, 0x24860
    for offset, value in ((0xC, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D)):
        struct.pack_into('<I', ram, sp + offset, value)
    struct.pack_into('<I', sram, 0x6594, tcb)
    for offset, value in ((0xC, 0x5441534B), (0x24, opaque.SIM_STACK),
            (0x30, opaque.SIM_STACK_SIZE), (0x5C, opaque.SIM_ENTRY)):
        struct.pack_into('<I', ram, tcb + offset, value)
    ram[tcb + 0x10:tcb + 0x14] = b'SIM\0'
    regs = [0x122, 0, 0x80140020, 1, 0x80140000, 0x67B7C, 1, 0x67D2C,
            0, 0, opaque.SIM_STACK, opaque.SIM_STACK + opaque.SIM_STACK_SIZE - 4,
            0x40003D8D, sp, 0x0817EE47, opaque.READ_PC]
    first = dict(enabled=True, firmware_sha256=digest, issued=True, sequence_pending=False,
        completed=True, admitted_reads=1, completed_discards=1, read_clear_strobes=1,
        address=opaque.ADDRESS, read_pc=0x0822C0A4, clobber_gate=0x0822C0A8,
        frame_sp=0x2471C, physical_status_known_mask=0)
    state = dict(base=0x80140000, access_width=2, irq_enable=0x122, disable_writes=1,
        last_write_pc=0x080F6EB4, accepted_active_commands=3,
        status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
        control_knowledge=dict(address=0x80140000, known_mask=3, known_value=0, accepted_writes=0),
        interrupt_mask=dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A),
        status_eligibility=dict(known_mask=0x122, known_value=0, unknown_mask=0xFEDD,
            clear_strobe_epoch=1, last_strobe_pc=0x0822C0A4),
        configuration=dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C),
        handshake_configuration=dict(enabled=True, requests=1, last_write_pc=0x0817EE3C, value=3),
        timeout_request=dict(enabled=True, requests=1, disable_requests=1, last_write_pc=0x0822C0AA,
            last_disable_write_pc=0x0817EE3C, last_requested_enable=False, pending_execution_unimplemented=True),
        fifo=dict(enabled=True, count=0, flush_writes=2, reads=0, last_write_pc=0x0817EE3E),
        tide_configuration=dict(enabled=True, value=1, reads=1, writes=1, last_write_pc=0x081A9B94),
        retry_limits=dict(enabled=True, value=0x101, reads=2, writes=2, last_write_pc=0x0817EE26),
        baud_rate=dict(enabled=True, value=0x05D1, writes=1),
        waiting_time=dict(enabled=True, value=0x09D4, writes=1))
    reads, strobes = [], []
    def memory(address, size):
        reads.append((address, size))
        for start, data in ((0, ram), (0x40000000, sram), (0x08000000, image)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('guard attempted an unknown or device memory read')
    def record(**kwargs):
        assert kwargs == dict(pc=opaque.READ_PC)
        assert not strobes
        strobes.append(kwargs)
        state['status_eligibility'].update(clear_strobe_epoch=2, last_strobe_pc=opaque.READ_PC)
    arguments = dict(memory_read=memory, sim_snapshot=lambda: deepcopy(state), registers=lambda n: regs[n],
        first_status_snapshot=lambda: deepcopy(first), record_strobe=record, enabled=True)
    model = opaque.OpaqueSIMSecondStatusRead(image, **arguments)
    return dict(model=model, image=image, ram=ram, sram=sram, regs=regs, state=state,
                first=first, reads=reads, strobes=strobes, arguments=arguments, sp=sp, tcb=tcb)


def read(f, **changes):
    kwargs = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=f['sp'], r2=0x80140020)
    kwargs.update(changes)
    return f['model'].read_override(**kwargs)


def step(f, pc, **changes):
    f['regs'][15] = pc
    f['regs'][0] = 0 if pc == opaque.REPLACE_PC else 0x67B7C
    kwargs = dict(r0=f['regs'][0], r1=0, r2=0x80140020, sp=f['sp'], cpsr=0x33)
    kwargs.update(changes)
    f['model'].observe_instruction(pc, **kwargs)


def test_second_actual_strobe_is_counted_once_without_learning_or_clearing_other_lanes(fixture):
    f = fixture
    before, first = deepcopy(f['state']), deepcopy(f['first'])
    ram, sram = bytes(f['ram']), bytes(f['sram'])
    assert read(f) == 0
    expected = deepcopy(before)
    expected['status_eligibility'].update(clear_strobe_epoch=2, last_strobe_pc=opaque.READ_PC)
    assert f['state'] == expected and len(f['strobes']) == 1
    step(f, opaque.REPLACE_PC)
    step(f, opaque.GATE_PC)
    state = f['model'].snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['owner_clear_strobe_epoch'] == 2
    assert state['modeled_status_known_mask'] == 0x122
    assert state['modeled_status_unknown_mask'] == 0xFEDD
    assert state['physical_status_known_mask'] == 0
    assert 'STRONG INFERENCE' in state['eligibility_classification']
    assert f['first'] == first and bytes(f['ram']) == ram and bytes(f['sram']) == sram
    assert read(f) is None
    assert len(f['strobes']) == 1


def test_default_off_and_other_sites_do_not_count_a_strobe(fixture):
    f = fixture
    disabled = opaque.OpaqueSIMSecondStatusRead(f['image'], **dict(f['arguments'], enabled=False))
    assert disabled.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert f['model'].read_override(0x80140000, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert not f['strobes'] and not f['reads']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(address=float(opaque.ADDRESS)), dict(pc=opaque.READ_PC + 2), dict(r2=0),
    dict(sp=0x246D5), dict(sp=0x40007974)])
def test_exact_second_halfword_context_preflight_before_owner_mutation(fixture, changes):
    with pytest.raises(Trap):
        read(fixture, **changes)
    assert not fixture['strobes']


@pytest.mark.parametrize('field,value', [('completed', False), ('sequence_pending', True),
    ('admitted_reads', 0), ('read_clear_strobes', 2), ('frame_sp', 0),
    ('read_pc', opaque.READ_PC), ('physical_status_known_mask', 0xFFFF), ('firmware_sha256', 'other')])
def test_old_first_read_must_be_real_completed_exact_evidence(fixture, field, value):
    fixture['first'][field] = value
    with pytest.raises(Trap, match='genuine completed first'):
        read(fixture)
    assert not fixture['strobes']


@pytest.mark.parametrize('section,field,value', [
    (None, 'irq_enable', 0), (None, 'accepted_active_commands', 2),
    ('control_knowledge', 'accepted_writes', 1),
    ('interrupt_mask', 'requests', 0), ('interrupt_mask', 'last_write_pc', 0),
    ('status_eligibility', 'known_mask', 0xFFFF), ('status_eligibility', 'known_value', 2),
    ('status_eligibility', 'unknown_mask', 0), ('status_eligibility', 'clear_strobe_epoch', 2),
    ('status_eligibility', 'last_strobe_pc', 0), ('fifo', 'count', 1), ('fifo', 'flush_writes', 1),
    ('tide_configuration', 'value', 0), ('retry_limits', 'value', 0x303),
    ('configuration', 'value', 0x80), ('handshake_configuration', 'requests', 0),
    ('timeout_request', 'disable_requests', 0), ('timeout_request', 'pending_execution_unimplemented', False),
])
def test_authoritative_enabled_subset_inactivity_and_partial_known_history_required(fixture, section, field, value):
    state = fixture['state'] if section is None else fixture['state'][section]
    state[field] = value
    with pytest.raises(Trap):
        read(fixture)
    assert not fixture['strobes']


@pytest.mark.parametrize('address', [0x246D4 + 0xC, 0x246D4 + 0x4C, 0x246D4 + 0x7C,
    0x24860 + 0xC, 0x24860 + 0x10, 0x24860 + 0x24, 0x24860 + 0x30, 0x24860 + 0x5C])
def test_native_sim_task_and_all_saved_callers_are_guarded_before_strobe(fixture, address):
    fixture['ram'][address] ^= 1
    with pytest.raises(Trap):
        read(fixture)
    assert not fixture['strobes']


@pytest.mark.parametrize('address,size', opaque.CODE_WINDOWS)
def test_helper_caller_literals_remain_exact(fixture, address, size):
    fixture['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap):
        read(fixture)
    assert not fixture['strobes']


@pytest.mark.parametrize('index', [0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 13, 14, 15])
def test_native_register_context_cannot_be_substituted(fixture, index):
    fixture['regs'][index] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('corruption', ['no_update', 'full_word', 'extra_epoch', 'float_mask', 'first_history'])
def test_strobe_callback_must_make_only_the_exact_partial_epoch_update(fixture, corruption):
    f = fixture
    original = f['model']._record
    def corrupt(**kwargs):
        if corruption == 'no_update':
            return
        original(**kwargs)
        if corruption == 'full_word': f['state']['status_eligibility']['known_mask'] = 0xFFFF
        elif corruption == 'extra_epoch': f['state']['status_eligibility']['clear_strobe_epoch'] = 3
        elif corruption == 'float_mask': f['state']['status_eligibility']['known_mask'] = float(0x122)
        elif corruption == 'first_history': f['first']['read_clear_strobes'] = 2
    f['model']._record = corrupt
    if corruption == 'first_history':
        assert read(f) == 0
        with pytest.raises(Trap): step(f, opaque.REPLACE_PC)
    else:
        with pytest.raises(Trap, match='count only the second'):
            read(f)


@pytest.mark.parametrize('change', ['scalar', 'flags', 'register', 'state', 'frame', 'first'])
def test_opaque_value_flags_or_history_cannot_escape_before_replacement(fixture, change):
    f = fixture
    read(f)
    step(f, opaque.REPLACE_PC)
    kwargs = {}
    if change == 'scalar': kwargs['r0'] = 1
    elif change == 'flags': kwargs['cpsr'] = 0x20000033
    elif change == 'register': f['regs'][3] = 0
    elif change == 'state': f['state']['status_eligibility']['known_mask'] = 0xFFFF
    elif change == 'frame': f['ram'][f['sp']] ^= 1
    elif change == 'first': f['first']['completed'] = False
    with pytest.raises(Trap): step(f, opaque.GATE_PC, **kwargs)


def test_store_preflight_and_instruction_order_are_strict(fixture):
    read(fixture)
    with pytest.raises(Trap, match='Board write'):
        fixture['model'].write_override(0x80140000, 2, 1, pc=opaque.REPLACE_PC, sp=fixture['sp'])
    with pytest.raises(Trap, match='guest write'):
        fixture['model'].observe_guest_write(0x1000, 4, 0, pc=opaque.REPLACE_PC)
    with pytest.raises(Trap): step(fixture, opaque.GATE_PC)


def test_required_owner_and_history_callbacks(fixture):
    with pytest.raises(ValueError, match='first-read provenance'):
        opaque.OpaqueSIMSecondStatusRead(fixture['image'], **dict(fixture['arguments'], record_strobe=None))


def test_external_all_65536_status_values_and_flag_classes_are_replaced_by_native_adds():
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
    cpu.mem_map(0x80140000, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    for index, register in enumerate(ids): cpu.reg_write(register, index * 0x101)
    cpu.reg_write(arm.UC_ARM_REG_R4, 0x80140000)
    cpu.reg_write(arm.UC_ARM_REG_R5, 0x67B7C)
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, size, value, user: writes.append((address, size, value)))
    def run(value, flags=0x33):
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', value))
        cpu.reg_write(arm.UC_ARM_REG_CPSR, flags)
        cpu.emu_start(opaque.READ_PC | 1, opaque.GATE_PC, count=2)
        return tuple(cpu.reg_read(register) for register in ids) + (
            cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC))
    expected = run(0)
    for value in range(0x10000): assert run(value) == expected
    for flags in range(16):
        for value in (0, 0x122, 0x8000, 0xFFFF): assert run(value, flags << 28 | 0x33) == expected
    assert expected[0] == 0x67B7C and expected[-2:] == (0x33, opaque.GATE_PC)
    assert not writes


def test_external_native_tail_records_real_owner_second_strobe_without_full_status_or_irq(fixture, monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from test_ot208_sim_initial_interrupt_mask import configured, issue
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image, _ = load_unlocked(path)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', image.sha256)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', image.sha256)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for start, data in ((0, fixture['ram']), (0x40000000, fixture['sram']), (0x08000000, image.data)):
        cpu.mem_map(start, len(data))
        cpu.mem_write(start, bytes(data))
    cpu.mem_map(0x80140000, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, fixture['regs']): cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    sim, first = configured()
    first['frame_sp'] = 0x2471C
    assert issue(sim)
    before, first_before = sim.snapshot(), deepcopy(first)
    model = opaque.OpaqueSIMSecondStatusRead(image.data, memory_read=cpu.mem_read, sim_snapshot=sim.snapshot,
        registers=lambda n: cpu.reg_read(ids[n]), first_status_snapshot=lambda: deepcopy(first),
        record_strobe=sim.record_status_read_strobe, enabled=True)
    reads, writes = [], []
    def instruction(cpu, pc, width, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if pc == opaque.GATE_PC: cpu.emu_stop()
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
    expected = deepcopy(before)
    expected['status_eligibility'].update(clear_strobe_epoch=2, last_strobe_pc=opaque.READ_PC)
    assert sim.snapshot() == expected and first == first_before
    assert reads == [(opaque.ADDRESS, 2)] and not writes
    assert model.snapshot()['completed']
    assert model.snapshot()['modeled_status_known_mask'] == 0x122
    assert model.snapshot()['physical_status_known_mask'] == 0
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0x67B7C
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x33
    with pytest.raises(Trap, match='SIM register'): sim.read_override(opaque.ADDRESS, 2)
    with pytest.raises(Trap): sim.record_status_read_strobe(pc=opaque.READ_PC)
