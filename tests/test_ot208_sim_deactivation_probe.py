"""Written R/W control bits do not authorize full CONT or SIMOFF responses."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import opaque_sim_deactivation_probe as probe
from ot208 import opaque_sim_status as base
from phoneemu.errors import Trap


SP = 0x246BC


def build_context(image):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    tcb = 0x24860
    struct.pack_into('<I', sram, 0x6594, tcb)
    for offset, value in ((0xC, 0x5441534B), (0x24, probe.SIM_STACK),
                         (0x30, probe.SIM_STACK_SIZE), (0x5C, probe.SIM_ENTRY)):
        struct.pack_into('<I', low, tcb + offset, value)
    low[tcb + 0x10:tcb + 0x14] = b'SIM\0'
    for offset, value in ((0x24, 0x0817F343), (0x64, 0x080F6EE1), (0x94, 0x080F6B1D)):
        struct.pack_into('<I', low, SP + offset, value)
    low[0x67CC8] = 0xFD
    struct.pack_into('<I', low, 0x67D24, 0x20)
    regs = [0, 0xABAB, 0xCDCD, 0, 0x67CAC, 0x67CBC, probe.ADDRESS, 0x67D2C,
            0, 0, probe.SIM_STACK, probe.SIM_STACK + probe.SIM_STACK_SIZE - 4,
            0x12345678, SP, 0x0817F343, probe.READ_PC]
    state = dict(base=probe.ADDRESS, access_width=2, irq_enable=0x122, disable_writes=1,
        last_write_pc=0x080F6EB4, accepted_active_commands=3,
        status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
        control_knowledge=dict(address=probe.ADDRESS, known_mask=0, known_value=None, accepted_writes=1),
        status_eligibility=dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
            clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0),
        interrupt_mask=dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A),
        configuration=dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C),
        fifo=dict(enabled=True, count=None, flush_writes=2, reads=0, last_write_pc=0x0817EE3E),
        timeout_request=dict(enabled=True, requests=1, disable_requests=1,
            last_requested_enable=False, pending_execution_unimplemented=True))
    failure = dict(enabled=True, firmware_sha256=probe.UNLOCKED_SHA256, sequence_pending=False,
        native_control_read_issued=True, board_store_validated=True, global_store_observed=True,
        activation_epoch_started=True, frame_sp=SP + 0x18, native_request_pc=0x0817EE66,
        virtual_status_pc=0x0822B8E6, virtual_status_value=0x20, virtual_events=1,
        virtual_status_inputs=1, irq_asserted=False, physical_status_known_mask=0)
    diagnostic = dict(enabled=True, firmware_sha256=probe.UNLOCKED_SHA256,
        issued=True, completed=True, sequence_pending=False, frame_sp=SP + 0x28,
        admitted_opaque_reads=2, known_configuration_reads=1, stack_writes_observed=32,
        unknown_bytes=[SP + 0x34, SP + 0x35, SP + 0x38, SP + 0x39, SP + 0x3C, SP + 0x3D])
    reads = []
    def memory(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x40000000, sram), (0x08000000, live)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('guard consulted device or unbounded memory')
    args = dict(memory_read=memory, registers=lambda n: regs[n], sim_snapshot=lambda: deepcopy(state),
        failure_snapshot=lambda: deepcopy(failure), diagnostic_snapshot=lambda: deepcopy(diagnostic))
    model = probe.OpaqueSIMDeactivationProbe(image, enabled=True, **args)
    return dict(model=model, args=args, low=low, sram=sram, image=live, regs=regs,
                state=state, failure=failure, diagnostic=diagnostic, reads=reads)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(probe, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', digest)
    return build_context(image)


def issue(c, **changes):
    args = dict(address=probe.ADDRESS, width=2, pc=probe.READ_PC, sp=SP, r2=c['regs'][2])
    args.update(changes)
    return c['model'].read_override(**args)


def step(c, pc, *, flags=0x60000033, **changes):
    c['regs'][15] = pc
    c['regs'][0] = 1 if pc == probe.SHIFT_PC else 0x80000000
    args = dict(r0=c['regs'][0], r1=c['regs'][1], r2=c['regs'][2], sp=SP,
                cpsr=flags if pc == probe.SHIFT_PC else (flags & ~0xE0000000) | 0x80000000)
    args.update(changes)
    c['model'].observe_instruction(pc, **args)


@pytest.mark.parametrize('flags', [0x33, 0x10000033, 0x60000033, 0xF0000033])
def test_read_uses_only_written_rw_bits_and_mask_converges_without_state_or_taint_changes(context, flags):
    c = context
    before = bytes(c['low']), bytes(c['sram']), deepcopy(c['state']), deepcopy(c['failure']), deepcopy(c['diagnostic'])
    assert issue(c) == 1
    step(c, probe.SHIFT_PC, flags=flags)
    step(c, probe.GATE_PC, flags=flags)
    s = c['model'].snapshot()
    assert s['completed'] and s['completed_discards'] == s['admitted_reads'] == 1
    assert (s['modeled_rw_known_mask'], s['modeled_rw_value'], s['unknown_control_mask']) == (3, 1, 0xFFFC)
    assert s['physical_full_control_known_mask'] == s['physical_status_known_mask'] == 0
    assert s['retention_classification'].startswith('STRONG INFERENCE')
    assert before == (bytes(c['low']), bytes(c['sram']), c['state'], c['failure'], c['diagnostic'])
    assert issue(c) is None


def test_default_off_does_not_consult_any_runtime_callback(context):
    def unexpected(*args, **kwargs): raise AssertionError('disabled guard consulted runtime')
    args = {key: unexpected for key in context['args']}
    args['diagnostic_snapshot'] = None
    m = probe.OpaqueSIMDeactivationProbe(context['image'], **args)
    assert m.read_override(probe.ADDRESS, 2, pc=probe.READ_PC, sp=SP) is None
    assert m.write_override(probe.ADDRESS, 2, 0, pc=0x0817EE98) is False
    with pytest.raises(ValueError, match='diagnostic'):
        probe.OpaqueSIMDeactivationProbe(context['image'], enabled=True, **args)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(address=float(probe.ADDRESS)), dict(pc=float(probe.READ_PC)), dict(sp=SP + 2), dict(r2=0)])
def test_exact_halfword_types_frame_and_register_view_are_required(context, changes):
    with pytest.raises(Trap): issue(context, **changes)


def test_other_sites_and_pages_delegate_to_the_existing_strict_owner(context):
    for address, pc in ((probe.ADDRESS, 0x0817EE90), (probe.ADDRESS, 0x0817EEB4),
                        (probe.ADDRESS + 0x14, probe.READ_PC), (0x90000000, probe.READ_PC)):
        assert issue(context, address=address, pc=pc) is None
    assert context['model'].write_override(probe.ADDRESS, 2, 1, pc=0x0817EE98) is False
    assert context['reads'] == []


@pytest.mark.parametrize('section,field,value', [
    ('state', 'irq_enable', 0), ('state', 'last_write_pc', 0x0817EE4A),
    ('state', 'accepted_active_commands', 4), ('failure', 'frame_sp', SP),
    ('failure', 'global_store_observed', False), ('failure', 'virtual_status_inputs', 0),
    ('failure', 'virtual_status_inputs', True), ('failure', 'virtual_events', 2),
    ('failure', 'irq_asserted', True), ('failure', 'physical_status_known_mask', 0xFFFF),
    ('diagnostic', 'completed', False), ('diagnostic', 'frame_sp', SP),
    ('diagnostic', 'admitted_opaque_reads', 1), ('diagnostic', 'known_configuration_reads', 0),
    ('diagnostic', 'stack_writes_observed', 31),
])
def test_actual_cold_store_consumed_failure_and_complete_diagnostic_proofs_cannot_be_inferred(context, section, field, value):
    context[section][field] = value
    with pytest.raises(Trap): issue(context)
    assert not context['model'].snapshot()['issued']


@pytest.mark.parametrize('section,field,value', [
    ('control_knowledge', 'accepted_writes', 0), ('control_knowledge', 'accepted_writes', 2),
    ('control_knowledge', 'accepted_writes', 1.0), ('control_knowledge', 'known_mask', 3),
    ('status_eligibility', 'accepted_rx_producer_inputs', 1), ('status_eligibility', 'known_mask', 0x122),
    ('status_eligibility', 'clear_strobe_epoch', 1), ('configuration', 'reads', 3),
    ('fifo', 'count', 0), ('fifo', 'flush_writes', 3),
    ('timeout_request', 'pending_execution_unimplemented', False),
])
def test_old_pristine_knowledge_extra_controller_writes_and_new_producers_stay_diagnostic(context, section, field, value):
    context['state'][section][field] = value
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('section,field', [('control_knowledge', 'known_value'), ('fifo', 'count')])
def test_missing_unknown_metadata_is_not_an_authoritative_explicit_none(context, section, field):
    context['state'][section].pop(field)
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address', [SP + 0x24, SP + 0x64, SP + 0x94, 0x24860 + 0xC,
    0x24860 + 0x10, 0x24860 + 0x24, 0x24860 + 0x30, 0x24860 + 0x5C,
    0x67CC8, 0x67D24, 0x67CC1, 0x67CB1])
def test_caller_task_and_actual_native_failure_bytes_are_guarded(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address,size', probe.CODE_WINDOWS)
def test_live_helper_caller_and_literal_windows_cannot_change(context, address, size):
    context['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('index', [0, 3, 4, 5, 6, 7, 10, 11, 13, 14, 15])
def test_native_failure_branch_register_context_cannot_be_substituted(context, index):
    context['regs'][index] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('kind', ['N', 'Z', 'C', 'V', 'scalar', 'register', 'frame', 'owner', 'failure', 'taint'])
def test_no_scalar_flags_metadata_or_opaque_stack_lane_can_escape_the_window(context, kind):
    issue(context)
    step(context, probe.SHIFT_PC)
    args = {}
    if kind in ('N', 'Z', 'C', 'V'):
        args['cpsr'] = 0x80000033 ^ {'N': 0x80000000, 'Z': 0x40000000, 'C': 0x20000000, 'V': 0x10000000}[kind]
    elif kind == 'scalar': args['r0'] = 1
    elif kind == 'register': context['regs'][1] ^= 1
    elif kind == 'frame': context['low'][SP + 0x34] ^= 1
    elif kind == 'owner': context['state']['control_knowledge']['accepted_writes'] = 2
    elif kind == 'failure': context['failure']['virtual_status_inputs'] = 2
    elif kind == 'taint': context['diagnostic']['unknown_bytes'] = []
    with pytest.raises(Trap): step(context, probe.GATE_PC, **args)


def test_pending_preflight_rejects_all_reads_and_writes_before_any_other_owner_mutates(context):
    issue(context)
    with pytest.raises(Trap): issue(context, address=0x90000000)
    with pytest.raises(Trap, match='Board write'):
        context['model'].write_override(0x90000000, 2, 0, pc=probe.SHIFT_PC)
    with pytest.raises(Trap, match='guest write'):
        context['model'].observe_guest_write(0x1000, 4, 0, pc=probe.SHIFT_PC)
    with pytest.raises(Trap): step(context, probe.GATE_PC)


def test_real_owner_retains_unknown_state_and_generic_reads_remain_unsupported(context):
    from test_ot208_sim_initial_interrupt_mask import configured
    owner, _ = configured()
    owner.write_override(probe.ADDRESS + 0x10, 2, 0x122, pc=0x0817EE4A)
    owner.record_status_read_strobe(pc=0x0817EE4C)
    owner.record_external_control_write(pc=0x0817EE66, value=1)
    before = owner.snapshot()
    context['model'] = probe.OpaqueSIMDeactivationProbe(context['image'], enabled=True,
        **dict(context['args'], sim_snapshot=owner.snapshot))
    assert issue(context) == 1
    step(context, probe.SHIFT_PC)
    step(context, probe.GATE_PC)
    assert owner.snapshot() == before
    for address in (probe.ADDRESS, probe.ADDRESS + 0x14):
        with pytest.raises(Trap): owner.read_override(address, 2)
    for value in (0, 1, 5):
        with pytest.raises(Trap): owner.write_override(probe.ADDRESS, 2, value, pc=0x0817EE98)


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    return load_unlocked(path)[0].data


def test_all_16384_unknown_lane_values_converge_in_unchanged_native_read_shift():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(probe.ADDRESS, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    for n, register in enumerate(ids): cpu.reg_write(register, n * 0x101)
    cpu.reg_write(arm.UC_ARM_REG_R6, probe.ADDRESS)
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, size, value, u: writes.append((address, size, value)))
    def run(word, flags=0x60000033):
        cpu.mem_write(probe.ADDRESS, struct.pack('<H', word))
        cpu.reg_write(arm.UC_ARM_REG_CPSR, flags)
        cpu.emu_start(probe.READ_PC | 1, probe.GATE_PC, count=2)
        return tuple(cpu.reg_read(r) for r in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC))
    reference = run(1)
    for word in range(1, 0x10000, 4): assert run(word) == reference
    assert reference[0] == 0x80000000 and reference[-2:] == (0x80000033, probe.GATE_PC)
    for flags in range(16):
        results = [run(word, flags << 28 | 0x33) for word in (1, 5, 0x8001, 0xFFFD)]
        assert all(result == results[0] for result in results)
        assert results[0][-2] == (flags & 1) << 28 | 0x80000033
    assert run(0)[0] == 0 and run(3)[-2] == 0xA0000033
    assert writes == []


def test_isolated_actual_failure_branch_establishes_distinct_caller_frame_before_probe(monkeypatch):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ
    import unicorn.arm_const as arm
    image = external_image()
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(probe, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', digest)
    c = build_context(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for start, data in ((0, c['low']), (0x40000000, c['sram']), (0x08000000, image)):
        cpu.mem_map(start, len(data)); cpu.mem_write(start, bytes(data))
    cpu.mem_map(probe.ADDRESS, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, c['regs']): cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_R6, 0x67D1C)
    cpu.reg_write(arm.UC_ARM_REG_SP, SP + 0x28)
    cpu.reg_write(arm.UC_ARM_REG_LR, 0x0817F26D)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xA0000033)
    m = probe.OpaqueSIMDeactivationProbe(image, enabled=True,
        **dict(c['args'], memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n])))
    accesses = []
    def read(cpu, access, address, size, value, user):
        result = m.read_override(address, size, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
        assert result == 1
        cpu.mem_write(address, struct.pack('<H', result))
        accesses.append((address, size))
    def code(cpu, pc, size, user):
        if m.sequence_pending:
            m.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]), r2=cpu.reg_read(ids[2]),
                sp=cpu.reg_read(ids[13]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR))
        if pc == probe.GATE_PC: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=probe.ADDRESS, end=probe.ADDRESS + 0xFFF)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(0x0817F29D, 0, count=80)
    assert m.snapshot()['completed'] and accesses == [(probe.ADDRESS, 2)]
    assert cpu.reg_read(ids[13]) == SP and cpu.reg_read(ids[14]) == 0x0817F343
    assert cpu.reg_read(ids[0]) == 0x80000000 and cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x80000033
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image
    assert m.write_override(probe.ADDRESS, 2, 1, pc=0x0817EE98) is False
