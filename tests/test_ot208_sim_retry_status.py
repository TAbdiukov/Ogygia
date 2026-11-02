"""A new native retry read strobe does not replay virtual20/40 or learn STS."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import opaque_sim_retry_status as opaque
from ot208 import opaque_sim_status as base
from phoneemu.errors import Trap


SP = 0x246D4


def context_for(image):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    struct.pack_into('<I', sram, 0x6594, 0x24860)
    for offset, value in ((0xC, 0x5441534B), (0x24, opaque.SIM_STACK),
                         (0x30, opaque.SIM_STACK_SIZE), (0x5C, opaque.SIM_ENTRY)):
        struct.pack_into('<I', low, 0x24860 + offset, value)
    low[0x24870:0x24874] = b'SIM\0'
    low[0x67CFB] = 1
    for offset, value in ((0xC, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D)):
        struct.pack_into('<I', low, SP + offset, value)
    regs = [0x122, 0, 0x80140020, 1, 0x80140000, 0x67B7C, 1, 0x67D2C,
            0, 0, opaque.SIM_STACK, opaque.SIM_STACK + opaque.SIM_STACK_SIZE - 4,
            0x40003D8D, SP, 0x0817EE47, opaque.READ_PC]
    retry = dict(enabled=True, firmware_sha256=opaque.UNLOCKED_SHA256,
        phase='irq-mask-retained', frame_sp=SP, retry_writes=2, configuration_writes=1,
        fifo_flush_writes=1, tide_writes=1, irq_mask_writes=1, status_read_strobes=0)
    shutdown = dict(enabled=True, firmware_sha256=opaque.UNLOCKED_SHA256, phase='retired',
        sequence_pending=False, frame_sp=SP - 0x18, activation_frame_sp=SP, control_read_inputs=2,
        virtual_events=1, virtual_status_inputs=1, irq_asserted=False, cleanup_flush_writes=1,
        cleanup_gate=0x0817EF12,
        cleanup_ram_stores_observed=2, cleanup_origin_global_observed=True,
        native_result3_verified=True, retired_after_cleanup=True)
    state = dict(base=0x80140000, access_width=2, irq_enable=0x122, disable_writes=1,
        last_write_pc=0x080F6EB4, accepted_active_commands=3,
        status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
        control_knowledge=dict(address=0x80140000, known_mask=0, known_value=None, accepted_writes=3),
        status_eligibility=dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
            clear_strobe_epoch=2, last_strobe_pc=opaque.READ_PC, accepted_rx_producer_inputs=0),
        retry_limits=dict(enabled=True, value=0x101, reads=4, writes=4, last_write_pc=0x0817EE26),
        configuration=dict(enabled=True, value=0x43, reads=2, writes=4, last_write_pc=0x0817EE3C),
        fifo=dict(enabled=True, count=None, flush_writes=4, reads=0, last_write_pc=0x0817EE3E),
        tide_configuration=dict(enabled=True, value=1, reads=2, writes=2, last_write_pc=0x081A9B94),
        interrupt_mask=dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A),
        handshake_configuration=dict(enabled=True, requests=1),
        timeout_request=dict(enabled=True, requests=1, disable_requests=1,
            last_requested_enable=False, pending_execution_unimplemented=True))
    calls, reads = [], []
    def memory(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x40000000, sram), (0x08000000, live)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('guard attempted device/unbounded memory read')
    def record(**fields):
        assert regs[15] == opaque.GATE_PC
        calls.append(fields)
        state['status_eligibility']['clear_strobe_epoch'] = 3
        retry.update(phase='status-strobe-recorded', status_read_strobes=1)
    args = dict(memory_read=memory, registers=lambda n: regs[n], sim_snapshot=lambda: deepcopy(state),
        retry_snapshot=lambda: deepcopy(retry), shutdown_snapshot=lambda: deepcopy(shutdown), record_strobe=record)
    return dict(model=opaque.OpaqueSIMRetryStatusRead(image, enabled=True, **args), args=args,
        low=low, sram=sram, image=live, regs=regs, retry=retry, state=state, shutdown=shutdown, calls=calls, reads=reads)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(base, 'UNLOCKED_SHA256', digest)
    return context_for(image)


def issue(c, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=SP, r2=0x80140020)
    args.update(changes)
    return c['model'].read_override(**args)


def step(c, pc, **changes):
    c['regs'][15] = pc
    c['regs'][0] = 0 if pc == opaque.REPLACE_PC else 0x67B7C
    args = dict(r0=c['regs'][0], r1=0, r2=0x80140020, sp=SP, cpsr=0x33)
    args.update(changes)
    c['model'].observe_instruction(pc, **args)


def test_only_native_gate_records_new_strobe_and_unknown_state_and_prior_shutdown_stay_unchanged(context):
    c = context
    before = bytes(c['low']), bytes(c['sram']), deepcopy(c['shutdown']), deepcopy(c['state'])
    assert issue(c) == 0
    assert c['calls'] == [] and c['state'] == before[3]
    step(c, opaque.REPLACE_PC)
    assert c['calls'] == []
    step(c, opaque.GATE_PC)
    assert c['calls'] == [dict(pc=opaque.READ_PC)]
    expected = deepcopy(before[3])
    expected['status_eligibility']['clear_strobe_epoch'] = 3
    assert c['state'] == expected
    assert (bytes(c['low']), bytes(c['sram']), c['shutdown']) == before[:3]
    s = c['model'].snapshot()
    assert s['completed'] and not s['sequence_pending']
    assert s['owner_clear_strobe_epoch'] == 3 and s['retry_status_read_strobes'] == 1
    assert s['physical_status_known_mask'] == s['modeled_status_known_mask'] == 0
    assert s['modeled_status_unknown_mask'] == 0xFFFF
    assert issue(c) is None
    step(c, opaque.GATE_PC)
    assert len(c['calls']) == 1


def test_disabled_policy_does_not_consult_callbacks_or_emit_read_strobe(context):
    def unexpected(*args, **kwargs): raise AssertionError('disabled guard consulted runtime')
    m = opaque.OpaqueSIMRetryStatusRead(context['image'], **{key: unexpected for key in context['args']})
    assert m.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=SP) is None
    assert m.write_override(0x90000000, 2, 0, pc=opaque.READ_PC) is False
    m.observe_instruction(opaque.GATE_PC)
    assert not m.snapshot()['issued']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(address=float(opaque.ADDRESS)), dict(pc=float(opaque.READ_PC)), dict(sp=SP + 2), dict(r2=0)])
def test_wrong_types_widths_and_frame_cannot_create_a_strobe(context, changes):
    with pytest.raises(Trap): issue(context, **changes)
    assert context['calls'] == []


@pytest.mark.parametrize('section,field,value', [
    ('retry', 'phase', 'retry-limits'), ('retry', 'status_read_strobes', 1),
    ('retry', 'status_read_strobes', False), ('retry', 'firmware_sha256', 'wrong'),
    ('retry', 'frame_sp', SP + 4), ('retry', 'retry_writes', 1),
    ('retry', 'configuration_writes', 0), ('retry', 'fifo_flush_writes', 0),
    ('retry', 'tide_writes', 0), ('retry', 'irq_mask_writes', 0),
    ('shutdown', 'phase', 'consumed'), ('shutdown', 'retired_after_cleanup', False),
    ('shutdown', 'frame_sp', SP), ('shutdown', 'activation_frame_sp', SP + 4),
    ('shutdown', 'virtual_status_inputs', 0), ('shutdown', 'virtual_events', 2),
    ('shutdown', 'cleanup_flush_writes', 0), ('shutdown', 'native_result3_verified', False),
])
def test_new_passive_ledger_and_retired_first_shutdown_are_required(context, section, field, value):
    context[section][field] = value
    with pytest.raises(Trap): issue(context)
    assert context['calls'] == []


@pytest.mark.parametrize('section,field,value', [
    ('control_knowledge', 'accepted_writes', 4), ('control_knowledge', 'known_mask', 3),
    ('status_eligibility', 'known_mask', 0x122), ('status_eligibility', 'clear_strobe_epoch', 3),
    ('status_eligibility', 'accepted_rx_producer_inputs', 1), ('retry_limits', 'writes', 2),
    ('retry_limits', 'reads', 3), ('configuration', 'value', 3), ('configuration', 'writes', 3),
    ('fifo', 'flush_writes', 3), ('fifo', 'count', 0), ('tide_configuration', 'writes', 1),
    ('interrupt_mask', 'value', 0x40), ('handshake_configuration', 'requests', 2),
    ('timeout_request', 'pending_execution_unimplemented', False),
])
def test_historical_counters_are_not_reset_to_fake_a_new_configured_epoch(context, section, field, value):
    context['state'][section][field] = value
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address', [SP + 0xC, SP + 0x4C, SP + 0x7C,
    0x24860 + 0xC, 0x24860 + 0x10, 0x24860 + 0x24, 0x24860 + 0x30, 0x24860 + 0x5C])
def test_live_saved_callers_and_sim_task_cannot_change(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('index', [0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 13, 14, 15])
def test_actual_native_retry_registers_are_required(context, index):
    context['regs'][index] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address,size', opaque.CODE_WINDOWS)
def test_live_helper_caller_and_literals_are_guarded(context, address, size):
    context['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('change', ['scalar', 'flags', 'register', 'frame', 'owner', 'shutdown', 'retry'])
def test_unknown_scalar_or_changed_proof_cannot_reach_the_gate(context, change):
    issue(context)
    step(context, opaque.REPLACE_PC)
    args = {}
    if change == 'scalar': args['r0'] = 1
    elif change == 'flags': args['cpsr'] = 0x40000033
    elif change == 'register': context['regs'][7] ^= 1
    elif change == 'frame': context['low'][SP + 0x34] ^= 1
    elif change == 'owner': context['state']['fifo']['flush_writes'] = 5
    elif change == 'shutdown': context['shutdown']['virtual_events'] = 2
    elif change == 'retry': context['retry']['status_read_strobes'] = 1
    with pytest.raises(Trap): step(context, opaque.GATE_PC, **args)
    assert context['calls'] == []


@pytest.mark.parametrize('bad', ['no_record', 'owner_change', 'shutdown_change'])
def test_metadata_observer_may_change_only_the_new_strobe_receipt(context, bad):
    issue(context)
    step(context, opaque.REPLACE_PC)
    original = context['model']._record
    def record(**fields):
        if bad == 'no_record': return
        original(**fields)
        if bad == 'owner_change': context['state']['configuration']['reads'] = 3
        else: context['shutdown']['phase'] = 'reused'
    context['model']._record = record
    with pytest.raises(Trap): step(context, opaque.GATE_PC)
    assert not context['model'].snapshot()['completed']


def test_pending_window_rejects_all_device_accesses_and_ram_stores_before_other_owners(context):
    issue(context)
    with pytest.raises(Trap): issue(context, address=0x90000000)
    with pytest.raises(Trap): context['model'].write_override(0x90000000, 2, 0, pc=opaque.REPLACE_PC)
    with pytest.raises(Trap): context['model'].observe_guest_write(0x1000, 4, 0, pc=opaque.REPLACE_PC)
    with pytest.raises(Trap): step(context, opaque.GATE_PC)
    assert context['calls'] == []


def test_full_status_and_other_sites_remain_unowned_after_the_one_discard(context):
    assert issue(context, pc=0x0822B8E6) is None
    assert issue(context, address=0x80140000) is None
    assert context['reads'] == []
    issue(context); step(context, opaque.REPLACE_PC); step(context, opaque.GATE_PC)
    assert issue(context, pc=0x0822B8E6) is None
    assert context['model'].write_override(0x80140000, 2, 5, pc=0x0817EE70) is False


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    return load_unlocked(path)[0].data


def test_all_65536_native_status_scalars_and_separate_flags_converge_without_a_store():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000); cpu.mem_write(0x08000000, image)
    cpu.mem_map(0x80140000, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    for n, reg in enumerate(ids): cpu.reg_write(reg, n * 0x101)
    cpu.reg_write(arm.UC_ARM_REG_R4, 0x80140000)
    cpu.reg_write(arm.UC_ARM_REG_R5, 0x67B7C)
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, size, value, u: writes.append((address, size, value)))
    def run(word, flags=0x33):
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', word))
        cpu.reg_write(arm.UC_ARM_REG_CPSR, flags)
        cpu.emu_start(opaque.READ_PC | 1, opaque.GATE_PC, count=2)
        return tuple(cpu.reg_read(r) for r in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC))
    reference = run(0)
    for word in range(0x10000): assert run(word) == reference
    assert reference[0] == 0x67B7C and reference[-2:] == (0x33, opaque.GATE_PC)
    for flags in range(16):
        for word in (0, 0x20, 0x40, 0xFFFF): assert run(word, flags << 28 | 0x33) == reference
    assert writes == []


def test_native_passive_reconfiguration_and_retry_read_use_real_owner_gate_callback():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    from test_ot208_sim_initial_interrupt_mask import configured
    from ot208.sim_startup import RETRY_LIMITS
    image = external_image()
    c = context_for(image)
    c['low'][0x67CB2:0x67CB5] = b'\1\4\2'
    struct.pack_into('<I', c['low'], SP + 0x30, 1)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for start, data in ((0, c['low']), (0x40000000, c['sram']), (0x08000000, image)):
        cpu.mem_map(start, len(data)); cpu.mem_write(start, bytes(data))
    cpu.mem_map(0x80140000, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, c['regs']): cpu.reg_write(register, value)
    for n, value in ((0, RETRY_LIMITS), (1, 0x43), (2, 0x700), (3, 0x101), (4, 0x67CAC), (14, 0x0817F239)):
        cpu.reg_write(ids[n], value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    owner, _ = configured()
    owner.write_override(0x80140010, 2, 0x122, pc=0x0817EE4A)
    owner.record_status_read_strobe(pc=0x0817EE4C)
    owner.record_external_control_write(pc=0x0817EE66, value=1)
    for address, value, pc in ((0x80140000, 1, 0x0817EE98), (0x80140010, 0x40, 0x0817EEB2),
                               (0x80140000, 0, 0x0817EEBA), (0x80140034, 1, 0x0817EEFC)):
        owner.record_external_deactivation_write(address=address, width=2, value=value, pc=pc)
    assert owner.read_override(RETRY_LIMITS, 2) == 0x101  # Actual capture already performed this first read.
    owner.configure_post_cleanup_retry(image, memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n]),
                                      shutdown_snapshot=lambda: deepcopy(c['shutdown']), enabled=True)
    model = opaque.OpaqueSIMRetryStatusRead(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), sim_snapshot=owner.snapshot,
        retry_snapshot=owner.retry_configuration_snapshot, shutdown_snapshot=lambda: deepcopy(c['shutdown']),
        record_strobe=owner.record_retry_status_read_strobe, enabled=True)
    reads, writes, before_strobe = [], [], []
    def read(cpu, access, address, width, value, user):
        pc = cpu.reg_read(ids[15])
        if address == opaque.ADDRESS:
            before_strobe.append(deepcopy(owner.snapshot()))
            result = model.read_override(address, width, pc=pc, sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
        else:
            result = owner.read_override(address, width)
        assert result is not None
        cpu.mem_write(address, result.to_bytes(width, 'little'))
        reads.append((address, width))
    def write(cpu, access, address, width, value, user):
        assert owner.write_override(address, width, value, pc=cpu.reg_read(ids[15]))
        writes.append((address, width, value))
    def code(cpu, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]), r2=cpu.reg_read(ids[2]),
                sp=cpu.reg_read(ids[13]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR))
        if pc == opaque.GATE_PC: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80140000, end=0x80140FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80140000, end=0x80140FFF)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(0x0817EE1D, 0, count=80)
    assert model.snapshot()['completed'] and cpu.reg_read(ids[15]) == opaque.GATE_PC
    assert writes == [(0x80140020, 2, 0x101), (0x80140020, 2, 0x101), (0x80140004, 2, 0x43),
                      (0x80140034, 2, 1), (0x80140024, 2, 1), (0x80140010, 2, 0x122)]
    assert reads == [(0x80140020, 2), (0x80140024, 2), (opaque.ADDRESS, 2)]
    expected = deepcopy(before_strobe[0])
    expected['status_eligibility']['clear_strobe_epoch'] = 3
    assert owner.snapshot() == expected
    assert owner.retry_configuration_snapshot()['status_read_strobes'] == 1
    assert c['shutdown']['virtual_status_inputs'] == c['shutdown']['virtual_events'] == 1
    with pytest.raises(Trap): owner.read_override(opaque.ADDRESS, 2)
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image


def prepare_epoch(c, epoch_id):
    """Independent finite ledger fixture; no virtual peripheral outputs."""
    c['retry'].update(epoch_id=epoch_id, phase='irq-mask-retained',
        retry_writes=2 * epoch_id, configuration_writes=epoch_id,
        fifo_flush_writes=(1, 3, 4)[epoch_id - 1], tide_writes=epoch_id,
        irq_mask_writes=epoch_id, status_read_strobes=epoch_id - 1)
    c['state']['control_knowledge']['accepted_writes'] = 3 * epoch_id
    c['state']['status_eligibility']['clear_strobe_epoch'] = 1 + epoch_id
    c['state']['retry_limits'].update(value=0x101 if epoch_id == 1 else 0,
        reads=2 + 2 * epoch_id, writes=2 + 2 * epoch_id,
        last_write_pc=0x0817EE26 if epoch_id == 1 else 0x0817EE36)
    c['state']['configuration'].update(value=(0x43, 0x40, 0)[epoch_id - 1], writes=3 + epoch_id)
    c['state']['fifo']['flush_writes'] = (4, 7, 9)[epoch_id - 1]
    c['state']['tide_configuration'].update(reads=1 + epoch_id, writes=1 + epoch_id)
    c['low'][0x67CFB] = int(epoch_id == 1)
    c['regs'][0], c['regs'][3], c['regs'][15] = 0x122, int(epoch_id == 1), opaque.READ_PC
    def record(**fields):
        assert c['regs'][15] == opaque.GATE_PC
        c['calls'].append(fields)
        c['state']['status_eligibility']['clear_strobe_epoch'] = 2 + epoch_id
        c['retry'].update(phase='status-strobe-recorded', status_read_strobes=epoch_id)
    c['model']._record = record


def complete(c):
    assert issue(c) == 0
    step(c, opaque.REPLACE_PC)
    step(c, opaque.GATE_PC)


def test_default_repeat_off_preserves_first_proof_when_next_passive_epoch_is_ready(context):
    c = context
    complete(c)
    first = c['model'].snapshot()
    prepare_epoch(c, 2)
    assert issue(c) is None
    assert c['model'].snapshot() == first
    assert len(c['calls']) == 1


def test_optional_three_distinct_epochs_preserve_lifetime_counts_and_immutable_prior_records(context):
    c = context
    complete(c)
    first = deepcopy(c['model'].snapshot()['completed_records'][0])
    first_shutdown = deepcopy(c['shutdown'])
    c['model'].configure_repeated_reads(enabled=True)
    for epoch_id in (2, 3):
        before = deepcopy(c['model'].snapshot()['completed_records'])
        prepare_epoch(c, epoch_id)
        before_ram = bytes(c['low'])  # Prepared native mode change belongs to the fixture, not the guard.
        assert c['model'].snapshot()['completed_records'] == before
        assert issue(c) == 0
        pending = c['model'].snapshot()
        assert pending['admitted_reads'] == epoch_id and pending['completed_discards'] == epoch_id - 1
        assert pending['current_epoch']['epoch_id'] == epoch_id and pending['current_epoch']['sequence_pending']
        assert pending['completed_records'] == before
        step(c, opaque.REPLACE_PC); step(c, opaque.GATE_PC)
        current = c['model'].snapshot()
        assert current['admitted_reads'] == current['completed_discards'] == current['retry_status_read_strobes'] == epoch_id
        assert current['current_epoch']['admitted_reads'] == current['current_epoch']['completed_discards'] == 1
        assert current['current_epoch']['owner_clear_strobe_epoch'] == 2 + epoch_id
        assert current['current_epoch']['physical_status_known_mask'] == 0
        assert current['completed_records'][0] == first
        assert bytes(c['low']) == before_ram
    assert c['shutdown'] == first_shutdown
    assert c['state']['status_eligibility']['clear_strobe_epoch'] == 5
    with pytest.raises(Trap): issue(c)
    exported = c['model'].snapshot()
    exported['completed_records'][0]['completed'] = False
    exported['current_epoch']['completed'] = False
    assert c['model'].snapshot()['completed_records'][0] == first
    assert c['model'].snapshot()['current_epoch']['completed']


@pytest.mark.parametrize('failure', ['skipped', 'missing_id', 'old_id', 'float_id', 'wrong_count', 'wrong_outer'])
def test_repeat_mode_requires_new_ordered_finite_ledger_and_exact_known_native_history(context, failure):
    c = context
    complete(c)
    c['model'].configure_repeated_reads(enabled=True)
    prepare_epoch(c, 2)
    if failure == 'skipped': prepare_epoch(c, 3)
    elif failure == 'missing_id': c['retry'].pop('epoch_id')
    elif failure == 'old_id': c['retry']['epoch_id'] = 1
    elif failure == 'float_id': c['retry']['epoch_id'] = 2.0
    elif failure == 'wrong_count': c['retry']['status_read_strobes'] = 0
    else: struct.pack_into('<I', c['low'], SP + 0x4C, 0x080F6EF9)
    before = c['model'].snapshot()
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot() == before
    assert len(c['calls']) == 1


def test_repeat_mode_cannot_change_during_pending_native_discard_or_change_enabled_state(context):
    issue(context)
    with pytest.raises(Trap): context['model'].configure_repeated_reads(enabled=True)
    with pytest.raises(ValueError): context['model'].configure_repeated_reads(enabled=1)
    assert not context['model'].snapshot()['repeated_reads_enabled']
    disabled = opaque.OpaqueSIMRetryStatusRead(context['image'], **context['args'])
    disabled.configure_repeated_reads(enabled=True)
    assert disabled.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=SP) is None


def test_legacy_completed_one_use_metadata_upgrades_without_resetting_or_replaying_it(context):
    c = context
    complete(c)
    proof, frame = deepcopy(c['model']._proof), bytes(c['model']._frame)
    for key in ('_completed_records', '_repeated_reads', '_admitted_reads', '_epoch_id'):
        delattr(c['model'], key)
    c['model'].configure_repeated_reads(enabled=True)
    s = c['model'].snapshot()
    assert s['admitted_reads'] == s['completed_discards'] == 1
    assert s['completed_records'][0]['epoch_id'] == 1
    assert c['model']._proof == proof and c['model']._frame == frame
    assert len(c['calls']) == 1


def test_invalid_legacy_completion_cannot_be_canonicalized_into_first_epoch_evidence(context):
    complete(context)
    context['model']._proof['status_eligibility']['clear_strobe_epoch'] = 2
    for key in ('_completed_records', '_repeated_reads', '_admitted_reads', '_epoch_id'):
        delattr(context['model'], key)
    with pytest.raises(Trap): context['model'].configure_repeated_reads(enabled=True)


@pytest.mark.parametrize('epoch_id', [2, 3])
@pytest.mark.parametrize('change', ['ack_flag', 'old_conf', 'old_limit', 'old_writer', 'old_r3'])
def test_later_status_requires_native_cleared_ack_branch_instead_of_replaying_first_worker(context, epoch_id, change):
    c = context
    complete(c)
    c['model'].configure_repeated_reads(enabled=True)
    if epoch_id == 3:
        prepare_epoch(c, 2)
        complete(c)
    prepare_epoch(c, epoch_id)
    if change == 'ack_flag': c['low'][0x67CFB] = 1
    elif change == 'old_conf': c['state']['configuration']['value'] = (0x43, 3)[epoch_id - 2]
    elif change == 'old_limit': c['state']['retry_limits']['value'] = 0x101
    elif change == 'old_writer': c['state']['retry_limits']['last_write_pc'] = 0x0817EE26
    else: c['regs'][3] = 1
    before = c['model'].snapshot()
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot() == before
    assert len(c['calls']) == epoch_id - 1


@pytest.mark.parametrize('selector,prior_limit,configuration', [(2, 0x101, 0x40), (4, 0, 0)])
def test_external_native_cleared_ack_initialization_reaches_status_with_zero_r3_and_exact_configuration(
        selector, prior_limit, configuration):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000); cpu.mem_write(0x08000000, image)
    cpu.mem_map(0, 0x100000); cpu.mem_map(0x80140000, 0x1000)
    cpu.mem_write(0x67CB4, bytes([selector]))
    cpu.mem_write(0x67CFB, b'\0')
    cpu.reg_write(arm.UC_ARM_REG_SP, SP + 0x10)
    cpu.reg_write(arm.UC_ARM_REG_LR, 0x0817F239)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    shadow = {0x80140020: prior_limit, 0x80140024: 1, opaque.ADDRESS: 0xA55A}
    writes, reads = [], []
    def read(cpu, access, address, width, value, user):
        assert width == 2 and address in shadow
        cpu.mem_write(address, struct.pack('<H', shadow[address]))
        reads.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, shadow[address]))
    def write(cpu, access, address, width, value, user):
        assert width == 2
        shadow[address] = value
        writes.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80140000, end=0x80140FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80140000, end=0x80140FFF)
    cpu.emu_start(0x0817EDE1, opaque.GATE_PC, count=80)
    assert writes == [(0x0817EE30, 0x80140020, prior_limit & ~7),
        (0x0817EE36, 0x80140020, 0), (0x0817EE3C, 0x80140004, configuration),
        (0x0817EE3E, 0x80140034, 1), (0x081A9B94, 0x80140024, 1),
        (0x0817EE4A, 0x80140010, 0x122)]
    assert reads == [(0x0817EE2A, 0x80140020, prior_limit),
        (0x0817EE32, 0x80140020, prior_limit & ~7),
        (0x081A9B8A, 0x80140024, 1), (opaque.READ_PC, opaque.ADDRESS, 0xA55A)]
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0x67B7C
    assert cpu.reg_read(arm.UC_ARM_REG_R1) == cpu.reg_read(arm.UC_ARM_REG_R3) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_R2) == 0x80140020
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == opaque.GATE_PC
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x33
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image
