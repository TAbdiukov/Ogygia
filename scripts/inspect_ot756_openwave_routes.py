"""Inventory TH42V-3EALRU1 MIME rows and candidate Openwave ROM references."""

import argparse
import json
import os
from pathlib import Path
import re
import struct

from ot756.firmware import validate_image


ROM_BASE = 0x03000000
BUILTIN_MIME_TABLE = 0x03F8064C
LOCAL_MIME_TABLE = 0x03F7B680
TARGETS = (0x03EF0614, 0x03EF121C, 0x03EF12CC, 0x03EBC364, 0x03EF15A4,
           0x03F32808, 0x03EC6FC0, 0x03F47A38, 0x03C44274, 0x03C43D84,
           0x03B025BC, LOCAL_MIME_TABLE, 0x032FA68C)
STRING_PATTERNS = (b"midpota", b"saveas.", b"/UD/JAVA", b"bluetooth", b"obex",
                   b"application/vnd.oma.dd", b"wap.push", b"content-type")
THUMB_BL = re.compile(rb"(?=([\x00-\xff][\xf0-\xf7][\x00-\xff][\xf8-\xff]))")
ARM_BLX = re.compile(rb"(?=([\x00-\xff]{3}[\xfa\xfb]))")


def rom_word(image, address):
    return struct.unpack_from("<I", image, address - ROM_BASE)[0]


def mime_string(image, address):
    if not address:
        return None
    offset = address - ROM_BASE
    end = image.index(0, offset)
    return image[offset:end].decode("ascii")


def mime_tables(image):
    builtin = []
    for index in range(30):
        address = BUILTIN_MIME_TABLE + index * 36
        mime = mime_string(image, rom_word(image, address))
        alias = image[address - ROM_BASE + 16]
        builtin.append({"row": index, "mime": mime, "class": alias or index,
                        "flags": f"{rom_word(image, address + 12):04X}",
                        "parser": f"{rom_word(image, address + 20):08X}"})
    local = []
    for index in range(31):
        address = LOCAL_MIME_TABLE + index * 16
        local.append({"row": index, "mime": mime_string(image, rom_word(image, address + 4)),
                      "lookup_code": image[address - ROM_BASE + 1],
                      "flags": f"{rom_word(image, address + 8):04X}",
                      "media": image[address - ROM_BASE + 12],
                      "flag_0d": image[address - ROM_BASE + 13]})
    return {"built_in": builtin, "local": local}


def find_candidates(image, targets):
    results = {target: {"thumb_bl": [], "arm_blx": [], "literal": []} for target in targets}
    for match in THUMB_BL.finditer(image):
        offset = match.start()
        if offset % 2:
            continue
        high, low = struct.unpack("<HH", match[1])
        delta = ((high & 0x7FF) << 12) | ((low & 0x7FF) << 1)
        if delta & 0x400000:
            delta -= 0x800000
        target = ROM_BASE + offset + 4 + delta
        if target in results:
            results[target]["thumb_bl"].append(f"{ROM_BASE + offset:08X}")
    for match in ARM_BLX.finditer(image):
        offset = match.start()
        if offset % 4:
            continue
        word = int.from_bytes(match[1], "little")
        delta = ((word & 0xFFFFFF) << 2) | ((word >> 23) & 2)
        if delta & 0x2000000:
            delta -= 0x4000000
        target = ROM_BASE + offset + 8 + delta
        if target in results:
            results[target]["arm_blx"].append(f"{ROM_BASE + offset:08X}")
    for target, hits in results.items():
        for value in (target, target | 1):
            literal = value.to_bytes(4, "little")
            for match in re.finditer(re.escape(literal), image):
                if match.start() % 2 == 0:
                    hits["literal"].append(f"{ROM_BASE + match.start():08X}={value:08X}")
    return {f"{target:08X}": hits for target, hits in results.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=lambda value: int(value, 0), action="append", default=[])
    args = parser.parse_args()
    if not os.environ.get("OT756_FIRMWARE"):
        parser.error("Set OT756_FIRMWARE to the external firmware image")
    image = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(image)
    result = mime_tables(image)
    result["reference_candidates"] = find_candidates(image, dict.fromkeys((*TARGETS, *args.target)))
    lower = image.lower()
    result["strings"] = {
        pattern.decode("ascii"): [f"{ROM_BASE + match.start():08X}"
                                  for match in re.finditer(re.escape(pattern.lower()), lower)]
        for pattern in STRING_PATTERNS
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
