"""Typed 130D data with the original resource and physical matrix scanner."""
import pytest

from ot715.factory_resources import ALLOWED_FIELDS, STARTUP_KEY_CODE
from ot715.input import Keypad
from ot715.timers import Timers
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def startup_key(abi):
    assert open_tag(abi, 0x13) == 0  # Native 2186E uses the zeroed global handle.
    keypad, timers = Keypad(context=abi.context), Timers()
    abi.map_device(0x06000000, 0x1000, keypad, 'native startup-key matrix')
    abi.map_device(0x0600D000, 0x1000, timers, 'native keypad settling delay')
    yield abi, keypad, timers


def unchanged_image(machine):
    assert_virtual_nor_views(machine)


def timed_call(machine, timers, entry, *args):
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    for register, value in enumerate(args):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(entry | 1)
    for _ in range(200):
        result = machine.run(1, quantum=100)
        if result != 'budget_exhausted':
            return result
        timers.advance(4)
    pytest.fail(f'Native startup-key code exceeded budget at {machine.cpu.reg(15):#x}')


def test_native_getter_and_length_supply_one_existing_logical_key(startup_key):
    machine, _, _ = startup_key
    assert ALLOWED_FIELDS[0x13][0x0D] == bytes((STARTUP_KEY_CODE,)) == b'\x19'
    assert machine.call(0x03C215BC, 0, 0x130D, 0x00100084) == 0
    pointer = machine.u32(0x00100084)
    assert machine.read(pointer, 1) == b'\x19'
    assert machine.call(0x03C21620, 0, 0x130D, 0x00100088) == 0
    assert machine.u32(0x00100088) == 1
    assert machine.read(0x03C46F7E, 25).index(STARTUP_KEY_CODE) == 4
    unchanged_image(machine)


@pytest.mark.parametrize('contact, expected', [(None, 0), ((4, 0), 1), ((3, 0), 0)])
def test_native_selected_key_scanner_returns_real_contact_state(startup_key, contact, expected):
    machine, keypad, timers = startup_key
    assert machine.call(0x03C215BC, 0, 0x130D, 0x00100084) == 0
    if contact is not None:
        keypad.set_matrix(*contact, True)
    assert timed_call(machine, timers, 0x03C0A9A4, STARTUP_KEY_CODE) == 'returned'
    assert machine.cpu.reg(0) == expected
    assert keypad.reads > 0 and keypad.writes > 0 and timers.ticks > 0
    assert keypad.drive == 0  # Original scanner restores drive lines.
    unchanged_image(machine)


def test_native_startup_with_no_contact_skips_held_key_event_path(startup_key):
    machine, keypad, timers = startup_key
    machine.write(0x03080010, b'\xff\xff')
    assert timed_call(machine, timers, 0x03C0A570) == 'returned'
    assert machine.read(0x03080010, 2) == b'\0\0'
    assert machine.factory_fallback.read_ids['0x130d'] == 1
    assert not keypad.pressed
    unchanged_image(machine)


def test_native_startup_with_selected_contact_reaches_real_repeat_scheduler(startup_key):
    machine, keypad, timers = startup_key
    keypad.set_matrix(4, 0, True)

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native_repeat_schedule')
        uc.emu_stop()

    hook = machine._code_hook(reached, 0x03C1F38C)
    try:
        assert timed_call(machine, timers, 0x03C0A570) == 'native_repeat_schedule'
    finally:
        machine.uc.hook_del(hook)
    assert machine.read(0x03080010, 1) == b'\1'
    assert machine.read(0x0308001D, 1) == b'\x19'
    assert machine.factory_fallback.read_ids['0x130d'] == 2
    unchanged_image(machine)


@pytest.mark.parametrize('address', [0x03C0A57A, 0x03C0A5F0, 0x03C0A9EC,
                                    0x03C0AA1C, 0x03C1CC36, 0x03C1CC50,
                                    0x03C46F79, 0x03C46F82])
def test_changed_native_consumer_or_key_table_stops_at_resource_lookup(startup_key, address):
    machine, _, _ = startup_key
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='0x130d native-code/matrix guard'):
        machine.call(0x03C215BC, 0, 0x130D, 0x00100084)


@pytest.mark.parametrize('length', [False, True])
def test_changed_synthetic_key_data_stops_getter_and_length(startup_key, length):
    machine, _, _ = startup_key
    assert machine.call(0x03C215BC, 0, 0x130D, 0x00100084) == 0
    machine.write(machine.u32(0x00100084), b'\xff')
    with pytest.raises(Trap, match='0x130d record differs'):
        machine.call(0x03C21620 if length else 0x03C215BC, 0, 0x130D, 0x00100088)


@pytest.mark.parametrize('value', [0x1A, 0xFE, 0xFF, 256])
def test_unknown_scanned_code_stops_before_native_out_of_bounds_row(startup_key, value):
    machine, _, timers = startup_key
    assert machine.call(0x03C215BC, 0, 0x130D, 0x00100084) == 0
    with pytest.raises(Trap, match='outside the original matrix'):
        timed_call(machine, timers, 0x03C0A9A4, value)


def test_code_mutation_after_getter_still_stops_before_matrix_scan(startup_key):
    machine, _, timers = startup_key
    assert machine.call(0x03C215BC, 0, 0x130D, 0x00100084) == 0
    machine.write(0x03C0AA1C, b'\0\0')
    with pytest.raises(Trap, match='0x130d native-code/matrix guard'):
        timed_call(machine, timers, 0x03C0A9A4, STARTUP_KEY_CODE)
