"""SIM_CONF reset/zero RMW does not enable a timeout or protocol engine."""
import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import BASE, CONFIGURATION, CONFIGURATION_MASK, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_startup_integration import native_sim


def test_configuration_read_and_zero_write_require_explicit_passive_selection():
    model = SIMPassiveStartup()
    with pytest.raises(Trap): model.read_override(CONFIGURATION, 2)
    with pytest.raises(Trap): model.write_override(CONFIGURATION, 2, 0)
    model.configure_configuration(enabled=True)
    assert model.read_override(CONFIGURATION, 2) == 0
    assert model.write_override(CONFIGURATION, 2, 0, pc=0x0822C08C)
    assert model.read_override(CONFIGURATION, 2) == 0
    state = model.snapshot()['configuration']
    assert state['value'] == 0 and state['defined_field_mask'] == CONFIGURATION_MASK == 0x7FF
    assert state['reads'] == 2 and state['writes'] == 1
    assert state['last_write_pc'] == 0x0822C08C
    model.configure_configuration(enabled=False)
    with pytest.raises(Trap): model.read_override(CONFIGURATION, 2)


@pytest.mark.parametrize('value', [0x80, 0x100, 0x200, 0x400, 0x40, 1, 0x8000, -1, True, False, 0.0])
def test_timeout_protocol_flow_voltage_handshake_and_invalid_words_remain_diagnostic(value):
    model = SIMPassiveStartup(retain_configuration=True)
    before = model.snapshot()
    with pytest.raises(Trap, match='SIM_CONF operation'):
        model.write_override(CONFIGURATION, 2, value, pc=0x0822C0AA)
    assert model.snapshot() == before


@pytest.mark.parametrize('width', [1, 4, True, None])
def test_configuration_width_does_not_expand(width):
    model = SIMPassiveStartup(retain_configuration=True)
    with pytest.raises(Trap, match='width/alignment'): model.read_override(CONFIGURATION, width)
    with pytest.raises(Trap, match='width/alignment'): model.write_override(CONFIGURATION, width, 0)


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_configuration_option_is_boolean(enabled):
    with pytest.raises(ValueError, match='boolean'):
        SIMPassiveStartup(retain_configuration=enabled)
    model = SIMPassiveStartup()
    with pytest.raises(ValueError, match='boolean'):
        model.configure_configuration(enabled=enabled)


def test_documented_configuration_does_not_supply_status_or_activate_other_registers():
    model = SIMPassiveStartup(retain_configuration=True)
    assert model.read_override(CONFIGURATION, 2) == 0
    for offset in (0, 0x14, 0x30, 0x34, 0x40, 0x48, 0x60):
        with pytest.raises(Trap): model.read_override(BASE + offset, 2)
        with pytest.raises(Trap): model.write_override(BASE + offset, 2, 0)


def test_actual_native_helper_reads_reset_conf_and_retains_only_zero_disable(native_sim):
    machine, events = native_sim()
    machine.board.sim_startup.configure_configuration(enabled=True)
    machine.map_region(0x40000000, 0xA000, 'independent native SIM configuration frame')
    machine.cpu.set_reg(13, 0x40005000)
    machine.cpu.set_reg(0, 10000)
    machine.cpu.set_reg(14, 0x080F6EC9)
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_conf_disabled')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0822C08E, end=0x0822C08E)
    machine.cpu.branch(0x0822C07D)
    try:
        assert machine.run(1, quantum=20) == 'native_sim_conf_disabled'
    finally:
        machine.uc.hook_del(hook)
    state = machine.board.sim_startup.snapshot()['configuration']
    assert state['reads'] == state['writes'] == 1 and state['value'] == 0
    accesses = [data for category, event, data in events if category == 'mmio' and event == 'access']
    assert [(data['direction'], data['address'], data['width'], data['value'], data['pc']) for data in accesses] == [
        ('read', CONFIGURATION, 2, 0, 0x0822C086), ('write', CONFIGURATION, 2, 0, 0x0822C08C)]
    assert machine.device_transaction is None
    assert 'UNKNOWN' in machine.board.sim_startup.snapshot()['physical_card_presence']
