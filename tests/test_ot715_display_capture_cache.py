"""LCD duplicate-store and native GUI normalization semantics."""
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
import zipfile

import pytest

import ot715.display as module
from ot715.display import OT715Display, GUI_DESCRIPTOR, GUI_OWNER, GUI_NATIVE_BYTES
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715 import state
from phoneemu.savestates import load_state, save_state
from phoneemu.memory import MemoryRegion
from test_ot715_lcd_bus import command
from test_ot715_gui_surface import native_gui  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


LCD_ADDRESS = (99 << 5) | 18


def test_single_bit_mask_keeps_original_bus_commands_cursor_gram_and_history(tmp_path):
    display = OT715Display(tmp_path, dump_frames=False)
    bus = module.LCDWriteBus()
    bus.attach_display(display, selected_panel=lambda: module.LCD_PANEL_DESCRIPTOR)
    command(bus, 5, 4)
    command(bus, 0x11, LCD_ADDRESS)
    command(bus, 0x10, 0)
    command(bus, 0x12)
    bus.write(module.LCD_DATA_PORT, 2, 0xFFFF)
    display.capture_if_dirty(lambda *args: pytest.fail('no guest read'))
    command(bus, 0x11, LCD_ADDRESS)
    command(bus, 0x10, 0xFF7F)  # One bit of y2's 2-bit pixel is writable.
    command(bus, 0x12)
    bus.write(module.LCD_DATA_PORT, 2, 0)
    display.capture_if_dirty(lambda *args: pytest.fail('no guest read'))
    snapshot = bus.snapshot()
    visible = bytes(display.lcd_raw)
    coverage = set(display.lcd_written_pixels)
    command(bus, 0x11, LCD_ADDRESS)
    command(bus, 0x12)
    bus.write(module.LCD_DATA_PORT, 2, 0)  # Real transfer repeats unchanged bits.
    assert not display.dirty
    assert display.frames['main'].image.getpixel((0, 2)) == 170
    assert bytes(display.lcd_raw) == visible and display.lcd_written_pixels == coverage
    assert bus.gram[LCD_ADDRESS] == 0xFF7F
    assert bus.cursor == LCD_ADDRESS - 32
    assert bus.registers[0x10] == 0xFF7F and bus.command == 0x12
    final = bus.snapshot()
    assert final['gram_writes'] == 3 and final['writes'] == 33
    assert final['widths'] == {1: 30, 2: 3}
    assert final['command_writes'] == 18 and final['data_writes'] == 15
    assert final['stream_sha256'] != snapshot['stream_sha256']
    assert len(final['recent']) == 33


def test_equal_visible_word_preserves_coverage_counter_milestone_without_redraw(tmp_path):
    marks = []
    display = OT715Display(tmp_path, dump_frames=False)
    display._core = SimpleNamespace(mark=lambda *args, **kwargs: marks.append((args, kwargs)))
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xFFFF)
    display.capture_if_dirty(lambda *args: pytest.fail('LCD capture must not read guest RAM'))
    initial = bytes(display.lcd_raw)
    frame = display.frames['main']
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xFFFF)
    assert bytes(display.lcd_raw) == initial
    assert display.lcd_writes == 2
    assert len(display.lcd_written_pixels) == 6
    assert len(marks) == 2
    assert not display.dirty and not display.dirty_rows
    assert display.capture_if_dirty(lambda *args: pytest.fail('no capture expected')) is None
    assert display.counts['main'] == 1 and display.frames['main'] is frame


def test_masked_change_only_dirties_changed_visible_rows_and_keeps_other_pixels(tmp_path):
    display = OT715Display(tmp_path, dump_frames=False)
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xFFFF)
    display.capture_if_dirty(lambda *args: pytest.fail('no guest read'))
    display.observe_lcd_word(LCD_ADDRESS, 0xFF3F, 0x00C0)
    assert display.dirty and display.dirty_rows == {2}
    display.capture_if_dirty(lambda *args: pytest.fail('no guest read'))
    image = display.frames['main'].image
    assert image.getpixel((0, 2)) == 255
    assert all(image.getpixel((0, y)) == 0 for y in (0, 1, 3, 4, 5))
    display.observe_lcd_word(LCD_ADDRESS, 0xFF3F, 0x0030)
    assert not display.dirty and not display.dirty_rows
    assert display.lcd_writes == 3


def test_hidden_or_zero_mask_does_not_select_source_but_first_visible_zero_does(tmp_path):
    display = OT715Display(tmp_path, dump_frames=False)
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xF000)
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0)
    assert display.source == 'ram_surface' and not display.dirty
    assert display.lcd_writes == 2 and not display.lcd_written_pixels
    display.observe_lcd_word(LCD_ADDRESS, 0, 0xFFFF)
    assert display.source == 'lcd_gram' and display.dirty
    assert display.dirty_rows == set(range(6))
    display.capture_if_dirty(lambda *args: pytest.fail('no guest read'))
    assert display.frames['main'].image.getextrema() == (255, 255)
    # New evidence of a zero in another column updates coverage, not pixels.
    display.observe_lcd_word(LCD_ADDRESS - 32, 0, 0xFFFF)
    assert len(display.lcd_written_pixels) == 12 and not display.dirty


def test_equal_word_does_not_clear_previous_dirty_rows_or_skip_source_switch(tmp_path):
    display = OT715Display(tmp_path, dump_frames=False)
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xFFFF)
    rows = set(display.dirty_rows)
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xFFFF)
    assert display.dirty and display.dirty_rows == rows
    display.capture_if_dirty(lambda *args: pytest.fail('no guest read'))
    display.source = 'ram_surface'
    display.screens['main'] = display.ram_surface
    display.observe_lcd_word(LCD_ADDRESS, 0xFFFF, 0xFFFF)
    assert display.source == 'lcd_gram' and display.dirty
    assert display.dirty_rows == rows


def watch_decoder(monkeypatch):
    calls = []
    original = module.decode_gui_surface
    def decode(raw):
        calls.append(bytes(raw))
        return original(raw)
    monkeypatch.setattr(module, 'decode_gui_surface', decode)
    return calls


def test_identical_gui_bytes_reuse_normalization_but_keep_shared_capture_trace(native_gui, monkeypatch):
    core, display, surface, call = native_gui
    decodes = watch_decoder(monkeypatch)
    events = []
    display.trace = lambda *args, **kwargs: events.append((args, kwargs))
    first = display.capture(core.read)
    frame = display.frames['main']
    second = display.capture(core.read)
    assert first == second and len(decodes) == 1
    assert display.counts['main'] == 2 and display.changed['main'] == 1
    assert display.frames['main'] is frame
    rows = [row for args, row in events if args == ('lcd', 'frame')]
    assert [row['number'] for row in rows] == [1, 2]
    assert [row['changed'] for row in rows] == [True, False]
    assert all(row['bytes'] == 3750 and row['framebuffer'] == surface for row in rows)
    # Broad host-write generations still run the original ownership guard,
    # but unchanged owned descriptor and native bytes remain equivalent.
    core.write(0x030F0000, b'unrelated host write')
    display.capture(core.read)
    assert len(decodes) == 1 and display.counts['main'] == 3


def test_gui_changed_native_bytes_and_palette_redecode(native_gui, monkeypatch):
    core, display, surface, call = native_gui
    decodes = watch_decoder(monkeypatch)
    display.capture(core.read)
    core.write(surface, b'\x00\x04')
    display.capture(core.read)
    assert len(decodes) == 2 and display.frames['main'].image.getpixel((0, 0)) == 170
    descriptor = replace(display.gui_surface,
        format=replace(display.gui_surface.format, palette=(0, 85, 170, 255)))
    display.gui_surface = descriptor
    display.screens['main'] = descriptor
    display.capture(core.read)
    assert len(decodes) == 3 and display.frames['main'].image.getpixel((0, 0)) == 85


def test_gui_pointer_and_owned_descriptor_change_cannot_reuse_previous_cache(native_gui, monkeypatch):
    core, display, surface, call = native_gui
    decodes = watch_decoder(monkeypatch)
    display.capture(core.read)
    # A new owner may legitimately reuse exactly the same pixel allocation.
    core.write(GUI_OWNER, b'\x57\x00')
    core.write(GUI_DESCRIPTOR + 0x40, b'\x57\x00')
    display.capture(core.read)
    assert len(decodes) == 2
    core.write(GUI_DESCRIPTOR, (surface + 0x1000).to_bytes(4, 'little'))
    display.capture(core.read)
    assert len(decodes) == 3
    assert display.gui_surface.framebuffer == surface + 0x1000
    core.write(GUI_OWNER, b'\xFF\xFF')
    assert display.capture(lambda *args: pytest.fail('released GUI may not be read')) is None
    assert display._gui_capture_native is None and display._gui_capture_packed is None


def test_source_switch_and_close_discard_native_normalization(native_gui, monkeypatch):
    core, display, surface, call = native_gui
    decodes = watch_decoder(monkeypatch)
    display.capture(core.read)
    display.observe_lcd_word(LCD_ADDRESS, 0, 0xFFFF)
    assert display._gui_capture_native is None and display._gui_capture_packed is None
    display.capture(core.read)
    assert len(decodes) == 1 and display.source == 'lcd_gram'
    display.close()
    assert display._gui_capture_descriptor is None


def test_equal_valued_remapped_storage_must_revalidate_and_redecode(native_gui, monkeypatch):
    core, display, surface, call = native_gui
    decodes = watch_decoder(monkeypatch)
    display.capture(core.read)
    original = next(region for region in core.memory.descriptors if region.base == 0x03000000)
    raw = core.read(original.base, original.size)
    generation = core.memory.host_write_generation
    core.memory.unmap(original.base)
    replacement = MemoryRegion(original.base, original.size, original.name,
        original.permissions, original.fill, original.cache_policy)
    core.memory.map(replacement)
    core.uc.mem_write(original.base, raw)
    assert core.memory.host_write_generation == generation
    assert replacement == original and replacement is not original
    display.capture(core.read)
    assert len(decodes) == 2 and display.changed['main'] == 1


def test_complete_state_excludes_cache_and_rebuilds_from_owned_guest_bytes(firmware, tmp_path, monkeypatch):
    machine = OT715Machine(firmware, output_dir=tmp_path/'source',
        profile=OT715Profile(auto_power_on=False), read_only_nvram=True,
        audio_config=dict(playback=False, wav_dump=False))
    clone = None
    try:
        surface = 0x030200D8
        descriptor = bytearray(0x54)
        descriptor[:4] = surface.to_bytes(4, 'little')
        descriptor[8:14] = bytes((100, 150, 0, 1, 0, 0))
        descriptor[0x40:0x45] = bytes((0x56, 0, 0xFF, 1, 1))
        machine.write(GUI_DESCRIPTOR, descriptor)
        machine.write(module.GUI_HANDLE, b'\x00\x01')
        machine.write(GUI_OWNER, b'\x56\x00')
        machine.write(surface, b'\x00\x04')
        machine.display.refresh_surface()
        machine.display.capture_if_dirty(machine.read)
        expected = machine.display.frames['main'].raw
        # This deliberate host-cache poison is never guest RAM or frame data.
        machine.display._gui_capture_native = b'private stale cache sentinel'
        machine.display._gui_capture_packed = bytes([0xFF]) * 3750
        path = tmp_path/'gui-cache.ppst'
        save_state(machine, path)
        with zipfile.ZipFile(path) as archive:
            for entry in archive.namelist():
                if entry.endswith('.json'):
                    assert b'private stale cache sentinel' not in archive.read(entry)
                    assert b'_gui_capture_native' not in archive.read(entry)
        decodes = watch_decoder(monkeypatch)
        clone = load_state(machine, path)
        assert decodes and clone.display.frames['main'].raw == expected
        assert clone.display._gui_capture_native == clone.read(surface, GUI_NATIVE_BYTES)
        assert clone.display.frames['main'].image.getpixel((0, 0)) == 170
        assert sha256(clone.read(0x03A00000, len(clone.firmware.data))).hexdigest() == clone.firmware.sha256
    finally:
        if clone is not None:
            state.dispose(clone)
        state.dispose(machine)
