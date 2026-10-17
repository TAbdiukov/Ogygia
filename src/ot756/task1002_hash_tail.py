"""Guard the task1002 zero-copy import while native SHA executes.

No generic zero-count admission, hash implementation or output is supplied."""

CALLER = 0x03CEEA9A
OBJECT, OBJECT_SIZE = 0x32E40, 0xFC
EXPECTED, OUTPUT, CONTEXT, BLOCK = 0x32EB4, 0x32EC8, 0x32EDC, 0x32EF8
STACK_BASE, STACK_SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
SP = STACK_BASE+STACK_SIZE-0x110
CODE = ((0x03CD66DA, 0x2EC),
        (0x03CD6FA4, 0xF2), (0x03CD70C6, 0xCE),
        (0x03CD726E, 6), (0x03CD72CC, 0x1C),
        (0x03CD7EC8, 0x24), (0x03CD7420, 0xDC),
        (0x03CEE7B2, 0x396), (0x03CEEDB0, 0xC),
        (0x03AEEF40, 0x10), (0x10E8C, 0x3C),
        (0x03B8499C, 0x10), (0x03B486E8, 4))


def bounded_sp(sp):
    return (type(sp) is int and sp == SP and sp % 4 == 0
            and STACK_BASE <= sp-0x70 < sp+0x108 <= STACK_BASE+STACK_SIZE)


def valid_history(record):
    """Retired scalar grammar only: never reopen stack/object/TCB/material."""
    fields = {'operation', 'destination', 'source', 'count', 'size',
              'caller', 'return_address', 'status'}
    return (type(record) is dict and set(record) == fields
            and type(record['operation']) is str and record['operation'] == 'copy8'
            and all(type(record[k]) is int for k in fields-{'operation'})
            and (record['caller'], record['return_address'], record['status'])
                == (CALLER, CALLER+4, 0)
            and record['count'] == record['size'] == 0
            and record['destination'] == BLOCK
            and bounded_sp(record['source']-0x20))


def validate(library, operation, destination, source, count, sp):
    machine, cpu = library.machine, library.machine.cpu
    fail = lambda reason: library._fail('task1002 material hash-tail '+reason)
    if machine.device_transaction is not None:
        fail('unfinished architectural MMIO transaction')
    if (machine.remapped is not True or cpu.reg(15) != 0x10E8E
            or cpu.cpsr & 0x3F != 0x33 or cpu.reg(14) != CALLER+5
            or cpu.reg(3) != 0x0400E769):
        fail('original copied import/ThumbSVC/caller lifetime')
    if (type(operation) is not str or operation != 'copy8'
            or any(type(v) is not int for v in (destination, source, count, sp))
            or count != 0 or not bounded_sp(sp) or destination != BLOCK
            or source != sp+0x20
            or any(cpu.reg(r) != value for r, value in
                   ((4, 8), (5, CONTEXT), (6, 8), (7, sp+0x18)))):
        fail('distinct zero-copy/context/register shape')
    library._image()
    try:
        library.validate_state()
    except ValueError as error:
        fail('retired import accounting: '+str(error))
    library._ram(sp-0x70, 0x178, 'material hash compressor/caller/task extents')
    library._ram(OBJECT, OBJECT_SIZE, 'material hash fixed native object')
    from .machine import COPY_RANGES
    for start, _, size in COPY_RANGES:
        if (sp-0x70 < start+size and start < sp+0x108
                or OBJECT < start+size and start < OBJECT+OBJECT_SIZE):
            fail('stack/object overlap live copied executable backing')
    if sp-0x70 < OBJECT+OBJECT_SIZE and OBJECT < sp+0x108:
        fail('stack/object overlap')
    for address, size in CODE:
        library._original(address, size)
    u32 = machine.u32
    tcb = u32(0x2D30)
    if (u32(0x660) != 0x1A3C or u32(0x664) != 50 or u32(0x668) != 0x40
            or not 0x1A3C <= tcb < 0x26BC or (tcb-0x1A3C) % 0x40):
        fail('initialized native TCB pool/current task')
    library._ram(tcb, 0x40, 'material hash current TCB')
    if (u32(tcb+0x18) != STACK_BASE or u32(tcb+0x1C) != STACK_SIZE
            or cpu.reg(10) != STACK_BASE or u32(STACK_BASE) != ENTRY):
        fail('native1002 profile/entry/stack owner')
    expected = {4: CONTEXT, 8: 3, 0xC: OUTPUT, 0x14: 0x03CEEAF3,
                0x20: CONTEXT, 0x24: OBJECT, 0x2C: 0x03CD6FFD,
                0x44: EXPECTED, 0x48: OBJECT, 0x4C: 0x03CD7069,
                0x58: OBJECT, 0xB0: 0x0BABE000, 0xC4: 0x03CD6835,
                0x104: 0x03B80EF3}
    if (any(u32(sp+offset) != value for offset, value in expected.items())
            or u32(sp+0x64) not in (0x03CD716B, 0x03CD7185)):
        fail('public startup/material/finalizer sparse frame lineage')
    # Unconsumed saved registers and parser/task-local padding stay opaque.
    if (any(u32(OBJECT+offset) != 0x55555555 for offset in (0, 0x70, 0xF8))
            or not any(machine.read(EXPECTED, 20))):
        fail('native initialized object/nonzero expected-material branch')
    encoded = machine.read(sp+0x18, 8)
    if (encoded != b'\0\0\0\0\0\0\0\x78'
            or (u32(CONTEXT+0x14), u32(CONTEXT+0x18)) != (0x200, 0)):
        fail('15-byte original length/native completed block counters')
    material = machine.read(sp+0x40, 2)+machine.read(sp+0x3C, 4)+machine.read(sp+0x30, 9)
    # Active ownership witness, not a count0 copy source/destination bus read.
    # Native SHA words/output remain opaque; this does not compute a digest.
    if machine.read(BLOCK, 64) != material+b'\x80'+bytes(40)+encoded:
        fail('native2/4/9 material/padding/encoded-length block')
    suffix = (
        dict(operation='copy8', destination=CONTEXT+0x54, source=sp+0x18,
             count=8, size=8, caller=0x03CEEA6A, return_address=0x03CEEA6E, status=0),
        dict(operation='copy8', destination=sp-0x60, source=BLOCK,
             count=64, size=64, caller=0x03CEE992, return_address=0x03CEE996, status=0))
    actual = tuple(library.history)[-2:]
    if (len(actual) != 2 or actual != suffix
            or any(type(r) is not dict or set(r) != set(suffix[0])
                   or type(r['operation']) is not str
                   or any(type(r[k]) is not int for k in r if k != 'operation')
                   for r in actual)):
        fail('typed final copy/compressor causal suffix')
