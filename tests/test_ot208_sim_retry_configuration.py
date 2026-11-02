"""Passive first retry parameters, after an explicit completed-cleanup fixture."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import sim_retry_configuration as retry
from ot208 import virtual_sim_no_atr as cold
from ot208.sim_startup import BASE, RETRY_LIMITS, CONFIGURATION, FIFO_COUNT, FIFO_TIDE, IRQ_ENABLE
from phoneemu.errors import Trap
from test_ot208_sim_control_handoff import ready
from test_ot208_virtual_sim_no_atr import build_context, SP


def build(image, *, enabled=True, pre_read=True):
    c, owner = build_context(image), ready()
    owner.record_external_control_write(pc=0x0817EE66, value=1)
    for address, value, pc in ((BASE, 1, 0x0817EE98), (IRQ_ENABLE, 0x40, 0x0817EEB2),
                              (BASE, 0, 0x0817EEBA), (FIFO_COUNT, 1, 0x0817EEFC)):
        owner.record_external_deactivation_write(address=address, width=2, value=value, pc=pc)
    if pre_read:
        assert owner.read_override(RETRY_LIMITS, 2) == 0x101  # Actual first stop follows this read.
    c['low'][0x67CB2:0x67CB5] = b'\1\4\2'
    c['low'][0x67CC1] = 0
    c['low'][0x67CFB] = 1
    struct.pack_into('<I', c['low'], SP + 0x30, 1)
    c['regs'][:] = [RETRY_LIMITS, 0x43, 0x700, 0x101, 0x67CAC, 0x67B7C, 1, 0x67D2C,
                   0, 0, retry.SIM_STACK, retry.SIM_STACK + retry.SIM_STACK_SIZE - 4,
                   0x40003D8D, SP, 0x0817F239, 0x0817EE1C]
    cleanup = dict(enabled=True, firmware_sha256=retry.UNLOCKED_SHA256, phase='retired',
        sequence_pending=False, frame_sp=SP - 0x18, activation_frame_sp=SP,
        control_read_inputs=2, virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
        cleanup_flush_writes=1, cleanup_gate=0x0817EF12, cleanup_ram_stores_observed=2,
        cleanup_origin_global_observed=True, native_result3_verified=True, retired_after_cleanup=True)
    regread = [lambda n: c['regs'][n]]
    owner.configure_post_cleanup_retry(image, memory_read=c['args']['memory_read'],
        registers=lambda n: regread[0](n), shutdown_snapshot=lambda: deepcopy(cleanup), enabled=enabled)
    c.update(owner=owner, cleanup=cleanup, regread=regread)
    return c


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(retry, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    monkeypatch.setattr(cold, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build(image)


def write(c, address, value, pc):
    c['regs'][15] = pc
    assert c['owner'].write_override(address, 2, value, pc=pc)


def sequence(c):
    ledger = c['owner'].retry_configuration_snapshot()
    next_index = ledger['epoch_id'] if ledger['phase'] in ('epoch-retired', 'new-worker-flushed') else 0
    config = retry.CONFIGURATIONS[next_index]
    first, second = retry.FIRST_LIMIT_VALUES[next_index], retry.LIMIT_VALUES[next_index]
    first_pc, second_pc = retry.FIRST_LIMIT_PCS[next_index], retry.SECOND_LIMIT_PCS[next_index]
    c['regs'][0:4] = [RETRY_LIMITS, config, 0x700, first]
    c['regs'][4] = 0x67CAC
    c['regs'][5:8] = [0x67B7C, 1, 0x67D2C]
    c['regs'][13:15] = [SP, 0x0817F239]
    write(c, RETRY_LIMITS, first, first_pc)
    c['regs'][15] = 0x0817EE1E if next_index == 0 else 0x0817EE32
    assert c['owner'].read_override(RETRY_LIMITS, 2) == first
    c['regs'][2:4] = [second, 1] if next_index == 0 else [0x700, second]
    write(c, RETRY_LIMITS, second, second_pc)
    c['regs'][4] = BASE
    write(c, CONFIGURATION, config, 0x0817EE3C)
    write(c, FIFO_COUNT, 1, 0x0817EE3E)
    c['regs'][0:3] = [2, 1, RETRY_LIMITS]
    c['regs'][14:16] = [0x0817EE47, 0x081A9B8A]
    assert c['owner'].read_override(FIFO_TIDE, 2) == 1
    c['regs'][0:2] = [1, 0]
    write(c, FIFO_TIDE, 1, 0x081A9B94)
    c['regs'][0] = 0x122
    write(c, IRQ_ENABLE, 0x122, 0x0817EE4A)


def test_one_passive_sequence_preserves_all_prior_requests_and_cumulative_producers(c):
    before = c['owner'].snapshot()
    sequence(c)
    after = c['owner'].snapshot()
    expected = deepcopy(before)
    expected['retry_limits'].update(reads=4, writes=4, last_write_pc=0x0817EE26)
    expected['configuration'].update(value=0x43, writes=4)
    expected['fifo'].update(flush_writes=4, last_write_pc=0x0817EE3E)
    expected['tide_configuration'].update(reads=2, writes=2)
    expected['irq_enable'] = 0x122
    expected['interrupt_mask'].update(value=0x122, last_write_pc=0x0817EE4A)
    assert after == expected
    ledger = c['owner'].retry_configuration_snapshot()
    assert ledger['phase'] == 'irq-mask-retained' and ledger['frame_sp'] == SP
    assert ledger['epoch_id'] == 1
    assert [ledger[k] for k in ('retry_writes', 'configuration_writes', 'fifo_flush_writes',
                              'tide_writes', 'irq_mask_writes', 'status_read_strobes')] == [2, 1, 1, 1, 1, 0]
    assert after['control_knowledge']['accepted_writes'] == 3
    assert after['status_eligibility']['known_mask'] == 0 and after['fifo']['count'] is None


def test_new_written_configuration_readback_is_the_actual_pin_request_not_a_voltage_result(c):
    sequence(c)
    assert c['owner'].read_override(CONFIGURATION, 2) == 0x43
    assert c['owner'].snapshot()['configuration']['reads'] == 3
    assert c['owner'].snapshot()['handshake_configuration']['value'] == 3  # Historical first request.


def test_default_off_and_original_stage_never_consult_or_accept_foreign_configuration(c):
    image = bytes(c['image'])
    disabled = build(image, enabled=False)
    with pytest.raises(Trap): write(disabled, RETRY_LIMITS, 0x101, 0x0817EE1C)
    assert disabled['owner'].retry_configuration_snapshot()['phase'] == 'initial'
    c['cleanup']['retired_after_cleanup'] = False
    with pytest.raises(Trap): write(c, RETRY_LIMITS, 0x101, 0x0817EE1C)
    assert c['owner'].snapshot()['retry_limits']['writes'] == 2


@pytest.mark.parametrize('failure', ['width', 'value', 'pc', 'selector', 'warm', 'counter', 'frame', 'ack_flag',
                                    'task', 'code', 'producer', 'read_token', 'extra_read', 'cleanup'])
def test_first_rewrite_rejects_unproved_state_without_changing_the_owner(c, failure):
    address, width, value, pc = RETRY_LIMITS, 2, 0x101, 0x0817EE1C
    if failure == 'width': width = 4
    elif failure == 'value': value = 0x301
    elif failure == 'pc': pc += 2; c['regs'][15] = pc
    elif failure == 'selector': c['low'][0x67CB4] = 4
    elif failure == 'warm': c['low'][0x67CC1] = 1
    elif failure == 'ack_flag': c['low'][0x67CFB] = 0
    elif failure == 'counter': struct.pack_into('<I', c['low'], SP + 0x30, 2)
    elif failure == 'frame': c['low'][SP + 0x0C] ^= 2
    elif failure == 'task': c['low'][0x24860 + 0x0C] ^= 2
    elif failure == 'code': c['image'][0x17EDE0] ^= 2
    elif failure == 'producer': c['owner'].accepted_controller_writes += 1
    elif failure == 'read_token': c['owner']._retry_read_value = None
    elif failure == 'extra_read': c['owner'].read_override(RETRY_LIMITS, 2)
    else: c['cleanup']['native_result3_verified'] = False
    before = c['owner'].snapshot()
    with pytest.raises(Trap): c['owner'].write_override(address, width, value, pc=pc)
    assert c['owner'].snapshot() == before


def test_missing_second_read_out_of_order_configuration_and_changed_cleanup_stay_diagnostic(c):
    write(c, RETRY_LIMITS, 0x101, 0x0817EE1C)
    before = c['owner'].snapshot()
    c['regs'][2:4] = [0x101, 1]
    with pytest.raises(Trap): write(c, RETRY_LIMITS, 0x101, 0x0817EE26)
    assert c['owner'].snapshot() == before
    with pytest.raises(Trap): write(c, CONFIGURATION, 0x43, 0x0817EE3C)
    assert c['owner'].snapshot() == before


def test_exact_new_strobe_changes_only_epoch_and_separate_ledger_after_real_gate(c):
    sequence(c)
    before, ledger = c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()
    with pytest.raises(Trap): c['owner'].record_retry_status_read_strobe()
    assert c['owner'].snapshot() == before
    c['regs'][0], c['regs'][15] = 0x67B7C, 0x0817EE50
    c['owner'].record_retry_status_read_strobe()
    expected = deepcopy(before); expected['status_eligibility']['clear_strobe_epoch'] = 3
    assert c['owner'].snapshot() == expected
    updated = deepcopy(ledger); updated.update(phase='status-strobe-recorded', status_read_strobes=1)
    assert c['owner'].retry_configuration_snapshot() == updated
    with pytest.raises(Trap): c['owner'].record_retry_status_read_strobe()


def test_unknown_status_cont_receive_data_and_later_requests_stay_diagnostic(c):
    sequence(c)
    for address in (BASE, BASE + 0x14, BASE + 0x30, FIFO_COUNT):
        with pytest.raises(Trap): c['owner'].read_override(address, 2)
    with pytest.raises(Trap): write(c, BASE, 1, 0x0817EE66)
    with pytest.raises(Trap): write(c, IRQ_ENABLE, 0x122, 0x0817EE4A)


def test_snapshot_is_passive_and_selection_does_not_poll_a_changing_cleanup(c):
    ledger = c['owner'].retry_configuration_snapshot()
    assert ledger['epoch_id'] is None
    c['cleanup']['phase'] = 'consumed'
    assert c['owner'].retry_configuration_snapshot() == ledger
    with pytest.raises(ValueError):
        c['owner'].configure_post_cleanup_retry(c['image'], memory_read=c['args']['memory_read'],
            registers=lambda n: c['regs'][n], shutdown_snapshot=lambda: c['cleanup'], enabled=True)


def strobe(c):
    c['regs'][0], c['regs'][15] = 0x67B7C, 0x0817EE50
    c['owner'].record_retry_status_read_strobe()


def foreign_write(c, epoch, pc, **changes):
    stages = {0x0817EE66: (BASE, 1, 'activation', 0x0817EE68),
              0x0817EE98: (BASE, 1, 'clock-on', 0x0817EE9A),
              0x0817EEB2: (IRQ_ENABLE, 0x40, 'irq-mask', 0x0817EEB2),
              0x0817EEBA: (BASE, 0, 'off', 0x0817EEBC),
              0x0817EEFC: (FIFO_COUNT, 1, 'cleanup', 0x0817EEFC)}
    address, value, stage, native_pc = stages[pc]
    c['regs'][13], c['regs'][15] = SP - (0 if stage == 'activation' else 0x18), native_pc
    proof = dict(enabled=True, firmware_sha256=retry.UNLOCKED_SHA256,
        epoch_id=epoch, stage=stage, native_pc=native_pc, post_pc=native_pc,
        value=value, frame_sp=c['regs'][13], activation_frame_sp=SP,
        board_store_validated=True, global_store_observed=True,
        virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
        cleanup_native_result3_present=True)
    proof.update(changes)
    c['owner'].record_external_retry_epoch_write(address=address, width=2, value=value,
        pc=pc, epoch=epoch, guard_snapshot=proof)


def finish(c, epoch, **changes):
    c['regs'][13], c['regs'][15] = SP - 0x18, 0x0817EF12
    proof = dict(enabled=True, firmware_sha256=retry.UNLOCKED_SHA256,
        epoch_id=epoch, stage='cleanup-retired', native_pc=0x0817EF12,
        phase='retired', sequence_pending=False, frame_sp=SP - 0x18, activation_frame_sp=SP,
        control_read_inputs=2, virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
        cleanup_flush_writes=1, cleanup_ram_stores_observed=2, cleanup_gate=0x0817EF12,
        native_result3_verified=True, retired_after_cleanup=True,
        selector=retry.SELECTOR_BYTES[epoch - 1][2], configuration=retry.CONFIGURATIONS[epoch - 1],
        activation=dict(epoch_id=epoch, virtual_events=1, virtual_status_inputs=1,
            retired_for_deactivation=True, irq_asserted=False),
        deactivation=dict(epoch_id=epoch, phase='retired', native_result3_verified=True,
            retired_after_cleanup=True),
        diagnostic=dict(epoch_id=epoch, issued=True, completed=True, admitted_opaque_reads=2,
            known_configuration_reads=1, stack_writes_observed=32))
    proof.update(changes)
    c['owner'].finish_retry_epoch(epoch=epoch, guard_snapshot=proof)


def completed_external_epoch(c, epoch):
    for pc in (0x0817EE66, 0x0817EE98, 0x0817EEB2, 0x0817EEBA):
        foreign_write(c, epoch, pc)
    c['low'][0x67CC8] = 3
    struct.pack_into('<I', c['low'], 0x67D24, 0x40)
    foreign_write(c, epoch, 0x0817EEFC)
    finish(c, epoch)


def next_parameters(c, epoch, *, execute=True, read_first=True):
    if epoch == 2:
        c['regs'][0:2], c['regs'][7] = [1, RETRY_LIMITS], 2
        c['regs'][13:16] = [SP + 0x10, 0x080F6EE1, 0x0817F1D2]
        write(c, FIFO_COUNT, 1, 0x0817F1D2)
    c['low'][0x67CB2:0x67CB5] = retry.SELECTOR_BYTES[epoch - 1]
    c['low'][0x67CFB] = retry.ACK_FLAGS[epoch - 1]
    if read_first:
        c['regs'][5:8] = [0x67B7C, 1, 0x67D2C]
        c['regs'][13:16] = [SP, 0x0817F239, 0x0817EE2A]
        assert c['owner'].read_override(RETRY_LIMITS, 2) == (0x101 if epoch == 2 else 0)
    if execute:
        sequence(c)


def test_default_off_does_not_observe_repeated_commands_or_replay_first_accounting(c):
    sequence(c); strobe(c)
    original = c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()
    with pytest.raises(Trap): foreign_write(c, 1, 0x0817EE66)
    assert (c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()) == original
    with pytest.raises(ValueError): c['owner'].configure_repeated_retry_epochs(enabled=1)


def test_finite_epochs_keep_absolute_counters_and_immutable_native_cleanup_history(c):
    sequence(c); strobe(c)
    baseline = c['owner'].snapshot()
    c['owner'].configure_repeated_retry_epochs(enabled=True)
    previous_records = []
    for epoch in (1, 2, 3):
        if epoch > 1:
            next_parameters(c, epoch); strobe(c)
        ledger, owner = c['owner'].retry_configuration_snapshot(), c['owner'].snapshot()
        assert ledger['epoch_id'] == epoch and ledger['completed_epochs'] == previous_records
        assert [ledger[k] for k in ('retry_writes', 'configuration_writes', 'fifo_flush_writes',
            'tide_writes', 'irq_mask_writes', 'status_read_strobes')] == [2 * epoch, epoch,
            (1, 3, 4)[epoch - 1], epoch, epoch, epoch]
        assert owner['control_knowledge']['accepted_writes'] == 3 * epoch
        assert owner['fifo']['flush_writes'] == (4, 7, 9)[epoch - 1]
        assert owner['retry_limits']['writes'] == owner['retry_limits']['reads'] == 2 + 2 * epoch
        assert owner['configuration']['value'] == retry.CONFIGURATIONS[epoch - 1]
        assert owner['retry_limits']['value'] == retry.LIMIT_VALUES[epoch - 1]
        completed_external_epoch(c, epoch)
        ledger = c['owner'].retry_configuration_snapshot()
        assert ledger['completed_epochs'][:-1] == previous_records
        previous_records = deepcopy(ledger['completed_epochs'])
        assert ledger['phase'] == 'epoch-retired' and len(previous_records) == epoch
    final = c['owner'].snapshot()
    assert final['control_knowledge']['accepted_writes'] == 12 and final['fifo']['flush_writes'] == 10
    assert final['status_eligibility']['clear_strobe_epoch'] == 5
    assert final['configuration']['reads'] == 2 and final['configuration']['writes'] == 6
    assert all(final[k] == baseline[k] for k in ('timeout_request', 'handshake_configuration',
        'baud_rate', 'waiting_time'))
    exported = c['owner'].retry_configuration_snapshot()
    exported['completed_epochs'][0]['owner']['configuration']['writes'] = 999
    assert c['owner'].retry_configuration_snapshot()['completed_epochs'] == previous_records
    c['regs'][13:15] = [SP, 0x0817F239]
    with pytest.raises(Trap): write(c, RETRY_LIMITS, 0x101, 0x0817EE1C)


@pytest.mark.parametrize('failure', ['missing_board', 'missing_global', 'wrong_epoch', 'wrong_native_pc',
                                    'wrong_stage', 'wrong_frame', 'foreign_producer'])
def test_repeated_store_observer_requires_the_exact_fresh_native_proof(c, failure):
    sequence(c); strobe(c); c['owner'].configure_repeated_retry_epochs(enabled=True)
    changes = {}
    if failure == 'missing_board': changes['board_store_validated'] = False
    elif failure == 'missing_global': changes['global_store_observed'] = False
    elif failure == 'wrong_epoch': changes['epoch_id'] = 2
    elif failure == 'wrong_native_pc': changes['native_pc'] = 0x0817EE66
    elif failure == 'wrong_stage': changes['stage'] = 'off'
    elif failure == 'wrong_frame': changes['frame_sp'] = SP - 4
    else: c['owner'].accepted_controller_writes += 1
    before = c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()
    with pytest.raises(Trap): foreign_write(c, 1, 0x0817EE66, **changes)
    assert (c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()) == before


def test_epoch_retirement_cannot_be_skipped_replayed_or_changed_inside_an_active_request(c):
    sequence(c); strobe(c); c['owner'].configure_repeated_retry_epochs(enabled=True)
    foreign_write(c, 1, 0x0817EE66)
    with pytest.raises(Trap): c['owner'].configure_repeated_retry_epochs(enabled=False)
    with pytest.raises(Trap): foreign_write(c, 1, 0x0817EE66)
    with pytest.raises(Trap): finish(c, 1)
    for pc in (0x0817EE98, 0x0817EEB2, 0x0817EEBA): foreign_write(c, 1, pc)
    c['low'][0x67CC8] = 3; struct.pack_into('<I', c['low'], 0x67D24, 0x40)
    foreign_write(c, 1, 0x0817EEFC)
    with pytest.raises(Trap): finish(c, 1, native_result3_verified=False)
    finish(c, 1)
    with pytest.raises(Trap): finish(c, 1)
    with pytest.raises(Trap): sequence(c)  # The second worker's real initial flush is required first.


def test_legacy_single_ledger_can_enable_finite_accounting_without_changing_old_history(c):
    sequence(c); strobe(c)
    ledger = c['owner']._post_cleanup_retry
    before = c['owner'].snapshot()
    for field in ('_repeated_epochs', '_epoch_id', '_completed_epochs'): delattr(ledger, field)
    c['owner'].configure_repeated_retry_epochs(enabled=True)
    assert c['owner'].snapshot() == before
    assert c['owner'].retry_configuration_snapshot()['epoch_id'] == 1
    assert c['owner'].retry_configuration_snapshot()['status_read_strobes'] == 1


@pytest.mark.parametrize('failure', ['width', 'caller', 'stack', 'argument', 'duplicate'])
def test_second_worker_flush_is_one_exact_native_output_after_completed_epoch(c, failure):
    sequence(c); strobe(c); c['owner'].configure_repeated_retry_epochs(enabled=True)
    completed_external_epoch(c, 1)
    c['regs'][0:2], c['regs'][7] = [1, RETRY_LIMITS], 2
    c['regs'][13:16] = [SP + 0x10, 0x080F6EE1, 0x0817F1D2]
    width = 2
    if failure == 'width': width = 4
    elif failure == 'caller': c['regs'][14] = 0x080F6EF9
    elif failure == 'stack': c['regs'][13] -= 4
    elif failure == 'argument': c['regs'][7] = 4
    else: write(c, FIFO_COUNT, 1, 0x0817F1D2)
    before = c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()
    with pytest.raises(Trap): c['owner'].write_override(FIFO_COUNT, width, 1, pc=0x0817F1D2)
    assert (c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()) == before


def test_second_epoch_rejects_the_disproved_f6ef9_outer_caller(c):
    sequence(c); strobe(c); c['owner'].configure_repeated_retry_epochs(enabled=True)
    completed_external_epoch(c, 1)
    c['regs'][0:2], c['regs'][7] = [1, RETRY_LIMITS], 2
    c['regs'][13:16] = [SP + 0x10, 0x080F6EE1, 0x0817F1D2]
    write(c, FIFO_COUNT, 1, 0x0817F1D2)
    struct.pack_into('<I', c['low'], SP + 0x4C, 0x080F6EF9)
    c['low'][0x67CB2:0x67CB5] = retry.SELECTOR_BYTES[1]
    c['owner'].read_override(RETRY_LIMITS, 2)
    with pytest.raises(Trap): sequence(c)


def test_runtime_ack_clear_rejects_old_forced_set_branch_and_preserves_both_real_halfword_stores(c):
    sequence(c); strobe(c); c['owner'].configure_repeated_retry_epochs(enabled=True)
    completed_external_epoch(c, 1)
    next_parameters(c, 2, execute=False)
    c['regs'][0:4], c['regs'][4] = [RETRY_LIMITS, 0x40, 0x700, 0x100], 0x67CAC
    before = c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()
    with pytest.raises(Trap): write(c, RETRY_LIMITS, 0x101, 0x0817EE1C)
    assert (c['owner'].snapshot(), c['owner'].retry_configuration_snapshot()) == before
    write(c, RETRY_LIMITS, 0x100, 0x0817EE30)
    assert c['owner'].snapshot()['retry_limits']['value'] == 0x100
    before = c['owner'].snapshot()
    c['regs'][15] = 0x0817EE1E
    with pytest.raises(Trap): c['owner'].read_override(RETRY_LIMITS, 2)
    assert c['owner'].snapshot() == before
    c['regs'][15] = 0x0817EE32
    assert c['owner'].read_override(RETRY_LIMITS, 2) == 0x100
    before = c['owner'].snapshot()
    with pytest.raises(Trap): c['owner'].read_override(RETRY_LIMITS, 2)
    assert c['owner'].snapshot() == before
    c['regs'][3] = 0
    write(c, RETRY_LIMITS, 0, 0x0817EE36)
    assert c['owner'].snapshot()['retry_limits']['value'] == 0
    assert c['owner'].snapshot()['retry_limits']['writes'] == 6


def test_cleared_parameter_readback_does_not_become_generic_startup_reset_knowledge(c):
    sequence(c); strobe(c); c['owner'].configure_repeated_retry_epochs(enabled=True)
    completed_external_epoch(c, 1)
    next_parameters(c, 2); strobe(c); completed_external_epoch(c, 2)
    c['owner'].configure_repeated_retry_epochs(enabled=False)
    assert c['owner'].snapshot()['retry_limits']['value'] == 0
    before = c['owner'].snapshot()
    with pytest.raises(Trap): c['owner'].read_override(RETRY_LIMITS, 2)
    assert c['owner'].snapshot() == before


@pytest.mark.parametrize('epoch', [1, 2, 3])
def test_external_native_reconfiguration_preserves_rom_and_stops_before_unknown_status(epoch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn import arm_const as ar
    image = load_unlocked(path)[0].data
    c, cpu = build(image, pre_read=False), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    if epoch > 1:
        c['owner'].configure_repeated_retry_epochs(enabled=True)
        assert c['owner'].read_override(RETRY_LIMITS, 2) == 0x101
        for previous in range(1, epoch):
            if previous == 1: sequence(c)
            else: next_parameters(c, previous)
            strobe(c); completed_external_epoch(c, previous)
        next_parameters(c, epoch, execute=False, read_first=False)
    # Enter the actual helper before it reads native selector and ACK globals.
    # Forcing entry at EE1C would wrongly bypass the real EE2A clear branch.
    c['regs'][:] = [0x67CFC, 2, 0, 0, 0x67CAC, 0x67CBC, 0x67D1C, 0x67D2C,
        0, 0, retry.SIM_STACK, retry.SIM_STACK + retry.SIM_STACK_SIZE - 4,
        0x40003D8D, SP + 0x10, 0x0817F239, 0x0817EDE0]
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                            (0x08000000, 0x400000, image), (BASE, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size); cpu.mem_write(base, bytes(data))
    ids = [getattr(ar, f'UC_ARM_REG_R{n}') for n in range(13)] + [ar.UC_ARM_REG_SP, ar.UC_ARM_REG_LR, ar.UC_ARM_REG_PC]
    for r, value in zip(ids, c['regs']): cpu.reg_write(r, value)
    c['regread'][0] = lambda n: cpu.reg_read(ids[n])
    c['owner']._post_cleanup_retry._read = cpu.mem_read
    writes, stopped = [], []
    def read(uc, kind, address, size, value, user):
        uc.mem_write(address, c['owner'].read_override(address, size).to_bytes(size, 'little'))
    def write_memory(uc, kind, address, size, value, user):
        if BASE <= address < BASE + 0x1000:
            writes.append((address, size, value, uc.reg_read(ids[15])))
            assert c['owner'].write_override(address, size, value, pc=uc.reg_read(ids[15]))
    def code(uc, pc, size, user):
        if pc == 0x0817EE4C:
            stopped.append(pc); uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write_memory)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x33)
    cpu.emu_start(0x0817EDE1, 0, count=120)
    assert stopped == [0x0817EE4C]
    assert writes == [(RETRY_LIMITS, 2, retry.FIRST_LIMIT_VALUES[epoch - 1], retry.FIRST_LIMIT_PCS[epoch - 1]),
        (RETRY_LIMITS, 2, retry.LIMIT_VALUES[epoch - 1], retry.SECOND_LIMIT_PCS[epoch - 1]),
        (CONFIGURATION, 2, retry.CONFIGURATIONS[epoch - 1], 0x0817EE3C),
        (FIFO_COUNT, 2, 1, 0x0817EE3E), (FIFO_TIDE, 2, 1, 0x081A9B94),
        (IRQ_ENABLE, 2, 0x122, 0x0817EE4A)]
    assert c['owner'].retry_configuration_snapshot()['phase'] == 'irq-mask-retained'
    assert cpu.reg_read(ids[13]) == SP and bytes(cpu.mem_read(0x08000000, len(image))) == image
