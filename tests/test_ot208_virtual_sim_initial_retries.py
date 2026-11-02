"""Finite retry proposal: test fixtures are not native whole-phone acceptance.

The request, failure consumer, masked probe, shutdown and cleanup models are
real. Ordinary-memory changes below explicitly represent intervening native
task/logger work; the persistent logger has its own native-code regressions.
No test enables the active phone profile or supplies a real phone output.
"""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import virtual_sim_initial_retries as proposal
from ot208 import virtual_sim_no_atr as activation
from ot208 import virtual_sim_deactivation as shutdown
from ot208 import opaque_sim_status as opaque
from ot208 import opaque_sim_deactivation_probe as probe
from ot208 import sim_retry_configuration as passive_retry
from phoneemu.errors import Trap
from test_ot208_virtual_sim_no_atr import build_context, failure_context
from test_ot208_virtual_sim_deactivation import first, mask, second
from test_ot208_sim_shutdown_cleanup import finish


ACT_SP, OFF_SP, LOGGER_SP = 0x246D4, 0x246BC, 0x246E4


class SharedDiagnosticFixture:
    """One already-tested native logger boundary, retaining uncertainty."""
    def __init__(self):
        self.enabled, self.pending = False, False
        self.prepares, self.reads, self.stores, self.instructions = [], [], [], []
        self.unknown = {ACT_SP + 0x20, ACT_SP + 0x21, ACT_SP + 0x24, ACT_SP + 0x25}
        self.current = dict(epoch_id=0, issued=True, completed=True, frame_sp=LOGGER_SP,
            admitted_opaque_reads=2, known_configuration_reads=1, stack_writes_observed=32)
        self.records = [deepcopy(self.current)]

    @property
    def sequence_pending(self): return self.pending

    def configure_repeated_epochs(self, *, enabled=False):
        self.enabled = enabled

    def prepare_next_epoch(self, *, epoch_id, virtual_sim_snapshot):
        value = virtual_sim_snapshot()
        assert self.enabled and value['epoch_id'] == epoch_id
        assert value['virtual_events'] == value['virtual_status_inputs'] == 1
        self.prepares.append(epoch_id)
        self.current = dict(epoch_id=epoch_id, issued=False, completed=False,
            frame_sp=LOGGER_SP, admitted_opaque_reads=0, known_configuration_reads=0,
            stack_writes_observed=0)

    def check_functional_read(self, address, size):
        if any(address <= byte < address + size for byte in self.unknown):
            raise Trap('Fixture shared functional read of unknown logger byte')

    def read_override(self, address, width, *, pc, sp, r2=None):
        self.reads.append((address, width, pc))
        if (address, width, pc) != (proposal.BASE, 2, 0x0817F26E): return None
        self.pending, self.current['issued'] = True, True
        return 0

    def write_override(self, address, width, value, *, pc, sp=None):
        self.stores.append((address, width, value, pc))
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        self.stores.append((address, size, value, pc))

    def observe_instruction(self, pc, **regs):
        self.instructions.append(pc)
        self.pending = False
        self.current.update(completed=True, admitted_opaque_reads=2,
            known_configuration_reads=1, stack_writes_observed=32)
        self.records.append(deepcopy(self.current))

    def snapshot(self):
        return dict(current_epoch=deepcopy(self.current), unknown_bytes=sorted(self.unknown),
            completed_epochs=deepcopy(self.records))


def context(image):
    c = build_context(image)
    c['diagnostics'] = SharedDiagnosticFixture()
    c['first_shutdown'] = dict(enabled=True, phase='retired', retired_after_cleanup=True,
        native_result3_verified=True, virtual_events=1, virtual_status_inputs=1,
        irq_asserted=False)
    c['ledger'], c['status'], c['writes'], c['finishes'] = {}, {}, [], []
    for address, source, size in (*shutdown.EVENT_CLEAR_COPIES, shutdown.CLEANUP_TIMER_COPY):
        offset = address - 0x40000000
        c['sram'][offset:offset + size] = image[source - 0x08000000:source - 0x08000000 + size]

    def metadata_write(*, address, width, value, pc, epoch, guard_snapshot):
        assert width == 2 and guard_snapshot['epoch_id'] == epoch
        c['writes'].append((address, width, value, pc, epoch, deepcopy(guard_snapshot)))
        state = c['state']
        if address == proposal.BASE:
            state['control_knowledge']['accepted_writes'] += 1
            state['control_knowledge'].update(known_mask=0, known_value=None)
            state['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF)
            state['fifo']['count'] = None
        elif address == proposal.BASE + 0x10:
            state['irq_enable'] = value
            state['interrupt_mask'].update(value=value, last_write_pc=pc)
        else:
            assert address == proposal.BASE + 0x34 and value == 1 and pc == shutdown.CLEANUP_WRITE
            state['fifo'].update(flush_writes=state['fifo']['flush_writes'] + 1, last_write_pc=pc)

    args = dict(memory_read=c['args']['memory_read'], diagnostic_memory_read=c['args']['memory_read'],
        registers=lambda n: c['regs'][n], sim_snapshot=lambda: deepcopy(c['state']),
        retry_snapshot=lambda: deepcopy(c['ledger']), retry_status_snapshot=lambda: deepcopy(c['status']),
        first_shutdown_snapshot=lambda: deepcopy(c['first_shutdown']), diagnostics=c['diagnostics'],
        clock=lambda: c['ticks'][0], on_irq=c['irq'].append, on_write=metadata_write,
        on_epoch_complete=lambda **fields: c['finishes'].append(deepcopy(fields)))
    c['retry_args'] = args
    c['model'] = proposal.VirtualSIMInitialRetries(image, enabled=True, **args)
    prepare(c, 1)
    return c


def prepare(c, epoch):
    """Explicit known native setup fixture, without pretending to run it."""
    s = c['state']
    s.update(irq_enable=0x122)
    s['interrupt_mask'].update(value=0x122, last_write_pc=0x0817EE4A)
    s['control_knowledge'].update(known_mask=0, known_value=None, accepted_writes=3 * epoch)
    s['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF,
        clear_strobe_epoch=2 + epoch)
    s['configuration'].update(value=proposal.CONFIGURATIONS[epoch - 1], writes=3 + epoch)
    s['fifo'].update(count=None, flush_writes=proposal.FLUSHES_BEFORE_ACT[epoch - 1],
        last_write_pc=0x0817EE3E)
    s['retry_limits'].update(value=proposal.RETRY_VALUES[epoch - 1],
        reads=2 + 2 * epoch, writes=2 + 2 * epoch, last_write_pc=proposal.RETRY_WRITERS[epoch - 1])
    s['tide_configuration'].update(reads=1 + epoch, writes=1 + epoch)
    s['timeout_request']['pending_execution_unimplemented'] = True
    c['ledger'].update(enabled=True, firmware_sha256=proposal.UNLOCKED_SHA256,
        epoch_id=epoch, phase='status-strobe-recorded', frame_sp=ACT_SP,
        retry_writes=2 * epoch, configuration_writes=epoch,
        fifo_flush_writes=(1, 3, 4)[epoch - 1], tide_writes=epoch,
        irq_mask_writes=epoch, status_read_strobes=epoch)
    c['status'].update(enabled=True, firmware_sha256=proposal.UNLOCKED_SHA256,
        current_epoch=dict(epoch_id=epoch, issued=True, completed=True, sequence_pending=False,
            read_pc=0x0817EE4C, clobber_gate=0x0817EE50, frame_sp=ACT_SP,
            owner_clear_strobe_epoch=2 + epoch, admitted_reads=1, completed_discards=1,
            physical_status_known_mask=0))
    for offset, value in ((0xC, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D)):
        struct.pack_into('<I', c['low'], ACT_SP + offset, value)
    c['low'][0x67CB4] = proposal.SELECTORS[epoch - 1]
    c['low'][0x67CB3] = proposal.REQUESTED[epoch - 1]
    c['low'][0x67CFB] = proposal.ACK_FLAGS[epoch - 1]
    c['low'][0x67CC1] = c['low'][0x67CB1] = 0
    c['regs'][:] = [0, proposal.BASE, proposal.BASE + 0x20, proposal.ACK_FLAGS[epoch - 1], proposal.BASE,
        0x67B7C, 1, 0x67D2C, 0, 0, proposal.SIM_STACK,
        proposal.SIM_STACK + proposal.SIM_STACK_SIZE - 4, 0x40003D8D,
        ACT_SP, 0x0817EE47, proposal.READ_PC]


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    for module in (proposal, activation, shutdown, opaque, probe, passive_retry):
        monkeypatch.setattr(module, 'UNLOCKED_SHA256', digest)
    return context(image)


def issue(c, **changes):
    args = dict(address=proposal.BASE, width=2, pc=proposal.READ_PC, sp=ACT_SP,
        r2=proposal.BASE + 0x20)
    args.update(changes)
    return c['model'].read_override(**args)


def instruction(c, pc, r0, cpsr):
    c['regs'][15], c['regs'][0] = pc, r0
    c['model'].observe_instruction(pc, r0=r0, r1=c['regs'][1], r2=c['regs'][2],
        sp=ACT_SP, cpsr=cpsr)


def arm(c, *, order='board-first'):
    assert issue(c) == 0
    instruction(c, proposal.OR_PC, 0, 0x80000033)
    instruction(c, proposal.WRITE_PC, 1, 0x33)
    args = dict(address=proposal.BASE, width=2, value=1, pc=proposal.WRITE_PC, sp=ACT_SP)
    def board(): assert c['model'].write_override(**args)
    def global_store(): c['model'].observe_guest_write(proposal.BASE, 2, 1, pc=proposal.WRITE_PC)
    if order == 'board-first': board(); global_store()
    else: global_store(); board()
    assert c['writes'][-1:] == [] or c['writes'][-1][3] != proposal.WRITE_PC
    instruction(c, proposal.POST_PC, 1, 0x33)


def consumed(c):
    m = c['model']
    arm(c)
    c['ticks'][0] = m.next_deadline()
    m.advance()
    sp = failure_context(c)
    assert m.read_override(proposal.STATUS, 2, pc=proposal.STATUS_PC, sp=sp) == 0x20


def diagnostic_done(c):
    m = c['model']
    assert m.read_override(proposal.BASE, 2, pc=0x0817F26E, sp=LOGGER_SP) == 0
    m.observe_instruction(0x0817F270, r0=0, r1=0, r2=0, cpsr=0x33, sp=LOGGER_SP)


def off_frame(c, *, probe_pc=False):
    for offset, value in ((0x14, 0x67CAC), (0x18, 0x67CBC), (0x1C, 0x67D1C),
        (0x20, 0x67D2C), (0x24, 0x0817F343), (0x48, 0), (0x4C, 0x67CDC),
        (0x50, 0x67CFC), (0x64, 0x080F6EE1), (0x94, 0x080F6B1D)):
        struct.pack_into('<I', c['low'], OFF_SP + offset, value)
    c['low'][0x67CC8] = 0xFD
    struct.pack_into('<I', c['low'], 0x67D24, 0x20)
    c['regs'][:] = [0 if probe_pc else 0x80000000, 0, 1, 0, 0x67CAC,
        0x67CBC, proposal.BASE, 0x67D2C, 0, 0, proposal.SIM_STACK,
        proposal.SIM_STACK + proposal.SIM_STACK_SIZE - 4, 0x0819CB65,
        OFF_SP, 0x0817F343, 0x0817EE8A if probe_pc else shutdown.FIRST_READ]


def masked_failure_probe(c):
    off_frame(c, probe_pc=True)
    m = c['model']
    assert m.read_override(proposal.BASE, 2, pc=0x0817EE8A, sp=OFF_SP) == 1
    for pc, r0, cpsr in ((0x0817EE8C, 1, 0x33), (0x0817EE8E, 0x80000000, 0x80000033)):
        c['regs'][15], c['regs'][0] = pc, r0
        m.observe_instruction(pc, r0=r0, r1=c['regs'][1], r2=c['regs'][2],
            sp=OFF_SP, cpsr=cpsr)
    c['regs'][15] = shutdown.FIRST_READ


def complete(c):
    consumed(c)
    diagnostic_done(c)
    masked_failure_probe(c)
    first(c)
    mask(c)
    second(c)
    m = c['model']
    c['ticks'][0] = m.next_deadline()
    m.advance()
    sp = failure_context(c)
    assert m.read_override(proposal.STATUS, 2, pc=proposal.STATUS_PC, sp=sp) == 0x40
    c['low'][0x67CC8] = 3
    struct.pack_into('<I', c['low'], 0x67D24, 0x40)
    struct.pack_into('<I', c['low'], OFF_SP, 0xFFFFFFFF)
    c['regs'][:] = [1, proposal.BASE + 0x20, 0x503, 0x80200000, 0x67B7C,
        0x67D1C, 0x67D2C, 0, 0, 0, proposal.SIM_STACK,
        proposal.SIM_STACK + proposal.SIM_STACK_SIZE - 4, 0x0819CB65,
        OFF_SP, shutdown.CLEANUP_TIMER_RETURN, shutdown.CLEANUP_WRITE]
    assert m.write_override(proposal.BASE + 0x34, 2, 1, pc=shutdown.CLEANUP_WRITE, sp=OFF_SP)
    finish(c)


def test_default_off_is_fully_inert_even_with_hostile_callbacks(c):
    def unexpected(*args, **kwargs): raise AssertionError('disabled proposal touched runtime')
    args = dict(c['retry_args'])
    for key in args:
        if callable(args[key]): args[key] = unexpected
    args['diagnostics'] = object()
    args['on_write'] = args['on_epoch_complete'] = None
    m = proposal.VirtualSIMInitialRetries(c['image'], **args)
    assert m.read_override(proposal.BASE, 2, pc=proposal.READ_PC, sp=ACT_SP) is None
    assert not m.write_override(proposal.BASE, 2, 1, pc=proposal.WRITE_PC)
    m.observe_guest_write(0, 4, 0, pc=0)
    m.observe_instruction(0)
    m.advance()
    assert m.next_deadline() is None and not m.irq_asserted
    with pytest.raises(AttributeError): m.enabled = True


@pytest.mark.parametrize('first', [dict(), dict(retired_after_cleanup=False), None])
def test_reset_installed_proposal_delegates_initial_request_and_first_shutdown(c, first):
    c['first_shutdown'] = first
    c['ledger'].clear()
    for pc in (proposal.READ_PC, 0x0817EE8A, shutdown.FIRST_READ, proposal.STATUS_PC):
        assert c['model'].read_override(proposal.BASE, 2, pc=pc, sp=ACT_SP) is None
    assert c['model'].snapshot()['epoch_id'] == 0
    assert c['writes'] == c['irq'] == c['diagnostics'].prepares == []


@pytest.mark.parametrize('order', ['board-first', 'global-first'])
def test_second_activation_requires_both_observers_and_starts_only_at_actual_gate(c, order):
    before = bytes(c['low']), bytes(c['sram']), bytes(c['image'])
    arm(c, order=order)
    assert c['model'].snapshot()['phase'] == 'no-atr-wait'
    assert c['state']['control_knowledge']['accepted_writes'] == 4
    assert c['model'].next_deadline() == 100 + 1866667
    assert c['irq'] == []
    assert before == (bytes(c['low']), bytes(c['sram']), bytes(c['image']))
    assert c['writes'][0][3:5] == (proposal.WRITE_PC, 1)
    assert c['writes'][0][5]['native_pc'] == proposal.POST_PC


@pytest.mark.parametrize('failure', ['width', 'caller', 'selector', 'requested', 'warm', 'code',
    'stale_strobe', 'old_status_epoch', 'counter_reset', 'ledger_reset', 'first_incomplete',
    'tainted_caller', 'tide', 'retry_read_count', 'baud', 'waiting', 'timeout', 'rx_input'])
def test_unproved_second_request_never_starts_or_emits_any_event(c, failure):
    changes = {}
    if failure == 'width': changes['width'] = 4
    elif failure == 'caller': struct.pack_into('<I', c['low'], ACT_SP + 0x4C, 0x080F6EF9)
    elif failure == 'selector': c['low'][0x67CB4] = 4
    elif failure == 'requested': c['low'][0x67CB3] = 2
    elif failure == 'warm': c['low'][0x67CC1] = 1
    elif failure == 'code': c['image'][proposal.READ_PC - 0x08000000] ^= 1
    elif failure == 'stale_strobe': c['ledger']['status_read_strobes'] = 0
    elif failure == 'old_status_epoch': c['status']['current_epoch']['epoch_id'] = 0
    elif failure == 'counter_reset': c['state']['control_knowledge']['accepted_writes'] = 0
    elif failure == 'ledger_reset': c['ledger']['fifo_flush_writes'] = 0
    elif failure == 'first_incomplete': c['first_shutdown']['native_result3_verified'] = False
    elif failure == 'tainted_caller': c['diagnostics'].unknown.add(ACT_SP + 0x4C)
    elif failure == 'tide': c['state']['tide_configuration']['value'] = 2
    elif failure == 'retry_read_count': c['state']['retry_limits']['reads'] = 2
    elif failure == 'baud': c['state']['baud_rate']['value'] = 0
    elif failure == 'waiting': c['state']['waiting_time']['value'] = 0
    elif failure == 'timeout': c['state']['timeout_request']['last_requested_enable'] = True
    else: c['state']['status_eligibility']['accepted_rx_producer_inputs'] = 1
    with pytest.raises(Trap): issue(c, **changes)
    assert c['writes'] == c['irq'] == c['diagnostics'].prepares == []
    assert c['model'].next_deadline() is None


@pytest.mark.parametrize('missing', ['board', 'global'])
def test_missing_native_store_observer_cannot_reuse_request_proof(c, missing):
    assert issue(c) == 0
    instruction(c, proposal.OR_PC, 0, 0x80000033)
    instruction(c, proposal.WRITE_PC, 1, 0x33)
    if missing != 'board':
        assert c['model'].write_override(proposal.BASE, 2, 1, pc=proposal.WRITE_PC, sp=ACT_SP)
    if missing != 'global': c['model'].observe_guest_write(proposal.BASE, 2, 1, pc=proposal.WRITE_PC)
    with pytest.raises(Trap, match='both real'): instruction(c, proposal.POST_PC, 1, 0x33)
    assert c['model'].next_deadline() is None and c['writes'] == c['irq'] == []


def test_no_atr_deadline_routes_one_real_consumer_and_prepares_same_diagnostic_owner(c):
    m = c['model']
    arm(c)
    deadline = m.next_deadline()
    sp = failure_context(c)
    c['ticks'][0] = deadline - 1
    m.advance()
    assert not m.irq_asserted and c['diagnostics'].prepares == []
    with pytest.raises(Trap): m.read_override(proposal.STATUS, 2, pc=proposal.STATUS_PC, sp=sp)
    c['ticks'][0] = deadline
    m.advance(); m.advance()
    assert c['irq'] == [True]
    assert m.read_override(proposal.STATUS, 2, pc=proposal.STATUS_PC, sp=sp) == 0x20
    assert c['irq'] == [True, False] and c['diagnostics'].prepares == [1]
    assert m.snapshot()['phase'] == 'diagnostics'
    assert c['diagnostics'].unknown == {ACT_SP + 0x20, ACT_SP + 0x21, ACT_SP + 0x24, ACT_SP + 0x25}


def test_shared_logger_callbacks_are_forwarded_through_parent_until_its_gate(c):
    consumed(c)
    m = c['model']
    assert m.read_override(proposal.BASE, 2, pc=0x0817F26E, sp=LOGGER_SP) == 0
    assert m.sequence_pending
    m.observe_guest_write(LOGGER_SP + 0x10, 4, 0, pc=0x0817F270)
    assert m.write_override(proposal.BASE + 0x34, 2, 1, pc=0x0817F278, sp=LOGGER_SP)
    assert len(c['diagnostics'].stores) == 2
    m.observe_instruction(0x0817F29C, r0=0, r1=0, r2=0, cpsr=0x33, sp=LOGGER_SP)
    assert not m.sequence_pending and m.snapshot()['phase'] == 'failure-probe'


def test_one_retry_failure_shutdown_and_native_result_gate_preserve_history(c):
    before_first = deepcopy(c['first_shutdown'])
    complete(c)
    state = c['model'].snapshot()
    assert state['phase'] == 'await-request' and len(state['completed_epochs']) == 1
    record = state['completed_epochs'][0]
    assert record['activation']['retired_for_deactivation']
    assert record['activation']['virtual_events'] == record['activation']['virtual_status_inputs'] == 1
    assert record['deactivation']['retired_after_cleanup']
    assert record['deactivation']['cleanup_ram_stores_observed'] == 2
    assert record['deactivation']['virtual_events'] == record['deactivation']['virtual_status_inputs'] == 1
    assert c['state']['control_knowledge']['accepted_writes'] == 6
    assert c['state']['fifo']['flush_writes'] == 5
    assert c['irq'] == [True, False, True, False]
    assert c['first_shutdown'] == before_first and len(c['finishes']) == 1
    assert [write[5]['stage'] for write in c['writes']] == ['activation', 'clock-on', 'irq-mask', 'off', 'cleanup']
    assert c['writes'][-1][5]['cleanup_native_result3_present']
    state['completed_epochs'][0]['activation']['virtual_events'] = 9
    assert c['model'].snapshot()['completed_epochs'][0]['activation']['virtual_events'] == 1


def test_exactly_three_new_pairs_keep_absolute_counters_and_disallow_fourth(c):
    first_record = None
    for epoch in (1, 2, 3):
        if epoch > 1: prepare(c, epoch)
        complete(c)
        state = c['model'].snapshot()
        if first_record is None: first_record = deepcopy(state['completed_epochs'][0])
        assert state['completed_epochs'][0] == first_record
        assert c['state']['control_knowledge']['accepted_writes'] == 3 * (epoch + 1)
        assert c['state']['fifo']['flush_writes'] == (5, 8, 10)[epoch - 1]
    assert state['phase'] == 'finished' and len(c['finishes']) == 3
    assert c['irq'] == [True, False, True, False] * 3
    assert c['diagnostics'].prepares == [1, 2, 3]
    assert [r['selector'] for r in state['completed_epochs']] == [2, 2, 4]
    assert [r['configuration'] for r in state['completed_epochs']] == [0x43, 0x40, 0]
    assert c['model'].next_deadline() is None
    assert issue(c) is None  # Strict next owner diagnoses it; this proposal adds no fourth ACT.
    assert len(c['writes']) == 15


@pytest.mark.parametrize('kind', ['new-worker', 'final'])
def test_native_retained_zero_probe_uses_only_actual_off_history_without_another_completion(c, kind):
    count = 1 if kind == 'new-worker' else 3
    for epoch in range(1, count + 1):
        if epoch > 1: prepare(c, epoch)
        complete(c)
    m = c['model']
    caller = 0x0817F1E7 if kind == 'new-worker' else 0x080F6DD9
    struct.pack_into('<I', c['low'], OFF_SP + 0x24, caller)
    c['regs'][6], c['regs'][13], c['regs'][14], c['regs'][15] = proposal.BASE, OFF_SP, caller, 0x0817EE8A
    before = deepcopy(c['state']), list(c['irq']), len(c['writes']), bytes(c['low'])
    assert m.read_override(proposal.BASE, 2, pc=0x0817EE8A, sp=OFF_SP) == 0
    for pc, cpsr in ((0x0817EE8C, 0xA0000033), (0x0817EE8E, 0x40000033)):
        c['regs'][0], c['regs'][15] = 0, pc
        m.observe_instruction(pc, r0=0, r1=c['regs'][1], r2=c['regs'][2], cpsr=cpsr, sp=OFF_SP)
    assert not m.sequence_pending
    assert m.snapshot()['zero_probes'][-1]['kind'] == kind
    assert m.snapshot()['zero_probes'][-1]['physical_full_control_known_mask'] == 0
    assert before == (c['state'], c['irq'], len(c['writes']), bytes(c['low']))
    with pytest.raises(Trap): m.read_override(proposal.BASE, 2, pc=0x0817EE8A, sp=OFF_SP)


@pytest.mark.parametrize('failure', ['old_diagnostic', 'old_probe', 'old_activation', 'activation_unconsumed',
    'reset_counter', 'tainted_caller'])
def test_shutdown_needs_current_epoch_failure_logger_probe_and_absolute_owner(c, failure):
    consumed(c)
    diagnostic_done(c)
    masked_failure_probe(c)
    m = c['model']
    before = list(c['irq']), len(c['writes'])
    if failure == 'old_diagnostic': c['diagnostics'].current['epoch_id'] = 0
    elif failure == 'old_probe': m._probe._epoch_id = 0
    elif failure == 'old_activation': m._activation._epoch_id = 0
    elif failure == 'activation_unconsumed': m._activation._consumed = False
    elif failure == 'reset_counter': c['state']['control_knowledge']['accepted_writes'] = 1
    else: c['diagnostics'].unknown.add(OFF_SP + 0x64)
    with pytest.raises(Trap): first(c)
    assert before == (c['irq'], len(c['writes']))
    assert not m._activation.snapshot()['retired_for_deactivation']


def test_epoch_retirement_callback_cannot_reset_cumulative_hardware_history(c):
    def destructive_finish(**fields): c['state']['control_knowledge']['accepted_writes'] = 0
    c['model']._finish_callback = destructive_finish
    with pytest.raises(Trap, match='retirement reset'): complete(c)
    assert c['model'].snapshot()['completed_epochs'] == []


@pytest.mark.parametrize('failure', ['ack_flag', 'old_configuration', 'old_limits', 'old_writer', 'old_r3'])
def test_second_outer_worker_cannot_reuse_disproved_ack_enabled_hypothesis(c, failure):
    complete(c)
    prepare(c, 2)
    if failure == 'ack_flag': c['low'][0x67CFB] = 1
    elif failure == 'old_configuration': c['state']['configuration']['value'] = 0x43
    elif failure == 'old_limits': c['state']['retry_limits']['value'] = 0x101
    elif failure == 'old_writer': c['state']['retry_limits']['last_write_pc'] = 0x0817EE26
    else: c['regs'][3] = 1
    before = list(c['irq']), len(c['writes'])
    with pytest.raises(Trap): issue(c)
    assert before == (c['irq'], len(c['writes']))
    assert c['model'].next_deadline() is None


def test_controller_metadata_callbacks_agree_with_real_passive_owner_and_finite_ledger(c):
    from test_ot208_sim_retry_configuration import build, sequence, strobe, next_parameters
    prior = build(bytes(c['image']))
    owner = prior['owner']
    ledger = owner._post_cleanup_retry
    ledger._read, ledger._regs = c['args']['memory_read'], lambda n: c['regs'][n]
    c['owner'] = owner
    c['low'][0x67CB2] = 1
    struct.pack_into('<I', c['low'], ACT_SP + 0x30, 1)
    sequence(c); strobe(c)
    owner.configure_repeated_retry_epochs(enabled=True)
    m = c['model']
    m._sim, m._retry = owner.snapshot, owner.retry_configuration_snapshot
    m._first = lambda: deepcopy(prior['cleanup'])
    m._write_callback = owner.record_external_retry_epoch_write
    m._finish_callback = owner.finish_retry_epoch
    for epoch in (1, 2, 3):
        prepare(c, epoch)
        struct.pack_into('<I', c['low'], ACT_SP + 0x30, 1)
        if epoch > 1:
            next_parameters(c, epoch); strobe(c)
            prepare(c, epoch)
        complete(c)
        assert owner.snapshot()['control_knowledge']['accepted_writes'] == 3 * (epoch + 1)
        assert owner.snapshot()['fifo']['flush_writes'] == (5, 8, 10)[epoch - 1]
        assert owner.snapshot()['fifo']['count'] is None
        assert owner.retry_configuration_snapshot()['phase'] == 'epoch-retired'
        assert len(owner.retry_configuration_snapshot()['completed_epochs']) == epoch
        assert len(m.snapshot()['completed_epochs']) == epoch


@pytest.mark.parametrize('epoch', [1, 2, 3])
def test_real_unlocked_retry_activation_fragment_runs_without_firmware_or_ram_patch(epoch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as reg
    image = load_unlocked(path)[0].data
    c, cpu = context(image), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    m = c['model']
    for previous in range(1, epoch):
        if previous > 1: prepare(c, previous)
        complete(c)
    prepare(c, epoch)
    cpu.mem_map(0, 0x100000); cpu.mem_write(0, bytes(c['low']))
    cpu.mem_map(0x40000000, 0xA000); cpu.mem_write(0x40000000, bytes(c['sram']))
    cpu.mem_map(0x08000000, len(image)); cpu.mem_write(0x08000000, image)
    cpu.mem_map(proposal.BASE, 0x1000)
    ids = [getattr(reg, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [reg.UC_ARM_REG_SP, reg.UC_ARM_REG_LR, reg.UC_ARM_REG_PC]
    for n, value in enumerate(c['regs']): cpu.reg_write(ids[n], value)
    m._regs = lambda n: cpu.reg_read(ids[n])
    m._memory = m._diagnostic_read = lambda address, size: bytes(cpu.mem_read(address, size))
    seen, stores = [], []
    def read(uc, access, address, size, value, user):
        result = m.read_override(address, size, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
        assert result == 0
        cpu.mem_write(address, result.to_bytes(size, 'little'))
    def write(uc, access, address, size, value, user):
        pc = cpu.reg_read(ids[15])
        stores.append((pc, address, size, value))
        assert m.write_override(address, size, value, pc=pc, sp=cpu.reg_read(ids[13]))
        m.observe_guest_write(address, size, value, pc=pc)
    def code(uc, pc, size, user):
        seen.append(pc)
        if m.sequence_pending:
            m.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(reg.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if pc == proposal.POST_PC: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=proposal.BASE, end=proposal.BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    before = bytes(c['low']), bytes(c['sram'])
    cpu.reg_write(reg.UC_ARM_REG_CPSR, 0x80000033)
    cpu.emu_start(proposal.READ_PC | 1, 0, count=10)
    assert seen == [proposal.READ_PC, proposal.OR_PC, proposal.WRITE_PC, proposal.POST_PC]
    assert stores == [(proposal.WRITE_PC, proposal.BASE, 2, 1)]
    assert m.snapshot()['phase'] == 'no-atr-wait' and m.next_deadline() == c['ticks'][0] + 1866667
    assert before == (bytes(cpu.mem_read(0, len(c['low']))), bytes(cpu.mem_read(0x40000000, len(c['sram']))))
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
    assert cpu.reg_read(ids[3]) == (1 if epoch == 1 else 0)
    assert c['irq'] == [True, False, True, False] * (epoch - 1)
    # No new completion or later phone execution occurs in this fragment.


@pytest.mark.parametrize('bad', ['enabled', 'ratio', 'metadata', 'diagnostics', 'image'])
def test_constructor_rejects_implicit_or_missing_authority(c, bad):
    kwargs = dict(c['retry_args'], enabled=True)
    image = c['image']
    if bad == 'enabled': kwargs['enabled'] = 1
    elif bad == 'ratio': kwargs['instructions_per_qbit'] = True
    elif bad == 'metadata': kwargs['on_write'] = None
    elif bad == 'diagnostics': kwargs['diagnostics'] = object()
    else: image = b'\0' * 0x400000
    with pytest.raises(ValueError): proposal.VirtualSIMInitialRetries(image, **kwargs)
