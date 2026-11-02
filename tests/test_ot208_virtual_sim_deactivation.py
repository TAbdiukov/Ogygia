"""Approved virtual deactivation policy, with real owner handoff callbacks."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import virtual_sim_deactivation as virtual
from ot208 import virtual_sim_no_atr as cold_module
from phoneemu.errors import Trap
from test_ot208_virtual_sim_no_atr import build_context, arm, failure_context, consume
from test_ot208_sim_control_handoff import ready


SP = 0x246BC


def build(image):
    c, owner = build_context(image), ready()
    for address, source, size in virtual.EVENT_CLEAR_COPIES:
        offset = source - 0x08000000
        c['sram'][address - 0x40000000:address - 0x40000000 + size] = image[offset:offset + size]
    regread = [lambda n: c['regs'][n]]
    registers = lambda n: regread[0](n)
    cold = cold_module.VirtualSIMNoATR(image, enabled=True, **dict(c['args'], registers=registers,
        sim_snapshot=owner.snapshot, on_activation=owner.record_external_control_write))
    c['model'] = cold
    arm(c)
    hisr_sp = failure_context(c)
    c['ticks'][0] = cold.next_deadline()
    cold.advance()
    assert consume(c, hisr_sp) == 0x20
    for offset, value in ((0x14, 0x67CAC), (0x18, 0x67CBC), (0x1C, 0x67D1C),
                         (0x20, 0x67D2C), (0x24, 0x0817F343), (0x48, 0),
                         (0x4C, 0x67CDC), (0x50, 0x67CFC), (0x64, 0x080F6EE1), (0x94, 0x080F6B1D)):
        struct.pack_into('<I', c['low'], SP + offset, value)
    c['low'][0x67CC8] = 0xFD
    struct.pack_into('<I', c['low'], 0x67D24, 0x20)
    c['regs'][:] = [0x80000000, 0, 1, 0, 0x67CAC, 0x67CBC, virtual.BASE, 0x67D2C,
        0, 0, virtual.SIM_STACK, virtual.SIM_STACK + virtual.SIM_STACK_SIZE - 4,
        0x0819CB65, SP, 0x0817F343, virtual.FIRST_READ]
    diagnostic = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_SHA256, completed=True,
        sequence_pending=False, frame_sp=SP + 0x28, admitted_opaque_reads=2,
        known_configuration_reads=1, stack_writes_observed=32)
    probe = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_SHA256, issued=True, completed=True,
        sequence_pending=False, admitted_reads=1, completed_discards=1, frame_sp=SP,
        read_pc=0x0817EE8A, clobber_gate=0x0817EE8E, modeled_rw_known_mask=3,
        modeled_rw_value=1, physical_full_control_known_mask=0)
    irq = []
    def memory(address, size):
        # Six old diagnostic words remain unknown. The new guard may not
        # read them to derive any deactivation control/context.
        unknown = [SP + 0x28 + offset + byte for offset in (0x10, 0x14, -0x30, -0x2C, -0x60, -0x5C)
                   for byte in (0, 1)]
        assert not any(address <= item < address + size for item in unknown)
        return c['args']['memory_read'](address, size)
    args = dict(memory_read=memory, registers=registers, sim_snapshot=owner.snapshot,
        cold_snapshot=cold.snapshot, diagnostic_snapshot=lambda: deepcopy(diagnostic),
        probe_snapshot=lambda: deepcopy(probe), clock=lambda: c['ticks'][0], on_irq=irq.append,
        on_handoff=cold.record_deactivation_handoff, on_write=owner.record_external_deactivation_write)
    model = virtual.VirtualSIMDeactivation(image, enabled=True, **args)
    c.update(model=model, cold=cold, owner=owner, regread=regread, proposal_args=args,
             diagnostic=diagnostic, probe=probe, proposal_irq=irq)
    return c


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(virtual, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(cold_module, 'UNLOCKED_SHA256', digest)
    return build(image)


def issue(c, *, second=False, **changes):
    args = dict(address=virtual.BASE, width=2,
        pc=virtual.SECOND_READ if second else virtual.FIRST_READ, sp=SP)
    args.update(changes)
    return c['model'].read_override(**args)


def step(c, pc, cpsr):
    c['regs'][15] = pc
    c['model'].observe_instruction(pc, r0=c['regs'][0], r1=c['regs'][1],
        r2=c['regs'][2], sp=SP, cpsr=cpsr)


def store(c, value, pc, order):
    args = dict(address=virtual.BASE, width=2, value=value, pc=pc, sp=SP)
    def board(): assert c['model'].write_override(**args)
    def global_store(): c['model'].observe_guest_write(virtual.BASE, 2, value, pc=pc)
    if order == 'board-first': board(); global_store()
    else: global_store(); board()


def first(c, order='board-first'):
    assert issue(c) == 1
    c['regs'][1] = 1
    step(c, 0x0817EE92, 0x80000033)
    c['regs'][0] = 5
    step(c, 0x0817EE94, 0x33)
    c['regs'][2] = 2
    step(c, 0x0817EE96, 0x33)
    step(c, virtual.FIRST_STORE, 0x33)
    store(c, 1, virtual.FIRST_STORE, order)
    step(c, virtual.FIRST_POST, 0x33)


def mask_registers(c):
    c['regs'][0], c['regs'][4], c['regs'][5] = 0x40, 0x67B7C, 0x67CFC
    c['regs'][3], c['regs'][12] = 0xFFFFFFF8, virtual.EVENT_CLEAR_IP
    c['regs'][14], c['regs'][15] = virtual.EVENT_CLEAR_RETURN, virtual.IRQ_STORE


def mask(c):
    mask_registers(c)
    assert c['model'].write_override(virtual.BASE + 0x10, 2, 0x40, pc=virtual.IRQ_STORE, sp=SP)


def second(c, order='board-first'):
    c['regs'][15] = virtual.SECOND_READ
    assert issue(c, second=True) == 1
    c['regs'][0] = 1
    step(c, 0x0817EEB6, 0x33)
    c['regs'][0] = 0
    step(c, 0x0817EEB8, 0x60000033)
    step(c, virtual.SECOND_STORE, 0x40000033)
    store(c, 0, virtual.SECOND_STORE, order)
    step(c, virtual.SECOND_POST, 0x40000033)


def waiting(c, order='board-first'):
    first(c, order)
    mask(c)
    second(c, order)


def test_default_off_does_not_consult_callbacks_or_delegate_new_inputs(c):
    def unexpected(*args, **kwargs): raise AssertionError('disabled proposal consulted runtime')
    args = {key: unexpected for key in c['proposal_args']}
    args['on_handoff'] = args['on_write'] = None
    m = virtual.VirtualSIMDeactivation(c['image'], **args)
    assert m.read_override(virtual.BASE, 2, pc=virtual.FIRST_READ, sp=SP) is None
    assert not m.write_override(virtual.BASE, 2, 1, pc=virtual.FIRST_STORE)
    m.advance()
    assert m.next_deadline() is None and not m.irq_asserted
    with pytest.raises(AttributeError): m.enabled = True
    with pytest.raises(ValueError): virtual.VirtualSIMDeactivation(c['image'], enabled=True, **args)


@pytest.mark.parametrize('order', ['board-first', 'global-first'])
def test_real_owner_handoff_preserves_cold_history_and_never_restores_preactivation_knowledge(c, order):
    cold_before, owner_before = c['cold'].snapshot(), c['owner'].snapshot()
    first(c, order)
    cold_after = c['cold'].snapshot()
    expected = deepcopy(cold_before)
    expected.update(retired_for_deactivation=True,
        deactivation_handoff=dict(pc=virtual.FIRST_STORE, value=1, frame_sp=SP, post_pc=virtual.FIRST_POST))
    assert cold_after == expected
    owner = c['owner'].snapshot()
    expected_owner = deepcopy(owner_before)
    expected_owner['control_knowledge']['accepted_writes'] = 2
    assert owner == expected_owner and owner['accepted_active_commands'] == 3
    assert c['proposal_irq'] == [] and c['model'].next_deadline() is None
    c['cold'].advance()  # Retired owner cannot enforce its old proof or emit an event.
    mask(c)
    assert c['owner'].snapshot()['irq_enable'] == 0x40
    assert c['owner'].snapshot()['interrupt_mask']['last_write_pc'] == virtual.IRQ_STORE
    second(c, order)
    assert c['owner'].snapshot()['control_knowledge']['accepted_writes'] == 3
    assert c['owner'].snapshot()['control_knowledge']['known_mask'] == 0
    assert c['owner'].snapshot()['fifo']['count'] is None
    assert c['model'].snapshot()['delay_ticks'] == 8000
    assert c['proposal_irq'] == []


def test_one_fixed_virtual_deadline_then_one_registered_hisr_simoff_input(c):
    waiting(c)
    m, start = c['model'], c['ticks'][0]
    deadline = m.next_deadline()
    assert deadline == start + 8000
    for tick in (start, start + 1, deadline - 1):
        c['ticks'][0] = tick
        m.advance()
        assert m.next_deadline() == deadline and c['proposal_irq'] == []
    sp = failure_context(c)
    with pytest.raises(Trap, match='fresh'):
        m.read_override(virtual.STATUS, 2, pc=virtual.STATUS_PC, sp=sp)
    c['ticks'][0] = deadline
    m.advance(); m.advance()
    assert c['proposal_irq'] == [True]
    assert m.read_override(virtual.STATUS, 2, pc=virtual.STATUS_PC, sp=sp) == 0x40
    assert c['proposal_irq'] == [True, False] and m.next_deadline() is None
    with pytest.raises(Trap): m.read_override(virtual.STATUS, 2, pc=virtual.STATUS_PC, sp=sp)
    assert m.snapshot()['virtual_events'] == m.snapshot()['virtual_status_inputs'] == 1


@pytest.mark.parametrize('failure', ['width', 'sp', 'probe', 'diagnostic', 'cold_unconsumed', 'cold_retired',
    'owner_producer', 'frame', 'code', 'register', 'clock'])
def test_first_read_cannot_admit_unproved_context_or_silently_supply_other_lanes(c, failure):
    kwargs = {}
    if failure == 'width': kwargs['width'] = 4
    elif failure == 'sp': kwargs['sp'] = SP + 4
    elif failure == 'probe': c['probe']['completed'] = False
    elif failure == 'diagnostic': c['diagnostic']['completed'] = False
    elif failure == 'cold_unconsumed': c['cold']._consumed = False
    elif failure == 'cold_retired': c['cold']._retired = True
    elif failure == 'owner_producer': c['owner'].accepted_controller_writes = 2
    elif failure == 'frame': c['low'][SP + 0x24] ^= 2
    elif failure == 'code': c['image'][0x17EE98] ^= 1
    elif failure == 'register': c['regs'][0] = 0
    else: c['ticks'][0] = -1
    with pytest.raises(Trap): issue(c, **kwargs)
    assert c['model'].snapshot()['control_read_inputs'] == 0
    assert c['proposal_irq'] == [] and c['model'].next_deadline() is None


@pytest.mark.parametrize('failure', ['missing_board', 'missing_global', 'wrong_store', 'irq', 'flags', 'owner_change'])
def test_incomplete_or_diverted_first_store_cannot_retire_old_owner(c, failure):
    issue(c); c['regs'][1] = 1
    step(c, 0x0817EE92, 0x80000033)
    c['regs'][0] = 5; step(c, 0x0817EE94, 0x33)
    c['regs'][2] = 2; step(c, 0x0817EE96, 0x33); step(c, virtual.FIRST_STORE, 0x33)
    if failure == 'wrong_store':
        with pytest.raises(Trap): c['model'].write_override(virtual.BASE, 2, 3, pc=virtual.FIRST_STORE, sp=SP)
    else:
        if failure != 'missing_board': c['model'].write_override(virtual.BASE, 2, 1, pc=virtual.FIRST_STORE, sp=SP)
        if failure != 'missing_global': c['model'].observe_guest_write(virtual.BASE, 2, 1, pc=virtual.FIRST_STORE)
        if failure == 'owner_change': c['owner'].accepted_rx_producer_inputs = 1
        with pytest.raises(Trap):
            step(c, 0x18 if failure == 'irq' else virtual.FIRST_POST, 0x60000033 if failure == 'flags' else 0x33)
    assert not c['cold'].snapshot()['retired_for_deactivation'] and c['proposal_irq'] == []


@pytest.mark.parametrize('failure', ['mask_before_first', 'mask_value', 'mask_pc', 'repeat_mask',
    'off_before_mask', 'off_width', 'repeat_read'])
def test_irq_mask_and_second_rmw_are_exact_ordered_native_requests(c, failure):
    if failure == 'mask_before_first':
        assert not c['model'].write_override(virtual.BASE + 0x10, 2, 0x40, pc=virtual.IRQ_STORE, sp=SP)
        assert c['model'].snapshot()['irq_mask_writes'] == 0
        return  # Before ownership, the strict startup/cold owner must decide.
    if failure != 'mask_before_first': first(c)
    if failure == 'repeat_mask': mask(c)
    if failure in ('off_width', 'repeat_read'): mask(c); c['regs'][15] = virtual.SECOND_READ
    with pytest.raises(Trap):
        if failure == 'off_before_mask': issue(c, second=True)
        elif failure == 'off_width': issue(c, second=True, width=1)
        elif failure == 'repeat_read': issue(c, second=True); issue(c, second=True)
        elif failure == 'mask_value': c['model'].write_override(virtual.BASE + 0x10, 2, 0x122, pc=virtual.IRQ_STORE, sp=SP)
        elif failure == 'mask_pc': c['model'].write_override(virtual.BASE + 0x10, 2, 0x40, pc=virtual.IRQ_STORE + 2, sp=SP)
        else: mask(c)
    assert c['proposal_irq'] == [] and c['model'].next_deadline() is None


def test_owner_change_clock_regression_and_unknown_followups_never_become_completion(c):
    waiting(c)
    c['ticks'][0] -= 1
    with pytest.raises(Trap, match='clock'): c['model'].advance()
    c['ticks'][0] += 1
    c['owner'].accepted_rx_producer_inputs = 1
    with pytest.raises(Trap, match='history'): c['model'].advance()
    for address in (virtual.BASE, virtual.BASE + 0x30, virtual.BASE + 0x34):
        with pytest.raises(Trap): c['model'].read_override(address, 2, pc=virtual.FIRST_READ, sp=SP)
    with pytest.raises(Trap): c['model'].write_override(virtual.BASE, 2, 1, pc=virtual.FIRST_STORE, sp=SP)
    assert c['proposal_irq'] == []


def test_metadata_observer_itself_accepts_no_bus_write_and_rejects_wrong_native_order(c):
    owner = c['owner']
    before = owner.snapshot()
    for args in (dict(address=virtual.BASE, width=2, value=0, pc=virtual.SECOND_STORE),
                 dict(address=virtual.BASE + 0x10, width=2, value=0x40, pc=virtual.IRQ_STORE),
                 dict(address=virtual.BASE, width=4, value=1, pc=virtual.FIRST_STORE)):
        with pytest.raises(Trap): owner.record_external_deactivation_write(**args)
        assert owner.snapshot() == before
    with pytest.raises(Trap): owner.write_override(virtual.BASE, 2, 1, pc=virtual.FIRST_STORE)


@pytest.mark.parametrize('register,value', [(3, 0), (12, 0x40003D89), (14, 0x0817EEB1)])
def test_irq_writer_rejects_the_old_seeded_return_or_changed_native_clobbers(c, register, value):
    first(c); mask_registers(c)
    c['regs'][register] = value
    before = c['owner'].snapshot()
    with pytest.raises(Trap, match='event-clear clobbers'):
        c['model'].write_override(virtual.BASE + 0x10, 2, 0x40, pc=virtual.IRQ_STORE, sp=SP)
    assert c['owner'].snapshot() == before
    assert c['model'].snapshot()['irq_mask_writes'] == 0 and c['proposal_irq'] == []


@pytest.mark.parametrize('index', range(len(virtual.EVENT_CLEAR_COPIES)))
def test_irq_writer_rejects_changed_copied_event_or_irq_return_code(c, index):
    first(c); mask_registers(c)
    address, _, _ = virtual.EVENT_CLEAR_COPIES[index]
    c['sram'][address - 0x40000000] ^= 1
    before = c['owner'].snapshot()
    with pytest.raises(Trap, match='copied event-clear'):
        c['model'].write_override(virtual.BASE + 0x10, 2, 0x40, pc=virtual.IRQ_STORE, sp=SP)
    assert c['owner'].snapshot() == before


@pytest.mark.parametrize('index', range(len(virtual.EVENT_CLEAR_ROM)))
def test_irq_writer_rejects_changed_rom_event_veneer_or_validator(c, index):
    first(c); mask_registers(c)
    address, _ = virtual.EVENT_CLEAR_ROM[index]
    c['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='native deactivation'):
        c['model'].write_override(virtual.BASE + 0x10, 2, 0x40, pc=virtual.IRQ_STORE, sp=SP)
    assert c['model'].snapshot()['irq_mask_writes'] == 0


def test_second_control_read_rechecks_real_copied_return_provenance(c):
    first(c); mask(c)
    c['regs'][15] = virtual.SECOND_READ
    c['regs'][14] = 0x0817EEB1
    with pytest.raises(Trap, match='event-clear clobbers'):
        issue(c, second=True)
    assert c['model'].snapshot()['control_read_inputs'] == 1


def test_actual_native_two_rmws_and_simoff_consumer_with_real_handoff_no_rtos_shortcut():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as reg
    image = load_unlocked(path)[0].data
    c, cpu = build(image), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                            (0x08000000, 0x400000, image), (virtual.BASE, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size); cpu.mem_write(base, bytes(data))
    ids = [getattr(reg, f'UC_ARM_REG_R{n}') for n in range(13)] + [reg.UC_ARM_REG_SP, reg.UC_ARM_REG_LR, reg.UC_ARM_REG_PC]
    for field, value in zip(ids, c['regs']): cpu.reg_write(field, value)
    c['regread'][0] = lambda n: cpu.reg_read(ids[n])
    m = virtual.VirtualSIMDeactivation(image, enabled=True, **dict(c['proposal_args'], memory_read=cpu.mem_read))
    c['model'] = m
    stop, writes = [virtual.FIRST_POST], []
    def read(uc, access, address, size, value, user):
        result = m.read_override(address, size, pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]))
        assert result is not None
        uc.mem_write(address, result.to_bytes(size, 'little'))
    def write(uc, access, address, size, value, user):
        writes.append((address, size, value))
        if virtual.BASE <= address < virtual.BASE + 0x1000:
            assert m.write_override(address, size, value, pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]))
        m.observe_guest_write(address, size, value, pc=uc.reg_read(ids[15]))
    def code(uc, pc, width, user):
        if m.sequence_pending:
            m.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]),
                r2=uc.reg_read(ids[2]), cpsr=uc.reg_read(reg.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == stop[0]: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=virtual.BASE, end=virtual.BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(reg.UC_ARM_REG_CPSR, 0x80000033)
    cpu.emu_start(virtual.FIRST_READ | 1, 0, count=10)
    assert c['cold'].snapshot()['retired_for_deactivation']
    # Independent native event fixture: valid empty waiter list and pending
    # event bit. Execute the ROM/real scatter copies, without replacing a call
    # or seeding LR after the first RMW. The kernel removes this event bit.
    cpu.mem_write(0x67D18, struct.pack('<I', 0x1FD00))
    cpu.mem_write(0x1FD00 + 0x0C, struct.pack('<I', 0x45564E54))
    cpu.mem_write(0x1FD00 + 0x18, struct.pack('<I', 1))
    stop[0] = virtual.SECOND_POST
    cpu.emu_start(virtual.FIRST_POST | 1, 0, count=1000)
    assert cpu.reg_read(ids[14]) == virtual.EVENT_CLEAR_RETURN
    assert cpu.reg_read(ids[12]) == virtual.EVENT_CLEAR_IP
    assert cpu.reg_read(ids[3]) == 0xFFFFFFF8
    assert bytes(cpu.mem_read(0x1FD00 + 0x18, 4)) == bytes(4)
    assert [row for row in writes if virtual.BASE <= row[0] < virtual.BASE + 0x1000] == [
        (virtual.BASE, 2, 1), (virtual.BASE + 0x10, 2, 0x40), (virtual.BASE, 2, 0)]
    assert m.next_deadline() == c['ticks'][0] + 8000 and c['proposal_irq'] == []
    c['ticks'][0] = m.next_deadline(); m.advance()
    # Run the unmodified HISR only to its actual event-set call, not through a
    # host replacement for that RTOS call.
    failure_context(c)
    cpu.mem_write(0, bytes(c['low'])); cpu.mem_write(0x40000000, bytes(c['sram']))
    cpu.mem_write(0x67D18, struct.pack('<I', 0x1FD00))
    for n, value in ((0, 0), (4, 25), (5, 0xF4F4), (6, 0xF41C), (7, 0xC8),
                     (13, 0x40006980), (14, virtual.FAILURE_CALLER)):
        cpu.reg_write(ids[n], value)
    writes.clear(); stop[0] = 0x0822B96E
    cpu.reg_write(reg.UC_ARM_REG_CPSR, 0x33)
    cpu.emu_start(virtual.FAILURE_ENTRY | 1, 0, count=100)
    assert (0x67CC8, 1, 3) in writes and (0x67D24, 4, 0x40) in writes
    assert tuple(cpu.reg_read(ids[n]) for n in (0, 1, 2)) == (0x1FD00, 1, 0)
    assert c['proposal_irq'] == [True, False] and m.snapshot()['virtual_status_inputs'] == 1
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
