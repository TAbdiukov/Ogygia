"""Stream files to and from the OT-756 XHTML hex dump format."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from xml.parsers import expat


PAGE_BYTES = 256
ROW_BYTES = 8
MAX_ROW_CHARS = 128
XHTML = "http://www.w3.org/1999/xhtml"
HEX_ROW = re.compile(r"([0-9a-fA-F]{4,})  ([0-9a-fA-F]{2}(?: [0-9a-fA-F]{2}){0,15})")


def pack(source, directory):
    directory.mkdir(parents=True)
    digest = sha256()
    offset = 0
    page = 0
    current = source.read(PAGE_BYTES)
    while True:
        following = source.read(PAGE_BYTES)
        with (directory / f"{page}.xhtml").open("x", encoding="ascii", newline="\n") as output:
            output.write(f'<html xmlns="{XHTML}">\n<head><title>Hex dump</title></head>\n<body>\n')
            if following:
                output.write(f'<p><a href="{page + 1}.xhtml">Next</a></p>\n')
            output.write("<pre>\n")
            for start in range(0, len(current), ROW_BYTES):
                row = current[start:start + ROW_BYTES].hex(" ").upper()
                output.write(f"{offset + start:04X}  {row}\n")
            output.write("</pre>\n</body>\n</html>\n")
        digest.update(current)
        offset += len(current)
        page += 1
        if not following:
            break
        current = following
    manifest = dict(pages=page, bytes=offset, sha256=digest.hexdigest())
    with (directory / "manifest.json").open("x", encoding="ascii", newline="\n") as output:
        output.write(json.dumps(manifest) + "\n")


def unpack_page(path, output, offset, digest):
    parser = expat.ParserCreate(namespace_separator=" ")
    in_hex = False
    seen_hex = False
    pending = ""

    def write_row(line):
        nonlocal offset
        if len(line) > MAX_ROW_CHARS:
            raise ValueError(f"{path}: hex row is too long")
        line = line.strip()
        if not line:
            return
        row = HEX_ROW.fullmatch(line)
        if row is None or int(row[1], 16) != offset:
            raise ValueError(f"{path}: expected a hex row at offset {offset:04X}")
        data = bytes.fromhex(row[2])
        output.write(data)
        digest.update(data)
        offset += len(data)

    def start(tag, _attributes):
        nonlocal in_hex, seen_hex
        if in_hex:
            raise ValueError(f"{path}: expected plain text inside the hex block")
        if tag in ("pre", f"{XHTML} pre"):
            if seen_hex:
                raise ValueError(f"{path}: expected one hex block")
            in_hex = seen_hex = True

    def end(_tag):
        nonlocal in_hex, pending
        if in_hex:
            write_row(pending)
            pending = ""
            in_hex = False

    def characters(text):
        nonlocal pending
        if in_hex:
            rows = (pending + text).split("\n")
            pending = rows.pop()
            if len(pending) > MAX_ROW_CHARS:
                raise ValueError(f"{path}: hex row is too long")
            for row in rows:
                write_row(row)

    def doctype(*args):
        raise ValueError(f"{path}: document types are unsupported")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = characters
    parser.StartDoctypeDeclHandler = doctype
    with path.open("rb") as source:
        parser.ParseFile(source)
    if not seen_hex:
        raise ValueError(f"{path}: missing hex block")
    return offset


def unpack(source, destination):
    manifest = None
    pages = (source,)
    if source.is_dir():
        with (source / "manifest.json").open(encoding="ascii") as stream:
            metadata = stream.read(1025)
        if len(metadata) > 1024:
            raise ValueError("manifest is too long")
        manifest = json.loads(metadata)
        if (not isinstance(manifest, dict)
                or type(manifest.get("pages")) is not int or manifest["pages"] < 1
                or type(manifest.get("bytes")) is not int or manifest["bytes"] < 0
                or not isinstance(manifest.get("sha256"), str)
                or re.fullmatch(r"[0-9a-f]{64}", manifest["sha256"]) is None):
            raise ValueError("invalid dump manifest")
        pages = (source / f"{page}.xhtml" for page in range(manifest["pages"]))

    digest = sha256()
    offset = 0
    output = destination.open("xb")
    try:
        with output:
            for path in pages:
                offset = unpack_page(path, output, offset, digest)
            if manifest and (offset != manifest["bytes"] or digest.hexdigest() != manifest["sha256"]):
                raise ValueError("dump differs from its manifest")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    packing = modes.add_parser("pack", help="write linked XHTML pages")
    packing.add_argument("source", help="binary input path or - for standard input")
    packing.add_argument("directory", type=Path, help="new directory for the XHTML pages")
    unpacking = modes.add_parser("unpack", help="reconstruct a binary from the hex rows")
    unpacking.add_argument("source", type=Path, help="page directory or one complete XHTML dump")
    unpacking.add_argument("destination", type=Path, help="new path for the recovered file")
    args = parser.parse_args()
    try:
        if args.mode == "unpack":
            unpack(args.source, args.destination)
        elif args.source == "-":
            pack(sys.stdin.buffer, args.directory)
        else:
            with Path(args.source).open("rb") as source:
                pack(source, args.directory)
    except (OSError, ValueError, expat.ExpatError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
