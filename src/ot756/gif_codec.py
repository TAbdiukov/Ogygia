"""Bounded, machine-independent GIF89a parsing and palette-index decoding.

Offsets are absolute within ``data``. Record parsing consumes the introducer;
image/extension parsers start immediately after it. An incomplete byte prefix
raises ``NeedMoreData``; with ``final=True`` an incomplete read is GIF error102.
Decoded rows retain GIF stream order. ``rows_display`` applies the interlace
permutation without compositing frames or converting palette indices to RGB.

This supplies format semantics, not the absent ROM's allocation/callback ABI.
The native adapter owns input reads, output buffers, object lifetimes and errors.
"""
from dataclasses import dataclass


MAX_INPUT_BYTES = 1024 * 1024
MAX_PIXELS = 4 * 1024 * 1024

GIF_OK = 1
GIF_ERROR = 0
READ_FAILED = 102
NOT_GIF_FILE = 103
WRONG_RECORD = 107
DATA_TOO_BIG = 108
IMAGE_DEFECT = 112
EOF_TOO_SOON = 113

IMAGE_RECORD = 2
EXTENSION_RECORD = 3
TERMINATE_RECORD = 4


class NeedMoreData(Exception):
    """The prefix is valid so far; at least ``required_offset`` bytes are needed."""

    def __init__(self, required_offset):
        self.required_offset = required_offset
        super().__init__(f'GIF input needs bytes through offset {required_offset}')


class GifCodecError(ValueError):
    """A GIF-format failure with a giflib decoding error number."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class GifHeader:
    version: str
    width: int
    height: int
    color_resolution: int
    background_index: int
    pixel_aspect: int
    sort_flag: bool
    global_palette: tuple


@dataclass(frozen=True)
class GifImageDescriptor:
    left: int
    top: int
    width: int
    height: int
    interlaced: bool
    sort_flag: bool
    local_palette: tuple


@dataclass(frozen=True)
class GifExtension:
    function: int
    blocks: tuple

    @property
    def payload(self):
        return b''.join(self.blocks)


@dataclass(frozen=True)
class GifDecodedImage:
    width: int
    height: int
    minimum_code_size: int
    pixels: bytes
    row_order: tuple

    @property
    def rows_encoded(self):
        return tuple(self.pixels[n:n + self.width]
                     for n in range(0, len(self.pixels), self.width))

    @property
    def rows_display(self):
        rows = [None] * self.height
        for destination, row in zip(self.row_order, self.rows_encoded):
            rows[destination] = row
        return tuple(rows)


class _Reader:
    def __init__(self, data, offset, final):
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError('GIF input must be bytes-like')
        if type(offset) is not int or offset < 0:
            raise ValueError('GIF offset must be a nonnegative integer')
        if type(final) is not bool:
            raise TypeError('GIF final flag must be bool')
        self.data = memoryview(data).cast('B')
        if len(self.data) > MAX_INPUT_BYTES or offset > MAX_INPUT_BYTES:
            raise GifCodecError(DATA_TOO_BIG, 'GIF input exceeds the 1-MiB bound')
        self.offset = offset
        self.final = final

    def take(self, count):
        end = self.offset + count
        if end > MAX_INPUT_BYTES:
            raise GifCodecError(DATA_TOO_BIG, 'GIF read exceeds the 1-MiB bound')
        if end > len(self.data):
            if self.final:
                raise GifCodecError(READ_FAILED, 'GIF input ended during a read')
            raise NeedMoreData(end)
        result = bytes(self.data[self.offset:end])
        self.offset = end
        return result


def _geometry(width, height):
    if (type(width) is not int or type(height) is not int
            or not 1 <= width <= 0xFFFF or not 1 <= height <= 0xFFFF
            or width * height > MAX_PIXELS):
        raise GifCodecError(DATA_TOO_BIG, 'GIF dimensions exceed the 4-Mpixel bound')


def _palette(reader, packed):
    if not packed & 0x80:
        return ()
    raw = reader.take(3 * (1 << ((packed & 7) + 1)))
    return tuple(tuple(raw[n:n + 3]) for n in range(0, len(raw), 3))


def parse_header(data, offset=0, *, final=False):
    """Read the signature, logical screen descriptor and global RGB palette."""
    reader = _Reader(data, offset, final)
    stamp = reader.take(6)
    if stamp not in (b'GIF87a', b'GIF89a'):
        raise GifCodecError(NOT_GIF_FILE, 'GIF87a/GIF89a signature is absent')
    raw = reader.take(7)
    width = int.from_bytes(raw[:2], 'little')
    height = int.from_bytes(raw[2:4], 'little')
    _geometry(width, height)
    packed = raw[4]
    palette = _palette(reader, packed)
    return (GifHeader(stamp.decode('ascii'), width, height,
                      ((packed >> 4) & 7) + 1, raw[5], raw[6],
                      bool(packed & 8), palette), reader.offset)


def parse_record(data, offset, *, final=False):
    """Consume one record introducer and return old giflib enum2/3/4."""
    reader = _Reader(data, offset, final)
    marker = reader.take(1)[0]
    try:
        kind = {0x2C: IMAGE_RECORD, 0x21: EXTENSION_RECORD,
                0x3B: TERMINATE_RECORD}[marker]
    except KeyError:
        raise GifCodecError(WRONG_RECORD, 'Unknown GIF record introducer') from None
    return kind, reader.offset


def parse_sub_block(data, offset, *, final=False):
    """Read one length-prefixed block; ``None`` means the zero terminator.

    Payload excludes its length byte. This also permits an adapter to expose
    one stable Pascal-style extension/code buffer at a time.
    """
    reader = _Reader(data, offset, final)
    count = reader.take(1)[0]
    block = reader.take(count) if count else None
    return block, reader.offset


def _sub_blocks(reader):
    blocks = []
    while True:
        count = reader.take(1)[0]
        if not count:
            return tuple(blocks)
        blocks.append(reader.take(count))


def parse_extension(data, offset, *, final=False):
    """Read an extension label and all its data blocks, after the ``!`` byte."""
    reader = _Reader(data, offset, final)
    function = reader.take(1)[0]
    blocks = _sub_blocks(reader)
    return GifExtension(function, blocks), reader.offset


def parse_image_descriptor(data, offset, *, final=False):
    """Read the image descriptor/palette, stopping before its LZW code size."""
    reader = _Reader(data, offset, final)
    raw = reader.take(9)
    left, top, width, height = (int.from_bytes(raw[n:n + 2], 'little')
                                for n in range(0, 8, 2))
    _geometry(width, height)
    packed = raw[8]
    palette = _palette(reader, packed)
    return (GifImageDescriptor(left, top, width, height, bool(packed & 0x40),
                               bool(packed & 0x20), palette), reader.offset)


def decode_lzw(compressed, minimum_code_size, pixel_count):
    """Decode a complete GIF LZW payload into exactly ``pixel_count`` indices.

    Transport truncation is handled before this call. Missing/early LZW end
    codes produce113; invalid codes produce112; excess output produces108.
    """
    reader = _Reader(compressed, 0, True)
    data = reader.data
    if type(minimum_code_size) is not int or not 2 <= minimum_code_size <= 8:
        raise GifCodecError(IMAGE_DEFECT, 'GIF LZW minimum code size is outside 2..8')
    if type(pixel_count) is not int or not 1 <= pixel_count <= MAX_PIXELS:
        raise GifCodecError(DATA_TOO_BIG, 'GIF pixel count exceeds the 4-Mpixel bound')
    clear = 1 << minimum_code_size
    end = clear + 1
    table = [bytes((n,)) for n in range(clear)] + [None, None]
    code_size = minimum_code_size + 1
    next_code = end + 1
    previous = None
    bit_offset = 0
    output = bytearray()
    while True:
        if bit_offset + code_size > len(data) * 8:
            raise GifCodecError(EOF_TOO_SOON, 'GIF LZW stream has no complete end code')
        byte_offset, shift = divmod(bit_offset, 8)
        # A GIF code is at most12 bits, hence at most three little-endian bytes.
        value = int.from_bytes(data[byte_offset:byte_offset + 3], 'little')
        code = (value >> shift) & ((1 << code_size) - 1)
        bit_offset += code_size
        if code == clear:
            table = [bytes((n,)) for n in range(clear)] + [None, None]
            code_size = minimum_code_size + 1
            next_code = end + 1
            previous = None
            continue
        if code == end:
            if len(output) != pixel_count:
                raise GifCodecError(EOF_TOO_SOON, 'GIF LZW end precedes the expected pixels')
            return bytes(output)
        if code < next_code and table[code] is not None:
            entry = table[code]
        elif code == next_code and previous is not None:
            entry = previous + previous[:1]
        else:
            raise GifCodecError(IMAGE_DEFECT, 'GIF LZW code is not in the dictionary')
        if len(output) + len(entry) > pixel_count:
            raise GifCodecError(DATA_TOO_BIG, 'GIF LZW pixels exceed image dimensions')
        output.extend(entry)
        if previous is not None and next_code < 4096:
            table.append(previous + entry[:1])
            next_code += 1
            if next_code == 1 << code_size and code_size < 12:
                code_size += 1
        previous = entry


def decode_image_data(data, offset, descriptor, *, final=False):
    """Read terminated image sub-blocks and decode index rows, without RGB work."""
    if type(descriptor) is not GifImageDescriptor or type(descriptor.interlaced) is not bool:
        raise TypeError('GIF decoding requires a parsed image descriptor')
    _geometry(descriptor.width, descriptor.height)
    reader = _Reader(data, offset, final)
    minimum_code_size = reader.take(1)[0]
    blocks = _sub_blocks(reader)
    pixels = decode_lzw(b''.join(blocks), minimum_code_size,
                        descriptor.width * descriptor.height)
    if descriptor.interlaced:
        row_order = tuple(n for start, step in ((0, 8), (4, 8), (2, 4), (1, 2))
                          for n in range(start, descriptor.height, step))
    else:
        row_order = tuple(range(descriptor.height))
    return (GifDecodedImage(descriptor.width, descriptor.height,
                            minimum_code_size, pixels, row_order), reader.offset)
