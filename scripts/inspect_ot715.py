"""Read-only raw firmware disassembly helper; never compiles reference C.

Usage: python scripts/inspect_ot715.py EXTERNAL.dat 0x03c005b0 --size 0x300
Explicit --thumb controls state. Aliased addresses use the initial +0xA00000
relationship; --offset bypasses that hypothesis for an exact raw-file offset.
"""
import argparse
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('firmware', type=Path)
    p.add_argument('address', type=lambda x: int(x, 0))
    p.add_argument('--size', type=lambda x: int(x, 0), default=0x100)
    p.add_argument('--thumb', action='store_true')
    p.add_argument('--offset', type=lambda x: int(x, 0))
    args = p.parse_args()
    address = args.address
    offset = args.offset
    if offset is None:
        canonical = address - 0xA00000 if 0x03C00000 <= address < 0x04000000 else address
        offset = canonical - 0x03000000
    raw = args.firmware.read_bytes()
    if offset < 0 or args.size <= 0 or offset + args.size > len(raw):
        p.error('Requested range is outside the raw image; supply --offset for another mapping')
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB if args.thumb else CS_MODE_ARM)
    for ins in decoder.disasm(raw[offset:offset+args.size], address):
        print(f'{ins.address:08x}  {ins.bytes.hex():8}  {ins.mnemonic:8} {ins.op_str}')


if __name__ == '__main__':
    main()
