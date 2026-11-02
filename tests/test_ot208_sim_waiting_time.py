"""The native WTIME parameter neither starts a counter nor supplies status."""
import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import (BASE, IRQ_ENABLE, BAUD_RATE, CONFIGURATION,
    WAITING_TIME, NATIVE_WAITING_TIME, SIMPassiveStartup)
from phoneemu.errors import Trap
from test_ot208_sim_startup_integration import native_sim


def prefix():
    model = SIMPassiveStartup(retain_baud_rate=True, retain_configuration=True, retain_wait_time=True)
    model.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    model.write_override(BAUD_RATE, 2, 0x05D1, pc=0x0817F6C0)
    model.write_override(CONFIGURATION, 2, 0, pc=0x0822C08C)
    return model


def test_default_off_and_no_read_before_native_parameter_write():
    model = SIMPassiveStartup()
    with pytest.raises(Trap): model.read_override(WAITING_TIME, 2)
    with pytest.raises(Trap): model.write_override(WAITING_TIME, 2, NATIVE_WAITING_TIME, pc=0x0822C09A)
    model.configure_wait_time(enabled=True)
    with pytest.raises(Trap, match='before an actual native'):
        model.read_override(WAITING_TIME, 2)
    with pytest.raises(Trap, match='startup prefix'):
        model.write_override(WAITING_TIME, 2, NATIVE_WAITING_TIME, pc=0x0822C09A)
    assert model.snapshot()['waiting_time']['value'] is None


def test_exact_native_parameter_retains_only_the_actual_word_without_active_command():
    model = prefix()
    assert model.write_override(WAITING_TIME, 2, 0x09D4, pc=0x0822C09A)
    assert model.read_override(WAITING_TIME, 2) == 0x09D4
    state = model.snapshot()
    assert state['waiting_time']['writes'] == state['waiting_time']['reads'] == 1
    assert state['waiting_time']['last_write_pc'] == 0x0822C09A
    assert state['accepted_active_commands'] == 0
    for address, value in ((BASE, 1), (CONFIGURATION, 0x80), (IRQ_ENABLE, 0x3E)):
        with pytest.raises(Trap): model.write_override(address, 2, value)
    with pytest.raises(Trap): model.read_override(BASE + 0x14, 2)
    assert model.snapshot()['accepted_active_commands'] == 0


@pytest.mark.parametrize('failure', ['irq', 'irq_pc', 'baud', 'baud_pc', 'conf', 'conf_pc',
    'pc', 'value', 'bool_value', 'width', 'bool_width'])
def test_missing_native_prefix_or_different_parameter_never_advances_model(failure):
    model = prefix()
    args = dict(address=WAITING_TIME, width=2, value=NATIVE_WAITING_TIME, pc=0x0822C09A)
    if failure == 'irq': model.disable_writes = 0
    elif failure == 'irq_pc': model.last_write_pc = 0
    elif failure == 'baud': model.baud_rate_writes = 0
    elif failure == 'baud_pc': model.last_baud_write_pc = 0
    elif failure == 'conf': model.configuration_writes = 0
    elif failure == 'conf_pc': model.last_configuration_write_pc = 0
    elif failure == 'pc': args['pc'] = 0x0822C09E
    elif failure == 'value': args['value'] = 0xFFFF
    elif failure == 'bool_value': args['value'] = True
    else: args['width'] = True if failure == 'bool_width' else 4
    before = model.snapshot()
    with pytest.raises(Trap): model.write_override(**args)
    assert model.snapshot() == before


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_waiting_time_option_requires_boolean(enabled):
    with pytest.raises(ValueError): SIMPassiveStartup(retain_wait_time=enabled)
    with pytest.raises(ValueError): SIMPassiveStartup().configure_wait_time(enabled=enabled)


def test_metadata_upgrade_has_no_reset_word_or_guest_operation():
    model = prefix()
    for key in ('wait_time', 'wait_time_reads', 'wait_time_writes', 'last_wait_time_write_pc', 'retain_wait_time'):
        delattr(model, key)
    model.configure_wait_time(enabled=True)
    assert model.snapshot()['waiting_time']['value'] is None
    assert model.disable_writes == model.baud_rate_writes == model.configuration_writes == 1


def test_native_parameter_computation_stops_before_unknown_status_read(native_sim):
    machine, events = native_sim()
    model = prefix()
    machine.board.sim_startup = model
    machine.map_region(0x40000000, 0xA000, 'independent native waiting-time frame')
    machine.cpu.set_reg(13, 0x40005000)
    machine.cpu.set_reg(0, 10000)
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_wait_parameter')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0822C0A0, end=0x0822C0A0)
    machine.cpu.branch(0x0822C07D)
    try:
        assert machine.run(1, quantum=30) == 'native_sim_wait_parameter'
    finally:
        machine.uc.hook_del(hook)
    assert model.read_override(WAITING_TIME, 2) == 0x09D4
    assert model.snapshot()['waiting_time']['last_write_pc'] == 0x0822C09A
    assert model.snapshot()['accepted_active_commands'] == 0
    assert not any(data['address'] == BASE + 0x14 for category, event, data in events
                   if category == 'mmio' and event == 'access')
    assert machine.device_transaction is None
