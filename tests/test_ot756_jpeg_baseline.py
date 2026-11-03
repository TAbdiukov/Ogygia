"""Bounded host codec and controlled original JPEG source/row ABI checks."""
from copy import deepcopy
from io import BytesIO

from PIL import Image
import pytest

from ot756 import jpeg_codec as codec
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


def image_bytes(size=(32, 32), mode='RGB', **options):
    image = Image.new(mode, size)
    if mode == 'RGB':
        image.putdata([((x*83+y*37)&255, (x*17+y*101)&255, (x*71+y*53)&255)
                       for y in range(size[1]) for x in range(size[0])])
    else:
        image.putdata([(x*83+y*37)&255 for y in range(size[1]) for x in range(size[0])])
    stream = BytesIO()
    image.save(stream, format='JPEG', quality=90, **options)
    return stream.getvalue()


@pytest.mark.parametrize('mode', ('RGB', 'L'))
@pytest.mark.parametrize('denominator', (1, 2, 4, 8))
def test_complete_nonblank_baseline_decodes_to_bounded_scaled_rgb(mode, denominator):
    data = image_bytes((31, 29), mode)
    width, height, pixels = codec.decode(data, denominator)
    assert (width, height) == ((31+denominator-1)//denominator, (29+denominator-1)//denominator)
    assert len(pixels) == width*height*3 and len(set(pixels)) > 8
    if denominator == 1:
        with Image.open(BytesIO(data)) as expected:
            assert pixels == expected.convert('RGB').tobytes()


@pytest.mark.parametrize('chunk', (1, 7, 100, 1048))
def test_incremental_marker_state_preserves_boundaries_and_ignores_app_marker_bytes(chunk):
    original = image_bytes()
    # Marker-looking bytes inside an APP segment are data, not image EOI.
    data = original[:2]+b'\xff\xef\x00\x08a\xff\xd9b\xff\x00'+original[2:]
    state = (0, False, None, False)
    for size in range(chunk, len(data)+chunk, chunk):
        prefix = data[:size]
        state, end = codec.advance(prefix, state)
        assert end == (len(data) if len(prefix) == len(data) else None)
    assert codec.decode(data) == codec.decode(original)


@pytest.mark.parametrize('invalid', (True, 1.0, 2.0, 4.0, 8.0))
def test_cached_integer_scale_never_admits_equal_boolean_or_float(invalid):
    data = image_bytes((8, 8))
    codec.decode(data, int(invalid))
    with pytest.raises(ValueError, match='scale denominator'):
        codec.decode(data, invalid)


@pytest.mark.parametrize('convert', (bytearray, memoryview, type('BytesSubclass', (bytes,), {})))
def test_cached_source_never_bypasses_immutable_plain_bytes_validation(convert):
    data = image_bytes((8, 8))
    codec.geometry(data)
    codec.decode(data, 1)
    with pytest.raises(ValueError, match='immutable bytes'):
        codec.geometry(convert(data))
    with pytest.raises(ValueError, match='immutable bytes'):
        codec.decode(convert(data), 1)


@pytest.mark.parametrize('damage', ('progressive', 'truncated', 'not-jpeg', 'too-wide', 'too-many-pixels', 'cmyk'))
def test_unsupported_or_malformed_input_is_diagnostic(damage):
    if damage == 'progressive':
        data = image_bytes(progressive=True)
    elif damage == 'cmyk':
        stream = BytesIO(); Image.new('CMYK', (8, 8)).save(stream, 'JPEG'); data = stream.getvalue()
    else:
        data = image_bytes()
        if damage == 'truncated':
            data = data[:-2]
        elif damage == 'not-jpeg':
            data = b'GIF89a'+data[6:]
        else:
            data = bytearray(data); frame = data.index(b'\xff\xc0')
            if damage == 'too-wide':
                data[frame+7:frame+9] = (4097).to_bytes(2, 'big')
            else:
                data[frame+5:frame+9] = (2048).to_bytes(2, 'big')*2
            data = bytes(data)
    with pytest.raises(ValueError):
        codec.decode(data)


def native_source(machine, data):
    from test_ot756_rom_jpeg import session, CINFO, SOURCE, BLOCK
    m = session(machine)
    s = m.jpeg_library.sessions[CINFO]
    s.update(source=None, phase='created', resolution=None)
    m.w32(CINFO+20, 200)
    m.jpeg_library.calls, m.jpeg_library.bytes_read = 1, 0
    m.jpeg_library.history.pop()
    user, address, buffer = 0x55100, 0x55200, BLOCK+0x400
    assert 1048 < len(data) < 0xE00  # Force multiple real fills without fixture overlap.
    m.write(address, data); m.write(user, bytes(24))
    m.w32(user+12, address); m.w32(user+16, len(data))
    m.w32(SOURCE+28, user); m.w32(SOURCE+32, buffer)
    return m


@pytest.mark.parametrize('mode', ('RGB', 'L'))
def test_original_source_refills_and_native_scanline_leases_receive_nonblank_rgb(controlled_library, mode):
    from unicorn import UC_HOOK_CODE
    from test_ot756_rom_jpeg import call, CINFO, ROWS, ROW, discard_controlled_image_pool
    data = image_bytes((40, 32), mode)
    m = native_source(controlled_library, data)
    fills = []
    hook = m.uc.hook_add(UC_HOOK_CODE, lambda *args: fills.append(True), begin=0x03B75924, end=0x03B75924)
    before_lcd = deepcopy(m.board.lcd.summary())
    try:
        assert call(m, 'header', CINFO, 1) == 1
    finally:
        m.uc.hook_del(hook)
    assert len(fills) >= 2 and m.jpeg_library.bytes_read == len(data)
    assert m.jpeg_library.sessions[CINFO]['resolution'] == data
    assert (m.u32(CINFO+28), m.u32(CINFO+32), m.u32(CINFO+36)) == (40, 32, 1 if mode == 'L' else 3)
    assert m.read(CINFO+40, 2) == bytes((1 if mode == 'L' else 3, 2))
    assert call(m, 'start', CINFO) == 1
    m.w32(ROWS, ROW)
    width, height, pixels = codec.decode(data)
    with Image.open(BytesIO(data)) as expected:
        assert pixels == expected.convert('RGB').tobytes()
    assert m.u32(CINFO+116) == m.u32(CINFO+120) == 3
    for row in range(height):
        m.write(ROW-1, b'\xa5'*(width*3+2))
        assert call(m, 'scanlines', CINFO, ROWS, 1) == 1
        assert m.read(ROW-1, width*3+2) == b'\xa5'+pixels[row*width*3:(row+1)*width*3]+b'\xa5'
    assert call(m, 'scanlines', CINFO, ROWS, 1) == 0
    assert m.board.lcd.summary() == before_lcd  # Native rendering owns display effects.
    discard_controlled_image_pool(m)
    assert call(m, 'abort', CINFO) == 0
    assert m.jpeg_library.sessions[CINFO]['resolution'] is None
    m.jpeg_library.validate_state()


def test_saved_external_source_restores_and_continues_native_rows(controlled_library, tmp_path):
    from ot756 import state
    from phoneemu.savestates import save_state, load_state
    from test_ot756_rom_jpeg import call, CINFO, ROWS, ROW
    data = image_bytes()
    m = native_source(controlled_library, data)
    assert call(m, 'header', CINFO, 1) == 1
    path = tmp_path/'external-jpeg.ppst'
    save_state(m, path)
    clone = load_state(m, path)
    try:
        assert clone.jpeg_library.sessions == m.jpeg_library.sessions
        assert call(clone, 'start', CINFO) == 1
        clone.w32(ROWS, ROW)
        assert call(clone, 'scanlines', CINFO, ROWS, 1) == 1
        assert clone.read(ROW, 32*3) == codec.decode(data)[2][:32*3]
        assert m.jpeg_library.sessions[CINFO]['phase'] == 'header'
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('policy', ('ot756-jpeg-blank-catalog-library-v1', 'ot756-jpeg-blank-catalog-library-v2'))
def test_external_source_cannot_claim_catalog_only_archive_policy(controlled_library, tmp_path, monkeypatch, policy):
    from hashlib import sha256
    from ot756 import state
    from phoneemu.savestates import load_state, _json
    from test_ot756_external_link_state import capture, write_fixture
    from test_ot756_rom_jpeg import call, CINFO
    m = native_source(controlled_library, image_bytes())
    assert call(m, 'header', CINFO, 1) == 1
    manifest, blobs = capture(m, tmp_path/'external.ppst')
    config = state.configuration(m)
    config['jpeg_library_policy'] = policy
    manifest['identity']['configuration_sha256'] = sha256(_json(config)).hexdigest()
    path = tmp_path/'counterfeit.ppst'
    write_fixture(path, manifest, blobs)
    before = deepcopy(m.jpeg_library.sessions)
    with pytest.raises(ValueError, match='Catalog-only JPEG identity'):
        state._jpeg_saved_schema(m, manifest, old=False, legacy_v1=policy.endswith('v1'), legacy_catalog=True)
    def forbidden(*args, **kwargs):
        pytest.fail('Catalog-only external JPEG archive reached memory preparation')
    monkeypatch.setattr(state, 'prepare_memory', forbidden)
    # The v1 label with otherwise current configuration is itself an unknown
    # complete identity; the v2 predecessor reaches its catalog-session guard.
    with pytest.raises(ValueError):
        load_state(m, path)
    assert m.jpeg_library.sessions == before


@pytest.mark.parametrize('resolution', (False, bytearray(b'not immutable'), b'not JPEG', None))
def test_saved_external_source_requires_valid_immutable_complete_bytes(controlled_library, resolution):
    from phoneemu.errors import Trap
    from test_ot756_rom_jpeg import call, CINFO
    m = native_source(controlled_library, image_bytes())
    assert call(m, 'header', CINFO, 1) == 1
    m.jpeg_library.sessions[CINFO]['resolution'] = resolution
    with pytest.raises((ValueError, Trap)):
        m.jpeg_library.validate_state()
