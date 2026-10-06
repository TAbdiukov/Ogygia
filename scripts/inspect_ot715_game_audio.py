"""Follow original Games sound references into the read-only A6 VOX bank.

This supported-image audit follows the native loader's ADR/BL references, the
linked physical resource directory and A0 filename records. It does not infer
game sounds from the ringtone catalogue, render audio or change a guest. Output
contains metadata, hashes and native call addresses; extraction is opt-in.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from inspect_ot715_ringtones import inspect_vox
from ot715.resources import inspect_directory


SUPPORTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
LOADER_START, LOADER_END = 0x03EEDDF8, 0x03EEDE68
LOOKUP, PLAY = 0x03EE8708, 0x03EE875C
RECORD_BYTES = 56
CALL_SCAN_START, CALL_SCAN_END = 0x03EE3000, 0x03EF1500


def read(raw, address, size):
    offset = address - IMAGE_BASE
    if size < 0 or offset < 0 or offset + size > len(raw):
        raise ValueError(f'Game resource read outside image: {address:#010x}+{size}')
    return raw[offset:offset + size]


def halfword(raw, address):
    return int.from_bytes(read(raw, address, 2), 'little')


def thumb_bl_target(raw, address):
    """Decode the original ARMv4T two-halfword BL encoding, not Thumb-2 BLX."""
    high, low = struct.unpack('<HH', read(raw, address, 4))
    if high & 0xF800 != 0xF000 or low & 0xF800 != 0xF800:
        raise ValueError('Native Games reference is not an ARMv4T BL')
    displacement = high & 0x7FF
    if displacement & 0x400:
        displacement -= 0x800
    return (address + 4 + (displacement << 12) + ((low & 0x7FF) << 1)) & 0xFFFFFFFF


def loader_references(raw):
    """Retain slot order from the actual ADR r0 / BL loader instructions."""
    if halfword(raw, LOADER_START) != 0xB580 or halfword(raw, LOADER_END - 2) != 0xBD80:
        raise ValueError('Original Games sound loader frame changed')
    references = []
    for address in range(LOADER_START + 2, LOADER_END - 2, 6):
        instruction = halfword(raw, address)
        if instruction & 0xFF00 != 0xA000 or thumb_bl_target(raw, address + 2) != LOOKUP:
            raise ValueError('Original Games sound loader reference changed')
        path_address = ((address + 4) & ~3) + (instruction & 255) * 4
        path = read(raw, path_address, 64).split(b'\0', 1)[0].decode('ascii')
        if not path.startswith('/SDM/GAMES/') or not path.endswith('.vox'):
            raise ValueError('Native Games reference is not its established VOX path')
        name = path.removeprefix('/SDM/GAMES/')
        if Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('Native Games filename is not a safe basename')
        references.append(dict(slot=len(references), loader_call=address + 2,
                               path_address=path_address, path=path, filename=name))
    return references


def short_bank(raw, tag):
    entries = [entry for entry in inspect_directory(raw)['entries'] if entry['tag'] == tag]
    if len(entries) != 1 or entries[0]['kind'] != 0x1000:
        raise ValueError(f'Original linked bank {tag:02X} is absent, duplicated or not type1000')
    entry = entries[0]
    address = entry['address'] + 4
    count = halfword(raw, address + 4)
    if not 1 <= count <= 256:
        raise ValueError('Linked short-bank count is outside the bounded inventory')
    offsets = struct.unpack(f'<{count + 1}H', read(raw, address + 6, (count + 1) * 2))
    if offsets[0] != 6 + (count + 1) * 2 or any(a >= b for a, b in zip(offsets, offsets[1:])):
        raise ValueError('Linked short-bank offsets overlap or cross the directory')
    if address + offsets[-1] != entry['next']:
        raise ValueError('Linked short-bank sentinel differs from the next physical resource')
    return dict(linked_record=entry['address'], address=address, count=count, offsets=offsets)


def play_references(raw):
    """Find direct BL encodings and retain immediate slots without guessing.

    This is a bounded static reference list, not proof that a branch executed.
    All current references use the immediately preceding MOVS r0,#slot. A future
    computed selector is reported as unknown rather than back-propagated through
    a guessed execution path.
    """
    references = []
    for address in range(CALL_SCAN_START, CALL_SCAN_END - 2, 2):
        instruction = halfword(raw, address)
        if instruction & 0xF800 != 0xF000:
            continue
        try:
            target = thumb_bl_target(raw, address)
        except ValueError:
            continue
        if target != PLAY:
            continue
        previous = halfword(raw, address - 2)
        slot = previous & 255 if previous & 0xFF00 == 0x2000 else None
        domain = ('Killer Expo implementation' if 0x03EE5000 <= address < 0x03EE6800 else
                  'Run Run Run implementation' if 0x03EEE300 <= address < 0x03EEF480 else
                  'Shared game actor/framework code')
        references.append(dict(pc=address, raw_offset=address - IMAGE_BASE,
                               slot=slot, code_domain=domain,
                               confidence='VERIFIED OBSERVATION: original static BL reference; runtime trigger separate'))
    return references


def inventory(raw, *, verify_image=True):
    digest = hashlib.sha256(raw).hexdigest()
    if verify_image and digest != SUPPORTED_SHA256:
        raise ValueError('Game-audio addresses require the established OT-715 image SHA256')
    game_bank, catalogue_bank = short_bank(raw, 0xA6), short_bank(raw, 0xA0)
    if catalogue_bank['count'] != 10:
        raise ValueError('Original A0 catalogue group count changed')
    count_address = catalogue_bank['address'] + catalogue_bank['offsets'][8]
    catalogue_address = catalogue_bank['address'] + catalogue_bank['offsets'][9]
    count = int.from_bytes(read(raw, count_address, 4), 'little')
    if catalogue_address != count_address + 4 or count != game_bank['count']:
        raise ValueError('Game A0 catalogue and A6 bank counts disagree')
    if catalogue_address + count * RECORD_BYTES != catalogue_bank['address'] + catalogue_bank['offsets'][10]:
        raise ValueError('Game A0 records exceed their native catalogue extent')
    loaded = loader_references(raw)
    if len(loaded) != count or len({row['filename'] for row in loaded}) != count:
        raise ValueError('Native game loader does not cover the complete A6 catalogue')
    slot_by_name = {row['filename']: row for row in loaded}
    calls = play_references(raw)
    if any(row['slot'] is not None and not 0 <= row['slot'] < count for row in calls):
        raise ValueError('Native game call refers outside its loaded sound slots')
    resources = []
    for index in range(count):
        record_address = catalogue_address + index * RECORD_BYTES
        record = read(raw, record_address, RECORD_BYTES)
        size, opaque, identifier = struct.unpack_from('<IIH', record)
        if identifier != 0xA600 + index:
            raise ValueError('Game A0 resource ID differs from its A6 directory index')
        name = record[10:].split(b'\0', 1)[0].decode('ascii')
        if name not in slot_by_name:
            raise ValueError('Game A0 filename lacks a native game loader reference')
        address = game_bank['address'] + game_bank['offsets'][index]
        extent = game_bank['offsets'][index + 1] - game_bank['offsets'][index]
        if size != extent:
            raise ValueError('Game A0 payload length differs from its exact A6 extent')
        data = read(raw, address, size)
        framing = inspect_vox(data)
        reference = slot_by_name[name]
        resources.append(dict(resource_id=identifier, encoded_source_id=0x90A60000 | identifier,
            filename=name, catalogue_address=record_address, catalogue_opaque_word=opaque,
            address=address, raw_offset=address - IMAGE_BASE, bytes=size,
            sha256=hashlib.sha256(data).hexdigest(), loader=reference,
            callers=[call for call in calls if call['slot'] == reference['slot']],
            format='VOX', vox=framing, sequence=None, instruments=None,
            current_emulator=dict(decoded_audio=False, renderer=False,
                reason='VOX codec and DSP stream1 decode contract unestablished; A6 outside current preview admission')))
    return dict(schema=1, firmware_sha256=digest, image_bytes=len(raw), image_base=IMAGE_BASE,
        game_bank=game_bank, catalogue_address=catalogue_address, catalogue_count_address=count_address,
        resource_count=count, format_counts=dict(Counter(row['format'] for row in resources)),
        total_frames=sum(row['vox']['frame_count'] for row in resources),
        native_lookup=0x03C17A72, native_sound_wrapper=PLAY, native_loader=LOADER_START,
        native_slot_table=0x030DA2A0, resources=resources,
        computed_slot_calls=[row for row in calls if row['slot'] is None],
        boundary='VERIFIED OBSERVATION: stored original references/extents/framing; codec, rate, timbre and runtime branch outcomes unknown')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path, help='External original OT-715 raw image')
    parser.add_argument('--output', type=Path, help='Write metadata JSON rather than stdout')
    parser.add_argument('--extract-dir', type=Path, help='Optionally extract original payloads privately; never overwrite files')
    args = parser.parse_args(argv)
    raw = args.firmware.read_bytes()
    result = inventory(raw)
    if args.output and args.output.resolve() == args.firmware.resolve():
        parser.error('Output must not replace the external firmware')
    if args.extract_dir:
        args.extract_dir.mkdir(parents=True, exist_ok=True)
        for row in result['resources']:
            with (args.extract_dir / row['filename']).open('xb') as stream:
                stream.write(read(raw, row['address'], row['bytes']))
    rendered = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding='utf8')
    else:
        print(rendered, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
