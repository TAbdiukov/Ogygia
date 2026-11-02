"""Native handshake/timeout-disable outputs do not complete a timer or card."""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import BASE, CONFIGURATION, FIFO_COUNT, RETRY_LIMITS, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_retry_limits import configured as retry_configured
from test_ot208_sim_startup_integration import native_sim


def configured(*, enabled=True):
    model = retry_configured()
    model.read_override(RETRY_LIMITS, 2)
    model.write_override(RETRY_LIMITS, 2, 0x301, pc=0x0817EE1C)
    model.read_override(RETRY_LIMITS, 2)
    model.write_override(RETRY_LIMITS, 2, 0x101, pc=0x0817EE26)
    model.configure_handshake_configuration(enabled=enabled)
    return model


def issue(model):
    return model.write_override(CONFIGURATION, 2, 3, pc=0x0817EE3C)


def test_default_off_never_silently_clears_the_pending_timeout_request():
    model = configured(enabled=False)
    before = model.snapshot()
    with pytest.raises(Trap): issue(model)
    assert model.snapshot() == before


def test_exact_handshake_word_records_disable_request_and_cumulative_history_without_completion():
    model = configured()
    before = model.snapshot()['timeout_request']
    assert issue(model)
    assert model.read_override(CONFIGURATION, 2) == 3
    state = model.snapshot()
    assert state['configuration']['value'] == 3 and state['configuration']['writes'] == 3
    assert state['configuration']['last_write_pc'] == 0x0817EE3C
    assert state['accepted_active_commands'] == 2
    assert state['handshake_configuration']['requests'] == state['timeout_request']['disable_requests'] == 1
    assert state['timeout_request']['last_disable_write_pc'] == 0x0817EE3C
    assert state['timeout_request']['last_requested_enable'] is False
    assert state['timeout_request']['requests'] == before['requests'] == 1
    assert state['timeout_request']['pending_execution_unimplemented']
    assert 'UNIMPLEMENTED' in state['timeout_request']['counter_start_gating_completion']
    model.configure_handshake_configuration(enabled=False)
    assert model.snapshot()['accepted_active_commands'] == 2
    for offset in (0, 0x14, 0x30):
        with pytest.raises(Trap): model.read_override(BASE + offset, 2)


def test_adjacent_second_native_fifo_flush_needs_handshake_and_never_restarts_pending_execution():
    model = configured()
    with pytest.raises(Trap): model.write_override(FIFO_COUNT, 2, 1, pc=0x0817EE3E)
    issue(model)
    pending = deepcopy(model.snapshot()['timeout_request'])
    assert model.write_override(FIFO_COUNT, 2, 1, pc=0x0817EE3E)
    assert model.read_override(FIFO_COUNT, 2) == 0
    assert model.snapshot()['fifo']['flush_writes'] == 2
    assert model.snapshot()['timeout_request'] == pending
    assert model.snapshot()['accepted_active_commands'] == 2
    with pytest.raises(Trap): model.write_override(FIFO_COUNT, 2, 1, pc=0x0817EE3E)
    with pytest.raises(Trap): model.write_override(FIFO_COUNT, 2, 1, pc=0x0817F1D2)


@pytest.mark.parametrize('failure', ['pc', 'value', 'width', 'bool_value', 'retry_count', 'retry_value',
    'retry_writer', 'timeout_count', 'timeout_writer', 'configuration', 'flush_count', 'flush_writer'])
def test_other_fields_or_incomplete_native_context_fail_without_mutation(failure):
    model = configured()
    args = dict(address=CONFIGURATION, width=2, value=3, pc=0x0817EE3C)
    if failure == 'pc': args['pc'] += 2
    elif failure == 'value': args['value'] = 1
    elif failure == 'width': args['width'] = 4
    elif failure == 'bool_value': args['value'] = True
    elif failure == 'retry_count': model.retry_limit_writes = 1
    elif failure == 'retry_value': model.retry_limit_value = 0x301
    elif failure == 'retry_writer': model.last_retry_limit_write_pc = 0
    elif failure == 'timeout_count': model.timeout_enable_requests = 0
    elif failure == 'timeout_writer': model.last_timeout_write_pc = 0
    elif failure == 'configuration': model.configuration_value = 0
    elif failure == 'flush_count': model.fifo_flush_writes = 0
    else: model.last_fifo_flush_pc = 0
    before = model.snapshot()
    with pytest.raises(Trap): model.write_override(**args)
    assert model.snapshot() == before


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_handshake_configuration_option_is_boolean(enabled):
    with pytest.raises(ValueError): SIMPassiveStartup(capture_handshake_configuration=enabled)
    with pytest.raises(ValueError): SIMPassiveStartup().configure_handshake_configuration(enabled=enabled)


def test_repeated_or_new_configuration_requests_remain_strict():
    model = configured()
    issue(model)
    for value, pc in ((3, 0x0817EE3C), (0, 0x0822C0B6), (0x80, 0x0822C0AA)):
        with pytest.raises(Trap): model.write_override(CONFIGURATION, 2, value, pc=pc)
    assert model.snapshot()['accepted_active_commands'] == 2


def test_actual_native_conf3_and_adjacent_count1_are_two_known_mcu_outputs(native_sim):
    machine, events = native_sim()
    model = configured()
    machine.board.sim_startup = model
    for index, value in {0: RETRY_LIMITS, 1: 3, 6: 1}.items():
        machine.cpu.set_reg(index, value)
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_handshake_and_flush')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0817EE40, end=0x0817EE40)
    machine.cpu.branch(0x0817EE39)
    try:
        assert machine.run(1, quantum=10) == 'native_sim_handshake_and_flush'
    finally:
        machine.uc.hook_del(hook)
    accesses = [data for category, event, data in events if category == 'mmio' and event == 'access']
    assert [(row['direction'], row['address'], row['width'], row['value'], row['pc']) for row in accesses] == [
        ('write', CONFIGURATION, 2, 3, 0x0817EE3C), ('write', FIFO_COUNT, 2, 1, 0x0817EE3E)]
    state = model.snapshot()
    assert state['configuration']['value'] == 3 and state['fifo']['count'] == 0 and state['fifo']['flush_writes'] == 2
    assert state['accepted_active_commands'] == 2 and state['control_knowledge']['accepted_writes'] == 0
    assert state['timeout_request']['requests'] == state['timeout_request']['disable_requests'] == 1
    assert state['timeout_request']['pending_execution_unimplemented']
    assert machine.device_transaction is None
