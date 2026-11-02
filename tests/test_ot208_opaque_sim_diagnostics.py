"""Two diagnostic scalars may die in a logger, but their RAM remains unknown."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import opaque_sim_diagnostics as diagnostic
from phoneemu.errors import Trap
from test_ot208_sim_control_handoff import ready


SP, TIMESTAMP = 0x246E4, 0x2EA166


def context(image):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    owner = ready()
    owner.record_external_control_write(pc=0x0817EE66, value=1)
    task = 0x24860
    struct.pack_into('<I', sram, 0x6594, task)
    for offset, value in ((0xC, 0x5441534B), (0x24, diagnostic.SIM_STACK),
                         (0x30, diagnostic.SIM_STACK_SIZE), (0x5C, diagnostic.SIM_ENTRY)):
        struct.pack_into('<I', low, task + offset, value)
    low[task + 0x10:task + 0x14] = b'SIM\0'
    for offset, value in ((0x20, 1), (0x24, 0x67CDC), (0x28, 0x67CFC),
                         (0x3C, 0x080F6EE1), (0x6C, 0x080F6B1D)):
        struct.pack_into('<I', low, SP + offset, value)
    low[0x67CC8], low[0x67CB4] = 0xFD, 4
    struct.pack_into('<I', low, 0x67D24, 0x20)
    low[0x63281] = 1
    regs = [TIMESTAMP, 973, TIMESTAMP, diagnostic.BASE, 0x67CAC, 0x67CBC, 0x67D1C,
            0x67D2C, 0, 0, diagnostic.SIM_STACK,
            diagnostic.SIM_STACK + diagnostic.SIM_STACK_SIZE - 4,
            0x0819CB65, SP, 0x0817F26D, diagnostic.CONT_PC]
    virtual = dict(enabled=True, firmware_sha256=diagnostic.UNLOCKED_SHA256,
        native_control_read_issued=True, board_store_validated=True, global_store_observed=True,
        sequence_pending=False, activation_epoch_started=True, native_request_pc=0x0817EE66,
        virtual_status_pc=0x0822B8E6, virtual_status_value=0x20, virtual_events=1,
        virtual_status_inputs=1, irq_asserted=False, frame_sp=SP - 0x10)
    reads = []
    def memory(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x40000000, sram), (0x08000000, live)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('guard consulted device or unbounded memory')
    args = dict(memory_read=memory, registers=lambda n: regs[n], sim_snapshot=owner.snapshot,
                virtual_sim_snapshot=lambda: deepcopy(virtual))
    return dict(model=diagnostic.OpaqueSIMDiagnostics(image, enabled=True, **args), args=args,
        owner=owner, low=low, sram=sram, image=live, regs=regs, virtual=virtual, reads=reads)


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(diagnostic, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    state = context(image)
    # The real owner always names the actual external identity; this fixture
    # changes only the guard identity for synthetic code-mutation checks.
    return state


def issue(c, **kwargs):
    fields = dict(address=diagnostic.BASE, width=2, pc=diagnostic.CONT_PC, sp=SP)
    fields.update(kwargs)
    return c['model'].read_override(**fields)


def test_default_off_is_inert_and_readonly(c):
    def unexpected(*args):
        raise AssertionError('disabled guard consulted runtime')
    m = diagnostic.OpaqueSIMDiagnostics(c['image'], memory_read=unexpected,
        registers=unexpected, sim_snapshot=unexpected, virtual_sim_snapshot=unexpected)
    assert m.read_override(diagnostic.BASE, 2, pc=diagnostic.CONT_PC, sp=SP) is None
    assert m.write_override(diagnostic.BASE, 2, 1, pc=0) is False
    assert not m.sequence_pending and not m.snapshot()['unknown_bytes']
    with pytest.raises(AttributeError):
        m.enabled = True


def test_admission_creates_no_ram_knowledge_device_output_or_owner_change(c):
    before = bytes(c['low']), bytes(c['sram']), c['owner'].snapshot(), deepcopy(c['virtual'])
    assert issue(c) == 0 and c['model'].sequence_pending
    assert before == (bytes(c['low']), bytes(c['sram']), c['owner'].snapshot(), c['virtual'])
    assert c['model'].snapshot()['unknown_bytes'] == []  # Only actual stores taint RAM.
    assert c['model'].snapshot()['admitted_opaque_reads'] == 1


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'sp', 'return', 'task', 'worker_code',
    'logger_code', 'failure', 'result', 'filter_on', 'trace_fault', 'controller', 'fifo',
    'virtual_pending', 'virtual_unconsumed', 'virtual_frame', 'virtual_irq', 'timestamp'])
def test_context_code_filter_or_foreign_producer_rejects_without_admission(c, failure):
    kwargs = {}
    if failure == 'width': kwargs['width'] = 4
    elif failure == 'bool_width': kwargs['width'] = True
    elif failure == 'sp': kwargs['sp'] = SP + 4
    elif failure == 'return': c['low'][SP + 0x3C] ^= 2
    elif failure == 'task': c['low'][0x24860 + 0x10] ^= 1
    elif failure == 'worker_code': c['image'][0x17F272] ^= 1
    elif failure == 'logger_code': c['image'][0x128158] ^= 1
    elif failure == 'failure': c['low'][0x67D24] = 0
    elif failure == 'result': c['low'][0x67CC8] = 0
    elif failure == 'filter_on': c['low'][0x6532D] = 2
    elif failure == 'trace_fault': c['sram'][0x659C] = 1
    elif failure == 'controller': c['owner'].accepted_controller_writes = 2
    elif failure == 'fifo': c['owner'].fifo_flush_writes = 1
    elif failure == 'virtual_pending': c['virtual']['sequence_pending'] = True
    elif failure == 'virtual_unconsumed': c['virtual']['virtual_status_inputs'] = 0
    elif failure == 'virtual_frame': c['virtual']['frame_sp'] += 4
    elif failure == 'virtual_irq': c['virtual']['irq_asserted'] = True
    else: c['regs'][0] += 1
    with pytest.raises(Trap):
        issue(c, **kwargs)
    assert not c['model'].sequence_pending and not c['model'].snapshot()['unknown_bytes']


def native_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    return load_unlocked(path)[0].data


def native_run(*, persistent_first=False):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as reg
    image = native_image()
    c, cpu = context(image), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                            (0x08000000, 0x400000, image), (diagnostic.BASE, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size)
        cpu.mem_write(base, bytes(data))
    ids = [getattr(reg, f'UC_ARM_REG_R{n}') for n in range(13)] + [reg.UC_ARM_REG_SP, reg.UC_ARM_REG_LR, reg.UC_ARM_REG_PC]
    for field, value in zip(ids, c['regs']):
        cpu.reg_write(field, value)
    cpu.reg_write(reg.UC_ARM_REG_CPSR, 0xA0000033)
    m = diagnostic.OpaqueSIMDiagnostics(image, enabled=True, **dict(c['args'],
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n])))
    c['model'], c['cpu'], c['ids'], c['mmio'], c['path'] = m, cpu, ids, [], []
    def read(uc, access, address, size, value, user):
        if diagnostic.BASE <= address < diagnostic.BASE + 0x1000:
            pc = uc.reg_read(ids[15])
            result = m.read_override(address, size, pc=pc, sp=uc.reg_read(ids[13]))
            assert result is not None
            c['mmio'].append((pc, address, size, result))
            uc.mem_write(address, result.to_bytes(size, 'little'))
        else:
            m.check_guest_read(address, size)
    def write(uc, access, address, size, value, user):
        pc = uc.reg_read(ids[15])
        if persistent_first: m.observe_persistent_write(address, size, value, pc=pc)
        m.observe_guest_write(address, size, value, pc=pc)
        if not persistent_first: m.observe_persistent_write(address, size, value, pc=pc)
    def code(uc, pc, size, user):
        c['path'].append(pc)
        m.check_code_fetch(pc, size)
        if m.sequence_pending:
            m.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]),
                r2=uc.reg_read(ids[2]), cpsr=uc.reg_read(reg.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == diagnostic.GATE_PC:
            uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(diagnostic.CONT_PC | 1, 0, count=300)
    return c


@pytest.mark.parametrize('persistent_first', [False, True])
def test_actual_native_disabled_logger_discards_scalars_but_preserves_six_unknown_stack_words(persistent_first):
    c = native_run(persistent_first=persistent_first)
    m, cpu = c['model'], c['cpu']
    assert c['path'] == [diagnostic.CONT_PC, *diagnostic.PATH]
    assert c['mmio'] == [(diagnostic.CONT_PC, diagnostic.BASE, 2, 0),
        (diagnostic.COUNT_PC, diagnostic.BASE + 0x34, 2, 0),
        (diagnostic.CONFIG_PC, diagnostic.BASE + 4, 2, 3)]
    state = m.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['stack_writes_observed'] == state['expected_stack_writes'] == 32
    assert len(state['unknown_bytes']) == 12
    assert c['owner'].snapshot()['control_knowledge']['known_mask'] == 0
    assert c['owner'].snapshot()['fifo']['count'] is None
    for offset in diagnostic.UNKNOWN_OFFSETS:
        address = SP + offset
        for check in (m.check_guest_read, m.check_functional_read, m.check_code_fetch):
            with pytest.raises(Trap): check(address, 1)
            with pytest.raises(Trap): check(address - 1, 4)
            check(address + 2, 2)  # The zero-extension upper half is known.
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == bytes(c['image'])


def test_only_genuine_future_byte_overwrites_release_corresponding_stack_lanes():
    c = native_run()
    m, address = c['model'], SP + 0x10
    m.observe_persistent_write(address + 2, 2, 0, pc=0x1000)
    assert len(m.snapshot()['unknown_bytes']) == 12
    m.observe_persistent_write(address, 1, 0x12, pc=0x1000)
    m.check_functional_read(address, 1)
    with pytest.raises(Trap): m.check_guest_read(address, 2)
    m.observe_persistent_write(address + 1, 1, 0x34, pc=0x1002)
    m.check_functional_read(address, 4)
    assert len(m.snapshot()['unknown_bytes']) == 10
    assert m.snapshot()['known_overwrite_bytes'] == 2


def test_irq_diversion_missing_store_and_unrelated_mmio_stop_before_discard(c):
    issue(c)
    with pytest.raises(Trap):
        c['model'].observe_instruction(0x18, sp=SP)
    with pytest.raises(Trap):
        c['model'].write_override(diagnostic.BASE, 2, 1, pc=diagnostic.CONT_PC, sp=SP)
    with pytest.raises(Trap):
        c['model'].observe_guest_write(SP + 0x10, 4, 0, pc=0x0817F278)
    assert c['model'].sequence_pending and not c['model'].snapshot()['completed']


def test_native_scalar_differentials_agree_except_the_six_persistent_unknown_low_halves():
    """Unchanged CPU code, independently varying real inputs; no guard replies."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
    import unicorn.arm_const as reg
    image, cpu = native_image(), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    c = context(image)
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                            (0x08000000, 0x400000, image), (diagnostic.BASE, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size)
        cpu.mem_write(base, bytes(data))
    ids = [getattr(reg, f'UC_ARM_REG_R{n}') for n in range(13)] + [reg.UC_ARM_REG_SP,
        reg.UC_ARM_REG_LR, reg.UC_ARM_REG_PC, reg.UC_ARM_REG_CPSR]
    for field, value in zip(ids, c['regs']): cpu.reg_write(field, value)
    cpu.reg_write(reg.UC_ARM_REG_CPSR, 0xA0000033)
    initial, values = cpu.context_save(), {diagnostic.BASE: 0, diagnostic.BASE + 0x34: 0,
                                         diagnostic.BASE + 4: 3}
    def read(uc, access, address, size, value, user):
        assert address in values and size == 2
        uc.mem_write(address, values[address].to_bytes(2, 'little'))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=diagnostic.BASE, end=diagnostic.BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_CODE, lambda uc, *args: uc.emu_stop(), begin=diagnostic.GATE_PC, end=diagnostic.GATE_PC)
    def execute(cont, count):
        values[diagnostic.BASE], values[diagnostic.BASE + 0x34] = cont, count
        cpu.context_restore(initial)
        cpu.mem_write(SP - 0x200, bytes(c['low'][SP - 0x200:SP + 0x40]))
        cpu.emu_start(diagnostic.CONT_PC | 1, 0, count=300)
        assert cpu.reg_read(reg.UC_ARM_REG_PC) == diagnostic.GATE_PC
        data = bytearray(cpu.mem_read(SP - 0x200, 0x240))
        for offset, expected in ((0x10, count), (0x14, cont), (-0x30, count),
                                 (-0x2C, cont), (-0x60, count), (-0x5C, cont)):
            index = offset + 0x200
            assert int.from_bytes(data[index:index + 4], 'little') == expected
            data[index:index + 2] = b'\0\0'
        return tuple(cpu.reg_read(field) for field in ids), bytes(data)
    baseline = execute(0, 0)
    boundaries = (0, 1, 2, 4, 0x20, 0xFF, 0x100, 0x7FFF, 0x8000, 0xAA55, 0xFFFE, 0xFFFF)
    for cont in boundaries:
        for count in boundaries:
            assert execute(cont, count) == baseline
