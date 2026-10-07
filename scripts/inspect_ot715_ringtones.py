"""Inventory the original OT-715 sound catalogue without synthesising audio.

The supported-image addresses come from the native catalogue, rather than a
signature scan. Raw resources are external inputs; the default output contains
metadata only. SEQ section lengths follow original 03C03F70/03C040E2, and its
command boundaries follow 03C03CB0 (opcodes 2 and 17hex have a second word).
Unknown opcodes, formats and reset instrument state remain explicit.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from ot715.sequence import decode_sequence
from ot715.ial import decode_ial


SUPPORTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
BANK_ADDRESS = 0x03AFB644
CATALOGUE_ADDRESS = 0x03B3DE50
CATALOGUE_COUNT_ADDRESS = 0x03B3DE4C
RECORD_BYTES = 56


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(raw: bytes, address: int, size: int) -> bytes:
    offset = address - IMAGE_BASE
    if size < 0 or offset < 0 or offset + size > len(raw):
        raise ValueError(f'Resource read outside image: {address:#010x}+{size}')
    return raw[offset:offset + size]


def inspect_commands(data: bytes) -> dict:
    """Inspect native word boundaries without assigning unsupported semantics.

    Unlike playback decoding, this retains notes whose channel reset instrument
    is unknown. They describe stored data, not a claim that a renderer can play
    it. An opcode-17 parameter cannot accidentally end a section.
    """
    if not data or len(data) % 2 or len(data) > 65536:
        raise ValueError('SEQ commands require bounded complete halfwords')
    words = struct.unpack(f'<{len(data) // 2}H', data)
    position = tick = 0
    relative_time_base = 1
    instruments, volumes = {}, {}
    commands, notes, programs = [], [], []
    unsupported = set()
    ended = False
    while position < len(words):
        index = position
        word = words[position]
        position += 1
        opcode, argument = word & 31, word >> 5
        channel, value = (word >> 5) & 15, word >> 9
        item = dict(word_index=index, word=word, opcode=opcode, argument=argument,
                    tick=tick)
        if word == 0x01FE:
            ended = True
            commands.append(item)
            break
        if opcode in (2, 0x17):
            if position == len(words):
                raise ValueError(f'Truncated SEQ opcode {opcode:#x} parameter')
            parameter = words[position]
            position += 1
            item['parameter'] = parameter
            if opcode == 2:
                notes.append(dict(word_index=index, channel=channel, pitch=value,
                                  program=instruments.get(channel),
                                  volume=volumes.get(channel), velocity=parameter & 63,
                                  start_tick=tick, duration_operand=parameter >> 6,
                                  relative_time_base=relative_time_base,
                                  duration_ticks=(parameter >> 6) * relative_time_base))
            else:
                unsupported.add(opcode)
        elif opcode == 3:
            instruments[channel] = value
            programs.append(dict(word_index=index, channel=channel, program=value,
                                 family=value >> 3, variant=value & 7, tick=tick))
        elif opcode == 4:
            volumes[channel] = value
        elif opcode == 0x16:
            tick += argument
        elif opcode == 0x1B:
            if not argument:
                raise ValueError('SEQ zero relative time base is forbidden')
            relative_time_base = argument
        else:
            unsupported.add(opcode)
        commands.append(item)
    # Nominal gates can overlap on the same channel. Unknown controls may alter
    # voices/timing, so this count is structural, not asserted DSP output.
    boundaries = sorted((time, delta) for n in notes if n['velocity'] and n['duration_ticks']
                        for time, delta in ((n['start_tick'], 1),
                                            (n['start_tick'] + n['duration_ticks'], -1)))
    active = polyphony = 0
    for _, delta in boundaries:
        active += delta
        polyphony = max(polyphony, active)
    duration = max([tick] + [n['start_tick'] + n['duration_ticks'] for n in notes])
    return dict(ended=ended, consumed_words=position, trailing_words=len(words) - position,
                opcode_counts=dict(sorted(Counter(c['opcode'] for c in commands).items())),
                unsupported_opcodes=sorted(unsupported), commands=commands, notes=notes,
                instruments=programs, wait_ticks=tick, nominal_duration_ticks=duration,
                nominal_gate_polyphony=polyphony,
                notes_with_unknown_channel_state=sum(n['program'] is None or n['volume'] is None
                                                     for n in notes))


def inspect_sequence(data: bytes) -> dict:
    """Read native 24-byte SEQ header and bounded 8-byte section records."""
    if len(data) < 24 or data[:4] != b'.SEQ' or data[4] & 15 != 1:
        raise ValueError('Resource lacks the original supported SEQ header')
    scalar = int.from_bytes(data[18:21], 'little')
    count = data[22]
    if not count or not scalar:
        raise ValueError('SEQ requires a positive scalar and section count')
    offset = 24
    sections = []
    for index in range(count):
        if offset + 8 > len(data):
            raise ValueError('Truncated SEQ section header')
        header = data[offset:offset + 8]
        if header[0] & 63 != 0x1E:
            raise ValueError('SEQ section lacks the native marker')
        record_bytes = int.from_bytes(header[3:6], 'little') * 2
        if record_bytes < 8 or offset + record_bytes > len(data):
            raise ValueError('SEQ section length exceeds its catalogue resource')
        payload = data[offset + 8:offset + record_bytes]
        item = dict(index=index, offset=offset, type=header[2] & 63,
                    record_bytes=record_bytes, payload_offset=offset + 8,
                    payload_bytes=len(payload), payload_sha256=_digest(payload))
        if item['type'] == 1:
            item['structure'] = inspect_commands(payload)
            try:
                score = decode_sequence(payload, tick_microseconds=scalar)
            except ValueError as exc:
                item['playback_decode'] = dict(supported=False, reason=str(exc))
            else:
                item['playback_decode'] = dict(supported=True, nominal_multiplier=1,
                                              duration_us=score.duration_us,
                                              polyphony=score.polyphony,
                                              note_count=len(score.notes))
        sections.append(item)
        offset += record_bytes
    return dict(format='SEQ', raw_tick_scalar=scalar, section_count=count,
                header_loop_descriptors_hex=data[10:18].hex(),
                timing_provenance='Header scalar; native parser multiplies by mutable '
                                  '0307EBE6. Reported durations assume multiplier 1.',
                sections=sections, trailing_bytes=len(data) - offset)


def inspect_vox(data: bytes) -> dict:
    """Inventory original aligned nine-word frames; do not guess the codec.

    All twelve catalogue assets use 0990, seven opaque payload words and a flags
    word (0200, with bit14 set each twelfth frame). The 14-byte body suggests a
    speech codec, but frame shape alone does not identify one or its sample rate.
    Incidental 0990 inside a body is data, not a second frame marker.
    """
    if (not isinstance(data, bytes) or len(data) < 22 or data[:4] != b'.VOX'
            or (len(data) - 4) % 18 or len(data) > 18 * 4096 + 4):
        raise ValueError('VOX requires bounded original aligned nine-word frames')
    payload = bytearray()
    flags = []
    for index, offset in enumerate(range(4, len(data), 18)):
        frame = data[offset:offset + 18]
        if frame[:2] != b'\x90\x09':
            raise ValueError(f'VOX aligned frame {index} lacks its original 0990 word')
        flag = int.from_bytes(frame[-2:], 'little')
        if flag != 0x0200 | (0x4000 if index % 12 == 11 else 0):
            raise ValueError(f'VOX aligned frame {index} has an unestablished flags pattern')
        payload.extend(frame[2:16])
        flags.append(flag)
    return dict(format='VOX', frame_bytes=18, frame_count=len(flags), first_word=0x0990,
                opaque_bytes_per_frame=14, opaque_payload_sha256=_digest(payload),
                flags_counts=dict(sorted(Counter(flags).items())),
                periodic_flag=0x4000, periodic_flag_interval_frames=12,
                codec='UNKNOWN; framing does not establish PCM/GSM-HR/ADPCM',
                sample_rate=None, duration_us=None)


def inventory(raw: bytes, *, verify_image: bool = True) -> dict:
    digest = _digest(raw)
    if verify_image and digest != SUPPORTED_SHA256:
        raise ValueError('Catalogue addresses require the established OT-715 image SHA256')
    bank_header = _read(raw, BANK_ADDRESS, 8)
    if bank_header[:4] != bytes((0xA3, 0, 3, 0x10)):
        raise ValueError('Original A3 bank header differs')
    bank_count = int.from_bytes(bank_header[4:8], 'little')
    if not 2 <= bank_count <= 256:
        raise ValueError('A3 entry count is outside the bounded inventory')
    # The final offset is a sentinel, not an additional file entry. It also
    # establishes the last sound's extent without scanning for another bank.
    offsets = struct.unpack(f'<{bank_count + 1}I',
                            _read(raw, BANK_ADDRESS + 8, (bank_count + 1) * 4))
    if (offsets[0] != 8 + (bank_count + 1) * 4 or
            any(a >= b for a, b in zip(offsets, offsets[1:]))):
        raise ValueError('A3 entries overlap or have an invalid directory boundary')
    count = int.from_bytes(_read(raw, CATALOGUE_COUNT_ADDRESS, 4), 'little')
    if count != bank_count - 2:
        raise ValueError('A0 sound catalogue and A3 bank counts disagree')
    resources = []
    seen = set()
    for index in range(count):
        record_address = CATALOGUE_ADDRESS + index * RECORD_BYTES
        record = _read(raw, record_address, RECORD_BYTES)
        size, opaque, resource_id = struct.unpack_from('<IIH', record)
        bank_index = resource_id - 0xA300
        if resource_id in seen or not 2 <= bank_index < bank_count:
            raise ValueError('A0 sound record has a duplicate/invalid A3 ID')
        seen.add(resource_id)
        catalogue_filename = record[10:].split(b'\0', 1)[0].decode('ascii')
        # A few original records contain an extra terminal dot. Retain it as
        # evidence, but avoid Windows silently trimming extraction filenames.
        filename = catalogue_filename.rstrip('.')
        if not filename or Path(filename).name != filename or '/' in filename or '\\' in filename:
            raise ValueError('Sound filename is not a safe catalogue basename')
        address = BANK_ADDRESS + offsets[bank_index]
        extent = offsets[bank_index + 1] - offsets[bank_index]
        if not size or size > extent or extent - size > 3:
            raise ValueError('A0 sound size exceeds/differs from the linked A3 extent')
        padding = _read(raw, address + size, extent - size)
        if any(padding):
            raise ValueError('A3 bank padding is not the established zero alignment')
        data = _read(raw, address, size)
        signature = data[:4].decode('ascii', errors='replace')
        expected_signature = '.' + filename.rsplit('.', 1)[-1]
        if signature != expected_signature:
            raise ValueError('Sound catalogue extension differs from its native signature')
        item = dict(resource_id=resource_id, encoded_source_id=0x90A30000 | resource_id,
                    filename=filename, catalogue_filename=catalogue_filename,
                    catalogue_address=record_address,
                    catalogue_opaque_word=opaque, address=address, bytes=size,
                    bank_extent_bytes=extent, bank_padding_bytes=len(padding),
                    sha256=_digest(data), format=signature[1:])
        if signature == '.SEQ':
            item['sequence'] = inspect_sequence(data)
        elif signature == '.IAL':
            item['ial'] = decode_ial(data).metadata()
            item['data_decode'] = dict(supported=True,
                                      evidence='Original 03C48C36 binary-to-iMelody exporter')
            item['playback_decode'] = dict(supported=True,
                rendering='model_fit: shared quarter-duty pulse; original ARM interpreter/register timing',
                policy='Guarded two-pass native file preview; provisional factory tuning/gain',
                implementation='src/ot715/tone.py')
        elif signature == '.VOX':
            item['vox'] = inspect_vox(data)
            item['playback_decode'] = dict(supported=False,
                                          reason='VOX framing known; encoded audio codec unestablished')
        else:
            item['playback_decode'] = dict(supported=False,
                                          reason='Unknown native sound format')
        resources.append(item)
    lists = []
    for index in range(2):
        data = _read(raw, BANK_ADDRESS + offsets[index], offsets[index + 1] - offsets[index])
        if len(data) % 4:
            raise ValueError('A3 leading reference list has incomplete words')
        references = list(struct.unpack(f'<{len(data) // 4}I', data))
        if any(ref & 0xFFFF not in seen or ref >> 16 != 0x90A3 for ref in references):
            raise ValueError('A3 leading list refers outside the sound catalogue')
        lists.append(dict(bank_index=index, address=BANK_ADDRESS + offsets[index],
                          bytes=len(data), references=references,
                          purpose='Original encoded-source list; consumer role unresolved'))
    return dict(schema=1, firmware_sha256=digest, image_bytes=len(raw),
                image_base=IMAGE_BASE, catalogue_address=CATALOGUE_ADDRESS,
                bank_address=BANK_ADDRESS, bank_count=bank_count,
                resource_count=count, format_counts=dict(Counter(r['format'] for r in resources)),
                leading_reference_lists=lists, resources=resources,
                boundary='Stored data and decoder coverage only; no DSP/instrument substitution')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path, help='External original OT-715 raw .dat image')
    parser.add_argument('--output', type=Path, help='Write JSON metadata instead of stdout')
    parser.add_argument('--extract-dir', type=Path,
                        help='Optionally extract raw original resources into a private directory')
    args = parser.parse_args(argv)
    raw = args.firmware.read_bytes()
    result = inventory(raw)
    if args.output and args.output.resolve() == args.firmware.resolve():
        parser.error('Output must not replace the input firmware')
    if args.extract_dir:
        # Never overwrite existing files, including firmware or user captures.
        args.extract_dir.mkdir(parents=True, exist_ok=True)
        for resource in result['resources']:
            target = args.extract_dir / resource['filename']
            with target.open('xb') as stream:
                stream.write(_read(raw, resource['address'], resource['bytes']))
    rendered = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding='utf-8')
    else:
        print(rendered, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
