"""Actual MCU FIFO flush and native CMP3 retirement, with no new SIM reply."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import virtual_sim_deactivation as virtual
from ot208 import virtual_sim_no_atr as cold_module
from phoneemu.errors import Trap
from test_ot208_virtual_sim_deactivation import build, waiting, SP
from test_ot208_virtual_sim_no_atr import failure_context


def completed(image):
    c = build(image)
    waiting(c)
    c['ticks'][0] = c['model'].next_deadline()
    c['model'].advance()
    hisr_sp = failure_context(c)
    assert c['model'].read_override(virtual.STATUS, 2, pc=virtual.STATUS_PC, sp=hisr_sp) == 0x40
    # Isolate the native resumed-task state; the external regression below
    # executes the genuine cleanup fragment and its result check.
    c['low'][0x67CC8] = 3
    struct.pack_into('<I', c['low'], 0x67D24, 0x40)
    struct.pack_into('<I', c['low'], SP, 0xFFFFFFFF)
    address, source, size = virtual.CLEANUP_TIMER_COPY
    c['sram'][address - 0x40000000:address - 0x40000000 + size] = image[source - 0x08000000:source - 0x08000000 + size]
    c['regs'][:] = [1, virtual.BASE + 0x20, 0x503, 0x80200000,
        0x67B7C, 0x67D1C, 0x67D2C, 0, 0, 0, virtual.SIM_STACK,
        virtual.SIM_STACK + virtual.SIM_STACK_SIZE - 4, 0x0819CB65,
        SP, virtual.CLEANUP_TIMER_RETURN, virtual.CLEANUP_WRITE]
    return c


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(virtual, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(cold_module, 'UNLOCKED_SHA256', digest)
    return completed(image)


def flush(c, **changes):
    args = dict(address=virtual.BASE + 0x34, width=2, value=1, pc=virtual.CLEANUP_WRITE, sp=SP)
    args.update(changes)
    return c['model'].write_override(**args)


def origin(c):
    c['model'].observe_guest_write(virtual.BASE + 0x34, 2, 1, pc=virtual.CLEANUP_WRITE)


def finish(c, *, bad_flags=False, omit_store=False):
    m, regs = c['model'], c['regs']
    for pc in virtual.CLEANUP_PATH:
        regs[15] = pc
        if pc == 0x0817EF00: regs[1] = 0x67B7C
        if pc == 0x0817EF02: regs[1] = 0x67C7B
        if pc == 0x0817EF04: regs[0] = 10
        if pc == 0x0817EF06: regs[1] = 0x67CBC
        if pc == 0x0817EF0A: regs[3] = 12
        if pc == 0x0817EF0C: regs[2] = 3
        flags = 0x60000033 if pc >= 0x0817EF0E else 0x33
        if bad_flags and pc == 0x0817EF0E: flags = 0x20000033
        m.observe_instruction(pc, r0=regs[0], r1=regs[1], r2=regs[2], cpsr=flags, sp=SP)
        if pc in (0x0817EF06, 0x0817EF10) and not omit_store:
            m.observe_guest_write(0x67CC7, 1, 10, pc=pc)
            c['low'][0x67CC7] = 10


@pytest.mark.parametrize('order', ['origin-before-board', 'origin-after-board', 'origin-unobserved'])
def test_one_documented_flush_then_native_result_gate_retires_without_new_event(c, order):
    before = deepcopy(c['owner'].snapshot())
    if order == 'origin-before-board': origin(c)
    assert flush(c)
    if order == 'origin-after-board': origin(c)
    expected = deepcopy(before)
    expected['fifo'].update(flush_writes=3, last_write_pc=virtual.CLEANUP_WRITE)
    assert c['owner'].snapshot() == expected
    assert expected['fifo']['count'] is None
    assert c['model'].sequence_pending and not c['model'].snapshot()['retired_after_cleanup']
    finish(c)
    state = c['model'].snapshot()
    assert state['retired_after_cleanup'] and state['native_result3_verified']
    assert state['cleanup_ram_stores_observed'] == 2 and state['cleanup_flush_writes'] == 1
    assert not state['sequence_pending'] and state['virtual_events'] == state['virtual_status_inputs'] == 1
    assert c['proposal_irq'] == [True, False] and c['model'].next_deadline() is None
    # A retired epoch supplies nothing to a later adapter; the base owner
    # still rejects unsupported essential reads instead of leaking zero.
    c['owner'].accepted_rx_producer_inputs = 1
    c['model'].advance()
    assert c['model'].read_override(virtual.BASE, 2, pc=virtual.FIRST_READ, sp=SP) is None
    assert not c['model'].write_override(virtual.BASE, 2, 1, pc=virtual.FIRST_STORE)
    with pytest.raises(Trap): c['owner'].read_override(virtual.BASE + 0x34, 2)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(value=0),
    dict(value=True), dict(pc=virtual.CLEANUP_WRITE + 2), dict(sp=SP + 4)])
def test_wrong_cleanup_bus_access_never_changes_owner(c, changes):
    before = deepcopy(c['owner'].snapshot())
    with pytest.raises(Trap): flush(c, **changes)
    assert c['owner'].snapshot() == before and not c['model'].sequence_pending


@pytest.mark.parametrize('failure', ['result', 'status', 'wait', 'caller', 'timer_copy', 'timer_lr',
    'producer', 'cold', 'diagnostic', 'probe'])
def test_missing_native_cleanup_provenance_never_flushes_or_retires(c, failure):
    if failure == 'result': c['low'][0x67CC8] = 4
    elif failure == 'status': c['low'][0x67D24] = 0x20
    elif failure == 'wait': c['low'][SP] = 0
    elif failure == 'caller': c['low'][SP + 0x24] ^= 2
    elif failure == 'timer_copy': c['sram'][virtual.CLEANUP_TIMER_COPY[0] - 0x40000000] ^= 2
    elif failure == 'timer_lr': c['regs'][14] = 0x0817EEF7
    elif failure == 'producer': c['owner'].accepted_controller_writes = 4
    elif failure == 'cold': c['cold']._retired = False
    elif failure == 'diagnostic': c['diagnostic']['completed'] = False
    else: c['probe']['completed'] = False
    before = deepcopy(c['owner'].snapshot())
    with pytest.raises(Trap): flush(c)
    assert c['owner'].snapshot() == before and not c['model'].sequence_pending


@pytest.mark.parametrize('field,value', [('_events', True), ('_status_inputs', 1.0),
    ('_cleanup_flushes', False), ('_cleanup_ram_stores', 0.0), ('_cleanup_origin_global', 0)])
def test_held_wrong_type_history_cannot_admit_a_cleanup(c, field, value):
    setattr(c['model'], field, value)
    before = deepcopy(c['owner'].snapshot())
    with pytest.raises(Trap): flush(c)
    assert c['owner'].snapshot() == before and not c['model'].sequence_pending


def test_actual_assertion_branch_and_missing_state_writes_cannot_retire(c):
    assert flush(c)
    with pytest.raises(Trap, match='CMP result3'): finish(c, bad_flags=True)
    assert not c['model'].snapshot()['retired_after_cleanup']


def test_skipped_native_state_store_remains_diagnostic(c):
    assert flush(c)
    with pytest.raises(Trap, match='store was skipped'): finish(c, omit_store=True)
    assert not c['model'].snapshot()['retired_after_cleanup']


def test_duplicate_origin_and_other_writes_cannot_hide_in_the_cleanup_window(c):
    assert flush(c)
    origin(c)
    with pytest.raises(Trap, match='origin'): origin(c)
    with pytest.raises(Trap): c['model'].observe_guest_write(SP, 4, 0, pc=virtual.CLEANUP_WRITE)
    with pytest.raises(Trap): flush(c)


def test_held_cleanup_configuration_is_metadata_only_and_never_resets_progress(c):
    m = c['model']
    before = m.snapshot(), c['owner'].snapshot(), bytes(c['low']), bytes(c['sram'])
    for name in tuple(m.__dict__):
        if name.startswith('_cleanup_'): delattr(m, name)
    m.configure_cleanup_tracking(on_write=c['owner'].record_external_deactivation_write)
    m.configure_cleanup_tracking()
    assert before == (m.snapshot(), c['owner'].snapshot(), bytes(c['low']), bytes(c['sram']))
    assert flush(c)
    with pytest.raises(Trap): m.configure_cleanup_tracking()


def test_external_native_cleanup_runs_unchanged_and_checks_result3_before_retirement():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as reg
    image = load_unlocked(path)[0].data
    c, cpu = completed(image), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0, 0x100000); cpu.mem_write(0, bytes(c['low']))
    cpu.mem_map(0x40000000, 0xA000); cpu.mem_write(0x40000000, bytes(c['sram']))
    cpu.mem_map(0x08000000, len(image)); cpu.mem_write(0x08000000, image)
    cpu.mem_map(virtual.BASE, 0x1000)
    ids = [getattr(reg, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [reg.UC_ARM_REG_SP, reg.UC_ARM_REG_LR, reg.UC_ARM_REG_PC]
    for n, value in enumerate(c['regs']): cpu.reg_write(ids[n], value)
    c['regread'][0] = lambda n: cpu.reg_read(ids[n])
    c['model']._read = lambda address, size: bytes(cpu.mem_read(address, size))
    seen, stores = [], []
    def write(uc, access, address, size, value, user):
        pc = cpu.reg_read(reg.UC_ARM_REG_PC)
        stores.append((pc, address, size, value))
        if address == virtual.BASE + 0x34:
            assert c['model'].write_override(address, size, value, pc=pc, sp=cpu.reg_read(reg.UC_ARM_REG_SP))
        c['model'].observe_guest_write(address, size, value, pc=pc)
    def code(uc, pc, size, user):
        seen.append(pc)
        if c['model'].sequence_pending:
            c['model'].observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(reg.UC_ARM_REG_CPSR), sp=cpu.reg_read(reg.UC_ARM_REG_SP))
        if pc == virtual.CLEANUP_GATE: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(reg.UC_ARM_REG_CPSR, 0x33)
    cpu.emu_start(0x0817EEF7, 0, count=25)
    assert seen == [0x0817EEF6, 0x0817EEF8, 0x0817EEFA, virtual.CLEANUP_WRITE, *virtual.CLEANUP_PATH]
    assert stores == [(virtual.CLEANUP_WRITE, virtual.BASE + 0x34, 2, 1),
                      (0x0817EF06, 0x67CC7, 1, 10), (0x0817EF10, 0x67CC7, 1, 10)]
    assert cpu.mem_read(0x67CC8, 1) == b'\3' and cpu.mem_read(0x67CC7, 1) == b'\x0A'
    assert c['model'].snapshot()['native_result3_verified'] and not c['model'].sequence_pending
    assert c['proposal_irq'] == [True, False]
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
