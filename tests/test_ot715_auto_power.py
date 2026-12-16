"""Virtual startup supplies only OT board inputs and preserves strict mode."""
from dataclasses import replace

import pytest

from ot715.input import KEY_CONTACTS, KEY_LOGICAL_CODES
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.startup import StartupPowerKey
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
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


@pytest.fixture(params=['python', 'native'])
def startup(firmware, tmp_path, request):
    return OT715Machine(firmware, output_dir=tmp_path, native_hooks=request.param)


def ready(machine):
    # Unit-test observation boundary; integration tests execute the producer.
    machine.cpu.branch(StartupPowerKey.RELEASE_PC | 1)
    machine.cpu.set_reg(0, 0)
    machine.cpu.set_reg(13, 0x03075900)
    machine.write(0x03080010, b'\1\0')
    machine.write(0x0308001D, b'\x19')
    machine.w32(StartupPowerKey.CURRENT_TASK, 0x16E0)
    machine.tasks.append(dict(tcb=0x16E0, entry=StartupPowerKey.UI_ENTRY, handle=7,
                              stack_base=0x03074000, stack_size=0x2000))
    machine.w32(0x03075924, 0x03DC3743)


def release(machine):
    machine.startup_power_key._release(machine.uc, StartupPowerKey.RELEASE_PC, 2, None)


def test_automatic_release_preserves_cpu_and_unrelated_host_keys(startup):
    ready(startup)
    startup.keypad.set_key('1', True)
    before = startup.cpu.snapshot()
    ram = startup.read(0x03000000, 0x200000)
    release(startup)
    assert startup.cpu.snapshot() == before
    assert startup.read(0x03000000, 0x200000) == ram
    assert startup.keypad.pressed == {(2, 3)}
    assert startup.keypad.held_keys == {'1'}
    assert startup.keypad.pending_events & 1
    assert startup.startup_power_key.released
    transitions = startup.keypad.transitions
    release(startup)
    assert startup.keypad.transitions == transitions


@pytest.mark.parametrize('invalid', ['arm', 'wrong-pc', 'no-held-cache', 'wrong-code',
                                   'changed-code', 'changed-ui-code', 'rejected-key',
                                   'counter-not-reset', 'foreign-task', 'foreign-entry',
                                   'wrong-stack', 'wrong-caller', 'missing-power-contact'])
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
    elif invalid == 'changed-code':
        startup.write(0x03C21282, b'\0\0')
    elif invalid == 'changed-ui-code':
        startup.write(0x03DB4C7C, b'\0\0')
    elif invalid == 'rejected-key':
        startup.cpu.set_reg(0, 0x10003C00)
    elif invalid == 'counter-not-reset':
        startup.write(0x03080011, b'\x08')
    elif invalid == 'foreign-task':
        startup.w32(StartupPowerKey.CURRENT_TASK, 0x16A0)
    elif invalid == 'foreign-entry':
        startup.tasks[0]['entry'] = 0x03D4DA33
    elif invalid == 'wrong-stack':
        startup.cpu.set_reg(13, 0x03073900)
    elif invalid == 'wrong-caller':
        startup.w32(0x03075924, 0x03DC3745)
    elif invalid == 'missing-power-contact':
        startup.keypad.set_matrix(*StartupPowerKey.CONTACT, False)
    before = startup.cpu.snapshot()
    contacts = startup.keypad.pressed.copy()
    with pytest.raises(Trap, match='startup-power'):
        release(startup)
    assert startup.cpu.snapshot() == before
    assert startup.keypad.pressed == contacts
    assert not startup.startup_power_key.released


def test_original_early_release_site_now_keeps_startup_contact_held(startup):
    ready(startup)
    startup.cpu.branch(0x03C25803)
    # Execute the real first instruction at the former release boundary. A
    # premature release hook would drop the contact and publish an IRQ here.
    transitions = startup.keypad.transitions
    startup.cpu.run(1)
    assert startup.keypad.transitions == transitions
    assert startup.keypad.pressed == {(4, 0)}
    assert not startup.startup_power_key.released


@pytest.mark.parametrize('key', ['1', 'down'])
def test_original_ui_acceptance_releases_actual_contact_once(startup, key):
    ready(startup)
    startup.write(0x03080011, b'\x09')
    startup.write(0x03084118, b'\xff\xff')  # Native inactive retry timer.
    startup.keypad.set_key(key, True)
    if key == 'down':
        startup.write(0x0308001D, bytes((KEY_LOGICAL_CODES[key],)))
    transitions = startup.keypad.transitions
    returns = []

    def returned(uc, address, size, data):
        returns.append((startup.cpu.reg(0), startup.read(0x03080010, 2)))
        assert not startup.startup_power_key.released

    def accepted(uc, address, size, data):
        startup.pending = ('stop', 'accepted_startup_key')
        uc.emu_stop()

    hooks = [startup._code_hook(returned, 0x03DB4C7A),
             startup._code_hook(accepted, 0x03DB4C94)]
    startup.cpu.branch(0x03DB4C77)
    try:
        assert startup.run(1, quantum=128) == 'accepted_startup_key'
    finally:
        for hook in hooks:
            startup.uc.hook_del(hook)
    assert returns == [(0, b'\1\0')]
    assert startup.cpu.reg(15) == 0x03DB4C94
    assert startup.cpu.reg(13) == 0x03075900
    assert startup.startup_power_key.released
    assert startup.keypad.pressed == KEY_CONTACTS[key]
    assert startup.keypad.pending_events & 1
    assert startup.keypad.transitions == transitions + 1
    assert startup.read(0x03080010, 2) == b'\1\0'
    assert_virtual_nor_views(startup)


def test_cold_boot_accepts_native_startup_after_repeated_down_taps(firmware, tmp_path):
    releases = []

    def trace(category, event, **fields):
        if event == 'startup_power_key_released':
            releases.append(fields['cached_key'])

    machine = OT715Machine(firmware, trace=trace, output_dir=tmp_path, fresh_nvram=True,
                           audio_config={'enabled': False, 'playback': False})
    # These physical transitions leave Down cached even after the host key is up.
    for opportunity in range(5000):
        if opportunity >= 3000 and (opportunity - 3000) % 101 == 0:
            machine.keypad.set_key('down', (opportunity - 3000) % 202 == 0)
        assert machine.run(1) == 'budget_exhausted'
        if releases:
            break

    assert releases == [KEY_LOGICAL_CODES['down']]
    assert machine.startup_power_key.released
    assert not machine.keypad.pressed and not machine.keypad.held_keys
    assert machine.run(32) == 'budget_exhausted'
    assert releases == [KEY_LOGICAL_CODES['down']]


@pytest.mark.parametrize('value', [None, 1, 'true'])
def test_auto_power_on_requires_boolean(value):
    with pytest.raises(ValueError, match='auto_power_on must be a boolean'):
        replace(OT715Profile(), auto_power_on=value)
