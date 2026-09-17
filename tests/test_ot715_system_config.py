"""Exact optional system configuration words and original native RMWs."""
import pytest
from unicorn import UC_HOOK_CODE

from ot715.system import SystemControl
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_interrupts_timers import _firmware, _firmware_core


@pytest.mark.parametrize('address,argument,name', [
    (0x06000008, 'aux_control_reset', 'aux_control'),
    (0x0600081C, 'io_control_reset', 'io_control'),
])
def test_optional_config_reset_is_unknown_until_profile_or_real_write(address, argument, name):
    system = SystemControl()
    assert system.snapshot()[name] is None
    with pytest.raises(Trap, match='unknown'):
        system.read(address, 2)
    system.write(address, 2, 0xA55A)
    assert system.read(address, 2) == system.read(address, 2) == 0xA55A
    system = SystemControl(**{argument: 0})
    assert system.read(address, 2) == 0
    system.write(address, 2, 0xFFFF)
    system.write(address, 2, system.read(address, 2) & 0xFFF7)
    assert system.read(address, 2) == 0xFFF7
    for width in (1, 4):
        with pytest.raises(Trap, match='unknown read'):
            system.read(address, width)
        with pytest.raises(Trap, match='unsupported write'):
            system.write(address, width, 0)
    with pytest.raises(Trap, match='unknown read'):
        system.read(address + 1, 1)
    for value in (-1, 0x10000, True, '0'):
        with pytest.raises(ValueError, match=argument):
            SystemControl(**{argument: value})
        with pytest.raises(Trap, match='halfword'):
            system.write(address, 2, value)


@pytest.mark.parametrize('selector,enabled,initial,expected', [
    (0, 1, 0, 8), (0, 0, 0xFFFF, 0xFFF7),
    (1, 1, 0, 0x20), (1, 0, 0xFFFF, 0xFFDF),
])
def test_external_native_io_setter_preserves_unrelated_bits(selector, enabled, initial, expected):
    core = _firmware_core(0x0320A000, _firmware())
    system = SystemControl(io_control_reset=initial)
    core.map_device(0x06000000, 0x1000, system, 'test system configuration')
    core.cpu.set_reg(0, selector)
    core.cpu.set_reg(1, enabled)
    core.cpu.branch(0x03C0A441)
    assert core.run(1, quantum=128) == 'returned'
    assert core.cpu.reg(0) == system.read(0x0600081C, 2) == expected
    core.cpu.set_reg(14, 0x00100000)
    core.cpu.branch(0x03C0A465)
    assert core.run(1, quantum=32) == 'returned'
    assert core.cpu.reg(0) == (expected >> 3) & 1


def test_external_native_aux_setup_discards_reset_read_then_writes_full_configuration():
    core = _firmware_core(0x032F0000, _firmware())
    system = SystemControl(aux_control_reset=0xA55A)
    core.map_device(0x06000000, 0x1000, system, 'test system configuration')
    core.memory.map(MemoryRegion(0x0600C000, 0x1000, 'fixture auxiliary register storage', 'rw', 0))
    core.memory.map(MemoryRegion(0x03000000, 0x1000, 'fixture native configuration cache', 'rw', 0))

    def setup_written(uc, address, size, data):
        core.pending = ('stop', 'native_full_write_observed')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, setup_written, begin=0x03CF0870, end=0x03CF0870)
    core.cpu.set_reg(0, 0)
    core.cpu.set_reg(1, 0)
    core.cpu.set_reg(4, 0x0600C300)
    core.cpu.branch(0x03CF0849)
    assert core.run(1, quantum=64) == 'native_full_write_observed'
    assert system.read(0x06000008, 2) == 0x8000
    assert core.read(0x0300066C, 2) == b'\0\x80'
    assert core.read(0x0600C310, 2) == b'\0\1'
