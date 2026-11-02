"""Retry limits are programmable configuration, not retry/error observations."""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import RETRY_LIMITS, RETRY_LIMIT_MASK, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_fifo_flush import configured as fifo_configured, flush
from test_ot208_sim_startup_integration import native_sim


def configured():
    model = fifo_configured()
    flush(model)
    model.configure_retry_limits(enabled=True)
    return model


def test_default_off_and_documented_fields_reset_to_three_without_error_or_retry_status():
    model = SIMPassiveStartup()
    with pytest.raises(Trap): model.read_override(RETRY_LIMITS, 2)
    model.configure_retry_limits(enabled=True)
    assert model.read_override(RETRY_LIMITS, 2) == 0x303
    state = model.snapshot()['retry_limits']
    assert state['RX_limit'] == state['TX_limit'] == 3
    assert state['defined_field_mask'] == RETRY_LIMIT_MASK == 0x707
    assert state['writes'] == 0


def test_observed_rx_then_tx_limit_writes_preserve_unimplemented_timeout_and_fifo_history():
    model = configured()
    pending, fifo = deepcopy(model.snapshot()['timeout_request']), deepcopy(model.snapshot()['fifo'])
    assert model.read_override(RETRY_LIMITS, 2) == 0x303
    assert model.write_override(RETRY_LIMITS, 2, 0x301, pc=0x0817EE1C)
    assert model.read_override(RETRY_LIMITS, 2) == 0x301
    assert model.write_override(RETRY_LIMITS, 2, 0x101, pc=0x0817EE26)
    assert model.read_override(RETRY_LIMITS, 2) == 0x101
    state = model.snapshot()
    assert state['retry_limits']['RX_limit'] == state['retry_limits']['TX_limit'] == 1
    assert state['retry_limits']['writes'] == 2 and state['retry_limits']['last_write_pc'] == 0x0817EE26
    assert state['timeout_request'] == pending and state['fifo'] == fifo and state['accepted_active_commands'] == 1
    assert state['control_knowledge']['accepted_writes'] == 0


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'value', 'reserved', 'bool_value', 'pc',
    'timeout', 'configuration', 'flush', 'flush_writer', 'no_read'])
def test_wrong_access_or_context_does_not_change_any_limit(failure):
    model = configured()
    if failure != 'no_read': model.read_override(RETRY_LIMITS, 2)
    args = dict(address=RETRY_LIMITS, width=2, value=0x301, pc=0x0817EE1C)
    if failure == 'width': args['width'] = 4
    elif failure == 'bool_width': args['width'] = True
    elif failure == 'value': args['value'] = 0x707
    elif failure == 'reserved': args['value'] |= 0x8000
    elif failure == 'bool_value': args['value'] = True
    elif failure == 'pc': args['pc'] += 2
    elif failure == 'timeout': model.timeout_enable_requests = 0
    elif failure == 'configuration': model.configuration_value = 0
    elif failure == 'flush': model.fifo_flush_writes = 0
    elif failure == 'flush_writer': model.last_fifo_flush_pc = 0
    before = model.snapshot()
    with pytest.raises(Trap): model.write_override(**args)
    assert model.snapshot() == before


def test_each_native_rmw_needs_a_fresh_limit_read_and_only_the_observed_pair_is_supported():
    model = configured()
    model.read_override(RETRY_LIMITS, 2)
    model.write_override(RETRY_LIMITS, 2, 0x301, pc=0x0817EE1C)
    with pytest.raises(Trap): model.write_override(RETRY_LIMITS, 2, 0x101, pc=0x0817EE26)
    model.read_override(RETRY_LIMITS, 2)
    model.write_override(RETRY_LIMITS, 2, 0x101, pc=0x0817EE26)
    model.read_override(RETRY_LIMITS, 2)
    with pytest.raises(Trap): model.write_override(RETRY_LIMITS, 2, 0, pc=0x0817EE36)


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_retry_limit_option_is_boolean(enabled):
    with pytest.raises(ValueError): SIMPassiveStartup(retain_retry_limits=enabled)
    with pytest.raises(ValueError): SIMPassiveStartup().configure_retry_limits(enabled=enabled)


def test_held_upgrade_adds_only_documented_limit_reset_fields_and_preserves_other_history():
    model = configured()
    pending = deepcopy(model.snapshot()['timeout_request'])
    for name in ('retry_limit_value', 'retry_limit_reads', 'retry_limit_writes', 'last_retry_limit_write_pc',
                 '_retry_read_value', 'retain_retry_limits'):
        delattr(model, name)
    model.configure_retry_limits(enabled=True)
    assert model.read_override(RETRY_LIMITS, 2) == 0x303
    assert model.snapshot()['retry_limits']['writes'] == 0 and model.snapshot()['timeout_request'] == pending


def test_real_native_rx_and_tx_limit_rmw_stores_execute_with_exact_halfwords(native_sim):
    machine, events = native_sim()
    model = configured()
    machine.board.sim_startup = model
    for index, value in {0: RETRY_LIMITS, 1: 3, 2: 0x700, 3: 3, 6: 1}.items():
        machine.cpu.set_reg(index, value)
    pending = deepcopy(model.snapshot()['timeout_request'])
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_retry_limits')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0817EE28, end=0x0817EE28)
    machine.cpu.branch(0x0817EE15)
    try:
        assert machine.run(1, quantum=30) == 'native_sim_retry_limits'
    finally:
        machine.uc.hook_del(hook)
    accesses = [data for category, event, data in events if category == 'mmio' and event == 'access']
    assert [(row['direction'], row['address'], row['width'], row['value'], row['pc']) for row in accesses] == [
        ('read', RETRY_LIMITS, 2, 0x303, 0x0817EE14), ('write', RETRY_LIMITS, 2, 0x301, 0x0817EE1C),
        ('read', RETRY_LIMITS, 2, 0x301, 0x0817EE1E), ('write', RETRY_LIMITS, 2, 0x101, 0x0817EE26)]
    assert model.snapshot()['retry_limits']['value'] == 0x101
    assert model.snapshot()['timeout_request'] == pending
    assert machine.device_transaction is None
