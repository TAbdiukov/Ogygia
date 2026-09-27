"""Strict OT-715 LCD port writes and external original driver instructions."""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot715.display import (LCDWriteBus, LCD_COMMAND_PORT, LCD_DATA_PORT, LCD_PORT_PAGE_SIZE,
                           LCD_PANEL_DESCRIPTOR, OT715Display, OT715Window,
                           CANDIDATE_FRAMEBUFFER, SURFACE_SIZE)
from ot715.input import Keypad
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


def test_lcd_ports_preserve_width_value_order_and_bound_diagnostics():
    traces = []
    bus = LCDWriteBus(lambda category, event, **row: traces.append((category, event, row)),
                      context=lambda: dict(pc=0x03CF1272, state='Thumb', mode=0x13, emulated_time=17))
    bus.write(LCD_COMMAND_PORT, 1, 0)
    bus.write(LCD_COMMAND_PORT, 1, 7)
    for value in range(1024):
        bus.write(LCD_DATA_PORT, 2, value)
    state = bus.snapshot()
    assert state['writes'] == 1026 and state['data_bytes'] == 2048
    assert state['command_bytes'] == 2 and state['widths'] == {1: 2, 2: 1024}
    assert len(state['recent']) == 64 and state['recent'][-1]['value'] == 1023
    assert state['recent'][-1]['width'] == 2 and state['recent'][-1]['emulated_time'] == 17
    assert len([row for row in traces if row[0] == 'lcd']) < 32
    assert len([row for row in traces if row[0] == 'lcd_bytes']) == 1026


@pytest.mark.parametrize('address,width', [(LCD_COMMAND_PORT, 4), (LCD_DATA_PORT, 4),
                                         (LCD_COMMAND_PORT + 1, 1), (LCD_DATA_PORT + 2, 2),
                                         (LCD_DATA_PORT + 0xFFF, 1)])
def test_lcd_padding_lanes_and_unevidenced_word_stores_trap(address, width):
    bus = LCDWriteBus()
    with pytest.raises(Trap, match='Unsupported OT715 LCD write'):
        bus.write(address, width, 0)
    assert bus.writes == 0


@pytest.mark.parametrize('address,width', [(LCD_COMMAND_PORT, 1), (LCD_DATA_PORT, 2)])
def test_lcd_writes_do_not_manufacture_readback_status(address, width):
    bus = LCDWriteBus()
    bus.write(address, width, 0x12)
    with pytest.raises(Trap, match='no panel status or ID value is established'):
        bus.read(address, width)
    assert bus.read_attempts == 1


@pytest.fixture
def original_driver():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.load_image(Path(filename), format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'fixture driver RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture payload/stack/return', 'rwx', 0))
    transfers = []
    bus = LCDWriteBus(lambda category, event, **row:
                      transfers.append(row) if category == 'lcd_bytes' else None,
                      context=machine.context)
    for port in (LCD_COMMAND_PORT, LCD_DATA_PORT):
        machine.map_device(port, LCD_PORT_PAGE_SIZE, bus, 'OT715 LCD test port')

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'returned')
        uc.emu_stop()

    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)

    def call(entry, *arguments):
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, 0x00100001)
        for register, value in enumerate(arguments):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(entry | 1)
        assert machine.run(1, quantum=10000) == 'returned'
        assert machine.cpu.reg(13) == 0x00100FF0
        return machine.cpu.reg(0)

    machine.call = call
    return machine, bus, transfers


@pytest.mark.parametrize('callback', [0x03CF1268, 0x03CF03EC])
def test_external_original_byte_callback_sends_high_then_low_at_same_data_port(original_driver, callback):
    machine, bus, transfers = original_driver
    machine.write(0x00100100, struct.pack('<2H', 0x1234, 0xABCD))
    assert machine.call(callback, LCD_DATA_PORT, 0x00100100, 2) == 2
    assert [(row['address'], row['width'], row['value']) for row in transfers] == [
        (LCD_DATA_PORT, 1, value) for value in (0x12, 0x34, 0xAB, 0xCD)]
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('swap', [False, True])
def test_external_original_halfword_callback_preserves_architectural_store_width(original_driver, swap):
    machine, bus, transfers = original_driver
    machine.write(0x00100100, struct.pack('<2H', 0x1234, 0xABCD))
    machine.write(0x0307DF8C, bytes([swap]))
    assert machine.call(0x03CF03BC, LCD_DATA_PORT, 0x00100100, 2) == 2
    assert [(row['width'], row['value']) for row in transfers] == [
        (2, value) for value in ((0x3412, 0xCDAB) if swap else (0x1234, 0xABCD))]


def test_external_original_panel_initialization_and_boolean_control_write_only(original_driver):
    machine, bus, transfers = original_driver
    # Fixture caller supplies a bounded zero configuration, not replacement
    # firmware code. The real driver and callback execute all port stores.
    machine.w32(0x0307DF5C, 0x00100100)
    assert machine.call(0x03CEFD7C) == 0
    commands = [row['value'] for row in transfers if row['port'] == 'command']
    assert commands == [byte for word in (0, 0, 0, 0, 3, 1, 2, 4, 5, 7)
                        for byte in (word >> 8, word & 255)]
    transfers.clear()
    assert machine.call(0x03CF0120, 1) == 0
    assert [(row['port'], row['value']) for row in transfers] == [
        ('command', 0), ('command', 7), ('data', 0), ('data', 1)]
    assert bus.read_attempts == 0
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def test_external_lcd_descriptor_ports_callback_and_dimension_bytes(original_driver):
    machine, bus, transfers = original_driver
    assert machine.u32(0x03CF13A8 + 0x44) == 0x03CF1269
    assert machine.u32(0x03CF13A8 + 0x54) == 0x03CF13A0
    assert machine.read(0x03CF13A0, 8) == struct.pack('<2I', LCD_COMMAND_PORT, LCD_DATA_PORT)
    # These dimensions belong to this panel descriptor. They do not prove the
    # separate 030DA06C application surface should be rendered as 100x150.
    assert machine.read(0x03CF13A8 + 0x58, 4) == bytes([100, 150, 2, 4])


def test_external_bulk_draw_advances_logical_x_for_contiguous_gram_words(original_driver):
    machine, bus, transfers = original_driver
    machine.w32(0x030005B0, 0x03CF13A8)
    machine.write(0x0308079F, b'\x01')
    machine.write(0x030005B8, bytes([12, 6, 0, 0, 1]))
    machine.write(0x00100100, struct.pack('<3H', 0x0123, 0x4567, 0x89AB))
    assert machine.call(0x03C1AD20, 0x00100100, 3, 1, 3) == 0
    assert machine.read(0x030005B8, 1) == bytes([15])
    words = [(transfers[n]['port'], transfers[n]['value'] << 8 | transfers[n + 1]['value'])
             for n in range(0, len(transfers), 2)]
    assert words == [('command', 0x11), ('data', (99 - 12) * 32 + 17),
                     ('command', 0x10), ('data', 0x3FFF), ('command', 0x12),
                     ('data', 0x0123), ('data', 0x4567), ('data', 0x89AB)]
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def command(bus, number, value=None):
    for byte in (number >> 8, number & 255):
        bus.write(LCD_COMMAND_PORT, 1, byte)
    if value is not None:
        for byte in (value >> 8, value & 255):
            bus.write(LCD_DATA_PORT, 1, byte)


def observed_bus(tmp_path):
    display = OT715Display(tmp_path, dump_frames=False)
    bus = LCDWriteBus()
    bus.attach_display(display, selected_panel=lambda: LCD_PANEL_DESCRIPTOR)
    command(bus, 5, 4)
    return display, bus


def test_gram_mask_cursor_and_capture_do_not_read_guest_memory(tmp_path):
    display, bus = observed_bus(tmp_path)
    address = 99 * 32 + 17  # x=0, first y=6; eight visible pixels.
    command(bus, 0x11, address)
    command(bus, 0x10, 0)
    command(bus, 0x12)
    bus.write(LCD_DATA_PORT, 2, 0x1B1B)
    bus.write(LCD_DATA_PORT, 2, 0xE4E4)
    assert bus.cursor == address - 64
    assert display.source == 'lcd_gram' and display.screen().size == (100, 150)
    assert display.snapshot()['lcd_written_pixels'] == 16
    display.capture_if_dirty(lambda *args: pytest.fail('controller capture must not read a guest MMIO port'))
    image = display.frames['main'].image
    assert [image.getpixel((0, y)) for y in range(6, 14)] == [255, 170, 85, 0] * 2
    assert [image.getpixel((1, y)) for y in range(6, 14)] == [0, 85, 170, 255] * 2
    command(bus, 0x11, address)
    command(bus, 0x10, 0xFCFF)  # Only y=9's two bits are writable.
    command(bus, 0x12)
    bus.write(LCD_DATA_PORT, 2, 0)
    assert bus.gram[address] == 0x181B
    display.capture_if_dirty(lambda *args: pytest.fail('no guest readback'))
    assert display.frames['main'].image.getpixel((0, 9)) == 255
    assert display.frames['main'].image.getpixel((0, 8)) == 85
    with pytest.raises(Trap, match='no panel status'):
        bus.read(LCD_DATA_PORT, 2)


def test_masked_or_outside_panel_rows_do_not_select_a_frame_and_wrap_is_unknown(tmp_path):
    display, bus = observed_bus(tmp_path)
    command(bus, 0x11, 99 * 32 + 18)
    command(bus, 0x10, 0x0FFF)  # y=-2,-1 only; outside the glass.
    command(bus, 0x12)
    bus.write(LCD_DATA_PORT, 2, 0xFFFF)
    assert display.source == 'ram_surface' and not display.dirty
    command(bus, 0x11, 0)  # x=99, y=142..149
    command(bus, 0x10, 0xFFFC)
    command(bus, 0x12)
    bus.write(LCD_DATA_PORT, 2, 3)
    assert display.snapshot()['lcd_written_pixels'] == 1
    assert display.lcd_raw[-1] & 3 == 3
    with pytest.raises(Trap, match='wrap unknown'):
        bus.write(LCD_DATA_PORT, 2, 3)
    assert bus.gram_writes == 2


def test_unevidenced_panel_protocol_is_raw_and_partial_words_are_not_guessed(tmp_path):
    display = OT715Display(tmp_path, dump_frames=False)
    panel = [0x03CF1340]
    bus = LCDWriteBus()
    bus.attach_display(display, selected_panel=lambda: panel[0])
    bus.write(LCD_COMMAND_PORT, 1, 0x15)
    bus.write(LCD_DATA_PORT, 1, 0xFF)
    assert not bus.registers and not display.dirty
    panel[0] = LCD_PANEL_DESCRIPTOR
    command(bus, 0x12)
    with pytest.raises(Trap, match='cursor mode'):
        bus.write(LCD_DATA_PORT, 2, 0)
    bus.write(LCD_COMMAND_PORT, 1, 0)
    with pytest.raises(Trap, match='incomplete'):
        bus.write(LCD_DATA_PORT, 1, 0)
    assert not display.dirty


def test_live_ram_surface_remains_separate_after_controller_frame_selection(tmp_path):
    display, bus = observed_bus(tmp_path)
    command(bus, 0x11, 0)
    command(bus, 0x10, 0xFFFC)
    command(bus, 0x12)
    bus.write(LCD_DATA_PORT, 2, 3)
    display.capture_if_dirty(lambda *args: pytest.fail('no guest readback'))
    display.bind_surface(0x030A0000)
    display.observe_write(0x030A0000 + SURFACE_SIZE - 1, 1)
    assert not display.dirty and display.screen().size == (100, 150)
    assert display.ram_surface.framebuffer == 0x030A0000
    assert display.screen().framebuffer == LCD_DATA_PORT and display.write_count == 1


def test_ot_window_uses_actual_controller_geometry_without_resizing_host_controls(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    display, bus = observed_bus(tmp_path)
    display.observe_write(CANDIDATE_FRAMEBUFFER, 1, 0)
    display.capture_if_dirty(lambda address, width: bytes(width))
    window = OT715Window(display, Keypad(), scale=2)
    try:
        assert window.lcd_rect.size == (320, 208)
        host_size = window.screen.get_size()
        command(bus, 0x11, 0)
        command(bus, 0x10, 0xFFFC)
        command(bus, 0x12)
        bus.write(LCD_DATA_PORT, 2, 3)
        display.capture_if_dirty(lambda *args: pytest.fail('no guest readback'))
        window.present()
        assert window.lcd_rect.size == (200, 300)
        assert window.screen.get_size() == host_size
    finally:
        window.close()


@pytest.fixture
def original_observed_panel(original_driver, tmp_path):
    machine, bus, transfers = original_driver
    display = OT715Display(tmp_path, dump_frames=False)
    display.attach(machine)
    machine.w32(0x030005B0, LCD_PANEL_DESCRIPTOR)
    machine.w32(0x0307DF5C, 0x00100200)
    bus.attach_display(display, selected_panel=lambda: machine.u32(0x030005B0))
    assert machine.call(0x03CEFD7C) == 0
    assert bus.registers == {3: 0x100, 1: 0, 2: 0, 4: 0, 5: 4, 7: 0}
    return machine, bus, display


def test_external_native_bulk_draw_updates_real_gram_words_and_pixel_bounds(original_observed_panel):
    machine, bus, display = original_observed_panel
    machine.write(0x0308079F, b'\x01')
    machine.write(0x030005B8, bytes([12, 6, 0, 0, 1]))
    machine.write(0x00100100, struct.pack('<3H', 0x0000, 0x4000, 0xC000))
    assert machine.call(0x03C1AD20, 0x00100100, 3, 1, 3) == 0
    display.capture_if_dirty(machine.read)
    assert [display.frames['main'].image.getpixel((x, 6)) for x in range(12, 15)] == [255, 170, 0]
    assert display.snapshot()['lcd_written_pixels'] == 3
    assert machine.milestones['MILESTONE_FIRST_FRAMEBUFFER_WRITE']
    assert bus.registers[0x10] == 0x3FFF and bus.gram_writes == 3
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def test_external_native_window_masks_preserve_adjacent_pixels(original_observed_panel):
    machine, bus, display = original_observed_panel
    # First fill one complete vertical word, then a one-pixel native window.
    assert machine.call(0x03CF01A4, 5, 6, 5, 13) == 0
    assert bus.registers[0x10] == 0
    assert machine.call(0x03CF040E) == 0
    machine.write(0x00100100, struct.pack('<H', 0xFFFF))
    assert machine.call(0x03CF1268, LCD_DATA_PORT, 0x00100100, 1) == 1
    assert machine.call(0x03CF01A4, 5, 9, 5, 9) == 0
    assert bus.registers[0x10] == 0xFCFF
    assert machine.call(0x03CF040E) == 0
    machine.write(0x00100100, bytes(2))
    assert machine.call(0x03CF1268, LCD_DATA_PORT, 0x00100100, 1) == 1
    display.capture_if_dirty(machine.read)
    assert [display.frames['main'].image.getpixel((5, y)) for y in range(6, 14)] == [0, 0, 0, 255, 0, 0, 0, 0]
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('x,y,expected', [(99, 149, 0), (100, 149, 8), (99, 150, 8)])
def test_external_native_bulk_draw_rejects_coordinates_outside_panel(original_observed_panel, x, y, expected):
    machine, bus, display = original_observed_panel
    machine.write(0x0308079F, b'\x01')
    machine.write(0x030005B8, bytes([x, y, 0, 0, 1]))
    machine.write(0x00100100, struct.pack('<H', 3))
    assert machine.call(0x03C1AD20, 0x00100100, 1, 1, 1) == expected
    assert bus.gram_writes == (1 if expected == 0 else 0)
    assert display.dirty == (expected == 0)
    if expected == 0:
        assert display.lcd_raw[-1] & 3 == 3 and display.snapshot()['lcd_written_pixels'] == 1
