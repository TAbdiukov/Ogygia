"""The native argument2 encodes TIDE1; no tide status/IRQ is supplied."""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import BASE, FIFO_COUNT, FIFO_TIDE, FIFO_TIDE_MASK, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_handshake_configuration import configured as handshake_configured, issue
from test_ot208_sim_startup_integration import native_sim


def configured():
    model = handshake_configured()
    issue(model)
    model.write_override(FIFO_COUNT, 2, 1, pc=0x0817EE3E)
    model.configure_tide_configuration(enabled=True)
    return model


def test_default_off_and_documented_configuration_reset_are_distinct_from_status():
    model = SIMPassiveStartup()
    with pytest.raises(Trap): model.read_override(FIFO_TIDE, 2)
    model.configure_tide_configuration(enabled=True)
    assert model.read_override(FIFO_TIDE, 2) == 0
    state = model.snapshot()['tide_configuration']
    assert state['RX_threshold_encoding'] == state['TX_threshold_encoding'] == 0
    assert state['defined_field_mask'] == FIFO_TIDE_MASK == 0xF0F
    assert state['writes'] == 0
    with pytest.raises(Trap): model.read_override(BASE + 0x14, 2)


def test_exact_native_zero_to_one_threshold_preserves_all_other_recorded_history():
    model = configured()
    before = deepcopy(model.snapshot())
    assert model.read_override(FIFO_TIDE, 2) == 0
    assert model.write_override(FIFO_TIDE, 2, 1, pc=0x081A9B94)
    assert model.read_override(FIFO_TIDE, 2) == 1
    state = model.snapshot()
    assert state['tide_configuration']['value'] == state['tide_configuration']['writes'] == 1
    assert state['tide_configuration']['last_write_pc'] == 0x081A9B94
    for key in ('timeout_request', 'fifo', 'retry_limits', 'handshake_configuration', 'control_knowledge', 'accepted_active_commands'):
        assert state[key] == before[key]
    for offset in (0, 0x14, 0x30):
        with pytest.raises(Trap): model.read_override(BASE + offset, 2)


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'value2', 'reserved', 'bool_value',
    'pc', 'no_read', 'handshake', 'disable', 'enable_history', 'configuration', 'flush', 'flush_writer', 'retry'])
def test_wrong_threshold_or_native_context_cannot_silently_enable_tide_behavior(failure):
    model = configured()
    if failure != 'no_read': model.read_override(FIFO_TIDE, 2)
    args = dict(address=FIFO_TIDE, width=2, value=1, pc=0x081A9B94)
    if failure == 'width': args['width'] = 4
    elif failure == 'bool_width': args['width'] = True
    elif failure == 'value2': args['value'] = 2
    elif failure == 'reserved': args['value'] = 0x8001
    elif failure == 'bool_value': args['value'] = True
    elif failure == 'pc': args['pc'] += 2
    elif failure == 'handshake': model.handshake_configuration_requests = 0
    elif failure == 'disable': model.timeout_disable_requests = 0
    elif failure == 'enable_history': model.timeout_enable_requests = 0
    elif failure == 'configuration': model.configuration_value = 0
    elif failure == 'flush': model.fifo_flush_writes = 1
    elif failure == 'flush_writer': model.last_fifo_flush_pc = 0
    elif failure == 'retry': model.retry_limit_value = 0x301
    before = model.snapshot()
    with pytest.raises(Trap): model.write_override(**args)
    assert model.snapshot() == before


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_tide_configuration_option_is_boolean(enabled):
    with pytest.raises(ValueError): SIMPassiveStartup(retain_tide_configuration=enabled)
    with pytest.raises(ValueError): SIMPassiveStartup().configure_tide_configuration(enabled=enabled)


def test_later_threshold_changes_and_replays_stay_unsupported():
    model = configured()
    model.read_override(FIFO_TIDE, 2)
    model.write_override(FIFO_TIDE, 2, 1, pc=0x081A9B94)
    model.read_override(FIFO_TIDE, 2)
    with pytest.raises(Trap): model.write_override(FIFO_TIDE, 2, 1, pc=0x081A9B94)
    with pytest.raises(Trap): model.write_override(FIFO_TIDE, 2, 0x101, pc=0x081A9B94)


def test_actual_native_argument_two_rmw_writes_encoded_threshold_one(native_sim):
    machine, events = native_sim()
    model = configured()
    machine.board.sim_startup = model
    machine.cpu.set_reg(0, 2)
    machine.cpu.set_reg(14, 0x0817EE47)
    pending = deepcopy(model.snapshot()['timeout_request'])
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_tide_parameter')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x081A9B96, end=0x081A9B96)
    machine.cpu.branch(0x081A9B89)
    try:
        assert machine.run(1, quantum=15) == 'native_sim_tide_parameter'
    finally:
        machine.uc.hook_del(hook)
    accesses = [row for category, event, row in events if category == 'mmio' and event == 'access']
    assert [(row['direction'], row['address'], row['width'], row['value'], row['pc']) for row in accesses] == [
        ('read', FIFO_TIDE, 2, 0, 0x081A9B8A), ('write', FIFO_TIDE, 2, 1, 0x081A9B94)]
    assert model.snapshot()['tide_configuration']['value'] == 1
    assert model.snapshot()['timeout_request'] == pending
    assert model.snapshot()['fifo']['count'] == 0
    assert machine.device_transaction is None
