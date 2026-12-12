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


def obex_rows(image):
    for index in range(74):
        offset = OBEX_TABLE_OFFSET + index * OBEX_ROW_SIZE
        media = image[offset]
        mime = image[offset + 4:offset + 0x3C].split(b"\0", 1)[0].decode("ascii")
        suffix = image[offset + 0x3C:offset + 0x4C].split(b"\0", 1)[0].decode("ascii")
        yield dict(row=index, suffix=suffix, mime=mime, media=media,
                   max_declared_bytes=unpack_from("<I", image, offset + 0x4C)[0],
                   in_short_table=index < 71, path_suffix=path_suffix(image, media))


def obex_directories(image):
    for index in range(17):
        offset = OBEX_DIRECTORY_OFFSET + index * OBEX_DIRECTORY_SIZE
        name = image[offset:offset + 0x34].split(b"\0", 1)[0].decode("ascii")
        access = image[offset + 0x4C:offset + OBEX_DIRECTORY_SIZE].split(b"\0", 1)[0].decode("ascii")
        selector, category = unpack_from("<2I", image, offset + 0x38)
        yield dict(row=index, name=name, access=access, close_selector=selector,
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
    args = parser.parse_args()
    started = perf_counter()
    image = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(image)
    result = dict(obex_rows=list(obex_rows(image)), obex_directories=list(obex_directories(image)),
                  save_rows=list(save_rows(image)),
                  internal=internal_targets(image),
                  directory=[list(directory_records(image, path, stage=args.stage)) for path in (None, *args.backing)])
    result.update(wall_seconds=perf_counter() - started, quanta_per_second=None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
