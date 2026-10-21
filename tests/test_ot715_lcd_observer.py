"""The compiled LCD observer preserves the ordinary controller's full state."""
import random

import pytest

from ot715.display import LCDWriteBus, OT715Display, LCD_DATA_PORT, LCD_PANEL_DESCRIPTOR
from ot715.lcd_observer import get_observer


class Events:
    def __init__(self):
        self.rows = []

    def __call__(self, category, event, **fields):
        self.rows.append((category, event, fields))


@pytest.fixture
def observer():
    instance = get_observer()
    if instance is None:
        pytest.skip('optional compiled LCD controller observer is unavailable')
    return instance


def bus_at(directory):
    events = Events()
    display = OT715Display(directory, events, dump_frames=False)
    bus = LCDWriteBus(events, context=lambda: {})
    bus.attach_display(display, selected_panel=lambda: LCD_PANEL_DESCRIPTOR)
    bus._panel = LCD_PANEL_DESCRIPTOR
    bus.registers = {5: 4, 0x10: 0}
    bus.command, bus.cursor = 0x12, 99*32+17
    bus.write(LCD_DATA_PORT, 2, 0)
    assert display.source == 'lcd_gram'
    events.rows.clear()
    return bus


def identity(bus):
    display = bus.display
    return (bus.snapshot(), dict(bus._partial), dict(bus.gram), bytes(display.lcd_raw),
        display.lcd_writes, set(display.lcd_written_pixels), display.dirty,
        set(display.dirty_rows), display.snapshot(), bus.trace.rows)


def replay_python(bus, rows):
    for address, pc, cpsr, value, width, ticks in rows:
        bus._write(address, width, value, panel=LCD_PANEL_DESCRIPTOR,
            context=dict(pc=pc, state='Thumb' if cpsr & 32 else 'ARM', mode=cpsr & 31,
                         emulated_time=ticks, time_unit='board phase ticks'))


def test_stateful_masked_rows_hidden_edges_partial_bytes_and_neighbours_match(observer, tmp_path):
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    rng = random.Random(715)
    masks = (0, 0xFFFF, 0xAAAA, 0x5555, 0xFCFF, 1, 2, 0x8000, 0x4000)
    for band in range(19):
        for mask in (*masks, rng.randrange(65536)):
            partial = rng.choice((None, rng.randrange(256)))
            for bus in (slow, native):
                bus.cursor = 99*32+band
                bus.registers[0x10] = mask
                bus._partial = {} if partial is None else {'data': partial}
                bus.display.dirty = False
                bus.display.dirty_rows.clear()
                bus.trace.rows.clear()
            amount = rng.randrange(1, 201-int(partial is not None))
            rows = [(LCD_DATA_PORT, 0x03CF1272+8*(index & 1),
                     0x33 if index & 1 else 0xA0000033, rng.randrange(256), 1, 53+index//31)
                    for index in range(amount)]
            replay_python(slow, rows)
            assert observer.replay(native, rows, 'board phase ticks') == len(rows)
            assert identity(native) == identity(slow)


def test_trace_exception_keeps_original_per_byte_publication_boundary(observer, tmp_path):
    slow, native = bus_at(tmp_path/'slow'), bus_at(tmp_path/'native')
    rows = [(LCD_DATA_PORT, 0x03CF1272, 0x33, 0x12, 1, 53),
            (LCD_DATA_PORT, 0x03CF127A, 0x33, 0x34, 1, 53)]
    def raising(original):
        class RaisingEvents:
            rows = original.rows

            def __call__(self, category, event, **fields):
                original(category, event, **fields)
                if category == 'lcd_bytes' and fields['value'] == 0x34:
                    raise RuntimeError('trace observation failed')
        return RaisingEvents()

    for bus in (slow, native):
        bus.trace = raising(bus.trace)
    with pytest.raises(RuntimeError, match='trace observation failed'):
        replay_python(slow, rows)
    with pytest.raises(RuntimeError, match='trace observation failed'):
        observer.replay(native, rows, 'board phase ticks')
    assert identity(native) == identity(slow)
