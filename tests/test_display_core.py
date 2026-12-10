"""Shared screen formats exercised without any handset firmware or model."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json
import os
import struct
import subprocess
import sys

from PIL import Image
import pytest

from phoneemu.display import Display, PixelFormat, ScreenDescriptor, decode_framebuffer, decode_pixels


def test_shared_display_import_does_not_load_a_handset_or_host_window():
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
    result = subprocess.run([sys.executable, '-c',
        'import sys; import phoneemu.display; '
        'assert not any(n == "w5200" or n.startswith("w5200.") for n in sys.modules); '
        'assert "pygame" not in sys.modules'], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('byte_order', ['little', 'big'])
def test_rgb565_channel_order_endianness_and_non_page_height(byte_order):
    values = [0, 0xf800, 0x07e0, 0x001f, 0xffff, 0x8410]
    raw = b''.join(value.to_bytes(2, byte_order) for value in values)
    image = decode_framebuffer(raw, 3, 2, 16, layout='rgb565', byte_order=byte_order)
    assert image.mode == 'RGB' and image.size == (3, 2)
    assert [image.getpixel((x, y)) for y in range(2) for x in range(3)] == [(0, 0, 0), (255, 0, 0), (0, 255, 0),
                                    (0, 0, 255), (255, 255, 255), (132, 130, 132)]


def test_planar_descriptor_uses_its_own_dimensions_address_and_bit_order(tmp_path):
    fmt = PixelFormat(bpp=2, bit_order='msb', palette=[255, 111, 66, 0], plane_order=[1, 0])
    screen = ScreenDescriptor('main', 0x20012000, 13, 24, fmt)
    display = Display([screen], tmp_path)
    raw = bytearray(screen.byte_size)
    raw[12 * 3 + 2] = 1
    raw[39 + 12 * 3 + 2] = 1
    reads = []
    def read(address, length):
        reads.append((address, length))
        return raw
    digest = display.capture(read)
    assert reads == [(0x20012000, 78)]
    assert display.frames['main'].image.size == (13, 24)
    assert display.frames['main'].image.getpixel((12, 23)) == 0
    assert display.frames['main'].image.getpixel((11, 23)) == 255
    assert digest == sha256(raw).hexdigest()
    assert (tmp_path / 'main-latest.raw').read_bytes() == raw
    metadata = json.loads((tmp_path / 'main-000001.json').read_text())
    assert (metadata['width'], metadata['height'], metadata['address'], metadata['bpp']) == (13, 24, 0x20012000, 2)
    assert 'pixel_interpretation_confidence' not in metadata


def test_multiple_screen_formats_capture_and_deduplicate_independently(tmp_path):
    main = ScreenDescriptor('main', 0x1000, 3, 2, PixelFormat(layout='rgb565', bpp=16))
    status = ScreenDescriptor('status', 0x8000, 9, 16, PixelFormat())
    display = Display([main, status], tmp_path)
    images = {0x1000: struct.pack('<6H', 0xf800, 0, 0, 0, 0, 0), 0x8000: b'\x01' + bytes(17)}
    def read(address, length):
        assert length == len(images[address])
        return images[address]
    display.capture(read)
    display.capture(read, 'status')
    display.capture(read)
    assert display.counts == {'main': 2, 'status': 1}
    assert display.changed == {'main': 1, 'status': 1}
    assert display.frames['main'].image.mode == 'RGB'
    assert display.frames['status'].image.mode == 'L'
    assert display.frames['status'].screen == 'status'
    assert (tmp_path / 'status-000001.raw').read_bytes() == images[0x8000]
    assert not (tmp_path / 'main-000002.png').exists()
    with Image.open(tmp_path / 'main-latest.png') as image:
        assert image.getpixel((0, 0)) == (255, 0, 0)
    metadata = json.loads((tmp_path / 'main-000001.json').read_text())
    assert metadata['layout'] == 'row-major packed RGB565' and metadata['byte_order'] == 'little'


@pytest.mark.parametrize('fmt,width,height', [
    (PixelFormat(bpp=2), 128, 128),
    (PixelFormat(), 96, 64),
    (PixelFormat(layout='packed', bpp=2), 100, 150),
    (PixelFormat(layout='rgb565', bpp=16), 3, 2),
])
def test_identical_bytes_reuse_hash_and_pixels_but_keep_read_and_flush_trace(
        tmp_path, monkeypatch, fmt, width, height):
    import phoneemu.display as shared
    screen = ScreenDescriptor('main', 0x1000, width, height, fmt)
    traces, reads = [], []
    display = Display([screen], tmp_path, lambda *a, **k: traces.append((a, k)))
    raw = bytearray(screen.byte_size)
    raw[0] = 1
    def read(address, length):
        reads.append((address, length))
        return raw
    digest = display.capture(read)
    frame = display.frames['main']
    files = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    def forbidden(*args):
        pytest.fail('An identical frame must not be hashed or decoded again')
    monkeypatch.setattr(shared, 'sha256', forbidden)
    monkeypatch.setattr(shared, 'decode_pixels', forbidden)
    assert display.capture(read) == digest
    assert reads == [(screen.framebuffer, screen.byte_size)] * 2
    assert display.frames['main'] is frame
    assert display.counts == {'main': 2} and display.changed == {'main': 1}
    assert traces[-1] == (('lcd', 'frame'), dict(display='main', number=2,
        changed=False, digest=digest, width=width, height=height,
        framebuffer=screen.framebuffer, bytes=screen.byte_size))
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == files


def test_equal_bytes_at_new_framebuffer_address_still_refresh_descriptor(tmp_path, monkeypatch):
    import phoneemu.display as shared
    screen = ScreenDescriptor('main', 0x1000, 4, 8, PixelFormat())
    display = Display([screen], tmp_path, dump_frames=False)
    raw = b'\x01\x02\x03\x04'
    reads = []
    def read(address, length):
        reads.append((address, length))
        return raw
    digest = display.capture(read)
    old_frame = display.frames['main']
    display.screens['main'] = replace(screen, framebuffer=0x2000)
    def forbidden(*args):
        pytest.fail('Identical bytes have the same hash even at a new address')
    monkeypatch.setattr(shared, 'sha256', forbidden)
    assert display.capture(read) == digest
    assert reads == [(0x1000, 4), (0x2000, 4)]
    assert display.frames['main'] is not old_frame
    assert display.frames['main'].number == 2
    assert display._captured_screens['main'].framebuffer == 0x2000
    assert display.changed == {'main': 2}


def test_mutable_source_is_snapshotted_and_changes_are_not_hidden(tmp_path):
    screen = ScreenDescriptor('main', 0x1000, 4, 8, PixelFormat())
    display = Display([screen], tmp_path, dump_frames=False)
    raw = bytearray(screen.byte_size)
    first = display.capture(lambda *args: raw)
    old_frame = display.frames['main']
    raw[0] = 1
    assert old_frame.raw == bytes(screen.byte_size)
    assert display.capture(lambda *args: raw) != first
    assert display.frames['main'].image.getpixel((0, 0)) == 0
    assert display.changed == {'main': 2}


def test_single_screen_never_reads_or_invents_an_optional_secondary(tmp_path):
    display = Display([ScreenDescriptor('main', 0x1000, 4, 8, PixelFormat())], tmp_path)
    assert display.screen('secondary') is None
    def forbidden(*args):
        pytest.fail('An undeclared screen must not read guest memory')
    with pytest.raises(ValueError, match='not declared'):
        display.capture(forbidden, 'secondary')
    assert display.counts == {'main': 0} and not list(tmp_path.iterdir())


def test_geometry_or_palette_change_redecodes_identical_raw_bytes(tmp_path):
    screen = ScreenDescriptor('main', 0x1000, 2, 16, PixelFormat())
    display = Display([screen], tmp_path, dump_frames=False)
    raw = b'\x01' + bytes(3)
    digest = display.capture(lambda address, length: raw)
    assert display.frames['main'].image.size == (2, 16)
    display.screens['main'] = replace(screen, width=4, height=8, format=PixelFormat(palette=[0, 255]))
    assert display.capture(lambda address, length: raw) == digest
    assert display.frames['main'].image.size == (4, 8)
    assert display.frames['main'].image.getpixel((0, 0)) == 255
    assert display.changed['main'] == 2 and list(tmp_path.iterdir()) == []


def test_format_owns_immutable_palette_and_plane_order():
    palette, order = [0, 30, 60, 90], [1, 0]
    fmt = PixelFormat(bpp=2, palette=palette, plane_order=order)
    palette[0], order[0] = 255, 0
    assert fmt.palette == (0, 30, 60, 90) and fmt.plane_order == (1, 0)
    assert decode_pixels(bytes(2), 1, 8, fmt).getpixel((0, 0)) == 0


@pytest.mark.parametrize('fmt,width,height', [(PixelFormat(), 2, 0), (PixelFormat(), True, 8),
    (PixelFormat(), 3, 7), (PixelFormat(layout='rgb565', bpp=16), 8192, 8192)])
def test_invalid_or_unbounded_geometry_is_rejected_before_allocation(fmt, width, height):
    with pytest.raises(ValueError):
        ScreenDescriptor('main', 0x1000, width, height, fmt)


@pytest.mark.parametrize('kwargs', [{'layout': 'guess'}, {'bpp': 4}, {'bpp': True},
    {'bit_order': 'guess'}, {'bpp': 2, 'plane_order': [0, 0]}, {'palette': [0, 256]},
    {'layout': 'rgb565', 'bpp': 2}, {'layout': 'rgb565', 'bpp': 16, 'byte_order': 'guess'},
    {'layout': 'rgb565', 'bpp': 16, 'palette': [0, 255]}])
def test_unsupported_pixel_formats_fail_explicitly(kwargs):
    with pytest.raises(ValueError): PixelFormat(**kwargs)


@pytest.mark.parametrize('name,address', [('../main', 0x1000), ('C:/main', 0x1000),
    ('', 0x1000), ('main', -1), ('main', 0xfffffffe)])
def test_screen_descriptor_bounds_guest_reads_and_artifact_names(name, address):
    with pytest.raises(ValueError): ScreenDescriptor(name, address, 4, 8, PixelFormat())


def test_duplicate_screen_names_do_not_silently_replace_a_screen(tmp_path):
    a = ScreenDescriptor('main', 0x1000, 4, 8, PixelFormat())
    with pytest.raises(ValueError, match='unique'): Display([a, replace(a, framebuffer=0x2000)], tmp_path)


@pytest.mark.parametrize('returned_size', [3, 5])
def test_short_and_oversized_memory_reads_leave_capture_state_untouched(tmp_path, returned_size):
    display = Display([ScreenDescriptor('main', 0x1000, 4, 8, PixelFormat())], tmp_path)
    with pytest.raises(ValueError, match='Expected 4'):
        display.capture(lambda address, length: bytes(returned_size))
    assert not display.frames and display.counts == {'main': 0} and display.changed == {'main': 0}
    assert not list(tmp_path.iterdir())


def test_legacy_adapter_keeps_original_metadata_fields_and_pixel_hash(tmp_path):
    from w5200.display import Display as W5200Display
    raw = bytes(range(256)) * 16
    display = W5200Display({}, tmp_path)
    digest = display.capture(lambda address, length: raw)
    metadata = json.loads((tmp_path / 'main-000001.json').read_text())
    assert metadata == dict(name='main', frame=1, sha256=sha256(raw).hexdigest(), address=0xfee880,
        width=128, height=128, bpp=2, layout='column-major vertical 8-pixel pages, contiguous planes',
        bit_order='lsb', palette=[255, 170, 85, 0], plane_order=None,
        pixel_interpretation_confidence='TENTATIVE')
    assert digest == sha256(raw).hexdigest()
    assert display.frames['main'].image.tobytes() == decode_framebuffer(raw, 128, 128, 2).tobytes()


def test_existing_ui_uses_declared_non_handset_dimensions_and_optional_secondary(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    from w5200.display import Display as W5200Display, PygameUI
    display = W5200Display(dict(width=160, height=80, framebuffer=0x20004000,
        secondary_framebuffer=None, scale=1, show_secondary=True, startup_logo=False,
        dump_frames=False), tmp_path)
    display.capture(lambda address, length: b'\x01' + bytes(length - 1))
    ui = PygameUI(display, host_settings={"screen_palette": "grayscale"})
    try:
        assert ui.main_rect.size == (160, 80) and ui.secondary_rect is None
        assert not ui.show_secondary and ui.fit_scale((1024, 768)) == 4
        ui.set_option('display.show_secondary', True)
        assert not ui.show_secondary and ui.secondary_rect is None
        expected = display.frames['main'].image.convert('RGB').tobytes()
        ui.present()
        assert ui.pg.image.tobytes(ui.screen.subsurface(ui.main_rect), 'RGB') == expected
        assert len(ui.buttons) == 28
    finally:
        ui.close()
