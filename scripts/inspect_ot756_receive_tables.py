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


def save_rows(image):
    for index in range(31):
        offset = 0xF7B680 + 16 * index
        media = image[offset + 12]
        mime = string(image, unpack_from("<I", image, offset + 4)[0])
        category = None if media in (35, 36) else 27 if media in (27, 28) else 1
        yield dict(row=index, mime=mime, media=media, suffix=canonical_suffix(image, media),
                   save_category=category)


def internal_targets(image):
    registrations = []
    for address in range(0x03FA8898, 0x03FA9278, 16):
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
    result = dict(save_rows=list(save_rows(image)), internal=internal_targets(image),
                  directory=[list(directory_records(image, path, stage=args.stage)) for path in (None, *args.backing)])
    result.update(wall_seconds=perf_counter() - started, quanta_per_second=None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
