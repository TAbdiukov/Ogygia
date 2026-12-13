"""Decode the TH42V-3EALRU1 receive and browser naming metadata."""

import argparse
import json
import os
from pathlib import Path
import re
from struct import unpack_from
from time import perf_counter

from ot756.firmware import validate_image
from ot756.flash import NorFlash, SECTOR_SIZE
from ot756.sound_inspection import DIRECTORY_BLOCK, _Volume


BASE = 0x03000000
OBEX_TABLE_OFFSET = 0x701EF4
OBEX_ROW_SIZE = 80
OBEX_DIRECTORY_OFFSET = 0x703614
OBEX_DIRECTORY_SIZE = 0x54
RESOURCE_CHAIN = 0x03800034
OBEX_RESOURCE_GROUP = 0x84
FIXTURES = {b"WAPCHK.JAR", b"HEXCHECK.JAD", b"MIDICTRL.MID", b"JARTEST.BIN",
            b"A5173381.JAR", b"A5173381.JAD"}
INTERNAL = re.compile(rb"internal:[a-zA-Z0-9._/#%?&=:+-]*")


def string(image, address):
    offset = address - BASE
    return image[offset:image.index(0, offset)].decode("ascii")


def canonical_suffix(image, media):
    # ADD PC at C4536C indexes byte offsets from its Thumb PC (C45370).
    target = 0x03C45370 + image[0x00C45370 + media] * 2
    instruction = unpack_from("<H", image, target - BASE)[0]
    # The high media cases jump to ADR instructions past the string pool.
    if instruction & 0xF800 == 0xE000:
        target = target + 4 + (instruction & 0x7FF) * 2
        instruction = unpack_from("<H", image, target - BASE)[0]
    if instruction & 0xFF00 != 0xA100:
        raise ValueError(f"Unexpected suffix selector for media {media}")
    return string(image, ((target + 4) & ~3) + (instruction & 0xFF) * 4)


def path_suffix(image, media):
    # This is the independent switch in C417DA, reached at C41A72.
    displacement = unpack_from("<H", image, 0xC41A78 + media * 2)[0]
    target = 0x03C41A76 + displacement * 2
    instruction = unpack_from("<H", image, target - BASE)[0]
    if instruction & 0xFF00 != 0xA100:
        raise ValueError(f"Unexpected path suffix selector for media {media}")
    return string(image, ((target + 4) & ~3) + (instruction & 0xFF) * 4)


def obex_resource(image):
    address = RESOURCE_CHAIN
    seen = set()
    while address and address not in seen:
        seen.add(address)
        offset = address - (BASE if address >= BASE else 0x02800000)
        next_address, group, kind, count = unpack_from("<IHHH", image, offset)
        if group == OBEX_RESOURCE_GROUP:
            if kind != 0x1000 or count < 1:
                raise ValueError("Unexpected OBEX resource layout")
            displacement = unpack_from("<H", image, offset + 10)[0]
            byte_offset = offset + 4 + displacement
            value = image[byte_offset]
            return dict(record=f"{address:08X}", value_address=f"{address + 4 + displacement:08X}",
                        raw_offset=byte_offset, first_byte=value, type_rows=74 if value else 71)
        address = next_address
    raise ValueError("No OBEX resource group in the ROM chain")


def obex_resource_backing(image, backing, raw_offset):
    try:
        flash = NorFlash(image, backing, read_only=True)
    except (OSError, ValueError) as error:
        return dict(backing=str(backing), error=str(error))
    sector, offset = divmod(raw_offset, SECTOR_SIZE)
    overlay = flash.sectors.get(sector)
    return dict(backing=str(backing), overlay=overlay is not None,
                first_byte=image[raw_offset] if overlay is None else overlay[offset])


def switch_targets(image, table, pc, count):
    return [f"{pc + 4 + 2 * offset:08X}"
            for offset in image[table - BASE:table - BASE + count]]


def obex_rows(image):
    for index in range(74):
        offset = OBEX_TABLE_OFFSET + index * OBEX_ROW_SIZE
        media = image[offset]
        mime = image[offset + 4:offset + 0x38].split(b"\0", 1)[0].decode("ascii")
        close_selector = unpack_from("<I", image, offset + 0x38)[0]
        suffix = image[offset + 0x3C:offset + 0x4C].split(b"\0", 1)[0].decode("ascii")
        yield dict(row=index, suffix=suffix, mime=mime, media=media, close_selector=close_selector,
                   max_declared_bytes=unpack_from("<I", image, offset + 0x4C)[0],
                   in_short_table=index < 71, path_suffix=path_suffix(image, media))


def obex_directories(image):
    for index in range(17):
        offset = OBEX_DIRECTORY_OFFSET + index * OBEX_DIRECTORY_SIZE
        name = image[offset:offset + 0x34].split(b"\0", 1)[0].decode("ascii")
        access = image[offset + 0x4C:offset + OBEX_DIRECTORY_SIZE].split(b"\0", 1)[0].decode("ascii")
        selector, category = unpack_from("<2I", image, offset + 0x38)
        yield dict(row=index, name=name, access=access, directory_selector=selector,
                   destination_category=category, resource_gated=index == 16)


def save_rows(image):
    for index in range(31):
        offset = 0xF7B680 + 16 * index
        media = image[offset + 12]
        mime = string(image, unpack_from("<I", image, offset + 4)[0])
        category = None if media in (35, 36) else 27 if media in (27, 28) else 1
        yield dict(row=index, mime=mime, media=media, suffix=canonical_suffix(image, media),
                   path_suffix=path_suffix(image, media), save_category=category)


def internal_targets(image):
    registrations = []
    # 03ECA8E6 sets the row count and 03ECA8F4 loads the start address.
    for address in range(0x03FA8CA8, 0x03FA9288, 16):
        target, handler, length, flag = unpack_from("<4I", image, address - BASE)
        if (BASE <= target < 0x04000000 and BASE <= handler < 0x04000000
                and handler & 1 and image[target - BASE:target - BASE + 9] == b"internal:"):
            uri = string(image, target)
            if len(uri) == length:
                registrations.append(dict(row=f"{address:08X}", uri=uri,
                                          handler=f"{handler & ~1:08X}", flag=flag))
    literals = [(f"{BASE + hit.start():08X}", hit[0].decode()) for hit in INTERNAL.finditer(image)]
    return {"registrations": registrations, "literal_candidates": literals}


def directory_records(image, backing, *, stage=False):
    flash = NorFlash(image, backing, read_only=True)
    combined = bytearray(image)
    for sector, data in flash.sectors.items():
        combined[sector * SECTOR_SIZE:(sector + 1) * SECTOR_SIZE] = data
    volume = _Volume(bytes(combined))
    directories, _ = volume.read(DIRECTORY_BLOCK)
    selected = (b"/UD/JAVA", b"/UD/INBOX", b"/FILO/tmp") if stage else (b"/UD/JAVA", b"/UD/INBOX")
    for offset in range(0, len(directories) - 91, 92):
        directory = directories[offset + 30:offset + 92].split(b"\0")[0]
        if directory not in selected:
            continue
        table = unpack_from("<H", directories, offset)[0]
        count = unpack_from("<H", directories, offset + 26)[0]
        data = volume.read(table)[0] if count else b""
        if count * 76 > len(data):
            raise ValueError("Directory extent is shorter than its native count")
        records = []
        for index in range(count):
            entry = data[76 * index:76 * (index + 1)]
            name = entry[30:].split(b"\0")[0]
            if stage or name in FIXTURES:
                record = dict(name=name.decode(), record=entry[:30].hex(" "),
                              size=unpack_from("<I", entry)[0], file_id=f"{unpack_from('<I', entry, 8)[0]:08X}")
                records.append(record)
        yield dict(directory=directory.decode(), logical_table=table, count=count, records=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backing", type=Path, action="append", default=[])
    parser.add_argument("--stage", action="store_true", help="Inventory all files in the three OTA directories")
    parser.add_argument("--resource-backing", type=Path, action="append", default=[],
                        help="Check whether a retained NOR delta overlays the OBEX resource")
    args = parser.parse_args()
    started = perf_counter()
    image = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(image)
    resource = obex_resource(image)
    result = dict(obex_rows=list(obex_rows(image)), obex_directories=list(obex_directories(image)),
                  obex_resource=resource,
                  obex_resource_backings=[obex_resource_backing(image, path, resource["raw_offset"])
                                          for path in args.resource_backing],
                  move_gate=switch_targets(image, 0x03C41DA0, 0x03C41D9E, 31),
                  close_dispatch=switch_targets(image, 0x03C3671C, 0x03C36718, 47),
                  detail_dispatch=switch_targets(image, 0x03C36850, 0x03C3684E, 41),
                  save_rows=list(save_rows(image)),
                  internal=internal_targets(image),
                  directory=[list(directory_records(image, path, stage=args.stage)) for path in (None, *args.backing)])
    result.update(wall_seconds=perf_counter() - started, quanta_per_second=None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
