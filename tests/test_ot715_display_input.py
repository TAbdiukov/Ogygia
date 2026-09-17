"""Device-level OT715 evidence; these do not claim a booted interactive GUI."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from phoneemu.display import PixelFormat, decode_pixels
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from ot715.display import (CANDIDATE_FRAMEBUFFER, FRAMEBUFFER_POINTER, HEIGHT,
                           OT715Display, OT715Window, ROW_STRIDE, SURFACE_SIZE)
from ot715.input import DRIVE, SENSE, KEY_MATRIX, Keypad


@pytest.mark.parametrize("order,expected", [
    ("msb", [255, 170, 85, 0, 0, 85, 170, 255]),
    ("lsb", [0, 85, 170, 255, 255, 170, 85, 0]),
])
def test_packed_pixel_order_and_each_row_padding(order, expected):
    fmt = PixelFormat(layout="packed", bpp=2, bit_order=order)
    image = decode_pixels(bytes([0x1b, 0x00, 0xe4, 0xff]), 5, 2, fmt)
    assert fmt.byte_size(5, 2) == 4
    assert [image.getpixel((x, 0)) for x in range(4)] == expected[:4]
    assert [image.getpixel((x, 1)) for x in range(4)] == expected[4:]
    assert image.getpixel((4, 0)) == 255 and image.getpixel((4, 1)) == 0


def test_packed_rejects_planes_and_inexact_buffer():
    with pytest.raises(ValueError, match="no separate planes"):
        PixelFormat(layout="packed", bpp=2, plane_order=(0, 1))
    with pytest.raises(ValueError, match="Expected 2"):
        decode_pixels(bytes(3), 5, 1, PixelFormat(layout="packed", bpp=2))


def test_framebuffer_bounds_last_row_and_capture_metadata(tmp_path):
    display = OT715Display(tmp_path)
    raw = bytearray(SURFACE_SIZE)
    raw[-1] = 0x03
    reads = []
    def read(address, width):
        reads.append((address, width))
        return raw
    assert display.capture_if_dirty(read) is None
    assert reads == []
    display.observe_write(CANDIDATE_FRAMEBUFFER + SURFACE_SIZE - 1, 1, 3)
    assert display.dirty_rows == {HEIGHT - 1}
    display.capture_if_dirty(read)
    assert reads == [(CANDIDATE_FRAMEBUFFER, SURFACE_SIZE)]
    assert not display.dirty
    image = display.frames["main"].image
    assert image.size == (160, 104) and image.getpixel((159, 103)) == 0
    assert image.getpixel((158, 103)) == 255
    metadata = json.loads((tmp_path / "main-000001.json").read_text())
    assert metadata["row_stride"] == ROW_STRIDE and metadata["bit_order"] == "msb"
    with pytest.raises(Trap, match="outside bounds"):
        display.observe_write(CANDIDATE_FRAMEBUFFER + SURFACE_SIZE - 1, 2)
    assert not display.dirty


def test_original_guest_store_marks_dirty_and_milestone(tmp_path):
    core = CoreMachine(native_hooks="python")
    core.memory.map(MemoryRegion(0x1000, 0x1000, "synthetic code", "rwx"))
    core.memory.map(MemoryRegion(CANDIDATE_FRAMEBUFFER, SURFACE_SIZE, "candidate surface", "rw"))
    # STRB r1,[r0]; B . -- synthetic test instructions, no firmware embedded.
    core.memory.write_code(0x1000, bytes.fromhex("0010c0e5feffffea"))
    core.cpu.set_reg(0, CANDIDATE_FRAMEBUFFER + SURFACE_SIZE - 1)
    core.cpu.set_reg(1, 3)
    core.cpu.branch(0x1000)
    display = OT715Display(tmp_path, dump_frames=False)
    display.attach(core)
    core.run(1, quantum=2)
    assert display.write_count == 1 and display.dirty_rows == {103}
    assert core.milestones["MILESTONE_FIRST_FRAMEBUFFER_WRITE"]
    display.capture_if_dirty(core.read)
    assert display.frames["main"].raw[-1] == 3


def test_live_framebuffer_pointer_does_not_create_arbitrary_maps(tmp_path):
    core = CoreMachine(native_hooks="python")
    core.memory.map(MemoryRegion(FRAMEBUFFER_POINTER & ~0xfff, 0x1000, "graphics globals", "rw"))
    core.memory.map(MemoryRegion(0x20000000, 0x3000, "graphics heap", "rw"))
    display = OT715Display(tmp_path, dump_frames=False)
    display.attach(core)
    for bad in (0, CANDIDATE_FRAMEBUFFER, 0xaaaaaaaa, 0x20002fff):
        core.w32(FRAMEBUFFER_POINTER, bad)
        assert not display.refresh_surface()
        assert display.screen().framebuffer == CANDIDATE_FRAMEBUFFER
    core.w32(FRAMEBUFFER_POINTER, 0x20000080)
    assert display.refresh_surface()
    assert display.screen().framebuffer == 0x20000080 and display.dirty
    assert not display.refresh_surface()
    assert len(core.memory.descriptors) == 2


@pytest.mark.parametrize("key,position", sorted(KEY_MATRIX.items()))
def test_numeric_matrix_active_low_and_host_press_release(key, position):
    irqs = []
    keypad = Keypad(irq=lambda source, asserted: irqs.append((source, asserted)))
    assert keypad.read(SENSE, 2) == 0x7f
    assert keypad.press(key)
    assert not keypad.press(key)
    drive, sense = position
    keypad.write(DRIVE, 2, 0x1f)
    assert keypad.read(SENSE, 2) == 0x7f
    keypad.write(DRIVE, 2, 0x1f & ~(1 << drive))
    assert keypad.read(SENSE, 2) == 0x7f & ~(1 << sense)
    assert keypad.release(key)
    assert not keypad.release(key)
    assert keypad.read(SENSE, 2) == 0x7f
    assert irqs == [(2, True), (2, False), (2, True), (2, False)]


def test_multiple_contacts_widths_and_unknown_registers():
    keypad = Keypad()
    keypad.set_matrix(0, 0, True)
    keypad.set_matrix(2, 6, True)
    assert keypad.read(SENSE, 1) == 0x3e
    keypad.write(DRIVE, 2, 0xab1f)
    keypad.write(DRIVE, 1, 0x1e)
    assert keypad.read(DRIVE, 2) == 0xab1e
    assert keypad.read(DRIVE + 1, 1) == 0xab
    assert keypad.read(SENSE, 2) == 0x7e
    for address, width in ((SENSE, 4), (DRIVE + 2, 2), (DRIVE - 1, 2)):
        with pytest.raises(Trap):
            keypad.read(address, width)
    with pytest.raises(Trap):
        keypad.write(SENSE, 2, 0)
    with pytest.raises(ValueError, match="not established"):
        keypad.press("up")
    keypad.release_all()
    assert keypad.read(SENSE, 2) == 0x7f


def test_ot715_window_numeric_input_and_close_releases_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    keypad = Keypad()
    display = OT715Display(tmp_path, dump_frames=False)
    display.observe_write(CANDIDATE_FRAMEBUFFER, 1)
    display.capture_if_dirty(lambda address, width: bytes([0x1b]) * width)
    window = OT715Window(display, keypad, scale=1)
    try:
        pg = window.pg
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_1, unicode="1"))
        assert window.pump()
        assert KEY_MATRIX["1"] in keypad.pressed
        window.present()
        assert pg.image.tobytes(window.screen, "RGB") == display.frames["main"].image.convert("RGB").tobytes()
        pg.event.post(pg.event.Event(pg.QUIT))
        assert not window.pump()
        assert not keypad.pressed
    finally:
        window.close()


@pytest.mark.parametrize('failure', ['init', 'set_mode', 'set_caption'])
def test_ot715_window_initialization_failure_releases_display(monkeypatch, failure):
    calls = []

    class DisplayError(Exception):
        pass

    cause = DisplayError('video device unavailable')

    def operation(name):
        def run(*args):
            calls.append(name)
            if name == failure:
                raise cause
        return run

    fake_display = SimpleNamespace(**{name: operation(name) for name in
                                     ('init', 'set_mode', 'set_caption', 'quit')})
    monkeypatch.setitem(sys.modules, 'pygame', SimpleNamespace(error=DisplayError,
                                                              display=fake_display))
    with pytest.raises(OSError, match='OT715 display initialization failed: video device unavailable') as caught:
        OT715Window(object(), Keypad())
    expected = ['init', 'set_mode', 'set_caption']
    assert calls == expected[:expected.index(failure) + 1] + ['quit']
    assert caught.value.__cause__ is cause


def test_external_firmware_key_table_and_dynamic_surface_evidence():
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("Set OT715_FIRMWARE to the external raw image")
    data = Path(path).read_bytes()
    assert data[0x246f79:0x246f7e] == bytes(0x1f & ~(1 << n) for n in range(5))
    for key, (drive, sense) in KEY_MATRIX.items():
        logical = int(key) if key.isdigit() else {"*": 10, "#": 11}[key]
        assert data[0x246f7e + sense * 5 + drive] == logical
    # The clear uses a pointer read, not a direct store to decompiler constant.
    assert data[0x53424e:0x534252] == bytes.fromhex("22681154")  # LDR r2,[r4]; STRB r1,[r2,r0]
    assert int.from_bytes(data[0x534424:0x534428], "little") == FRAMEBUFFER_POINTER
