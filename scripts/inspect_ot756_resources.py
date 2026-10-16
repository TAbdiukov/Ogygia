"""Inspect OT-756 resource metadata from the exact supported external image.

Prints addresses, lengths and diagnostics; never exports resource payload bytes.
The reported data-pointer translations do not establish physical ROM aliases.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ot756.resources import ResourceError, SUPPORTED_IMAGE_SHA256, inspect_directory, supported_resource_image


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--tag", type=lambda value: int(value, 0), help="limit layout output to a native tag")
    parser.add_argument("--output", type=Path, help="save metadata JSON, preferably below ignored device artifacts")
    args = parser.parse_args(argv)
    try:
        if args.output and (args.output.resolve() == args.firmware.resolve() or (
                args.output.exists() and args.output.samefile(args.firmware))):
            raise ResourceError("metadata output aliases the firmware input")
        raw = args.firmware.read_bytes()
        inventory = inspect_directory(supported_resource_image(raw))
        tags = [args.tag] if args.tag is not None else sorted({record.tag for record in inventory.records})
        layouts = []
        for tag in tags:
            try:
                layout = inventory.layout(tag)
                layouts.append({"tag": tag, "data_record": layout.data_record.address,
                                "index_record": layout.index_record.address,
                                "offset_width": layout.offset_width,
                                "fields": [asdict(field) for field in layout.fields]})
            except ResourceError as exc:
                layouts.append({"tag": tag, "diagnostic": str(exc)})
        result = {"evidence_kind": "BINARY", "execution_coverage": "static metadata only",
                  "firmware_sha256": SUPPORTED_IMAGE_SHA256,
                  "size": len(raw), "termination": inventory.termination,
                  "terminal_address": inventory.terminal_address,
                  "diagnostic": inventory.diagnostic,
                  "record_count": len(inventory.records),
                  "kinds": {f"0x{kind:04x}": count for kind, count in sorted(Counter(record.kind for record in inventory.records).items())},
                  "mappings": [asdict(mapping) for mapping in inventory.image.mappings],
                  "layout_diagnostic_count": sum("diagnostic" in layout for layout in layouts),
                  "records": [asdict(record) for record in inventory.records], "layouts": layouts}
        encoded = json.dumps(result, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded, encoding="utf-8")
        else:
            print(encoded, end="")
        return 0 if inventory.termination == "null" and not (args.tag is not None and "diagnostic" in layouts[0]) else 1
    except (OSError, ResourceError) as exc:
        print(f"OT-756 resource inspection failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
