"""Original source-latch, factory-filter and physical-key startup decisions."""
from itertools import product
from types import MappingProxyType

import pytest

from ot715 import factory_resources
from ot715.devices import Devices
from ot715.input import Keypad
from ot715.interrupts import InterruptController
from ot715.timers import Timers
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401
from test_ot715_startup_key_resource import timed_call, unchanged_image


LATCH = 0x0600080C
SOURCES = 0x03084318
FINAL_FLAGS = 0x030808EE
CONTACT = (4, 0)


@pytest.fixture
def startup_source(request, monkeypatch):
    # A board configuration input, not a changed guest result or instruction.
    # Instantiate the ABI only after choosing the missing factory byte, so
    # the adapter's own typed-data guards still validate every native getter.
    capability = request.param
    fields = dict(factory_resources.ALLOWED_FIELDS)
    board = dict(fields[0x13])
    board[1] = bytes((capability,))
    fields[0x13] = MappingProxyType(board)
    monkeypatch.setattr(factory_resources, 'ALLOWED_FIELDS', MappingProxyType(fields))
    machine = request.getfixturevalue('abi')
    assert open_tag(machine, 0x13) == 0

    # These are the unmodified original vector/gate routines copied by reset.
    # The isolated fixture has no scheduler; its ordinary inhibit flag keeps
    # the native gate-release helper from scheduling nonexistent tasks.
    machine.memory.map(MemoryRegion(0, 0x3000, 'original gates and fixture globals', 'rwx', 0))
    machine.write(0, machine.firmware.data[0x200000:0x201000])
    machine.w32(0x25D8, 1)
    irq = InterruptController()
    keypad = Keypad(context=machine.context, irq=irq.set_line)
    timers = Timers()
    bus = Devices(machine)
    bus.route(0x06000820, 0x06000822, keypad)
    bus.route(0x06000824, 0x06000826, keypad)
    machine.map_device(0x06000000, 0x1000, bus, 'source latch and actual keypad')
    machine.map_device(0x06002000, 0x1000, irq, 'original critical-section gates')
    machine.map_device(0x0600D000, 0x1000, timers, 'native keypad settling timer')
    yield machine, bus, keypad, timers, irq
    unchanged_image(machine)


def halfword(machine, address):
    return int.from_bytes(machine.read(address, 2), 'little')


def native_call(board, entry):
    machine, _, _, timers, irq = board
    assert timed_call(machine, timers, entry) == 'returned'
    assert machine.cpu.reg(13) == 0x00100FF0
    assert irq.gate_depth == 0


@pytest.mark.parametrize('startup_source,latch,held', list(product((0, 1), (0, 0x10), (False, True))),
                         indirect=['startup_source'])
def test_native_startup_requires_latch_capability_and_configured_contact(startup_source, latch, held):
    machine, bus, keypad, timers, _ = startup_source
    bus.reset_values[LATCH] = (latch, 4)
    keypad.set_matrix(*CONTACT, held)
    native_call(startup_source, 0x03C211DC)
    assert halfword(machine, SOURCES) == latch
    latch_reads = [row for row in bus.recent if row['address'] == LATCH]
    assert len(latch_reads) == 1
    assert (latch_reads[0]['pc'], latch_reads[0]['width'], latch_reads[0]['value']) == (
        0x03C21204, 2, latch)

    native_call(startup_source, 0x03C21240)
    capability = factory_resources.ALLOWED_FIELDS[0x13][1][0]
    accepted = bool(latch and capability and held)
    assert halfword(machine, SOURCES) == (0x10 if accepted else 0)
    assert halfword(machine, FINAL_FLAGS) == 0
    reads_before_conversion = keypad.reads
    native_call(startup_source, 0x03C1CBA0)
    assert halfword(machine, FINAL_FLAGS) == int(accepted)
    if accepted:
        assert keypad.reads > reads_before_conversion > 0
        assert timers.ticks > 0
        assert machine.factory_fallback.read_ids['0x130d'] == 2
    else:
        assert keypad.reads == reads_before_conversion
    assert keypad.drive == 0


@pytest.mark.parametrize('startup_source', [1], indirect=True)
def test_native_conversion_rechecks_contact_after_source_filter(startup_source):
    machine, bus, keypad, _, _ = startup_source
    bus.reset_values[LATCH] = (0x10, 4)
    keypad.set_matrix(*CONTACT, True)
    native_call(startup_source, 0x03C211DC)
    native_call(startup_source, 0x03C21240)
    assert halfword(machine, SOURCES) == 0x10
    keypad.set_matrix(*CONTACT, False)
    reads = keypad.reads
    native_call(startup_source, 0x03C1CBA0)
    assert keypad.reads > reads
    assert halfword(machine, SOURCES) == 0x10
    assert halfword(machine, FINAL_FLAGS) == 0
    assert machine.factory_fallback.read_ids['0x130d'] == 2


@pytest.mark.parametrize('startup_source', [1], indirect=True)
def test_native_source_uses_retained_value_instead_of_cold_latch(startup_source):
    machine, bus, _, _, _ = startup_source
    bus.reset_values[LATCH] = (0x10, 4)
    machine.write(0x03000580, b'\x40\0')
    native_call(startup_source, 0x03C211DC)
    assert halfword(machine, SOURCES) == 0x40
    assert halfword(machine, FINAL_FLAGS) == 0x20
    assert halfword(machine, 0x03000580) == 0
    assert not any(row['address'] == LATCH for row in bus.recent)
