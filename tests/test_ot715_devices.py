"""Unknown OT-715 bus activity stays observable and causally bounded."""
from types import SimpleNamespace

import pytest

from ot715.devices import Devices
from phoneemu.errors import Trap
from phoneemu.savestates import StateGraph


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


class CountedRoutes(list):
    def __init__(self):
        super().__init__()
        self.lookups = 0

    def __iter__(self):
        self.lookups += 1
        return super().__iter__()


def test_cached_route_still_calls_device_and_records_every_transaction(bus):
    device, events = bus
    device.routes = CountedRoutes()
    transactions = []
    peripheral = SimpleNamespace(
        read=lambda address, width: transactions.append(('read', address, width)) or len(transactions),
        write=lambda address, width, value: transactions.append(('write', address, width, value)))
    device.route(UNKNOWN, UNKNOWN + 4, peripheral)
    assert device.read(UNKNOWN, 2) == 1
    assert device.read(UNKNOWN, 2) == 2
    device.write(UNKNOWN, 2, 0xABCD)
    assert device.read(UNKNOWN, 2) == 4
    assert device.routes.lookups == 1
    assert transactions == [('read', UNKNOWN, 2), ('read', UNKNOWN, 2),
                            ('write', UNKNOWN, 2, 0xABCD), ('read', UNKNOWN, 2)]
    assert len(device.recent) == len(events) == 4
    assert (device.reads, device.writes) == (3, 1)


@pytest.mark.parametrize('reverse', [False, True])
def test_route_cache_preserves_first_overlap_and_crossing_precedence(bus, reverse):
    device, _ = bus
    narrow, broad = object(), object()
    routes = [(UNKNOWN + 2, UNKNOWN + 4, narrow), (UNKNOWN, UNKNOWN + 8, broad)]
    for route in reversed(routes) if reverse else routes:
        device.route(*route)
    expected = broad if reverse else narrow
    for _ in range(2):
        assert device._device(UNKNOWN + 2, 2) is expected
        assert device._device(UNKNOWN, 1) is broad
        assert device._device(UNKNOWN + 4, 4) is broad
        assert device._device(UNKNOWN + 8, 1) is None
        if reverse:
            assert device._device(UNKNOWN, 4) is broad
        else:
            # The earlier partial overlap must reject this wider transaction,
            # even though a later route could contain all its bytes.
            with pytest.raises(Trap, match='crosses device boundary'):
                device._device(UNKNOWN, 4)


def test_route_added_after_shadow_access_takes_ownership_without_stale_miss(bus):
    device, _ = bus
    device.write(UNKNOWN, 2, 0xABCD)
    assert device.read(UNKNOWN, 2) == 0xABCD
    assert device._route_cache == {(UNKNOWN, 2): None}
    first = SimpleNamespace(read=lambda address, size: 7)
    device.route(UNKNOWN, UNKNOWN + 2, first)
    assert device.read(UNKNOWN, 2) == 7
    second = SimpleNamespace(read=lambda address, size: 9)
    device.route(UNKNOWN, UNKNOWN + 4, second)
    assert device.read(UNKNOWN, 2) == 7
    assert device.read(UNKNOWN + 2, 2) == 9
    with pytest.raises(Trap, match='crosses device boundary'):
        device.read(UNKNOWN, 4)
    assert device.shadow == {UNKNOWN: 0xCD, UNKNOWN + 1: 0xAB}


def test_route_cache_is_bounded_and_does_not_retain_crossing_accesses(bus):
    device, _ = bus
    peripheral = object()
    count = device.ROUTE_CACHE_LIMIT + 20
    device.route(UNKNOWN, UNKNOWN + count, peripheral)
    for offset in range(count):
        assert device._device(UNKNOWN + offset, 1) is peripheral
    assert len(device._route_cache) == device.ROUTE_CACHE_LIMIT
    expected = device._route_cache.copy()
    for offset in range(count):
        assert device._device(UNKNOWN + count + offset, 1) is None
    for width in (2, 4, 8):
        with pytest.raises(Trap, match='crosses device boundary'):
            device._device(UNKNOWN - 1, width)
    assert device._route_cache == expected
    # Saturation affects only performance; uncached mapped accesses still work.
    assert device._device(UNKNOWN + count - 1, 1) is peripheral


def test_cached_no_device_result_keeps_unknown_guards_shadow_and_width_semantics(bus):
    device, events = bus
    device.routes = CountedRoutes()
    for _ in range(3):
        with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
            device.read(UNKNOWN, 2)
    assert device.routes.lookups == 1
    assert device._route_cache == {(UNKNOWN, 2): None}
    device.write(UNKNOWN, 2, 0xABCD)
    assert device.read(UNKNOWN, 2) == 0xABCD
    device.write(UNKNOWN + 1, 1, 0x12)
    assert device.read(UNKNOWN, 2) == 0x12CD
    # The ownership cache cannot supply bytes outside the retained write span.
    with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
        device.read(UNKNOWN, 4)
    assert device._route_cache[(UNKNOWN, 4)] is None
    assert device.routes.lookups == 3
    assert device.shadow == {UNKNOWN: 0xCD, UNKNOWN + 1: 0x12}
    assert all(not row['known'] for _, _, row in events)
    assert device.writes == 2 and device.reads == 6
    device.route(UNKNOWN + 2, UNKNOWN + 4, object())
    assert not device._route_cache
    for _ in range(2):
        with pytest.raises(Trap, match='crosses device boundary'):
            device.read(UNKNOWN, 4)
    assert (UNKNOWN, 4) not in device._route_cache
    assert device.routes.lookups == 5


def test_flushing_write_counter_retains_original_archive_field(bus):
    device, _ = bus
    device.write(UNKNOWN, 2, 0xABCD)
    device.writes = 123
    adapter = SimpleNamespace(CLASSES=('ot715.devices.Devices',),
        EXCLUDED={'Devices': ('machine', '_gate_reads', '_repeat_writes')})
    graph = StateGraph(adapter)
    saved = dict(root=graph.encode(device), nodes=graph.nodes)
    node = saved['nodes'][0]
    assert node['attrs']['writes'] == 123 and '_writes' not in node['attrs']
    restored = Devices(device.machine)
    StateGraph(adapter).restore(restored, saved, graph.blobs)
    assert vars(restored)['writes'] == restored.writes == 123
    restored.write(UNKNOWN, 2, 0x1234)
    assert restored.writes == 124 and restored.read(UNKNOWN, 2) == 0x1234


@pytest.mark.parametrize('trace_mmio', [False, True])
def test_compact_history_preserves_original_context_without_per_access_dicts(trace_mmio):
    events = []
    position = [0x03C01234, 0x33]
    machine = SimpleNamespace(cpu=SimpleNamespace(execution_position=lambda: tuple(position)),
        time=42, host_clock=None,
        context=lambda: pytest.fail('compact recording must not allocate a context dict'),
        trace=lambda category, event, **fields: events.append((category, event, fields)))
    device = Devices(machine, trace_mmio=trace_mmio)
    device.route(UNKNOWN, UNKNOWN + 2,
                 SimpleNamespace(read=lambda address, size: 0x1234))
    for _ in range(8):
        assert device.read(UNKNOWN, 2) == 0x1234
    expected = dict(operation='read', address=UNKNOWN, width=2, value=0x1234,
        repeat=8, known=True, pc=position[0], state='Thumb', mode=0x13,
        emulated_time=42, time_unit='deterministic device ticks')
    # Captures retain the context of each transaction rather than using the
    # time/state at which the diagnostic ring is subsequently requested.
    position[:] = [0x03C05678, 0xD2]
    machine.time, machine.host_clock = 100, object()
    assert device.last_access == expected
    assert device.snapshot()['recent'][-1] == expected
    assert all(isinstance(record, tuple) for record in device._recent)
    assert [row[2]['repeat'] for row in events] == ([1, 2, 3, 4, 8] if trace_mmio else [])
    device.read(UNKNOWN, 2)
    assert device.last_access == dict(expected, pc=position[0], state='ARM',
        mode=0x12, repeat=1, emulated_time=100, time_unit='board phase ticks')


def test_disabled_known_mmio_trace_keeps_polling_warning_and_blocker(bus):
    device, events = bus
    device.trace_mmio = False
    device.route(UNKNOWN, UNKNOWN + 2, SimpleNamespace(read=lambda address, size: 0x20))
    key = (0x03C01234, UNKNOWN, 2)
    device.polls[key] = (0x20, 4095)
    assert device.read(UNKNOWN, 2) == 0x20
    assert events[-1][0:2] == ('poll', 'repeated_read')
    assert events[-1][2]['repeat'] == 4096
    device.polls[key] = (0x20, 65535)
    with pytest.raises(Trap, match='polling blocker.*0x03c01234'):
        device.read(UNKNOWN, 2)
    assert device.last_access['repeat'] == 65536


def test_unknown_transactions_remain_observed_when_known_mmio_trace_is_disabled(bus):
    device, events = bus
    device.trace_mmio = False
    device.write(UNKNOWN, 2, 0x3456)
    assert device.read(UNKNOWN, 2) == 0x3456
    with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
        device.read(UNKNOWN + 2, 2)
    assert [(event[2]['operation'], event[2]['value']) for event in events] == [
        ('write', 0x3456), ('read', 0x3456), ('read', None)]


def test_cached_history_appends_keep_the_same_bounded_ring(bus):
    device, _ = bus
    device.write(UNKNOWN, 2, 0x20)
    device.read(UNKNOWN, 2)
    row = device.last_access
    for count in range(2, 100):
        device.record_cached(dict(row, repeat=count))
    assert len(device.recent) == 64
    assert [entry['repeat'] for entry in device.recent] == list(range(36, 100))


@pytest.mark.parametrize('selection', [None, 0, 1, 'false'])
def test_mmio_trace_selection_requires_a_boolean(bus, selection):
    with pytest.raises(ValueError, match='must be boolean'):
        Devices(bus[0].machine, trace_mmio=selection)
