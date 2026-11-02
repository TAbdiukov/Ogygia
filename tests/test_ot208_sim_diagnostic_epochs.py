"""One persistent uncertainty authority across opt-in native logger epochs."""
from copy import deepcopy

import pytest

from ot208 import opaque_sim_diagnostics as diagnostic
from phoneemu.errors import Trap
from test_ot208_opaque_sim_diagnostics import native_run, SP, TIMESTAMP


def prepare_owner(c, epoch):
    """Explicit prior-phase fixture; this does not execute a phone retry."""
    owner = c['owner']
    owner.accepted_controller_writes = 3 * epoch + 1
    owner.status_clear_strobe_epoch = 2 + epoch
    owner.configuration_value = diagnostic.RETRY_CONFIGURATIONS[epoch - 1]
    owner.configuration_writes = 3 + epoch
    owner.retry_limit_reads = owner.retry_limit_writes = 2 + 2 * epoch
    owner.retry_limit_value = diagnostic.RETRY_LIMIT_VALUES[epoch - 1]
    owner.last_retry_limit_write_pc = 0x0817EE26 if epoch == 1 else 0x0817EE36
    owner.fifo_flush_writes = (4, 7, 9)[epoch - 1]
    owner.last_fifo_flush_pc = 0x0817EE3E
    owner.tide_reads = owner.tide_writes = 1 + epoch
    c['cpu'].mem_write(0x67CFB, bytes([diagnostic.RETRY_ACK_FLAGS[epoch - 1]]))
    c['virtual'] = dict(c['virtual'], epoch_id=epoch,
        activation_owner_signature=diagnostic._signature(owner.snapshot()))
    return lambda: deepcopy(c['virtual'])


def repeat(c, epoch):
    import unicorn.arm_const as reg
    callback = prepare_owner(c, epoch)
    c['model'].prepare_next_epoch(epoch_id=epoch, virtual_sim_snapshot=callback)
    regs = [TIMESTAMP + epoch, 973, TIMESTAMP + epoch, diagnostic.BASE,
        0x67CAC, 0x67CBC, 0x67D1C, 0x67D2C, 0, 0, diagnostic.SIM_STACK,
        diagnostic.SIM_STACK + diagnostic.SIM_STACK_SIZE - 4, 0x0819CB65,
        SP, 0x0817F26D, diagnostic.CONT_PC]
    for field, value in zip(c['ids'], regs): c['cpu'].reg_write(field, value)
    c['cpu'].reg_write(reg.UC_ARM_REG_CPSR, 0xA0000033)
    c['cpu'].mem_write(0x67CB4, bytes([diagnostic.RETRY_SELECTORS[epoch - 1]]))
    c['cpu'].emu_start(diagnostic.CONT_PC | 1, 0, count=300)


@pytest.mark.parametrize('persistent_first', [False, True])
def test_four_native_logger_windows_share_taint_and_monotonic_history(persistent_first):
    c = native_run(persistent_first=persistent_first)
    m = c['model']
    first_record = deepcopy(m.snapshot()['completed_epochs'][0])
    first_unknown = set(m.snapshot()['unknown_bytes'])
    m.configure_repeated_epochs(enabled=True)
    for epoch in (1, 2, 3):
        before = m.snapshot()
        callback = prepare_owner(c, epoch)
        m.prepare_next_epoch(epoch_id=epoch, virtual_sim_snapshot=callback)
        prepared = m.snapshot()
        assert prepared['unknown_bytes'] == before['unknown_bytes']
        assert prepared['known_overwrite_bytes'] == before['known_overwrite_bytes']
        assert prepared['admitted_opaque_reads'] == before['admitted_opaque_reads']
        assert prepared['stack_writes_observed'] == before['stack_writes_observed']
        # repeat() also prepares; restore just the explicit fixture setup by
        # executing the native window directly after the already checked prepare.
        import unicorn.arm_const as reg
        values = [TIMESTAMP + epoch, 973, TIMESTAMP + epoch, diagnostic.BASE,
            0x67CAC, 0x67CBC, 0x67D1C, 0x67D2C, 0, 0, diagnostic.SIM_STACK,
            diagnostic.SIM_STACK + diagnostic.SIM_STACK_SIZE - 4, 0x0819CB65,
            SP, 0x0817F26D, diagnostic.CONT_PC]
        for field, value in zip(c['ids'], values): c['cpu'].reg_write(field, value)
        c['cpu'].reg_write(reg.UC_ARM_REG_CPSR, 0xA0000033)
        c['cpu'].mem_write(0x67CB4, bytes([diagnostic.RETRY_SELECTORS[epoch - 1]]))
        c['cpu'].emu_start(diagnostic.CONT_PC | 1, 0, count=300)
        state = m.snapshot()
        assert state['admitted_opaque_reads'] == 2 * (epoch + 1)
        assert state['known_configuration_reads'] == epoch + 1
        assert state['stack_writes_observed'] == 32 * (epoch + 1)
        assert state['current_epoch']['epoch_id'] == epoch and state['current_epoch']['completed']
        assert len(state['completed_epochs']) == epoch + 1
        assert state['completed_epochs'][0] == first_record
        assert set(state['unknown_bytes']) == first_unknown
    state['completed_epochs'][0]['admitted_opaque_reads'] = 0
    assert m.snapshot()['completed_epochs'][0] == first_record
    with pytest.raises(Trap): m.prepare_next_epoch(epoch_id=4, virtual_sim_snapshot=callback)


def test_prepare_preserves_partial_old_taint_and_native_unknown_copy_retaints_only_its_slots():
    c = native_run()
    m, address = c['model'], SP + 0x10
    m.observe_persistent_write(address, 1, 0x77, pc=0x0817F21E)
    c['cpu'].mem_write(address, b'\x77')
    assert address not in m.snapshot()['unknown_bytes'] and address + 1 in m.snapshot()['unknown_bytes']
    known = m.snapshot()['known_overwrite_bytes']
    m.configure_repeated_epochs(enabled=True)
    repeat(c, 1)
    assert address in m.snapshot()['unknown_bytes'] and address + 1 in m.snapshot()['unknown_bytes']
    assert m.snapshot()['known_overwrite_bytes'] == known
    for consume in (m.check_functional_read, m.check_code_fetch):
        with pytest.raises(Trap): consume(address, 2)


def test_known_native_store_can_release_overlapping_old_epoch_bytes_without_clearing_other_taint():
    c = native_run(persistent_first=True)
    m = c['model']
    # Represents stale uncertainty from an earlier overlapping frame. The
    # native timestamp store is known; source-unknown CONT/COUNT stores are not.
    m._unknown.update((SP + 0x18, SP + 0x19))
    before = set(m.snapshot()['unknown_bytes'])
    m.configure_repeated_epochs(enabled=True)
    repeat(c, 1)
    assert set(m.snapshot()['unknown_bytes']) == before - {SP + 0x18, SP + 0x19}
    assert m.snapshot()['known_overwrite_bytes'] == 2


@pytest.mark.parametrize('failure', ['disabled', 'same', 'skip', 'float', 'old_failure', 'owner_signature'])
def test_no_epoch_reset_or_unproved_failure_can_prepare_a_new_logger(failure):
    c = native_run()
    m = c['model']
    if failure != 'disabled': m.configure_repeated_epochs(enabled=True)
    callback = prepare_owner(c, 1)
    epoch = 0 if failure == 'same' else 2 if failure == 'skip' else 1.0 if failure == 'float' else 1
    if failure == 'old_failure': c['virtual']['virtual_status_inputs'] = 0
    if failure == 'owner_signature': c['owner'].fifo_flush_writes += 1
    before = m.snapshot()
    with pytest.raises(Trap): m.prepare_next_epoch(epoch_id=epoch, virtual_sim_snapshot=callback)
    assert m.snapshot() == before


def test_retry_word_guards_do_not_derive_semantic_control_from_saved_unknown_bytes():
    c = native_run()
    m = c['model']
    m.configure_repeated_epochs(enabled=True)
    callback = prepare_owner(c, 1)
    m.prepare_next_epoch(epoch_id=1, virtual_sim_snapshot=callback)
    m._unknown.add(SP + 0x20)
    with pytest.raises(Trap, match='functional read'): m._word(SP + 0x20)


def test_worker_two_native_logger_rejects_stale_ack_enabled_configuration():
    c = native_run()
    m = c['model']
    m.configure_repeated_epochs(enabled=True)
    repeat(c, 1)
    callback = prepare_owner(c, 2)
    c['owner'].configuration_value = 0x43
    # Recompute only fixture provenance so the dedicated actual configuration
    # guard, rather than a stale fixture signature, must reject the old theory.
    c['virtual']['activation_owner_signature'] = diagnostic._signature(c['owner'].snapshot())
    before = m.snapshot()
    with pytest.raises(Trap, match='configuration epoch'):
        m.prepare_next_epoch(epoch_id=2, virtual_sim_snapshot=callback)
    assert m.snapshot() == before
