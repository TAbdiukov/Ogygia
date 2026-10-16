"""Owned resource copies into two initialized-data cells in scatter RAM.

The surrounding memory-import contract performs the copy. This module only
checks the native caller, live resource and bounded data destination.
"""
import struct

CALLER = 0x23BE0
TABLE = 0x033CB77E
RECORD, RAW = 0x02FFDBBC, 0x7FDBBC
COPY_RANGE = (0x033C9958, 0xFF731C, 0x5260)
CASES = ((0x311F, TABLE+2, 0x03C83A75), (0x3120, TABLE+6, 0x03C83A89))
CODE = ((0x23BD8, 0x24), (0x17258, 0x74), (0x03C8239C, 0x10),
        (0x03AEEED0, 0x20), (0x03C844A8, 0x72),
        (0x03C837AC, 0x670), (0x03B776CC, 0x50), (0x170A4, 0x1B4),
        (0x03B77520, 0x70))


def validate(library, operation, caller, destination, source, count, sp):
    """Validate without changing CPU, RAM, references or copying payload."""
    machine, cpu = library.machine, library.machine.cpu
    fail = lambda reason: library._fail('copied-resource-data '+reason)
    if machine.device_transaction is not None:
        fail('unfinished architectural MMIO transaction')
    if operation != 'copy8' or caller != CALLER or count != 2 or sp & 3:
        fail('unsupported memory operation/caller/extent')
    library._ram(sp, 0x30, 'copied-resource-data caller frames')
    library._ram(destination, 2, 'copied-resource-data destination')
    from .machine import COPY_RANGES
    exclusions = [(start, start+length) for start, _, length in COPY_RANGES]
    exclusions.append((0x03163590, 0x03163988))  # Resource controller/50 descriptors.
    if any(sp < end and start < sp+0x30 for start, end in exclusions):
        fail('caller frame overlaps copied backing/resource ownership')
    for address, size in CODE:
        library._original(address, size)
    selector = cpu.reg(7)
    selected = next((row for row in CASES
                     if row[0] == selector and row[1] == destination), None)
    if (selected is None or cpu.reg(4) != destination or cpu.reg(5) != 0 or cpu.reg(6) != 2
            or machine.u32(sp) != selector or machine.u32(sp+4) != 0x03C84519
            or machine.u32(sp+8) != source or machine.u32(sp+0xC) != 0
            or machine.u32(sp+0x10) != TABLE or machine.u32(sp+0x1C) != selected[2]
            or machine.u32(sp+0x20) != destination):
        fail('native initializer/helper/checked-copy lineage')
    # S+14/S+18 are opaque saved outer registers. Only the low halfword at
    # S+2C is the handle; its upper half is unrelated caller storage.
    handle = int.from_bytes(machine.read(sp+0x2C, 2), 'little')
    if not 0 <= handle < 50:
        fail('native resource descriptor index')
    descriptor = 0x031635A0+20*handle
    library._ram(0x03163590, 1, 'resource initialization flag')
    library._ram(descriptor, 20, 'native open resource descriptor')
    entry = machine.read(descriptor, 20)
    if (machine.read(0x03163590, 1) != b'\x01'
            or int.from_bytes(entry[:2], 'little') != 0x31
            or int.from_bytes(entry[4:8], 'little') != RECORD+4
            or int.from_bytes(entry[8:12], 'little') != RECORD+10
            or not 1 <= entry[16] <= 255 or entry[17] != 0):
        fail('native descriptor/source/reference lifetime')
    # Descriptor padding and auxiliary storage are not consumed by this getter.
    data = machine.firmware.data
    metadata = struct.unpack_from('<IHHH', data, RAW)
    if metadata != (0x02FFDC64, 0x31, 0x1000, 48):
        fail('original inline resource metadata')
    index = selector & 0xFF
    first, end = struct.unpack_from('<HH', data, RAW+10+2*index)
    if source != RECORD+4+first or end-first != 2:
        fail('native field pointer/length')
    library._nor(source, count)
    if COPY_RANGE not in COPY_RANGES:
        fail('initialized-data scatter backing changed')
    # Destination bytes remain mutable. Their equality to initial scatter data
    # is neither required nor a reason to omit the actual two-byte copy.
