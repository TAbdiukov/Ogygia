"""Verify the ROM anchors for the stock OT-756 Openwave form paths."""

import argparse
import json
import os
from pathlib import Path
import struct

from inspect_ot756_openwave_routes import BUILTIN_MIME_TABLE, ROM_BASE, mime_tables
from ot756.firmware import validate_image


MIME_ROWS = {
    16: ("application/vnd.wap.wmlc", "03EB4DAD"),
    18: ("application/vnd.wap.xhtml+xml", "03EB4B51"),
    19: ("application/xhtml+xml", "03EB4B51"),
    26: ("text/html", "03EB4B51"),
    29: ("text/vnd.wap.wml", "03EB4B51"),
}
KEYWORDS = {
    0x03F7E5B0: "hidden",
    0x03F7E608: "checkbox",
    0x03F7E614: "radio",
    0x03F7E61C: "button",
    0x03F7E624: "image",
    0x03F7E62C: "submit",
    0x03F7E634: "reset",
    0x03F7E63C: "file",
    0x03F7E644: "phonenum",
    0x03F7E7A8: "password",
}
STRINGS = {
    0x03F827CC: "6.2.2.6.i.1.110",
    0x03F803C8: "device:picker",
    0x03F9BB31: "accept",
    0x03FA0F7D: "Content-Disposition",
    0x03FA164E: "boundary",
    0x03FA18AD: "filename=",
    0x03FA9A60: "form-data",
    0x03FA9A6C: "--UP.Browser.Boundary",
    0x03FA9A84: "application/vnd.wap.multipart.form-data",
    0x03FA9AE4: "multipart/form-data",
    0x03FA9FA0: "multipart/form-data",
    0x03FA9FB4: "application/x-www-form-urlencoded",
}
CALLS = {
    0x03F5A760: 0x03F5A12C,  # File field constructor
    0x03F5A7A4: 0x03F5A12C,  # File button constructor
    0x03EB959A: 0x03E75124,  # File button device hook
    0x03F58AC0: 0x03E75124,  # device:picker device hook
    0x03F58442: 0x03E75120,  # Picker result query
    0x03EBF0FE: 0x03F2B384,  # Widget collector
    0x03F2BC16: 0x03F2AD10,  # Field pair and type vector
    0x03EFC288: 0x03EEBED0,  # Action, method and enctype
    0x03EFC2E2: 0x03EEC1FC,  # Build form body
    0x03EEC35E: 0x03F48090,  # Encode one form field
    0x03F481FA: 0x03EF121C,  # Read nonempty file value
    0x03F4821A: 0x03ED2D54,  # Append file part
    0x03F4825A: 0x03ED2D54,  # Append text part
    0x03EEC3A8: 0x03ED2DB0,  # Finalize multipart
    0x03ED2E32: 0x03F3C3CC,  # WAP multipart serializer
    0x03F57946: 0x03EC6BAC,  # Pre-queue trace
    0x03EF0CD2: 0x03F11044,  # Network submission trace
    0x03F110B0: 0x03ED54C0,  # Pass serialized headers to network code
}
OPCODES = {
    0x03E6E51A: bytes.fromhex("4b 21 49 03"),  # Browser pool size, 0x4b << 13
    0x03E75120: bytes.fromhex("00 20 70 47 70 47 70 47"),  # Zero, return, two empty hooks
    0x03E81C48: bytes.fromhex("01 21 89 04"),  # Alternate heap initialization, 1 << 18
    0x03EF0CA4: bytes.fromhex("01 2f 01 d0 03 2f 05 d1"),  # Empty body for codes 1 and 3
    0x03F2ADF0: bytes.fromhex("66 20 00 29 00 d1 6e 20"),  # Select f or n
    0x03F400AE: bytes.fromhex("24 24"),  # File control kind
    0x03F576A8: bytes.fromhex("01 20 20 76"),  # Stage POST code 1
    0x03F48104: bytes.fromhex("66 28"),  # Compare f
    0x03F481E4: bytes.fromhex("00 25"),  # Empty file adds zero bytes
    0x03EEC292: bytes.fromhex("7f 2d"),  # Multipart postfield child index
}


def thumb_call_target(image, address):
    high, low = struct.unpack_from("<HH", image, address - ROM_BASE)
    if high & 0xF800 != 0xF000 or low & 0xF800 != 0xF800:
        raise ValueError(f"Expected Thumb BL at 0x{address:08X}")
    delta = ((high & 0x7FF) << 12) | ((low & 0x7FF) << 1)
    if delta & 0x400000:
        delta -= 0x800000
    return address + 4 + delta


def check_bytes(image, address, expected):
    offset = address - ROM_BASE
    if image[offset:offset + len(expected)] != expected:
        raise ValueError(f"Unexpected ROM bytes at 0x{address:08X}")


def audit(image):
    validate_image(image)
    rows = mime_tables(image)["built_in"]
    for index, (mime, callback) in MIME_ROWS.items():
        row = rows[index]
        if (row["mime"], row["class"], row["flags"], row["parser"]) != (
            mime, index, "0002", callback
        ):
            raise ValueError(f"Unexpected MIME row {index}")
    for address, string in (KEYWORDS | STRINGS).items():
        check_bytes(image, address, string.encode("ascii"))
    for address, expected in OPCODES.items():
        check_bytes(image, address, expected)
    for address, target in CALLS.items():
        if thumb_call_target(image, address) != target:
            raise ValueError(f"Unexpected Thumb BL target at 0x{address:08X}")
    return {
        "mime_rows": [rows[index] | {"address": f"0x{BUILTIN_MIME_TABLE + index * 36:08X}"}
                      for index in MIME_ROWS],
        "input_type_strings": {f"0x{address:08X}": string for address, string in KEYWORDS.items()},
        "rom_strings": {f"0x{address:08X}": string for address, string in STRINGS.items()},
        "thumb_calls": {f"0x{address:08X}": f"0x{target:08X}" for address, target in CALLS.items()},
        "instruction_bytes": {f"0x{address:08X}": expected.hex(" ")
                              for address, expected in OPCODES.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    path = os.environ.get("OT756_FIRMWARE")
    if not path:
        parser.error("Set OT756_FIRMWARE to the external firmware image")
    try:
        result = audit(Path(path).read_bytes())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
