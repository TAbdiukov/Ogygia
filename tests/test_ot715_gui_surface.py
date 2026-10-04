"""The native main GUI surface is distinct from game RAM and LCD GRAM."""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot715.display import (OT715Display, GUI_DESCRIPTOR, GUI_HANDLE, GUI_OWNER,
                           GUI_NATIVE_BYTES, GUI_CODE_RANGES, FRAMEBUFFER_POINTER,
                           LCD_WIDTH, LCD_HEIGHT, decode_gui_surface)
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


def test_vertical_halfword_layout_all_pixels_hidden_rows_and_exact_extent():
    words = [0] * (GUI_NATIVE_BYTES // 2)
    # Hidden rows must not leak into the visible image.
    for x in range(100):
        words[x] = 0xF000
    for y in range(150):
        for x in range(100):
            pixel = (x + 3 * y) % 4
            words[((y + 2) // 8) * 100 + x] |= pixel << (14 - 2 * ((y + 2) % 8))
    packed = decode_gui_surface(struct.pack('<1900H', *words))
    assert len(packed) == 3750
    for y in range(150):
        for x in range(100):
            assert packed[y * 25 + x // 4] >> (6 - 2 * (x % 4)) & 3 == (x + 3 * y) % 4
    for size in (0, GUI_NATIVE_BYTES - 1, GUI_NATIVE_BYTES + 1):
        with pytest.raises(ValueError, match='Expected 3800'):
            decode_gui_surface(bytes(size))


@pytest.fixture(params=['python', 'auto'])
def native_gui(request, tmp_path):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original raw image')
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                       native_hooks=request.param)
    core.load_image(Path(filename), format='raw', base=0x03A00000)
    core.map_image(permissions='rx')
    core.memory.map(MemoryRegion(0x03000000, 0x200000, 'fixture initialized RAM', 'rw', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture return and stack', 'rwx', 0))
    surface = 0x030200D8
    descriptor = bytearray(0x54)
    struct.pack_into('<I', descriptor, 0, surface)
    descriptor[8:14] = bytes((100, 150, 0, 1, 0, 0))
    descriptor[0x40:0x45] = bytes((0x56, 0, 0xFF, 1, 1))
    core.write(GUI_DESCRIPTOR, descriptor)
    core.write(GUI_HANDLE, b'\x00\x01')
    core.write(GUI_OWNER, b'\x56\x00')
    display = OT715Display(tmp_path, dump_frames=False)
    display.attach(core)
    assert display.refresh_surface()

    def returned(uc, address, size, data):
        core.pending = ('stop', 'returned')
        uc.emu_stop()
    hook = core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)

    def call(entry, *args):
        core.cpu.set_reg(13, 0x00100FF0)
        core.cpu.set_reg(14, 0x00100001)
        for index, value in enumerate(args):
            core.cpu.set_reg(index, value)
        core.cpu.branch(entry | 1)
        assert core.run(1, quantum=10000) == 'returned'
        assert core.cpu.reg(13) == 0x00100FF0
        return core.cpu.reg(0)
    yield core, display, surface, call
    display.close()
    core.uc.hook_del(hook)


def test_descriptor_binding_captures_blank_without_claiming_native_pixels(native_gui):
    core, display, surface, call = native_gui
    assert display.source == 'gui_surface'
    assert display.screen().size == (100, 150)
    assert display.gui_writes == 0
    assert not core.milestones
    display.capture_if_dirty(core.read)
    assert display.frames['main'].image.getextrema() == (255, 255)
    assert not core.milestones
    assert display.snapshot()['gui_native_bytes'] == 3800
    assert not display.refresh_surface()


def test_original_native_pixel_writer_proves_pair_order_and_bounds(native_gui):
    core, display, surface, call = native_gui
    # Run the original format-context constructor, then the original pixel
    # writer. Fixture arguments replace no graphics routine or guest store.
    context = 0x03040000
    call(0x03C28B58, context, surface, LCD_WIDTH, LCD_HEIGHT + 2)
    display.capture_if_dirty(core.read)
    core.write(surface - 2, b'\xA5\x5A')
    core.write(surface + GUI_NATIVE_BYTES, b'\xC3\x3C')
    points = [(0, 0, 1), (99, 0, 2), (0, 5, 3), (0, 6, 2),
              (53, 80, 1), (99, 149, 3)]
    for x, y, value in points:
        call(0x03C3121E, context, x, y + 2, value)
    assert display.gui_writes == len(points)
    assert core.milestones['MILESTONE_FIRST_FRAMEBUFFER_WRITE']
    assert 'MILESTONE_RECOGNIZABLE_FRAME' not in core.milestones
    display.capture_if_dirty(core.read)
    image = display.frames['main'].image
    for x, y, value in points:
        assert image.getpixel((x, y)) == (255, 170, 85, 0)[value]
    assert image.getpixel((1, 0)) == 255
    assert core.read(surface - 2, 2) == b'\xA5\x5A'
    assert core.read(surface + GUI_NATIVE_BYTES, 2) == b'\xC3\x3C'
    assert int.from_bytes(core.read(surface, 2), 'little') == 0x0403
    assert int.from_bytes(core.read(surface + GUI_NATIVE_BYTES - 2, 2), 'little') == 3
    assert core.read(0x03A00000, len(core.firmware.data)) == core.firmware.data


def test_original_allocator_requests_exact_hidden_row_extent(native_gui):
    core, display, surface, call = native_gui
    display.close()
    core.write(GUI_DESCRIPTOR, bytes(0x54))
    core.write(0x03092B41, bytes((100,)))
    core.write(0x03092B40, bytes((150,)))
    rectangle = 0x03010000
    core.write(rectangle, bytes((100, 150, 0, 0)))
    seen = []
    def allocation(uc, address, size, data):
        seen.append((core.cpu.reg(1), core.cpu.reg(2)))
        core.pending = ('stop', 'allocator')
        uc.emu_stop()
    hook = core.uc.hook_add(UC_HOOK_CODE, allocation, begin=0x03C384A0, end=0x03C384A0)
    core.cpu.set_reg(0, GUI_HANDLE)
    core.cpu.set_reg(1, rectangle)
    core.cpu.set_reg(2, GUI_OWNER)
    core.cpu.set_reg(13, 0x00100FF0)
    core.cpu.branch(0x03C363A3)
    assert core.run(1, quantum=200) == 'allocator'
    assert seen == [(GUI_NATIVE_BYTES, GUI_DESCRIPTOR)]
    core.uc.hook_del(hook)


@pytest.mark.parametrize('address,value', [
    (GUI_HANDLE, b'\x01\x01'), (GUI_HANDLE + 1, b'\x02'),
    (GUI_DESCRIPTOR + 8, b'\x63'), (GUI_DESCRIPTOR + 9, b'\x97'),
    (GUI_DESCRIPTOR + 10, b'\x01'), (GUI_DESCRIPTOR + 11, b'\x00'),
    (GUI_DESCRIPTOR + 12, b'\x01'), (GUI_DESCRIPTOR + 13, b'\x01'),
    (GUI_DESCRIPTOR + 0x40, b'\x57'), (GUI_DESCRIPTOR + 0x43, b'\x00'),
    (GUI_DESCRIPTOR + 0x44, b'\x00'), (GUI_DESCRIPTOR + 0x51, b'\x01'),
    (GUI_DESCRIPTOR, struct.pack('<I', 0x03A200D8)),
    (GUI_DESCRIPTOR, struct.pack('<I', 0x03200000 - GUI_NATIVE_BYTES + 2)),
    (GUI_DESCRIPTOR, struct.pack('<I', 0x030200D9)),
])
def test_unknown_freed_or_unowned_descriptor_releases_without_guest_effect(native_gui, address, value):
    core, display, surface, call = native_gui
    core.write(address, value)
    assert display.refresh_surface()
    assert display.gui_surface is None and display._gui_hook is None
    assert display.source == 'ram_surface'
    assert display.gui_writes == 0 and not core.milestones
    assert core.read(address, len(value)) == value


def test_changed_original_format_code_declines_observation(native_gui):
    core, display, surface, call = native_gui
    address = GUI_CODE_RANGES[0][0]
    original = core.read(address, 1)
    core.memory.write_code(address, bytes((original[0] ^ 1,)))
    assert display.refresh_surface()
    assert display.gui_surface is None and not core.milestones


def test_gui_code_guard_caches_and_invalidates_after_host_write(native_gui):
    core, display, surface, call = native_gui
    reads = []
    original_read = core.read
    def counted(address, size):
        if any(start == address for start, _ in GUI_CODE_RANGES):
            reads.append(address)
        return original_read(address, size)
    core.read = counted
    assert display._gui_code_matches()
    assert display._gui_code_matches()
    assert not reads
    # Host changes anywhere invalidate the guard; each firmware range is
    # checked once, then subsequent native pixel stores reuse the result.
    core.write(surface, b'\x01\x00')
    assert display._gui_code_matches()
    assert len(reads) == len(GUI_CODE_RANGES)
    assert display._gui_code_matches()
    assert len(reads) == len(GUI_CODE_RANGES)
    address = GUI_CODE_RANGES[0][0]
    core.memory.write_code(address, bytes([original_read(address, 1)[0] ^ 1]))
    assert not display._gui_code_matches()


def test_gui_code_guest_store_invalidates_cached_guard(native_gui):
    core, display, surface, call = native_gui
    # The fixture's image is RX; this test explicitly allows a self-modifying
    # guest store to exercise the narrow invalidation observer.
    core.uc.mem_protect(0x03A00000, 0x600000, 7)
    address = GUI_CODE_RANGES[0][0]
    original = core.read(address, 1)[0]
    core.memory.write_code(0x00100010, bytes.fromhex('01707047'))  # STRB r1,[r0]; BX lr
    core.cpu.set_reg(0, address)
    core.cpu.set_reg(1, original ^ 1)
    core.cpu.set_reg(14, 0x00100001)
    core.cpu.branch(0x00100011)
    assert core.run(1, quantum=10) == 'returned'
    assert display._gui_code_dirty
    assert not display._gui_code_matches()


def test_gui_priority_survives_game_binding_then_lcd_takes_precedence(native_gui):
    core, display, surface, call = native_gui
    game = 0x03050000
    core.w32(FRAMEBUFFER_POINTER, game)
    assert display.refresh_surface()
    assert display.ram_surface.framebuffer == game
    assert display.source == 'gui_surface' and display.screen().framebuffer == surface
    display.observe_lcd_word((99 << 5) + 18, 0x03FF, 0xFFFF)
    assert display.source == 'lcd_gram'
    display.capture_if_dirty(core.read)
    lcd_pixels = bytes(display.lcd_raw)
    context = 0x03040000
    call(0x03C28B58, context, surface, LCD_WIDTH, LCD_HEIGHT + 2)
    call(0x03C3121E, context, 0, 2, 3)
    assert display.gui_writes == 1
    assert core.milestones['MILESTONE_FIRST_FRAMEBUFFER_WRITE']
    assert int.from_bytes(core.read(surface, 2), 'little') == 0x0C00
    assert not display.dirty and not display.dirty_rows
    assert bytes(display.lcd_raw) == lcd_pixels
    core.w32(GUI_DESCRIPTOR, surface + 0x1000)
    assert display.refresh_surface()
    assert display.gui_surface.framebuffer == surface + 0x1000
    assert display.source == 'lcd_gram'


def test_rebinding_observes_only_current_allocation_and_close_removes_hooks(native_gui):
    core, display, surface, call = native_gui
    other = surface + 0x1000
    core.w32(GUI_DESCRIPTOR, other)
    assert display.refresh_surface()
    context = 0x03040000
    call(0x03C28B58, context, surface, 100, 152)
    call(0x03C3121E, context, 0, 2, 3)
    assert display.gui_writes == 0 and not core.milestones
    call(0x03C28B58, context, other, 100, 152)
    call(0x03C3121E, context, 0, 2, 3)
    assert display.gui_writes == 1
    display.close()
    call(0x03C3121E, context, 1, 2, 3)
    assert display.gui_writes == 1
    assert display._hook is display._gui_hook is None


@pytest.mark.parametrize('change', ['freed', 'owner', 'code', 'unaligned'])
def test_capture_revalidates_ownership_after_last_refresh(native_gui, change):
    core, display, surface, call = native_gui
    if change == 'freed':
        core.write(GUI_DESCRIPTOR + 0x44, b'\x00')
    elif change == 'owner':
        core.write(GUI_OWNER, b'\x57\x00')
    elif change == 'code':
        address = GUI_CODE_RANGES[1][0]
        core.memory.write_code(address, bytes((core.read(address, 1)[0] ^ 1,)))
    else:
        core.w32(GUI_DESCRIPTOR, 0x030200D9)
    assert display.dirty
    assert display.capture_if_dirty(lambda *args: pytest.fail('stale GUI allocation was read')) is None
    assert display.gui_surface is None and not display.dirty
    assert not core.milestones and not display.frames


def test_changed_descriptor_before_native_store_does_not_claim_gui_write(native_gui):
    core, display, surface, call = native_gui
    context = 0x03040000
    call(0x03C28B58, context, surface, 100, 152)
    core.write(GUI_DESCRIPTOR + 0x44, b'\x00')
    call(0x03C3121E, context, 0, 2, 3)
    assert int.from_bytes(core.read(surface, 2), 'little') == 0x0C00
    assert display.gui_writes == 0 and not core.milestones


def test_gui_ownership_cache_avoids_repeated_reads_during_original_pixel_stores(native_gui):
    core, display, surface, call = native_gui
    context = 0x03040000
    call(0x03C28B58, context, surface, 100, 152)
    reads = []
    original_read = core.read
    def counted(address, size):
        if address in (GUI_DESCRIPTOR, GUI_HANDLE, GUI_OWNER):
            reads.append(address)
        return original_read(address, size)
    core.read = counted
    # A host write invalidates ownership even when unrelated to the GUI.
    core.write(context + 0x80, b'\x00')
    for x in range(12):
        call(0x03C3121E, context, x, 2, 3)
    assert display.gui_writes == 12
    assert reads == [GUI_DESCRIPTOR, GUI_OWNER, GUI_HANDLE]
    assert display._gui_pointer() == surface
    assert reads == [GUI_DESCRIPTOR, GUI_OWNER, GUI_HANDLE]


@pytest.mark.parametrize('address,value', [
    (GUI_OWNER, 0x57), (GUI_HANDLE + 1, 2),
    (GUI_DESCRIPTOR + 8, 99), (GUI_DESCRIPTOR + 0x44, 0),
])
def test_native_ownership_write_invalidates_cache_before_next_pixel_store(native_gui, address, value):
    core, display, surface, call = native_gui
    context = 0x03040000
    call(0x03C28B58, context, surface, 100, 152)
    # Run a real Thumb store after populating the guard. Its write hook is
    # independent of host generations and precedes any subsequent pixel.
    core.memory.write_code(0x00100010, bytes.fromhex('01707047'))
    assert display._gui_pointer() == surface
    assert not display._gui_pointer_dirty
    core.cpu.set_reg(0, address)
    core.cpu.set_reg(1, value)
    core.cpu.set_reg(14, 0x00100001)
    core.cpu.branch(0x00100011)
    assert core.run(1, quantum=10) == 'returned'
    assert display._gui_pointer_dirty
    call(0x03C3121E, context, 0, 2, 3)
    assert core.read(surface, 2) == b'\x00\x0c'
    assert display.gui_writes == 0 and not core.milestones


def test_overlapping_native_word_store_invalidates_gui_owner_cache(native_gui):
    core, display, surface, call = native_gui
    core.memory.write_code(0x00100010, bytes.fromhex('001080e51eff2fe1'))
    assert display._gui_pointer() == surface
    generation = core.memory.host_write_generation
    # This original-width STR begins before the two-byte owner field.
    core.cpu.set_reg(0, GUI_OWNER - 2)
    core.cpu.set_reg(1, 0x00570000)
    core.cpu.set_reg(14, 0x00100001)
    core.cpu.branch(0x00100010)
    assert core.run(1, quantum=10) == 'returned'
    assert core.memory.host_write_generation == generation
    assert display._gui_pointer_dirty
    assert core.read(GUI_OWNER, 2) == b'\x57\x00'
    assert display._gui_pointer() is None


def test_gui_ownership_cache_rechecks_replaced_read_only_ram_region(native_gui):
    core, display, surface, call = native_gui
    assert display._gui_pointer() == surface
    initial = next(region for region in core.memory.descriptors if region.base == 0x03000000)
    raw = core.read(initial.base, initial.size)
    generation = core.memory.host_write_generation
    core.memory.unmap(initial.base)
    core.memory.map(MemoryRegion(initial.base, initial.size, 'replacement read-only RAM', 'r'))
    # Retain bytes while isolating topology invalidation from the independent
    # host-write-generation guard. The remapped RAM no longer permits stores.
    core.uc.mem_write(initial.base, raw)
    assert core.memory.host_write_generation == generation
    assert not display._gui_pointer_dirty
    assert display._gui_pointer() is None


def test_gui_ownership_cache_rechecks_equal_valued_new_ram_with_erased_metadata(native_gui):
    core, display, surface, call = native_gui
    initial = next(region for region in core.memory.descriptors if region.base == 0x03000000)
    # Remap and retain the bytes before populating the cache. This puts RAM
    # last through the real API, so the later replacement keeps mapping order
    # and can only be detected by object identity.
    raw = core.read(initial.base, initial.size)
    core.memory.unmap(initial.base)
    core.memory.map(initial)
    core.write(initial.base, raw)
    assert display._gui_pointer() == surface
    generation = core.memory.host_write_generation
    previous = tuple(core.memory.descriptors)
    core.memory.unmap(initial.base)
    replacement = MemoryRegion(initial.base, initial.size, initial.name,
        initial.permissions, initial.fill, initial.cache_policy)
    assert replacement == initial and replacement is not initial
    core.memory.map(replacement)
    assert tuple(core.memory.descriptors) == previous
    assert core.memory.host_write_generation == generation
    assert not display._gui_pointer_dirty
    assert core.read(GUI_DESCRIPTOR, 0x54) == bytes(0x54)
    assert display._gui_pointer() is None


@pytest.mark.parametrize('offset', [-2, GUI_NATIVE_BYTES - 2])
def test_overlapping_word_store_outside_native_extent_is_not_a_gui_write(native_gui, offset):
    core, display, surface, call = native_gui
    # Synthetic STR r1,[r0]; BX lr attempts a real overlapping guest write.
    core.memory.write_code(0x00100100, bytes.fromhex('001080e51eff2fe1'))
    core.cpu.set_reg(0, surface + offset)
    core.cpu.set_reg(1, 0xABCDEF12)
    core.cpu.set_reg(14, 0x00100001)
    core.cpu.branch(0x00100100)
    assert core.run(1, quantum=8) == 'returned'
    assert core.read(surface + offset, 4) == bytes.fromhex('12efcdab')
    assert display.gui_writes == 0 and not core.milestones


def test_repeated_native_row_writes_remain_observed_on_cached_code(native_gui):
    core, display, surface, call = native_gui
    context = 0x03040000
    call(0x03C28B58, context, surface, 100, 152)
    for y in (0, 75, 149):
        for x in range(100):
            call(0x03C3121E, context, x, y + 2, x % 4)
    assert display.gui_writes == 300
    display.capture_if_dirty(core.read)
    image = display.frames['main'].image
    for y in (0, 75, 149):
        assert [image.getpixel((x, y)) for x in range(100)] == [255, 170, 85, 0] * 25
    assert 'MILESTONE_RECOGNIZABLE_FRAME' not in core.milestones
