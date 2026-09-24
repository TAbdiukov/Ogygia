"""Virtual startup supplies only OT board inputs and preserves strict mode."""
from dataclasses import replace

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.startup import StartupPowerKey
from phoneemu.errors import Trap
from test_ot715_machine import firmware  # noqa: F401


@pytest.mark.parametrize('compatibility,automatic', [(False, True), (False, False),
                                                    (True, False), (True, True)])
def test_startup_action_is_local_to_enabled_ot_compatibility(firmware, tmp_path,
                                                           compatibility, automatic):
    profile = OT715Profile(factory_resource_fallback=compatibility, auto_power_on=automatic,
                           cold_memory_flags=0x100)
    machine = OT715Machine(firmware, profile=profile, output_dir=tmp_path,
                           native_hooks='python')
    active = compatibility and automatic
    assert bool(machine.startup_power_key) is active
    assert machine.keypad.pressed == ({(4, 0)} if active else set())
    assert machine.devices.reset_values[StartupPowerKey.SOURCE_LATCH] == (
        0x110 if active else 0x100, 4)
    assert machine.cpu.reg(15) == 0 and machine.cpu.cpsr == 0xD3
    assert machine.snapshot()['startup_power_key']['enabled'] is active


@pytest.fixture
def startup(firmware, tmp_path):
    return OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')


def ready(machine):
    # Unit-test observation boundary; integration tests execute the producer.
    machine.cpu.branch(StartupPowerKey.RELEASE_PC | 1)
    machine.write(0x03080010, b'\1')
    machine.write(0x0308001D, b'\x19')


def release(machine):
    machine.startup_power_key._release(machine.uc, StartupPowerKey.RELEASE_PC, 2, None)


def test_automatic_release_preserves_cpu_and_unrelated_host_keys(startup):
    ready(startup)
    startup.keypad.set_key('1', True)
    before = startup.cpu.snapshot()
    release(startup)
    assert startup.cpu.snapshot() == before
    assert startup.keypad.pressed == {(2, 3)}
    assert startup.keypad.held_keys == {'1'}
    assert startup.keypad.pending_events & 1
    assert startup.startup_power_key.released
    transitions = startup.keypad.transitions
    release(startup)
    assert startup.keypad.transitions == transitions


@pytest.mark.parametrize('invalid', ['arm', 'wrong-pc', 'no-held-cache', 'wrong-code', 'changed-code'])
def test_unverified_release_leaves_contact_held(startup, invalid):
    ready(startup)
    if invalid == 'arm':
        startup.cpu.branch(StartupPowerKey.RELEASE_PC)
    elif invalid == 'wrong-pc':
        startup.cpu.branch((StartupPowerKey.RELEASE_PC + 2) | 1)
    elif invalid == 'no-held-cache':
        startup.write(0x03080010, b'\0')
    elif invalid == 'wrong-code':
        startup.write(0x0308001D, b'\xff')
    else:
        startup.write(0x03C21282, b'\0\0')
    before = startup.cpu.snapshot()
    with pytest.raises(Trap, match='startup-power'):
        release(startup)
    assert startup.cpu.snapshot() == before
    assert startup.keypad.pressed == {(4, 0)}
    assert not startup.startup_power_key.released


@pytest.mark.parametrize('value', [None, 1, 'true'])
def test_auto_power_on_requires_boolean(value):
    with pytest.raises(ValueError, match='auto_power_on must be a boolean'):
        replace(OT715Profile(), auto_power_on=value)
