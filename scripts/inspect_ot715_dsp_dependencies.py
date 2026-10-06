"""Read-only Games VOX/DSP dependency archaeology for the supported OT image.

This reports native ARM instructions, the separate optional DSP download bank,
numeric tuning leads and exact reference-table matches. It executes/compiles no
reference code, supplies no codec, renders no PCM and modifies no guest state.
All extracted values remain in the caller's private metadata report.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB


SUPPORTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
RESOURCE_START, RESOURCE_END = 0x03FEA000, 0x03FF8FB8
PATCH_TABLE = 0x03FFA030
NATIVE_RANGES = {
    'resource_range_registration': (0x03C1E0AE, 0x03C1E0F6),
    'optional_patch_sender': (0x03C25AB4, 0x03C25B18),
    'vox_header': (0x03C04180, 0x03C041A4),
    'stream_selection': (0x03C03492, 0x03C034DC),
    'framed_ring_scanner': (0x03CD8F32, 0x03CD8FAE),
    'framed_mailbox_producer': (0x03CD8A86, 0x03CD8B12),
    'alternate_8f_producer': (0x03CD7758, 0x03CD7808),
    'seq_instrument_packer': (0x03C04C2A, 0x03C04C6A),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(raw, address, size, *, image_base=IMAGE_BASE):
    offset = address - image_base
    if size < 0 or offset < 0 or offset + size > len(raw):
        raise ValueError(f'Image read out of bounds: {address:#x}+{size}')
    return raw[offset:offset + size]


def optional_patch_packets(raw, *, table=PATCH_TABLE, image_base=IMAGE_BASE):
    """Follow native pointer/count boundaries without interpreting DSP payloads."""
    rows = []
    for index in range(128):
        address = int.from_bytes(read(raw, table + index * 4, 4, image_base=image_base), 'little')
        if not address:
            return dict(table_address=table, pointer_count=len(rows),
                        terminal_pointer_address=table + index * 4,
                        halfwords=sum(row['halfwords'] for row in rows),
                        opcode_counts=dict(sorted(Counter(row['opcode'] for row in rows).items())),
                        packets=rows,
                        native_final_packet=[0x0238, 0x8000],
                        interpretation='Original optional sender framing; DSP operations remain opaque')
        header = int.from_bytes(read(raw, address, 2, image_base=image_base), 'little')
        count, opcode = header >> 8, header & 255
        if not 0 < count < 128:
            raise ValueError('Patch packet fails original positive high-byte count bound')
        data = read(raw, address, count * 2, image_base=image_base)
        words = struct.unpack(f'<{count}H', data)
        row = dict(index=index, address=address, raw_offset=address - image_base,
                   header=header, opcode=opcode, halfwords=count, sha256=digest(data))
        if opcode == 0x37 and count >= 3:
            row.update(inner_count=words[1], target_word=words[2],
                       inner_count_matches_payload=words[1] == count - 3,
                       interpretation='Memory-write interpretation strongly inferred from native protocol')
        else:
            row['interpretation'] = 'Opaque DSP command; no instrument or codec assigned'
            if opcode == 0x2A and count >= 5:
                row['descriptor_words'] = list(words[1:5])
                row['matches_counted_u32_block_shape'] = count == 5 + 2 * words[1]
        rows.append(row)
    raise ValueError('Patch pointer table has no bounded original terminator')


def direct_layout_probe(data):
    """Bound simple storage hypotheses, without disassembling or identifying a core.

    Motorola's DSP56600 manual defines 24-bit instruction words. LSI's original
    Oak-compatible CWDSP167x manual, instruction RET, defines bits15..6=0100010110.
    These mixed code/data bytes are not an independently recovered text section;
    neither a hit nor an absence identifies/excludes a DSP, encryption or packing.
    """
    halfwords = struct.unpack(f'<{len(data) // 2}H', data[:len(data) // 2 * 2])
    layouts = []
    for width in (3, 4):
        for alignment in range(width):
            values = [int.from_bytes(data[i:i + width], 'little')
                      for i in range(alignment, len(data) - width + 1, width)]
            layouts.append(dict(width=width, alignment=alignment, words=len(values),
                zero_words=values.count(0), words_equal_00000c=values.count(12),
                nonzero_high_byte_words=sum(value > 0xFFFFFF for value in values)))
    return dict(bytes=len(data), aligned_le16_oak_ret_mask_matches=sum(
                    word & 0xFFC0 == 0x4580 for word in halfwords),
                layouts=layouts,
                confidence='WORKING HYPOTHESIS comparison only; mixed region, unknown code boundary/packing',
                identified_isa=None,
                manuals=['https://www.nxp.com/docs/en/user-guide/DSP56600FM.pdf',
                         'https://www.icbase.com/pdf/LSI/LSI00490106.pdf'])


def reference_arrays(source, *, allow_symbolic=False):
    """Parse numeric ROM initializers as data; expressions are explicitly rejected."""
    source = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    pattern = r'(ShortwordRom|LongwordRom)\s+(\w+)\s*(?:\[[^\]]+\]\s*)+\s*=\s*\{'
    result = []
    for match in re.finditer(pattern, source):
        start, depth, end = match.end(), 1, match.end()
        while depth and end < len(source):
            depth += (source[end] == '{') - (source[end] == '}')
            end += 1
        if depth:
            raise ValueError('Reference ROM initializer is truncated')
        body = source[start:end - 1]
        tokens = [token.strip() for token in re.sub(r'[{}]', ' ', body).split(',') if token.strip()]
        literal = r'[-+]?(?:0[xX][0-9a-fA-F]+|0[0-7]*|[1-9]\d*)'
        if any(re.fullmatch(literal, token) is None for token in tokens):
            if allow_symbolic:
                result.append(dict(name=match[2], width=2 if match[1] == 'ShortwordRom' else 4,
                    values=None, unresolved='Symbolic reference initializer; never evaluated or compiled'))
                continue
            raise ValueError(f'Reference ROM initializer {match[2]} is not numeric data')
        def value(token):
            unsigned = token.lstrip('+-')
            base = 16 if unsigned.lower().startswith('0x') else 8 if unsigned.startswith('0') else 10
            return int(token, base)
        values = [value(token) for token in tokens]
        width = 2 if match[1] == 'ShortwordRom' else 4
        if not values or any(not -(1 << (width * 8 - 1)) <= value < (1 << (width * 8 - 1)) for value in values):
            raise ValueError('Reference ROM initializer has an invalid signed value')
        result.append(dict(name=match[2], width=width, values=values))
    if not result:
        raise ValueError('No supported numeric ROM initializers found in reference')
    return result


def reference_table_search(raw, arrays):
    """Search exact 16-value anchors; absence does not exclude transformed/ROM data."""
    result = []
    for table in arrays:
        values, width = table['values'], table['width']
        if values is None:
            result.append(dict(name=table['name'], values=None, width=width,
                               searched_anchors=0, matches=[], unresolved=table['unresolved']))
            continue
        transforms = [('little', '<', width, True), ('big', '>', width, True)]
        if width == 2:
            transforms += [('sign_extended_le32', '<', 4, True), ('zero_extended_le32', '<', 4, False)]
        anchors, matches = 0, []
        for index in range(0, len(values) - 15, 16):
            selected = values[index:index + 16]
            if len(set(selected)) < 8:
                continue  # Low-information zero/default runs are not codec evidence.
            for name, endian, output_width, signed in transforms:
                code = ('h' if output_width == 2 else 'i') if signed else 'I'
                encoded = selected if signed else [value & 65535 for value in selected]
                needle = struct.pack(endian + code * 16, *encoded)
                anchors += 1
                offset = 0
                while (offset := raw.find(needle, offset)) >= 0:
                    matches.append(dict(raw_offset=offset, physical_address=IMAGE_BASE + offset,
                                        reference_value_index=index, transform=name, bytes=len(needle)))
                    offset += 1
        result.append(dict(name=table['name'], values=len(values), width=width,
                           searched_anchors=anchors, matches=matches))
    return dict(tables=result, searched_anchors=sum(row['searched_anchors'] for row in result),
                matching_tables=sum(bool(row['matches']) for row in result),
                scope='Exact ordered 16-value anchors with at least eight distinct values; '
                      'LE/BE native width and signed/zero-extended LE32 shortwords. '
                      'No match cannot exclude reordered, rescaled, compressed or internal-ROM tables.')


def inspect(raw, *, reference=None):
    if digest(raw) != SUPPORTED_SHA256:
        raise ValueError('DSP dependency addresses require the established OT image SHA256')
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    instructions = {}
    for name, (start, end) in NATIVE_RANGES.items():
        data = read(raw, start, end - start)
        instructions[name] = dict(start=start, end=end, sha256=digest(data),
            instructions=[dict(address=item.address, mnemonic=item.mnemonic, operands=item.op_str)
                          for item in decoder.disasm(data, start)])
    pitch_words = struct.unpack('<12H', read(raw, 0x03FEA72A, 24))
    pitches = [word * 1000 / 65536 for word in pitch_words]
    result = dict(schema=1, firmware_sha256=digest(raw), image_bytes=len(raw),
        registered_resource_region=dict(start=RESOURCE_START, end=RESOURCE_END,
            hashed_half_open_bytes=RESOURCE_END - RESOURCE_START,
            sha256=digest(read(raw, RESOURCE_START, RESOURCE_END - RESOURCE_START)),
            endpoint_semantics='Native configured end; physical inclusive/exclusive semantics unknown',
            native_initializer=0x03C1E0AE, dsp_resource_setup=[0x045D, 4, 0x03FE, 0xA000]),
        numeric_pitch_table=dict(address=0x03FEA72A, words=list(pitch_words), frequencies_hz=pitches,
            equal_tempered_q16_khz=all(abs(word - round(440 * 2 ** ((i - 9) / 12) * 65536 / 1000)) == 0
                                      for i, word in enumerate(pitch_words)),
            classification='VERIFIED numeric identity; exact DSP indexing/scaling unresolved'),
        optional_patch_bank=optional_patch_packets(raw), native=instructions,
        boundary='No DSP ISA, original instrument algorithm, VOX codec, frame duration or PCM rate established')
    result['optional_patch_bank']['labels'] = dict(
        address=0x03FFA000, ascii=read(raw, 0x03FFA000, 8).decode('ascii'),
        secondary_address=0x03FFA024, secondary_ascii=read(raw, 0x03FFA024, 8).decode('ascii'),
        interpretation='Version labels; no processor identification or code-boundary claim')
    result['direct_layout_probe'] = dict(
        start=0x03FEA7F0, end=RESOURCE_END,
        start_reason='First instruction-looking pairs following known tuning data; unproved code boundary',
        **direct_layout_probe(read(raw, 0x03FEA7F0, RESOURCE_END - 0x03FEA7F0)))
    if reference is not None:
        result['reference'] = dict(sha256=digest(reference),
            source_url='https://www.3gpp.org/ftp/Specs/archive/06_series/06.06/0606-421.zip',
            compiled_or_executed=False,
            **reference_table_search(raw, reference_arrays(reference.decode('ascii'), allow_symbolic=True)))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--gsmhr-reference', type=Path, help='Optional external GSM06.06 SP_ROM.C; never compiled')
    parser.add_argument('--output', required=True, type=Path, help='Private metadata JSON destination')
    args = parser.parse_args(argv)
    if args.output.resolve() in {path.resolve() for path in (args.firmware, args.gsmhr_reference) if path}:
        parser.error('Metadata output must not replace a source input')
    result = inspect(args.firmware.read_bytes(),
                     reference=args.gsmhr_reference.read_bytes() if args.gsmhr_reference else None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
