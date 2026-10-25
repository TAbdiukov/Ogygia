"""Filtered compiled trace accounting retains every canonical diagnostic."""
from collections import Counter, deque
import sys

import pytest

from ot715.display import LCDWriteBus, OT715Display, LCD_DATA_PORT, LCD_PANEL_DESCRIPTOR
from ot715.lcd_observer import get_observer
from phoneemu.trace import Trace


BYTE_KEY = ('lcd_bytes', 'port_write', None, LCD_DATA_PORT, None)
SAMPLE_KEY = ('lcd', 'port_write_sample', None, LCD_DATA_PORT, None)


@pytest.fixture
def observer():
    instance = get_observer()
    if instance is None or instance._filtered is None:
        pytest.skip('optional compiled filtered LCD trace observer is unavailable')
    return instance


def bus_at(directory, *, categories='bootstrap,assertion,cpu,poll', trace_class=Trace):
    quiet = lambda *args, **kwargs: None
    display = OT715Display(directory, quiet, dump_frames=False)
    bus = LCDWriteBus(quiet, context=lambda: {})
    bus.attach_display(display, selected_panel=lambda: LCD_PANEL_DESCRIPTOR)
    bus._panel = LCD_PANEL_DESCRIPTOR
    bus.registers = {5: 4, 0x10: 0}
    bus.command, bus.cursor = 0x12, 99*32+17
    bus.write(LCD_DATA_PORT, 2, 0)
    bus.cursor = 99*32+17
    bus.trace = trace_class(directory, categories)
    display.trace = bus.trace
    return bus


def rows(count=200):
    return [(LCD_DATA_PORT, 0x03CF1272+8*(index & 1),
             0x33 if index & 1 else 0xA0000033, (index*37) & 255, 1, 53+index//31)
            for index in range(count)]


def replay_python(bus, captured):
    for address, pc, cpsr, value, width, ticks in captured:
        bus._write(address, width, value, panel=LCD_PANEL_DESCRIPTOR,
            context=dict(pc=pc, state='Thumb' if cpsr & 32 else 'ARM', mode=cpsr & 31,
                         emulated_time=ticks, time_unit='board phase ticks'))


def identity(bus):
    trace, display = bus.trace, bus.display
    trace.file.flush()
    return (bus.snapshot(), dict(bus._partial), dict(bus.gram), bytes(display.lcd_raw),
        display.lcd_writes, set(display.lcd_written_pixels), display.dirty,
        set(display.dirty_rows), trace.seq, list(trace.recent),
        [list(row) for row in trace.recent], dict(trace.counts), dict(trace.suppressed),
        (trace.directory/'trace.jsonl').read_bytes())


@pytest.mark.parametrize('initial', [0, 99, 100, 9999, 10000, (1 << 80)+9999, -2])
def test_filtered_counts_suppression_recent_row_order_and_unbounded_seq_match(observer, tmp_path, initial):
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    for bus in (slow, native):
        bus.trace.seq = (1 << 100)+7
        bus.trace.counts[BYTE_KEY] = initial
        bus.trace.counts[SAMPLE_KEY] = initial
        bus.trace.suppressed[str(BYTE_KEY)] = 1 << 90
        bus.data_writes = 99
    captured = rows()
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert identity(native) == identity(slow)
    assert native.trace.counts[BYTE_KEY] == initial+len(captured)
    assert not (native.trace.directory/'trace.jsonl').read_bytes()
    assert list(native.trace.recent[-1]) == [
        'seq', 'category', 'event', 'address', 'width', 'value', 'port', 'sequence',
        'port_count', 'pc', 'state', 'mode', 'emulated_time', 'time_unit']


@pytest.mark.parametrize('categories', [None, 'lcd', 'lcd_bytes', 'lcd,lcd_bytes'])
def test_selected_lcd_categories_keep_original_trace_file_bytes(observer, tmp_path, categories):
    slow = bus_at(tmp_path/'slow', categories=categories)
    native = bus_at(tmp_path/'native', categories=categories)
    captured = rows(120)
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert identity(native) == identity(slow)
    assert (native.trace.directory/'trace.jsonl').read_bytes()


def test_direct_optional_entry_also_rejects_selected_categories_before_mutation(observer, tmp_path):
    slow = bus_at(tmp_path/'slow', categories='lcd_bytes')
    native = bus_at(tmp_path/'native', categories='lcd_bytes')
    captured = rows(120)
    replay_python(slow, captured)
    assert observer.native.ot715_lcd_observer_replay_filtered_trace(
        native, captured, 'board phase ticks', native.trace) == len(captured)
    assert identity(native) == identity(slow)


def test_canonical_filtered_trace_selects_optional_entry_and_old_helper_entry_remains_usable(observer, tmp_path, monkeypatch):
    called = []
    original = observer._filtered
    def filtered(*args):
        called.append(args[-1])
        return original(*args)
    monkeypatch.setattr(observer, '_filtered', filtered)
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    captured = rows(100)
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert called == [native.trace] and identity(native) == identity(slow)
    other = bus_at(tmp_path/'older')
    assert observer.native.ot715_lcd_observer_replay(other, captured, 'board phase ticks') == len(captured)
    assert identity(other) == identity(slow)


def test_filtered_companion_avoids_python_trace_frames_while_retaining_each_diagnostic(observer, tmp_path):
    native = bus_at(tmp_path/'native')
    captured = rows(100)
    called = []
    code = Trace.__call__.__code__
    def profile(frame, event, arg):
        if event == 'call' and frame.f_code is code:
            called.append(frame)
    previous = sys.getprofile()
    try:
        sys.setprofile(profile)
        assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    finally:
        sys.setprofile(previous)
    assert not called
    assert native.trace.counts[BYTE_KEY] == len(captured)
    assert native.trace.seq > len(captured) and len(native.trace.recent) == 64


def test_old_companion_without_new_export_uses_original_three_argument_replay(observer, tmp_path, monkeypatch):
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    monkeypatch.setattr(observer, '_filtered', None)
    captured = rows(100)
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert identity(native) == identity(slow)


def test_custom_trace_subclass_retains_each_original_callable_observation(observer, tmp_path, monkeypatch):
    class Custom(Trace):
        def __init__(self, *args):
            super().__init__(*args)
            self.observed = []
        def __call__(self, category, event, **fields):
            self.observed.append((category, event, dict(fields)))
            return super().__call__(category, event, **fields)
    slow = bus_at(tmp_path/'slow', trace_class=Custom)
    native = bus_at(tmp_path/'native', trace_class=Custom)
    monkeypatch.setattr(observer, '_filtered', lambda *args: pytest.fail('specialized custom trace'))
    captured = rows(100)
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert identity(native) == identity(slow)
    assert native.trace.observed == slow.trace.observed


def test_replaced_canonical_call_keeps_python_callback_and_exception_boundary(observer, tmp_path, monkeypatch):
    original = Trace.__call__
    observed = []
    def changed(self, category, event, **fields):
        observed.append((category, event, fields['value']))
        original(self, category, event, **fields)
        if category == 'lcd_bytes' and fields['value'] == 37:
            raise RuntimeError('injected canonical trace')
    monkeypatch.setattr(Trace, '__call__', changed)
    monkeypatch.setattr(observer, '_filtered', lambda *args: pytest.fail('specialized replaced trace'))
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    captured = rows(10)
    with pytest.raises(RuntimeError, match='injected canonical trace'):
        replay_python(slow, captured)
    first = list(observed)
    observed.clear()
    with pytest.raises(RuntimeError, match='injected canonical trace'):
        observer.replay(native, captured, 'board phase ticks')
    assert observed == first and identity(native) == identity(slow)


@pytest.mark.parametrize('injected', ['counter', 'suppressed', 'recent', 'categories', 'sequence'])
def test_noncanonical_trace_fields_use_original_path(observer, tmp_path, monkeypatch, injected):
    class CustomCounter(Counter):
        pass
    class CustomDeque(deque):
        pass
    class CustomInt(int):
        pass
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    for bus in (slow, native):
        if injected == 'counter':
            bus.trace.counts = CustomCounter()
        elif injected == 'suppressed':
            bus.trace.suppressed = CustomCounter()
        elif injected == 'recent':
            bus.trace.recent = CustomDeque(maxlen=64)
        elif injected == 'categories':
            bus.trace.categories = frozenset(('cpu',))
        else:
            bus.trace.seq = CustomInt(7)
    monkeypatch.setattr(observer, '_filtered', lambda *args: pytest.fail('specialized injected fields'))
    captured = rows(100)
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert identity(native) == identity(slow)


def test_injected_counter_value_keeps_original_addition_semantics(observer, tmp_path):
    observed = []
    class CustomInt(int):
        def __add__(self, other):
            observed.append((int(self), other))
            return int(self)+other
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    for bus in (slow, native):
        bus.trace.counts[BYTE_KEY] = CustomInt(99)
    captured = rows(100)
    replay_python(slow, captured)
    first = list(observed)
    observed.clear()
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert observed == first == [(99, 1)] and identity(native) == identity(slow)


def test_injected_recent_eviction_keeps_original_python_mutation_order(observer, tmp_path):
    class OnEviction:
        def __init__(self, trace):
            self.trace = trace
        def __del__(self):
            self.trace.seq = 1000
            self.trace.categories.add('lcd_bytes')
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    for bus in (slow, native):
        bus.trace.recent = deque((OnEviction(bus.trace),), maxlen=1)
    captured = rows(100)
    replay_python(slow, captured)
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert identity(native) == identity(slow)


def test_injected_category_subclass_retains_original_comparisons(observer, tmp_path, monkeypatch):
    observed = []
    class CustomCategory(str):
        __hash__ = str.__hash__
        def __eq__(self, other):
            observed.append(str(other))
            return str.__eq__(self, other)
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    for bus in (slow, native):
        bus.trace.categories = {CustomCategory('lcd_bytes')}
    monkeypatch.setattr(observer, '_filtered', lambda *args: pytest.fail('specialized injected category'))
    captured = rows(100)
    replay_python(slow, captured)
    first = list(observed)
    observed.clear()
    assert observer.replay(native, captured, 'board phase ticks') == len(captured)
    assert observed == first and identity(native) == identity(slow)
