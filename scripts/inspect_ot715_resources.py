"""Reproduce the missing-resource diagnostic from an external image, read-only."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ot715.resources import inspect_directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    raw = args.firmware.read_bytes()
    report = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw),
                  final_8k_erased=len(raw) >= 8192 and raw[-8192:] == b'\xff' * 8192,
                  physical_directory=inspect_directory(raw),
                  code_metadata_directory=inspect_directory(raw, 0x03C00A14))
    output = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding='utf8')
    else:
        print(output)


if __name__ == '__main__':
    main()
