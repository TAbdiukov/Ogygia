"""Synthetic format/algorithm checks; no machine, firmware or guest execution."""
from dataclasses import FrozenInstanceError, asdict
from io import BytesIO
import json
from random import Random
from struct import pack

from PIL import Image
import pytest

from ot756.gif_codec import (
    DATA_TOO_BIG, EOF_TOO_SOON, EXTENSION_RECORD, GifCodecError,
    GifImageDescriptor, IMAGE_DEFECT, IMAGE_RECORD, MAX_INPUT_BYTES,
    MAX_PIXELS, NOT_GIF_FILE, NeedMoreData, READ_FAILED, TERMINATE_RECORD,
    WRONG_RECORD, decode_image_data, decode_lzw, parse_extension,
    parse_header, parse_image_descriptor, parse_record, parse_sub_block,
)


HEADER = b'GIF89a' + pack('<HHBBB', 1, 1, 0x80, 0, 0) + b'\0\0\0\xff\xff\xff'
DESCRIPTOR = pack('<HHHHB', 0, 0, 1, 1, 0)
# LSB-first 3-bit codes: clear4, pixel0, end5.
TINY_GIF = HEADER + b',' + DESCRIPTOR + b'\x02\x02\x44\x01\0;'


def walk(data):
    header, offset = parse_header(data, final=True)
    extensions, images = [], []
    while True:
        kind, offset = parse_record(data, offset, final=True)
        if kind == EXTENSION_RECORD:
            extension, offset = parse_extension(data, offset, final=True)
            extensions.append(extension)
        elif kind == IMAGE_RECORD:
            descriptor, offset = parse_image_descriptor(data, offset, final=True)
            image, offset = decode_image_data(data, offset, descriptor, final=True)
            images.append((descriptor, image))
        else:
            assert kind == TERMINATE_RECORD
            return header, extensions, images, offset


def encoded_image(width, height, pixels, *, interlace=False, **options):
    image = Image.frombytes('P', (width, height), bytes(pixels))
    image.putpalette(bytes(n for i in range(256)
                           for n in (i, (i * 17) & 255, (i * 73) & 255)))
    output = BytesIO()
    image.save(output, format='GIF', optimize=False, interlace=interlace, **options)
    return output.getvalue()


def assert_code(expected, function, *args, **kwargs):
    with pytest.raises(GifCodecError) as error:
        function(*args, **kwargs)
    assert error.value.code == expected


def test_fixed_one_pixel_file_and_exact_consumption():
    header, extensions, images, offset = walk(TINY_GIF + b'next object')
    assert (header.version, header.width, header.height) == ('GIF89a', 1, 1)
    assert header.global_palette == ((0, 0, 0), (255, 255, 255))
    assert not extensions
    descriptor, decoded = images[0]
    assert descriptor.local_palette == ()
    assert decoded.pixels == b'\0'
    assert decoded.rows_encoded == decoded.rows_display == (b'\0',)
    assert offset == len(TINY_GIF)


def test_header_without_palette_and_87a_version():
    data = b'GIF87a' + pack('<HHBBB', 128, 160, 0x70, 7, 42)
    header, offset = parse_header(data, final=True)
    assert offset == 13
    assert (header.color_resolution, header.background_index, header.pixel_aspect) == (8, 7, 42)
    assert header.global_palette == ()


def test_global_and_local_palette_layout():
    palette = bytes(range(12))
    header, offset = parse_header(b'GIF89a' + pack('<HHBBB', 9, 5, 0x99, 2, 0) + palette)
    assert offset == 25
    assert header.color_resolution == 2 and header.sort_flag
    assert header.global_palette == ((0, 1, 2), (3, 4, 5), (6, 7, 8), (9, 10, 11))
    descriptor, offset = parse_image_descriptor(pack('<HHHHB', 7, 11, 9, 5, 0xE1) + palette, 0)
    assert (descriptor.left, descriptor.top, descriptor.width, descriptor.height) == (7, 11, 9, 5)
    assert descriptor.interlaced and descriptor.sort_flag
    assert descriptor.local_palette == header.global_palette and offset == 21


def test_extension_blocks_preserve_boundaries_and_unknown_label():
    raw = b'\xfe\x03abc\x02de\0following'
    extension, offset = parse_extension(raw, 0)
    assert extension.function == 0xFE
    assert extension.blocks == (b'abc', b'de') and extension.payload == b'abcde'
    assert offset == 9
    unknown, end = parse_extension(b'\x93\0', 0)
    assert (unknown.function, unknown.blocks, end) == (0x93, (), 2)


def test_single_sub_block_is_incremental_and_does_not_consume_next():
    data = b'\x03abc\x01d\0suffix'
    first, offset = parse_sub_block(data, 0)
    second, offset = parse_sub_block(data, offset)
    final, offset = parse_sub_block(data, offset)
    assert (first, second, final, offset) == (b'abc', b'd', None, 7)


@pytest.mark.parametrize('stamp', [b'GIF90a', b'PNG89a', b'gif89a'])
def test_bad_signature_is_not_a_gif(stamp):
    assert_code(NOT_GIF_FILE, parse_header, stamp + HEADER[6:])


@pytest.mark.parametrize('end', [0, 5, 6, 12, 13, 18])
def test_incomplete_header_is_need_more_until_transport_eof(end):
    with pytest.raises(NeedMoreData) as error:
        parse_header(HEADER[:end])
    assert error.value.required_offset > end
    assert_code(READ_FAILED, parse_header, HEADER[:end], final=True)


@pytest.mark.parametrize('parser,data,offset', [
    (parse_record, b'', 0),
    (parse_extension, b'\xf9\x04\0\0', 0),
    (parse_image_descriptor, DESCRIPTOR[:7], 0),
    (parse_sub_block, b'\x03ab', 0),
])
def test_incomplete_record_reads_are_not_format_failure(parser, data, offset):
    with pytest.raises(NeedMoreData):
        parser(data, offset)
    assert_code(READ_FAILED, parser, data, offset, final=True)


def test_all_partial_image_data_prefixes_resume_without_input_mutation():
    descriptor, _ = parse_image_descriptor(DESCRIPTOR, 0)
    data = bytearray(b'\x02\x02\x44\x01\0')
    before = bytes(data)
    for end in range(len(data)):
        with pytest.raises(NeedMoreData):
            decode_image_data(memoryview(data)[:end], 0, descriptor)
    decoded, offset = decode_image_data(data, 0, descriptor)
    assert decoded.pixels == b'\0' and offset == len(data)
    assert bytes(data) == before


def test_dictionary_special_case_and_lzw_error_distinctions():
    # Codes4,0,6,5: code6 is the just-being-defined string00.
    assert decode_lzw(b'\x84\x0b', 2, 3) == b'\0\0\0'
    assert_code(IMAGE_DEFECT, decode_lzw, b'\x7c\x01', 2, 1)  # code7 is undefined
    assert_code(EOF_TOO_SOON, decode_lzw, b'\x2c', 2, 1)  # end before one pixel
    assert_code(EOF_TOO_SOON, decode_lzw, b'\x04', 2, 1)  # incomplete end code
    assert_code(DATA_TOO_BIG, decode_lzw, b'\x84\x0b', 2, 1)


@pytest.mark.parametrize('minimum', [0, 1, 9, 255, True])
def test_invalid_lzw_minimum_code_sizes(minimum):
    assert_code(IMAGE_DEFECT, decode_lzw, b'\x44\x01', minimum, 1)


def test_pillow_encoder_oracle_crosses_dictionary_widths_and_clear_codes():
    # Incompressible input forces all9..12-bit widths and dictionary resets.
    pixels = Random(703).randbytes(160 * 128)
    data = encoded_image(160, 128, pixels)
    header, _, images, offset = walk(data)
    descriptor, decoded = images[0]
    assert (header.width, header.height, offset) == (160, 128, len(data))
    assert not descriptor.interlaced
    assert decoded.pixels == pixels
    assert b''.join(decoded.rows_display) == pixels


@pytest.mark.parametrize('height', [1, 2, 3, 5, 8, 19, 33])
def test_interlace_maps_stream_rows_without_compositing(height):
    pixels = bytes((x + y * 13) & 255 for y in range(height) for x in range(20))
    data = encoded_image(20, height, pixels, interlace=True)
    _, _, images, _ = walk(data)
    descriptor, decoded = images[0]
    assert b''.join(decoded.rows_display) == pixels
    if descriptor.interlaced:
        assert sorted(decoded.row_order) == list(range(height))
        assert decoded.row_order == tuple(n for a, d in ((0, 8), (4, 8), (2, 4), (1, 2))
                                           for n in range(a, height, d))


def test_animated_gif_metadata_and_local_frame_pixels():
    first = Image.frombytes('P', (20, 20), bytes([1] * 400))
    second_pixels = bytes((x + y) % 3 for y in range(20) for x in range(20))
    second = Image.frombytes('P', (20, 20), second_pixels)
    palette = bytes(n for i in range(256) for n in (i, i, i))
    first.putpalette(palette)
    second.putpalette(palette)
    output = BytesIO()
    first.save(output, format='GIF', save_all=True, append_images=[second],
               optimize=False, interlace=False, duration=[40, 70], loop=2, disposal=2)
    _, extensions, images, end = walk(output.getvalue())
    assert end == len(output.getvalue()) and len(images) == 2
    assert any(e.function == 0xFF and e.blocks[0] == b'NETSCAPE2.0' for e in extensions)
    assert [int.from_bytes(e.blocks[0][1:3], 'little') for e in extensions
            if e.function == 0xF9] == [4, 7]
    assert images[0][1].pixels == bytes([1] * 400)
    descriptor, decoded = images[1]
    expected = bytes(second_pixels[(descriptor.top + y) * 20 + descriptor.left + x]
                     for y in range(descriptor.height) for x in range(descriptor.width))
    assert decoded.pixels == expected


def test_bounds_and_unknown_record_are_explicit():
    assert_code(WRONG_RECORD, parse_record, b'X', 0)
    assert_code(DATA_TOO_BIG, parse_header, b'GIF89a' + pack('<HHBBB', 0, 1, 0, 0, 0))
    assert_code(DATA_TOO_BIG, parse_header, b'GIF89a' + pack('<HHBBB', 2049, 2048, 0, 0, 0))
    assert_code(DATA_TOO_BIG, parse_record, b'X' * (MAX_INPUT_BYTES + 1), 0)
    assert_code(DATA_TOO_BIG, parse_record, b'', MAX_INPUT_BYTES)
    header, _ = parse_header(b'GIF89a' + pack('<HHBBB', 1024, 4096, 0, 0, 0))
    assert header.width * header.height == MAX_PIXELS


def test_header_descriptor_are_immutable_plain_serializable_values():
    header, _ = parse_header(HEADER)
    descriptor, _ = parse_image_descriptor(DESCRIPTOR, 0)
    assert json.loads(json.dumps(asdict(header)))['global_palette'][1] == [255, 255, 255]
    assert json.loads(json.dumps(asdict(descriptor)))['width'] == 1
    with pytest.raises(FrozenInstanceError):
        header.width = 7
    forged = GifImageDescriptor(0, 0, 1, 1, 1, False, ())
    with pytest.raises(TypeError):
        decode_image_data(b'', 0, forged)


@pytest.mark.parametrize('offset', [True, -1, 0.5])
def test_host_offset_types_do_not_silently_convert(offset):
    with pytest.raises(ValueError):
        parse_record(b';', offset)
