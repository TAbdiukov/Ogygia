"""Ownership validator for one native hash finalizer's zero-byte copy tail.

No hashing, allocation, copying, transformation or guest-state mutation occurs
here. The unavailable memory import alone completes as the existing no-op ABI.
"""
from .runtime_overlay import BASE, SIZE, SOURCE, TRANSFORMS

CALLER = 0x03CEEA9A
OWNER_POINTER, DIGEST = 0x033BAC94, 0x033BAC98
CODE = ((0x03CEE7B2, 0x396), (0x03CEEDB0, 0x0C),
        (0x03CD7420, 0x2E8), (0x03CD774C, 0x0C),
        (0x03FC99B6, 0xCA), (0x03B48592, 0x16E),
        (0x03CDBD00, 0x328), (0x03AEEF00, 0x10))


def _bounded_sp(sp):
    from .machine import LOW_RAM_END, MAIN_RAM_END
    return type(sp) is int and sp % 4 == 0 and any(
        start <= sp-0x60 and sp+0x160 <= end
        for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))


def valid_history(record):
    """Completed scalar proof only; never reread a retired frame or pool slot."""
    return (type(record) is dict and all(type(record.get(field)) is int for field in
                ('destination', 'source', 'count', 'size', 'caller', 'return_address', 'status'))
            and record.get('operation') == 'copy8' and record.get('caller') == CALLER
            and record.get('count') == record.get('size') == 0
            and record['return_address'] == CALLER+4 and record['status'] == 0
            and record['destination'] == record['source']+0x7C
            and _bounded_sp(record['source']-0x20))


def _original_bits(library):
    # The original scanner hashes each C0 record, then this transform's20-byte
    # normalized field and53 bytes of the original material at03CDBD00.
    data, offset, total = library.machine.firmware.data, 0xCDBD37, 0
    while offset < 0xCDC027:
        header = int.from_bytes(data[offset:offset+2], 'big')
        size = int.from_bytes(data[offset+2:offset+4], 'big')
        if header & 0xE000 != 0xE000 or size not in (4, 20):
            library._fail('hash-tail original material metadata layout')
        if header & 0x1FFF == 0xC0:
            if size != 4:
                library._fail('hash-tail original material length field')
            total += int.from_bytes(data[offset+4:offset+8], 'little')
        offset += 4+size
    if offset != 0xCDC027 or data[offset] != 0:
        library._fail('hash-tail original material terminator')
    return (total+20+0x35)*8


def validate(library, operation, destination, source, count, sp):
    machine, cpu = library.machine, library.machine.cpu
    fail = lambda reason: library._fail('hash-tail '+reason)
    if machine.device_transaction is not None:
        fail('unfinished architectural MMIO transaction')
    try:
        library.validate_state()  # Scalar accounting only; no retired RAM reads.
    except ValueError as error:
        fail('retired import accounting: '+str(error))
    if (operation != 'copy8' or count != 0 or not _bounded_sp(sp)
            or destination != sp+0x9C or source != sp+0x20
            or any(cpu.reg(reg) != value for reg, value in
                   ((4, 8), (5, sp+0x80), (6, 8), (7, sp+0x18)))):
        fail('zero-copy register/frame extent')
    library._ram(sp-0x60, 0x1C0, 'hash-tail compressor/callee/caller extents')
    if sp-0x60 < DIGEST+20 and OWNER_POINTER < sp+0x160:
        fail('native frame overlaps owner/digest')
    for address, size in CODE:
        library._original(address, size)
    u32 = machine.u32
    expected = {4: sp+0x80, 8: 3, 0xC: DIGEST, 0x10: 0x35, 0x14: 0x03CEEAF3,
                0x20: sp+0x128, 0x24: sp+0x13C, 0x28: DIGEST, 0x2C: 0x03CD755B,
                0x7C: 0x03CDC027, 0xE0: 20, 0xE4: 0x03CDBD00, 0xE8: 0x35,
                0xFC: 0x03CD7615,
                0x100: sp+0x128, 0x104: sp+0x13C, 0x110: 0x03B83F1C,
                0x138: 20, 0x15C: 0x03B48633}
    # S+F0 is the loader's opaque saved r5. After the first transform it holds
    # a digest cursor, not OWNER_POINTER; CD74FC only restores it on return.
    if any(u32(sp+offset) != value for offset, value in expected.items()):
        fail('native finalizer/material/loader frame lineage')
    library._ram(OWNER_POINTER, 24, 'hash-tail native owner/digest')
    owner, transform, copied = u32(OWNER_POINTER), u32(sp+0x114), u32(sp+0x118)
    pointers = (owner, transform, copied)
    if len(set(pointers)) != 3 or any(pointer & 3 for pointer in pointers):
        fail('three distinct native metadata slots')
    from .machine import COPY_RANGES
    exclusions = [(sp-0x60, sp+0x160), (OWNER_POINTER, DIGEST+20)]
    exclusions += [(start, start+size) for start, _, size in COPY_RANGES]
    for pointer in pointers:
        if library._table_allocation(pointer, 0x48, OWNER_POINTER, sp) != 0x48:
            fail('native metadata allocation capacity')
        if any(pointer < last and first < pointer+0x48 for first, last in exclusions):
            fail('metadata allocation overlaps frame/owner/code')
    if any(a < b+0x48 and b < a+0x48 for i, a in enumerate(pointers) for b in pointers[i+1:]):
        fail('overlapping metadata allocations')
    if any(sp-0x60 < last and first < sp+0x160 for first, last in exclusions[2:]):
        fail('native frame overlaps copied executable backing')
    tag = lambda pointer: int.from_bytes(machine.read(pointer, 2), 'little')
    if (tag(owner) != 0x600 or u32(owner+4) != BASE or u32(owner+8) != BASE
            or u32(owner+0xC) != SIZE or tag(copied) != 0x700
            or u32(copied+8) != SOURCE or u32(copied+0xC) != SIZE):
        fail('native copy/owner record schema')
    selected = next((row for row in TRANSFORMS if row[1:] ==
                     (u32(transform+4), u32(transform+8), u32(transform+0xC))), None)
    if (selected is None or tag(transform) != 0x60 or u32(transform+0x10) != 20
            or machine.read(transform+0x14, 20) !=
                machine.firmware.data[selected[0]+28:selected[0]+48]
            or u32(sp+0xDC) != transform+0x14 or u32(sp+0x120) != transform+0x14
            or u32(sp+0x10C) != 0x03000000+selected[0]+24
            or u32(sp+0x124) != selected[1] or u32(sp+0x134) != selected[3]):
        fail('normalized live transform/input record')
    # Do not constrain record padding+2..4 or unconsumed tag7/trailing bytes.
    old_bits = int.from_bytes(machine.read(sp+0x18, 8), 'big')
    bits = u32(sp+0x94) | u32(sp+0x98) << 32
    remainder = old_bits & 511
    padded = old_bits + (512 if remainder < 448 else 1024)-remainder
    if (old_bits != _original_bits(library) or bits != padded & ((1 << 64)-1)
            or bits & 511):
        fail('native encoded length/context finalization counters')
    expected_history = (
        dict(operation='copy8', destination=sp+0xD4, source=sp+0x18,
             count=8, size=8, caller=0x03CEEA6A, return_address=0x03CEEA6E, status=0),
        dict(operation='copy8', destination=sp-0x60, source=sp+0x9C,
             count=64, size=64, caller=0x03CEE992, return_address=0x03CEE996, status=0))
    actual_history = tuple(library.history)[-2:]
    if (len(actual_history) != 2 or actual_history != expected_history
            or any(type(record) is not dict or set(record) != set(expected_history[0])
                or any(type(record[field]) is not int for field in record if field != 'operation')
                   for record in actual_history)):
        fail('retired fill-block/compressor import ownership')
