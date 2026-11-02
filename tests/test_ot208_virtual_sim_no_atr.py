"""Disabled coherent virtual input proposal; no live card or timeout claims."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import virtual_sim_no_atr as virtual
from phoneemu.errors import Trap


SP = 0x246D4


def build_context(image):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    tcb = 0x24860
    struct.pack_into('<I', sram, 0x6594, tcb)
    for offset, value in ((0xC, 0x5441534B), (0x24, virtual.SIM_STACK),
                         (0x30, virtual.SIM_STACK_SIZE), (0x5C, virtual.SIM_ENTRY)):
        struct.pack_into('<I', low, tcb + offset, value)
    low[tcb + 0x10:tcb + 0x14] = b'SIM\0'
    for offset, value in ((0xC, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D)):
        struct.pack_into('<I', low, SP + offset, value)
    regs = [0, virtual.BASE, virtual.BASE + 0x20, 1, virtual.BASE, 0x67B7C, 1, 0x67D2C,
            0, 0, virtual.SIM_STACK, virtual.SIM_STACK + virtual.SIM_STACK_SIZE - 4,
            0x40003D8D, SP, 0x0817EE47, virtual.READ_PC]
    second = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_SHA256, issued=True,
        completed=True, sequence_pending=False, admitted_reads=1, completed_discards=1,
        read_pc=0x0817EE4C, clobber_gate=0x0817EE50, frame_sp=SP, owner_clear_strobe_epoch=2,
        modeled_status_known_mask=0x122, modeled_status_unknown_mask=0xFEDD, physical_status_known_mask=0)
    state = dict(base=virtual.BASE, access_width=2, irq_enable=0x122, disable_writes=1,
        last_write_pc=0x080F6EB4, accepted_active_commands=3,
        status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
        interrupt_mask=dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A),
        control_knowledge=dict(address=virtual.BASE, known_mask=3, known_value=0, accepted_writes=0),
        status_eligibility=dict(known_mask=0x122, known_value=0, unknown_mask=0xFEDD,
            clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0),
        configuration=dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C),
        timeout_request=dict(enabled=True, requests=1, disable_requests=1, last_requested_enable=False),
        handshake_configuration=dict(enabled=True, requests=1, value=3),
        fifo=dict(enabled=True, count=0, flush_writes=2, reads=0, last_write_pc=0x0817EE3E),
        tide_configuration=dict(enabled=True, value=1, reads=1, writes=1, last_write_pc=0x081A9B94),
        retry_limits=dict(enabled=True, value=0x101, writes=2),
        baud_rate=dict(enabled=True, value=0x05D1, writes=1),
        waiting_time=dict(enabled=True, value=0x09D4, writes=1))
    ticks, irq, activation, reads = [100], [], [], []
    def memory(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x40000000, sram), (0x08000000, live)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('candidate consulted device/unbounded memory')
    def handoff(**fields):
        activation.append(fields)
        state['control_knowledge'].update(known_mask=0, known_value=None, accepted_writes=1)
        state['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF)
        state['fifo']['count'] = None
    args = dict(memory_read=memory, registers=lambda n: regs[n], sim_snapshot=lambda: deepcopy(state),
        second_status_snapshot=lambda: deepcopy(second), clock=lambda: ticks[0], on_irq=irq.append,
        on_activation=handoff)
    return dict(model=virtual.VirtualSIMNoATR(image, enabled=True, **args), args=args,
        low=low, sram=sram, image=live, regs=regs, state=state, second=second,
        ticks=ticks, irq=irq, activation=activation, reads=reads)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(virtual, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build_context(image)


def issue(c, **changes):
    args = dict(address=virtual.BASE, width=2, pc=virtual.READ_PC, sp=SP, r2=virtual.BASE + 0x20)
    args.update(changes)
    return c['model'].read_override(**args)


def step(c, pc, **changes):
    c['regs'][15] = pc
    c['regs'][0] = 0 if pc == virtual.OR_PC else 1
    args = dict(r0=c['regs'][0], r1=virtual.BASE, r2=virtual.BASE + 0x20,
                sp=SP, cpsr=0x80000033 if pc == virtual.OR_PC else 0x33)
    args.update(changes)
    c['model'].observe_instruction(pc, **args)


def arm(c, *, order='board-first'):
    assert issue(c) == 0
    assert c['model'].next_deadline() is None and c['irq'] == []
    step(c, virtual.OR_PC)
    step(c, virtual.WRITE_PC)
    def board():
        return c['model'].write_override(virtual.BASE, 2, 1, pc=virtual.WRITE_PC, sp=SP)
    def global_store():
        c['model'].observe_guest_write(virtual.BASE, 2, 1, pc=virtual.WRITE_PC)
    if order == 'board-first': board(); global_store()
    else: global_store(); board()
    assert c['activation'] == [] and c['model'].next_deadline() is None
    step(c, virtual.POST_PC)


def failure_context(c):
    pointer, stack, stack_size, sp = 0x1FB48, 0x400065E0, 0x3F8, 0x40006958
    struct.pack_into('<I', c['low'], 0xF420, pointer)
    c['low'][0xF41C] = 25
    struct.pack_into('<I', c['low'], 0xF4F4, virtual.FAILURE_ENTRY | 1)
    for offset, value in ((0xC, 0x48495352), (0x24, stack), (0x28, stack + stack_size - 4),
                          (0x30, stack_size), (0x44, 0x080D7379)):
        struct.pack_into('<I', c['low'], pointer + offset, value)
    c['low'][pointer + 0x10:pointer + 0x18] = b'DRVHISR\0'
    struct.pack_into('<I', c['sram'], sp - 0x40000000 + 0x24, virtual.FAILURE_CALLER)
    c['regs'][0], c['regs'][4], c['regs'][5], c['regs'][6], c['regs'][7] = virtual.BASE, 25, 0xF4F4, 0xF41C, 0xC8
    c['regs'][13], c['regs'][14], c['regs'][15] = sp, virtual.FAILURE_CALLER, virtual.STATUS_PC
    return sp


def consume(c, sp, **changes):
    args = dict(address=virtual.STATUS, width=2, pc=virtual.STATUS_PC, sp=sp)
    args.update(changes)
    return c['model'].read_override(**args)


def test_disabled_default_never_reads_clock_or_provenance_or_changes_irq(context):
    def unexpected(*args, **kwargs): raise AssertionError('disabled model consulted runtime')
    args = {name: unexpected for name in context['args']}
    args['on_activation'] = None
    m = virtual.VirtualSIMNoATR(context['image'], **args)
    assert m.read_override(virtual.BASE, 2, pc=virtual.READ_PC, sp=SP) is None
    assert m.write_override(virtual.BASE, 2, 1, pc=virtual.WRITE_PC) is False
    m.advance()
    assert m.next_deadline() is None and not m.irq_asserted
    with pytest.raises(AttributeError): m.enabled = True
    with pytest.raises(ValueError, match='invalidation'):
        virtual.VirtualSIMNoATR(context['image'], enabled=True, **args)


@pytest.mark.parametrize('order', ['board-first', 'global-first'])
def test_one_real_cold_store_starts_fixed_policy_epoch_and_invalidates_old_owner(context, order):
    before = bytes(context['low']), bytes(context['sram']), bytes(context['image'])
    arm(context, order=order)
    model = context['model']
    assert context['activation'] == [dict(pc=virtual.WRITE_PC, value=1)]
    assert model.snapshot()['frame_sp'] == SP
    assert model.snapshot()['start_tick'] == 100
    assert model.next_deadline() == 100 + 1866667
    assert context['state']['control_knowledge']['known_mask'] == 0
    assert context['state']['status_eligibility']['unknown_mask'] == 0xFFFF
    assert context['state']['fifo']['count'] is None
    assert before == (bytes(context['low']), bytes(context['sram']), bytes(context['image']))
    assert not model.sequence_pending and not model.irq_asserted
    assert 'POLICY' in model.snapshot()['timing']
    assert model.snapshot()['physical_ATRERR_deadline'] == 'UNKNOWN'


def test_deadline_is_fixed_no_early_result_and_exactly_one_irq_and_one_virtual_failure(context):
    arm(context)
    deadline = context['model'].next_deadline()
    sp = failure_context(context)
    for tick in (100, 200, deadline - 1):
        context['ticks'][0] = tick
        context['model'].advance()
        assert context['model'].next_deadline() == deadline and context['irq'] == []
    with pytest.raises(Trap, match='deadline'): consume(context, sp)
    context['ticks'][0] = deadline
    context['model'].advance()
    context['model'].advance()
    assert context['irq'] == [True] and context['model'].irq_asserted
    assert context['model'].next_deadline() is None
    assert consume(context, sp) == 0x20
    assert context['irq'] == [True, False] and not context['model'].irq_asserted
    context['ticks'][0] += 100000000
    context['model'].advance()
    with pytest.raises(Trap): consume(context, sp)
    assert context['model'].snapshot()['virtual_events'] == context['model'].snapshot()['virtual_status_inputs'] == 1


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(address=float(virtual.BASE)), dict(pc=float(virtual.READ_PC)), dict(sp=SP + 2), dict(r2=0)])
def test_wrong_initial_access_is_diagnostic_without_input_or_epoch(context, changes):
    with pytest.raises(Trap): issue(context, **changes)
    assert not context['model'].snapshot()['native_control_read_issued']
    assert context['activation'] == context['irq'] == []


def test_earlier_masked_controller_reader_delegates_without_inspecting_or_seeding(context):
    assert issue(context, pc=0x0817EE8A) is None
    assert context['reads'] == context['activation'] == context['irq'] == []
    assert not context['model'].snapshot()['native_control_read_issued']


def test_real_startup_owner_snapshot_preserves_disable_writer_and_separate_irq_writer(context):
    from test_ot208_sim_initial_interrupt_mask import configured
    owner, _ = configured()
    owner.write_override(virtual.BASE + 0x10, 2, 0x122, pc=0x0817EE4A)
    owner.record_status_read_strobe(pc=0x0817EE4C)
    before = owner.snapshot()
    assert before['last_write_pc'] == 0x080F6EB4
    assert before['interrupt_mask']['last_write_pc'] == 0x0817EE4A
    def unexpected(**kwargs): raise AssertionError('preflight must not record activation')
    context['model'] = virtual.VirtualSIMNoATR(context['image'], enabled=True,
        **dict(context['args'], sim_snapshot=owner.snapshot, on_activation=unexpected))
    assert issue(context) == 0
    assert owner.snapshot() == before and context['irq'] == []
    assert not context['model'].snapshot()['activation_epoch_started']


def test_real_owner_foreign_store_observer_invalidates_only_derived_inactive_knowledge(context):
    from test_ot208_sim_initial_interrupt_mask import configured
    owner, _ = configured()
    owner.write_override(virtual.BASE + 0x10, 2, 0x122, pc=0x0817EE4A)
    owner.record_status_read_strobe(pc=0x0817EE4C)
    before = owner.snapshot()
    memory_before = bytes(context['low']), bytes(context['sram'])
    context['model'] = virtual.VirtualSIMNoATR(context['image'], enabled=True,
        **dict(context['args'], sim_snapshot=owner.snapshot, on_activation=owner.record_external_control_write))
    arm(context)
    expected = deepcopy(before)
    expected['control_knowledge'].update(known_mask=0, known_value=None, accepted_writes=1)
    expected['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF)
    expected['fifo']['count'] = None
    assert owner.snapshot() == expected
    assert context['model'].snapshot()['activation_epoch_started']
    assert memory_before == (bytes(context['low']), bytes(context['sram']))


@pytest.mark.parametrize('field,value', [('last_write_pc', 0x0817EE4A),
                                      ('nested_irq_writer', 0x080F6EB4)])
def test_historical_disable_and_current_irq_request_writers_cannot_be_conflated(context, field, value):
    if field == 'nested_irq_writer': context['state']['interrupt_mask']['last_write_pc'] = value
    else: context['state'][field] = value
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('kind', ['second_incomplete', 'second_frame', 'second_epoch', 'irq', 'control_write',
    'rx', 'TOUT', 'fifo', 'tide', 'baud', 'caller', 'task', 'code', 'register'])
def test_every_source_frame_and_quiet_producer_guard_is_required(context, kind):
    if kind == 'second_incomplete': context['second']['completed'] = False
    elif kind == 'second_frame': context['second']['frame_sp'] += 4
    elif kind == 'second_epoch': context['second']['owner_clear_strobe_epoch'] = 1
    elif kind == 'irq': context['state']['irq_enable'] = 0
    elif kind == 'control_write': context['state']['control_knowledge']['accepted_writes'] = 1
    elif kind == 'rx': context['state']['status_eligibility']['accepted_rx_producer_inputs'] = 1
    elif kind == 'TOUT': context['state']['configuration']['value'] = 0x80
    elif kind == 'fifo': context['state']['fifo']['count'] = 1
    elif kind == 'tide': context['state']['tide_configuration']['value'] = 2
    elif kind == 'baud': context['state']['baud_rate']['value'] = 0
    elif kind == 'caller': context['low'][SP + 0xC] ^= 1
    elif kind == 'task': context['low'][0x24860 + 0x10] ^= 1
    elif kind == 'code': context['image'][0x17EE64] ^= 1
    elif kind == 'register': context['regs'][6] = 5
    with pytest.raises(Trap): issue(context)
    assert not context['model'].snapshot()['native_control_read_issued']


@pytest.mark.parametrize('bad', ['missing_board', 'missing_global', 'wrong_store', 'other_mmio',
    'ram_store', 'irq', 'flags', 'no_invalidation', 'other_owner_change'])
def test_request_window_cannot_skip_mutate_or_seed_a_timer(context, bad):
    assert issue(context) == 0
    step(context, virtual.OR_PC)
    step(context, virtual.WRITE_PC)
    if bad in ('wrong_store', 'other_mmio'):
        with pytest.raises(Trap): context['model'].write_override(
            virtual.BASE if bad == 'wrong_store' else 0x90000000, 2, 5, pc=virtual.WRITE_PC, sp=SP)
        return
    if bad == 'ram_store':
        with pytest.raises(Trap): context['model'].observe_guest_write(0x1000, 4, 0, pc=virtual.WRITE_PC)
        return
    if bad != 'missing_board': context['model'].write_override(virtual.BASE, 2, 1, pc=virtual.WRITE_PC, sp=SP)
    if bad != 'missing_global': context['model'].observe_guest_write(virtual.BASE, 2, 1, pc=virtual.WRITE_PC)
    if bad == 'no_invalidation': context['model']._activation = lambda **kwargs: None
    if bad == 'other_owner_change':
        original = context['model']._activation
        def changed(**kwargs):
            original(**kwargs)
            context['state']['baud_rate']['value'] = 0
        context['model']._activation = changed
    with pytest.raises(Trap): step(context, 0x18 if bad == 'irq' else virtual.POST_PC,
                                  **({'cpsr': 0x60000033} if bad == 'flags' else {}))
    assert not context['model'].snapshot()['activation_epoch_started'] and context['irq'] == []


@pytest.mark.parametrize('bad_clock', [-1, True, 1.5, None])
def test_clock_invalid_types_and_negative_values_cannot_arm(context, bad_clock):
    context['ticks'][0] = bad_clock
    with pytest.raises(Trap, match='clock'): issue(context)


def test_clock_regression_and_changed_owner_stop_without_failure(context):
    arm(context)
    context['ticks'][0] = 99
    with pytest.raises(Trap, match='clock'): context['model'].advance()
    context['ticks'][0] = 200
    context['state']['status_eligibility']['accepted_rx_producer_inputs'] = 1
    with pytest.raises(Trap, match='owner'): context['model'].advance()
    assert context['irq'] == []


@pytest.mark.parametrize('kind', ['early_site', 'stack', 'return', 'registration', 'current_index', 'handler_code'])
def test_failure_input_requires_registered_native_driver_hisr(context, kind):
    arm(context)
    sp = failure_context(context)
    context['ticks'][0] = context['model'].next_deadline()
    context['model'].advance()
    kwargs = {}
    if kind == 'early_site': kwargs['pc'] = virtual.STATUS_PC + 2
    elif kind == 'stack': sp += 4
    elif kind == 'return': context['regs'][14] += 2
    elif kind == 'registration': context['low'][0xF4F4] ^= 1
    elif kind == 'current_index': context['low'][0xF41C] = 24
    elif kind == 'handler_code': context['image'][0x22B8E0] ^= 1
    with pytest.raises(Trap): consume(context, sp, **kwargs)
    assert context['irq'] == [True] and context['model'].irq_asserted
    assert context['model'].snapshot()['virtual_status_inputs'] == 0


def test_follow_up_deactivation_data_and_generic_status_stay_strict(context):
    arm(context)
    for address in (virtual.BASE, virtual.STATUS, virtual.BASE + 0x30, virtual.BASE + 0x34):
        with pytest.raises(Trap): context['model'].read_override(address, 2, pc=0x0817EE8A, sp=SP)
    with pytest.raises(Trap): context['model'].write_override(virtual.BASE, 2, 0, pc=0x0817EE66, sp=SP)
    assert context['model'].write_override(0x90000000, 2, 1, pc=0) is False


@pytest.mark.parametrize('ratio,delay', [(1, 58334), (3, 175000), (32, 1866667)])
def test_nominal_ratio_rounds_up_once_without_sliding_deadlines(context, ratio, delay):
    context['model'] = virtual.VirtualSIMNoATR(context['image'], enabled=True,
                                              instructions_per_qbit=ratio, **context['args'])
    arm(context)
    assert context['model'].next_deadline() == 100 + delay


def handoff_context(c):
    arm(c)
    sp = failure_context(c)
    c['ticks'][0] = c['model'].next_deadline()
    c['model'].advance()
    assert consume(c, sp) == 0x20
    frame = SP - 0x18
    for index, value in ((0, 5), (1, 1), (2, 2), (6, virtual.BASE),
                         (13, frame), (14, 0x0817F343), (15, 0x0817EE9A)):
        c['regs'][index] = value
    struct.pack_into('<I', c['low'], frame + 0x24, 0x0817F343)
    proof = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_SHA256,
        phase='clock-on-store-verified', sequence_pending=False, frame_sp=frame,
        activation_frame_sp=SP, first_read_pc=0x0817EE90, first_store_pc=0x0817EE98,
        first_post_pc=0x0817EE9A, first_board_store_validated=True,
        first_global_store_observed=True, first_control_value=1, virtual_outputs=0, irq_asserted=False)
    return dict(pc=0x0817EE98, value=1, frame_sp=frame, guard_snapshot=proof)


def test_metadata_handoff_retires_only_the_consumed_epoch_without_new_input_or_memory_change(context):
    args = handoff_context(context)
    before = bytes(context['low']), bytes(context['sram']), deepcopy(context['state']), list(context['irq'])
    context['model'].record_deactivation_handoff(**args)
    state = context['model'].snapshot()
    assert state['retired_for_deactivation'] and state['virtual_events'] == state['virtual_status_inputs'] == 1
    assert state['deactivation_handoff'] == dict(pc=0x0817EE98, value=1, frame_sp=SP - 0x18, post_pc=0x0817EE9A)
    assert before == (bytes(context['low']), bytes(context['sram']), context['state'], context['irq'])
    # A separate new owner can now record its genuine producer without the
    # retired cold model reasserting its old inactive proof or any IRQ.
    context['state']['control_knowledge']['accepted_writes'] = 2
    context['ticks'][0] += 1000000
    context['model'].advance()
    assert context['model'].next_deadline() is None and context['irq'] == [True, False]
    assert context['model'].read_override(virtual.BASE, 2, pc=0x0817EEB4, sp=args['frame_sp']) is None
    assert context['model'].write_override(virtual.BASE, 2, 0, pc=0x0817EEBA) is False
    with pytest.raises(Trap, match='hand off once'): context['model'].record_deactivation_handoff(**args)


@pytest.mark.parametrize('field,value', [('enabled', False), ('phase', 'waiting'),
    ('sequence_pending', True), ('frame_sp', SP - 0x10), ('activation_frame_sp', SP + 4),
    ('first_read_pc', 0x0817EE8A), ('first_store_pc', 0x0817EE66), ('first_post_pc', 0x0817EE98),
    ('first_board_store_validated', False), ('first_global_store_observed', False),
    ('first_control_value', True), ('virtual_outputs', 1), ('irq_asserted', True)])
def test_retirement_requires_every_new_guard_poststore_field(context, field, value):
    args = handoff_context(context)
    args['guard_snapshot'][field] = value
    with pytest.raises(Trap): context['model'].record_deactivation_handoff(**args)
    assert not context['model'].snapshot()['retired_for_deactivation']


@pytest.mark.parametrize('failure', ['pc', 'value', 'frame', 'return', 'register', 'code', 'owner'])
def test_wrong_store_context_or_already_changed_owner_cannot_retire_cold_epoch(context, failure):
    args = handoff_context(context)
    if failure == 'pc': args['pc'] += 2
    elif failure == 'value': args['value'] = 0
    elif failure == 'frame': args['frame_sp'] += 4
    elif failure == 'return': context['low'][args['frame_sp'] + 0x24] ^= 1
    elif failure == 'register': context['regs'][15] = 0x0817EE98
    elif failure == 'code': context['image'][0x17EE98] ^= 1
    elif failure == 'owner': context['state']['control_knowledge']['accepted_writes'] = 2
    with pytest.raises(Trap): context['model'].record_deactivation_handoff(**args)
    assert not context['model'].snapshot()['retired_for_deactivation']


def test_unconsumed_or_pending_epoch_cannot_be_retired(context):
    arm(context)
    with pytest.raises(Trap, match='consumed cold epoch'):
        context['model'].record_deactivation_handoff(pc=0x0817EE98, value=1,
            frame_sp=SP - 0x18, guard_snapshot={})
    assert not context['model'].snapshot()['retired_for_deactivation']


def test_native_cold_rmw_and_failure_handler_use_unchanged_external_code_only():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as armreg
    from test_ot208_sim_initial_interrupt_mask import configured
    image = load_unlocked(path)[0].data
    c = build_context(image)
    owner, _ = configured()
    owner.write_override(virtual.BASE + 0x10, 2, 0x122, pc=0x0817EE4A)
    owner.record_status_read_strobe(pc=0x0817EE4C)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                             (0x08000000, 0x400000, image), (virtual.BASE, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size)
        cpu.mem_write(base, bytes(data))
    ids = [getattr(armreg, f'UC_ARM_REG_R{n}') for n in range(13)] + [armreg.UC_ARM_REG_SP,
        armreg.UC_ARM_REG_LR, armreg.UC_ARM_REG_PC]
    for reg, value in zip(ids, c['regs']): cpu.reg_write(reg, value)
    c['model'] = virtual.VirtualSIMNoATR(image, enabled=True, **dict(c['args'],
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n]),
        sim_snapshot=owner.snapshot, on_activation=owner.record_external_control_write))
    model, writes, stop = c['model'], [], [virtual.POST_PC]
    def read(cpu, access, address, size, value, user):
        value = model.read_override(address, size, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        assert value is not None
        cpu.mem_write(address, value.to_bytes(size, 'little'))
    def written(cpu, access, address, size, value, user):
        writes.append((address, size, value))
        if address == virtual.BASE:
            assert model.write_override(address, size, value, pc=cpu.reg_read(ids[15]), sp=SP)
            model.observe_guest_write(address, size, value, pc=cpu.reg_read(ids[15]))
    def code(cpu, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), sp=cpu.reg_read(ids[13]), cpsr=cpu.reg_read(armreg.UC_ARM_REG_CPSR))
        if pc == stop[0]: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=virtual.BASE, end=virtual.BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(armreg.UC_ARM_REG_CPSR, 0x80000033)
    cpu.emu_start(virtual.READ_PC | 1, 0, count=10)
    assert writes == [(virtual.BASE, 2, 1)] and model.snapshot()['activation_epoch_started']
    assert owner.snapshot()['control_knowledge']['accepted_writes'] == 1
    assert owner.snapshot()['status_eligibility']['known_mask'] == 0
    # The policy is still isolated: this fixture manually advances its clock,
    # then executes the real registered handler up to its native RTOS call.
    failure_context(c)
    cpu.mem_write(0, bytes(c['low']))
    cpu.mem_write(0x40000000, bytes(c['sram']))
    struct.pack_into('<I', c['low'], 0x67D18, 0x1FD00)
    cpu.mem_write(0x67D18, struct.pack('<I', 0x1FD00))
    for n, value in ((0, 0), (4, 25), (5, 0xF4F4), (6, 0xF41C), (7, 0xC8),
                     (13, 0x40006980), (14, virtual.FAILURE_CALLER)):
        cpu.reg_write(ids[n], value)
    c['ticks'][0] = model.next_deadline()
    model.advance()
    stop[0] = 0x0822B96E
    writes.clear()
    cpu.reg_write(armreg.UC_ARM_REG_CPSR, 0x33)
    cpu.emu_start(virtual.FAILURE_ENTRY | 1, 0, count=100)
    assert cpu.reg_read(ids[15]) == stop[0]
    assert (0x67D24, 4, 0x20) in writes and (0x67CC8, 1, 0xFD) in writes
    assert (cpu.reg_read(ids[0]), cpu.reg_read(ids[1]), cpu.reg_read(ids[2])) == (0x1FD00, 1, 0)
    assert c['irq'] == [True, False] and model.snapshot()['virtual_status_inputs'] == 1
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image
