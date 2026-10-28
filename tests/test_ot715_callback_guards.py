"""Current callback/route ownership stays authoritative without guard generators."""
from types import SimpleNamespace

import pytest

from ot715.interrupts import InterruptController
from ot715.irq_gate_reads import IRQGateReads
from ot715.snapshot_latch import SnapshotLatch


def latch(current, original):
    result = object.__new__(SnapshotLatch)
    result._lcd_callbacks = original
    result._lcd_signature = lambda: current
    return result


@pytest.mark.parametrize('changed', range(7))
def test_board_guard_checks_every_live_identity(changed):
    expected = tuple(object() for _ in range(7))
    adapter = latch(expected, expected)
    assert adapter._board_callbacks_valid()
    current = list(expected)
    current[changed] = object()
    adapter._lcd_signature = lambda: tuple(current)
    assert not adapter._board_callbacks_valid()


def test_board_guard_evaluates_entire_signature_before_comparison():
    calls = []

    class Observed:
        def __init__(self, name):
            self.name = name

        def __getattribute__(self, name):
            if name not in ('name', '__dict__'):
                calls.append((object.__getattribute__(self, 'name'), name))
            return object.__getattribute__(self, name)

    display = Observed('display')
    display.observe_lcd_word = lambda: None
    lcd = Observed('lcd')
    lcd.read = lambda: None
    lcd.write = lambda: None
    lcd.trace = lcd.context = lcd.selected_panel = None
    lcd.display = display
    adapter = object.__new__(SnapshotLatch)
    adapter.machine = SimpleNamespace(lcd_bus=lcd)
    adapter._lcd_callbacks = (object(),) * 7
    assert not adapter._board_callbacks_valid()
    assert calls == [('lcd', field) for field in
        ('read', 'write', 'trace', 'context', 'selected_panel', 'display', 'display')
    ] + [('display', 'observe_lcd_word')]


@pytest.mark.parametrize('current,original,expected', [
    ((), (), True), ((None,), (None, object()), True),
    ((None, object()), (None,), True), ((object(),), (None,), False),
])
def test_replaced_signature_retains_iterable_zip_fallback(current, original, expected):
    adapter = latch(iter(current), original)
    assert adapter._board_callbacks_valid() is expected


def test_board_guard_without_original_does_not_call_replaced_helper():
    adapter = latch(None, None)
    adapter._lcd_signature = lambda: pytest.fail('unowned signature was inspected')
    assert not adapter._board_callbacks_valid()


def irq_guard():
    irq = InterruptController()
    visits = []

    def route(address, width):
        visits.append((address, width))
        return irq

    result = object.__new__(IRQGateReads)
    result.machine = SimpleNamespace(irq=irq, trace=None, _input_trace=None,
        devices=SimpleNamespace(_device=route))
    return result, irq, visits


@pytest.mark.parametrize('method', ('read', 'write', 'sync_gate_counter'))
def test_status_guard_rechecks_replaced_methods_before_routes(method):
    adapter, irq, visits = irq_guard()
    assert adapter._status_bindings_valid()
    assert visits == [(address, 2) for address in adapter.STATUS]
    visits.clear()
    setattr(irq, method, lambda *args: None)
    assert not adapter._status_bindings_valid()
    assert visits == []


@pytest.mark.parametrize('changed', range(2))
def test_status_guard_checks_both_live_routes_in_order(changed):
    adapter, irq, visits = irq_guard()

    def route(address, width):
        visits.append((address, width))
        return object() if address == adapter.STATUS[changed] else irq

    adapter.machine.devices._device = route
    assert not adapter._status_bindings_valid()
    assert visits == [(address, 2) for address in adapter.STATUS[:changed+1]]


@pytest.mark.parametrize('addresses', [(), (0x060028A8,), (1, 2, 3)])
def test_status_guard_keeps_replaced_address_sequence_fallback(addresses):
    adapter, _, visits = irq_guard()
    adapter.STATUS = addresses
    assert adapter._status_bindings_valid()
    assert visits == [(address, 2) for address in addresses]


def test_status_guard_reads_custom_address_property_once_after_method_checks(monkeypatch):
    adapter, irq, _ = irq_guard()
    visits = []
    addresses = (1, 2, 3)

    class ObservedStatus(IRQGateReads):
        @property
        def STATUS(self):
            visits.append('status')
            return addresses

    observed = object.__new__(ObservedStatus)
    observed.machine = adapter.machine

    def route(address, width):
        visits.append((address, width))
        return irq

    observed.machine.devices._device = route
    assert observed._status_bindings_valid()
    assert visits == ['status', (1, 2), (2, 2), (3, 2)]
    visits.clear()
    irq.write = lambda *args: None
    assert not observed._status_bindings_valid()
    assert visits == []
    monkeypatch.delattr(InterruptController, 'read')
    with pytest.raises(AttributeError):
        observed._status_bindings_valid()
    assert visits == []


def test_status_guard_rechecks_trace_and_passive_callback_authority():
    adapter, irq, _ = irq_guard()
    adapter.machine._input_trace = lambda *args: None
    assert not adapter._status_bindings_valid()

    class PassiveTrace:
        deferred_events = True

    adapter.machine.trace = irq.trace = PassiveTrace()
    assert adapter._status_bindings_valid()
    adapter.machine.trace = PassiveTrace()
    assert not adapter._status_bindings_valid()
