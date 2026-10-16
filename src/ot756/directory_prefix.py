"""One empty native directory-list prefix passed to the absent copy import.

Only ownership is validated here. Enumeration, allocation, concatenation,
publication and freeing are original instructions, including the zero prefix.
"""

CALLER = 0x15D26
OWNER, RECORD = 0x0315FB50, 0x031609A0
CODE = ((0x15BA0, 0x2AC), (0x03B2D6B0, 0x618), (0x03B6B0EC, 0x10))
POOL_START, POOL_END = 0x03002324, 0x0312EEA8


def valid_history(record):
    """Retired scalar shape; no expired allocation or caller-frame lease."""
    return (type(record) is dict and all(type(record.get(field)) is int for field in
                ('destination', 'source', 'count', 'size', 'caller', 'return_address', 'status'))
            and record.get('operation') == 'copy8' and record['caller'] == CALLER
            and record['count'] == record['size'] == record['status'] == 0
            and record['return_address'] == CALLER+4
            and record['destination'] != record['source']
            and all(POOL_START <= record[field] < POOL_END and record[field] % 4 == 0
                    for field in ('destination', 'source')))


def validate(library, operation, destination, source, count, sp):
    machine, cpu = library.machine, library.machine.cpu
    fail = lambda reason: library._fail('directory-prefix '+reason)
    if (operation != 'copy8' or count != 0 or machine.device_transaction is not None
            or cpu.reg(4) != 0 or cpu.reg(7) != 0
            or cpu.reg(5) != destination or cpu.reg(6) != OWNER):
        fail('zero-prefix arguments/registers/transaction')
    library._ram(sp, 0x90, 'directory-prefix full native frame')
    library._ram(OWNER, 0x90, 'directory-prefix native owner')
    library._ram(RECORD, 0x5C, 'directory-prefix native directory record')
    for address, size in CODE:
        library._original(address, size)
    u32 = machine.u32
    outer = u32(sp+0x88)  # Original caller's saved r7, not a new allocation.
    library._ram(outer, 0x30, 'directory-prefix original output record')
    expected = {0x50: destination, 0x54: source, 0x6C: OWNER+0x70,
                0x74: outer+0x14, 0x78: outer+0x2C, 0x8C: 0x03B2D8BD}
    if (outer & 3 or u32(OWNER+8) != 0x03B83F1C
            or any(u32(sp+offset) != value for offset, value in expected.items())):
        fail('native caller/frame/profile ownership')
    from .machine import COPY_RANGES
    globals_and_code = [(OWNER, OWNER+0x90), (RECORD, RECORD+0x5C)]
    globals_and_code += [(start, start+size) for start, _, size in COPY_RANGES]
    frame, outputs = (sp, sp+0x90), (outer, outer+0x30)
    overlap = lambda a, b: a[0] < b[1] and b[0] < a[1]
    if (any(overlap(frame, span) or overlap(outputs, span) for span in globals_and_code)
            or overlap(frame, outputs)):
        fail('caller frame/output overlaps native owner or copied code')
    entries = int.from_bytes(machine.read(RECORD+0x1A, 2), 'little')
    # Same native allocator as the existing table contract. The requested
    # sizes, not today's fitting classes or slot addresses, establish capacity.
    old_capacity = library._table_allocation(source, 0x3E80, OWNER, sp)
    new_capacity = library._table_allocation(destination, 0x50*entries, OWNER, sp)
    old, new = (source, source+old_capacity), (destination, destination+new_capacity)
    exclusions = globals_and_code+[frame, outputs]
    metadata_extents = ((source-4, source+old_capacity+4),
                        (destination-4, destination+new_capacity+4))
    if (overlap(old, new)
            or any(overlap(allocation, span) for allocation in metadata_extents for span in exclusions)):
        fail('live buffer capacity overlaps allocation/frame/output/owner/code')
