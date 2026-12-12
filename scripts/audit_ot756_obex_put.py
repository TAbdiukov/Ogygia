"""Inspect the TH42V-3EALRU1 OBEX table and bounded native PUT admission."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from struct import pack, unpack_from
from time import perf_counter
from zipfile import ZipFile, ZipInfo

from ot756.firmware import validate_image
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_MODE_THUMB
from unicorn import UC_PROT_EXEC, UC_PROT_READ
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                              UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)


LOWER_BASE, UPPER_BASE = 0x02800000, 0x03800000
TABLE, PROVIDER, PUT = 0x02F01EF4, 0x033A9EAC, 0x02EF511A
SCRATCH = 0x02000000
RETURN, SESSION = SCRATCH + 0x100, SCRATCH + 0x200
NAME, MIME, BODY, STACK = (SCRATCH + n for n in (0x400, 0x500, 0x600, 0x1800))
WATCH = {
    0x02EF3DEC: "suffix-and-type", 0x02EF5756: "type-agreement",
    0x02EF3ECC: "path-preparation", 0x03C45BF8: "resolve-path",
    0x02EF4E60: "response-headers", 0x02EF31E4: "create-veneer",
    0x03C43648: "media-create", 0x03C417DA: "media-path",
    0x03B2DCC8: "filesystem-open", 0x03C444FE: "media-write",
    0x03B2E80C: "filesystem-write", RETURN: "return",
}


def archive_fixture():
    """Recreate the existing 305-byte fixture with two non-executable members."""
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr(ZipInfo("META-INF/MANIFEST.MF"), b"Manifest-Version: 1.0\r\n\r\n")
        archive.writestr(ZipInfo("README.TXT"), b"Non-executable archive for native file copy.\r\n")
    payload = stream.getvalue()
    if len(payload) != 305 or sha256(payload).hexdigest() != (
        "89ad9a1af450e0595787b4921e9a62de39e075566246b3954aa7b6325aa97d34"
    ):
        raise ValueError("Archive fixture differs from its documented identity")
    return payload


def decode_table(image):
    offset = TABLE - LOWER_BASE
    rows = []
    for index in range(74):
        row = image[offset + 80 * index:offset + 80 * (index + 1)]
        rows.append({"row": index, "type": row[0], "mime": row[4:60].split(b"\0")[0].decode(),
                     "suffix": row[60:76].split(b"\0")[0].decode(),
                     "size_field": unpack_from("<I", row, 76)[0], "in_71": index < 71})
    return rows


def direct_put(image, count, name, mime, payload):
    started = perf_counter()
    core = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, data in ((LOWER_BASE, image[:0x800000]), (UPPER_BASE, image[0x800000:])):
        core.mem_map(base, len(data))
        core.mem_write(base, data)
        core.mem_protect(base, len(data), UC_PROT_READ | UC_PROT_EXEC)
    core.mem_map(0, 0x1000)  # Direct-call case has no initialized low-RAM filesystem state.
    core.mem_map(0x033A9000, 0x1000)
    core.mem_map(SCRATCH, 0x2000)
    core.mem_write(PROVIDER + 0x60, pack("<4I", TABLE, count, SESSION, 1))
    core.mem_write(SESSION + 0x3C, pack("<I", 0))
    core.mem_write(SESSION + 0x4C, b"RW\0")
    name_bytes = name.encode("ascii") + b"\0"
    mime_bytes = mime.encode("ascii") + b"\0" if mime else b""
    core.mem_write(NAME, name_bytes)
    core.mem_write(MIME, mime_bytes or b"\0")
    core.mem_write(BODY, payload)
    core.mem_write(STACK, pack("<II", len(mime_bytes), len(payload)))
    for register, value in ((UC_ARM_REG_R0, PROVIDER), (UC_ARM_REG_R1, NAME),
                            (UC_ARM_REG_R2, len(name_bytes)), (UC_ARM_REG_R3, MIME if mime else 0),
                            (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, RETURN | 1)):
        core.reg_write(register, value)
    trace = []
    body_reads = []
    row = {"table_size": count, "name": name, "mime": mime, "body_bytes": len(payload),
           "events": trace, "body_reads": body_reads}

    def observe(uc, pc, size, _):
        event = {"pc": f"{pc:08X}", "event": WATCH[pc]}
        if pc in (0x03C45BF8, 0x03C43648):
            event.update(name=bytes(uc.mem_read(NAME, 32)).split(b"\0")[0].decode(),
                         registers=[uc.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                                                 UC_ARM_REG_R2, UC_ARM_REG_R3)])
        trace.append(event)
        if pc in (RETURN, 0x03C43648, 0x03B2DCC8, 0x03B2E80C):
            uc.emu_stop()

    for pc in WATCH:
        core.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
    core.hook_add(UC_HOOK_MEM_READ, lambda uc, access, addr, size, value, _: body_reads.append(size),
                  begin=BODY, end=BODY + len(payload) - 1)
    try:
        core.emu_start(PUT | 1, 0xFFFFFFFF, timeout=1_000_000, count=120_000)
    except UcError as error:
        row["diagnostic"] = str(error)
    row.update(pc=f"{core.reg_read(UC_ARM_REG_PC):08X}", status=core.mem_read(PROVIDER + 4, 1)[0],
               r0=core.reg_read(UC_ARM_REG_R0), wall_seconds=perf_counter() - started,
               quanta_per_second=None)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table-only", action="store_true")
    args = parser.parse_args()
    started = perf_counter()
    image = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(image)
    print(json.dumps({"table": decode_table(image), "wall_seconds": perf_counter() - started,
                      "quanta_per_second": None}), flush=True)
    if args.table_only:
        return
    payload = archive_fixture()
    for count in (74, 71):
        for suffix, mime in (("JAR", None), ("JAD", None), ("MID", None), ("GIF", None),
                             ("3GP", None), ("MP4", None), ("XYZ", None), (None, None),
                             ("MID", "image/gif"), ("MID", "audio/sp-midi"),
                             ("JAR", "application/java-archive")):
            name = "WAPCHK" if suffix is None else f"WAPCHK.{suffix}"
            result = direct_put(image, count, name, mime, payload)
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
