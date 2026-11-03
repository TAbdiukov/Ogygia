"""Bounded baseline JPEG syntax and host RGB decoding for the missing ROM.

The adapter supplies bytes from actual guest source callbacks. This module
opens no host path and knows nothing about phone storage, heap or displays.
"""
from functools import lru_cache
from io import BytesIO


MAX_INPUT_BYTES = 1024 * 1024
MAX_PIXELS = 1024 * 1024
MAX_DIMENSION = 4096


def advance(data, state=(0, False, None, False)):
    """Return ``(state, end_offset)``; None means another native fill is needed.

    Retain the returned state between chunks so entropy scanning stays linear.
    Only one sequential, 8-bit grayscale/three-component scan is admitted.
    """
    if type(data) is not bytes or len(data) > MAX_INPUT_BYTES:
        raise ValueError('JPEG input exceeds its bounded byte extent')
    position, entropy, frame, scanned = state
    if not position:
        if len(data) < 2:
            return state, None
        if data[:2] != b'\xff\xd8':
            raise ValueError('JPEG requires its SOI marker')
        position = 2
    while position < len(data):
        start = position
        if entropy:
            found = data.find(b'\xff', position)
            if found < 0:
                return (len(data), True, frame, scanned), None
            start = position = found
        elif data[position] != 0xFF:
            raise ValueError('JPEG marker prefix is invalid')
        marker = position + 1
        while marker < len(data) and data[marker] == 0xFF:
            marker += 1
        if marker >= len(data):
            return (start, entropy, frame, scanned), None
        kind = data[marker]
        if entropy and (kind == 0 or 0xD0 <= kind <= 0xD7):
            position = marker + 1
            continue
        if kind == 0xD9:
            if not scanned or frame is None:
                raise ValueError('JPEG has no complete baseline scan')
            return (marker+1, False, frame, scanned), marker+1
        if entropy:
            raise ValueError('JPEG supports one complete sequential scan')
        if kind not in (0xC0, 0xC4, 0xDA, 0xDB, 0xDD, 0xFE) and not 0xE0 <= kind <= 0xEF:
            raise ValueError('JPEG marker is outside bounded baseline support')
        if marker+3 > len(data):
            return (start, entropy, frame, scanned), None
        length = int.from_bytes(data[marker+1:marker+3], 'big')
        if length < 2:
            raise ValueError('JPEG segment has an invalid length')
        end = marker+1+length
        if end > MAX_INPUT_BYTES:
            raise ValueError('JPEG segment exceeds the input bound')
        if end > len(data):
            return (start, entropy, frame, scanned), None
        payload = data[marker+3:end]
        if kind == 0xC0:
            if frame is not None or len(payload) < 6:
                raise ValueError('JPEG baseline frame is missing or repeated')
            precision, height, width, components = (payload[0], int.from_bytes(payload[1:3], 'big'),
                int.from_bytes(payload[3:5], 'big'), payload[5])
            if (precision != 8 or components not in (1, 3) or len(payload) != 6+3*components
                    or not 0 < width <= MAX_DIMENSION or not 0 < height <= MAX_DIMENSION
                    or width*height > MAX_PIXELS):
                raise ValueError('JPEG baseline geometry/components exceed support')
            identifiers = tuple(payload[6+3*i] for i in range(components))
            if len(set(identifiers)) != components:
                raise ValueError('JPEG frame component identifiers repeat')
            frame = width, height, identifiers
        elif kind == 0xDA:
            if frame is None or scanned or not payload:
                raise ValueError('JPEG scan has no unique baseline frame')
            components = payload[0]
            if (components != len(frame[2]) or len(payload) != 4+2*components
                    or tuple(payload[1+2*i] for i in range(components)) != frame[2]
                    or payload[-3:] != b'\x00\x3f\x00'):
                raise ValueError('JPEG scan is outside sequential baseline support')
            entropy, scanned = True, True
        position = end
    return (position, entropy, frame, scanned), None


def geometry(data):
    """Validate the complete bounded syntax and return its native header."""
    _input(data)
    return _geometry(data)


def _input(data):
    if type(data) is not bytes or len(data) > MAX_INPUT_BYTES:
        raise ValueError('JPEG input requires bounded immutable bytes')


@lru_cache(maxsize=8)
def _geometry(data):
    state, end = advance(data)
    if end != len(data):
        raise ValueError('JPEG requires a complete bounded image through EOI')
    width, height, identifiers = state[2]
    return width, height, len(identifiers)


def decode(data, denominator=1):
    """Return bounded RGB scanlines; Pillow's libjpeg is explicit host HLE."""
    # Validate before cache lookup: bool/float values compare equal to integer
    # denominators, and bytes subclasses can compare equal to plain bytes.
    _input(data)
    if type(denominator) is not int or denominator not in (1, 2, 4, 8):
        raise ValueError('JPEG scale denominator is unsupported')
    return _decode(data, denominator)


@lru_cache(maxsize=8)
def _decode(data, denominator):
    width, height, _ = geometry(data)
    from PIL import Image
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != 'JPEG' or image.mode not in ('L', 'RGB') or image.size != (width, height):
                raise ValueError('JPEG host decoder disagrees with baseline frame')
            expected = (width+denominator-1)//denominator, (height+denominator-1)//denominator
            if denominator != 1:
                image.draft('RGB', (max(1, width//denominator), max(1, height//denominator)))
            image.load()
            rgb = image.convert('RGB')
            if rgb.size != expected:
                rgb = rgb.resize(expected, Image.Resampling.BOX)
            pixels = rgb.tobytes()
    except (OSError, SyntaxError) as error:
        raise ValueError('JPEG baseline decode failed: '+str(error)) from error
    if len(pixels) != expected[0]*expected[1]*3:
        raise ValueError('JPEG decoder returned an incomplete RGB extent')
    return expected[0], expected[1], pixels
