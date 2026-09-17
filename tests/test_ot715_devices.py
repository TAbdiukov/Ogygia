"""Unknown OT-715 bus activity stays observable and causally bounded."""
from types import SimpleNamespace

import pytest

from ot715.devices import Devices
from phoneemu.errors import Trap


UNKNOWN = 0x0600F000


@pytest.fixture
def bus():
    events = []
    machine = SimpleNamespace(
        cpu=SimpleNamespace(reg=lambda number: 0x03C01234),
        trace=lambda category, event, **fields: events.append((category, event, fields)),
        context=lambda: dict(pc=0x03C01234, state='Thumb', mode=0x13,
                             emulated_time=42, time_unit='deterministic device ticks'))
    return Devices(machine), events


def test_unknown_read_traps_and_trace_contains_original_execution_context(bus):
    device, events = bus
    with pytest.raises(Trap, match='Unknown OT715 MMIO read.*0x03c01234.*0x0600f000.*width=2'):
        device.read(UNKNOWN, 2)
    category, event, fields = events[-1]
    assert (category, event) == ('mmio', 'access')
    assert fields == dict(operation='read', address=UNKNOWN, width=2, value=None,
        repeat=1, known=False, pc=0x03C01234, state='Thumb', mode=0x13,
        emulated_time=42, time_unit='deterministic device ticks')


def test_unknown_write_shadow_preserves_mixed_access_widths_without_filling_neighbors(bus):
    device, events = bus
    device.write(UNKNOWN, 4, 0x11223344)
    device.write(UNKNOWN + 1, 1, 0xAA)
    assert device.read(UNKNOWN, 4) == 0x1122AA44
    assert device.read(UNKNOWN + 1, 2) == 0x22AA
    assert device.read(UNKNOWN + 3, 1) == 0x11
    with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
        device.read(UNKNOWN + 3, 2)
    writes = [fields for _, _, fields in events if fields['operation'] == 'write']
    assert [(row['address'], row['width'], row['value']) for row in writes] == [
        (UNKNOWN, 4, 0x11223344), (UNKNOWN + 1, 1, 0xAA)]


def test_poll_reads_are_counted_and_throttled_then_real_write_restarts_count(bus):
    device, events = bus
    device.write(UNKNOWN, 2, 0x20)
    for _ in range(8):
        assert device.read(UNKNOWN, 2) == 0x20
    repeats = [fields['repeat'] for _, _, fields in events if fields['operation'] == 'read']
    assert repeats == [1, 2, 3, 4, 8]
    assert device.snapshot()['recent'][-1]['repeat'] == 8
    device.write(UNKNOWN, 2, 0x21)
    assert device.read(UNKNOWN, 2) == 0x21
    assert events[-1][2]['repeat'] == 1


def test_unchanging_retained_register_produces_bounded_poll_diagnostic(bus):
    device, events = bus
    device.write(UNKNOWN, 2, 0x20)
    # Seed the already-observed count to test the boundary without a busy test.
    device.polls[(0x03C01234, UNKNOWN, 2)] = (0x20, 4095)
    device.read(UNKNOWN, 2)
    assert events[-1][0:2] == ('poll', 'repeated_read')
    device.polls[(0x03C01234, UNKNOWN, 2)] = (0x20, 65535)
    with pytest.raises(Trap, match='polling blocker.*0x03c01234.*0x0600f000'):
        device.read(UNKNOWN, 2)


def test_routed_device_receives_original_width_and_unknown_neighbor_stays_strict(bus):
    device, events = bus
    transactions = []
    peripheral = SimpleNamespace(
        read=lambda address, width: transactions.append(('read', address, width)) or 0x1234,
        write=lambda address, width, value: transactions.append(('write', address, width, value)))
    device.route(UNKNOWN, UNKNOWN + 2, peripheral)
    device.write(UNKNOWN, 2, 0x3456)
    assert device.read(UNKNOWN, 2) == 0x1234
    assert transactions == [('write', UNKNOWN, 2, 0x3456), ('read', UNKNOWN, 2)]
    assert events[-1][2]['known']
    with pytest.raises(Trap, match='crosses device boundary'):
        device.read(UNKNOWN, 4)
    with pytest.raises(Trap, match='crosses device boundary'):
        device.write(UNKNOWN, 4, 0xFFFFFFFF)
    with pytest.raises(Trap, match='crosses device boundary'):
        device.write(UNKNOWN - 1, 2, 0xFFFF)
    assert len(transactions) == 2
    assert device.shadow == {}
    assert events[-1][2]['address'] == UNKNOWN - 1
    assert events[-1][2]['width'] == 2
    assert events[-1][2]['value'] == 0xFFFF
    assert events[-1][2]['pc'] == 0x03C01234
