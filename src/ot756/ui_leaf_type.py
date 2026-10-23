"""Virtual type input for the original menu walker's no-child lookahead.

This is a bounded compatibility guess, not physical RAM or a recovered alias.
The original LDRH executes and receives zero only for a validated leaf record.
No function, return, flag, menu or caller result is supplied by this service.
"""
from phoneemu.errors import Trap

POLICY = 'ot756-native-menu-leaf-child-type-zero-v1'
ADDRESS, PAGE_BASE, PAGE_SIZE = 0x033D0D38, 0x033D0000, 0x1000
PAGE_NAME = 'OT756 virtual menu no-child type input'
SITE = 0x03E10508
TABLE, TABLE_SIZE, RECORD_SIZE = 0x032D0D40, 6400, 16
TABLE_END = TABLE + TABLE_SIZE
FRAME_SIZE, ROW_SLOT = 0x58, 0x40
CODE = ((0x03E10030, 0x6E), (0x03E103E8, 0x20),
        (0x03E104A2, 0x126), (0x03E10804, 0x1C))


def handles(address):
    return type(address) is int and PAGE_BASE <= address < PAGE_BASE + PAGE_SIZE


def _fail(machine, reason):
    raise Trap(f'OT756 virtual menu leaf type: {reason}; {machine.context()}')


def _integer(value):
    return type(value) is int and 0 <= value <= 0xFFFFFFFF


def _ram(machine, address, size):
    from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
    return (_integer(address) and type(size) is int and size > 0
        and address + size <= 1 << 32
        and any(a <= address < address + size <= z for a, z in
                ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
        and any(r.base <= address < address + size <= r.base + r.size
                and 'r' in r.permissions and 'w' in r.permissions
                for r in machine.memory.descriptors)
        and not any(address < destination + count and destination < address + size
                    for destination, _, count in COPY_RANGES))


def _word(machine, address):
    if not _ram(machine, address, 4):
        _fail(machine, 'ownership word outside ordinary writable RAM')
    return int.from_bytes(machine.read(address, 4), 'little')


def _prove(machine, address, width):
    from .board import Board
    from .machine import OT756Machine
    from .rom_library import RomLibrary
    board, library, cpu = machine.board, machine.rom_library, machine.cpu
    if (type(machine) is not OT756Machine or type(board) is not Board or board.machine is not machine
            or type(library) is not RomLibrary or library.machine is not machine
            or type(address) is not int or address != ADDRESS
            or type(width) is not int or width != 2
            or machine.remapped is not True or machine.pending is not None
            or machine.device_transaction is not None or machine.halted is not None
            or cpu.cpsr & 0x3F != 0x33 or cpu.reg(15) != SITE):
        _fail(machine, 'known halfword/native Thumb-SVC instruction or service ownership')
    library._image()
    for start, size in CODE:
        library._original(start, size)
    # The original reset clears this static BSS interval; E10030 loads the
    # fixed 400-row buffer directly from resource630A, not a heap pointer.
    # Native flags can change, so never compare the whole live table to ROM.
    from .machine import CLEAR_RANGES
    if (not any(a <= TABLE < TABLE_END <= z for a, z in CLEAR_RANGES)
            or not _ram(machine, TABLE, TABLE_SIZE)):
        _fail(machine, 'fixed native menu buffer lifetime or extent changed')
    if (cpu.reg(1) != ADDRESS - 8 or cpu.reg(2) != 0xFFFF0
            or cpu.reg(3) != TABLE):
        _fail(machine, 'native no-child index/address operands changed')
    # Current native TCB pool geometry establishes stack ownership. R10,
    # task identity, caller LR and historical stack depths are not inputs.
    if tuple(_word(machine, a) for a in (0x660, 0x664, 0x668)) != (0x1A3C, 0x32, 0x40):
        _fail(machine, 'native TCB pool geometry changed')
    tcb, sp = _word(machine, 0x2D30), cpu.reg(13)
    if (not 0x1A3C <= tcb < 0x26BC or (tcb - 0x1A3C) % 0x40
            or not _ram(machine, tcb, 0x40) or not _integer(sp) or sp & 3):
        _fail(machine, 'current TCB or aligned stack ownership')
    stack, size = _word(machine, tcb + 0x18), _word(machine, tcb + 0x1C)
    if (stack & 3 or size & 3 or not _ram(machine, stack, size)
            or not stack <= sp < sp + FRAME_SIZE <= stack + size
            or stack < tcb + 0x40 and tcb < stack + size):
        _fail(machine, 'current native stack does not own the complete inner frame')
    # Only the initialized record-pointer slot and live first-child field are
    # read. Saved registers and all other local/application bytes stay opaque.
    row = _word(machine, sp + ROW_SLOT)
    if (not TABLE <= row < row + RECORD_SIZE <= TABLE_END
            or (row - TABLE) % RECORD_SIZE or not _ram(machine, row, RECORD_SIZE)
            or stack < row + RECORD_SIZE and row < stack + size
            or tcb < row + RECORD_SIZE and row < tcb + 0x40):
        _fail(machine, 'current record is outside the declared 400-row menu table')
    if int.from_bytes(machine.read(row + 2, 2), 'little') != 0xFFFF:
        _fail(machine, 'current record has a child; no sentinel lookahead is owned')
    consumed = machine.read(row + 8, 4)
    if (cpu.reg(5) != int.from_bytes(consumed[:2], 'little')
            or cpu.reg(6) != int.from_bytes(consumed[2:], 'little')):
        _fail(machine, 'already-loaded native type/qualifier fields changed')
    return row


def read(machine, address, width):
    _prove(machine, address, width)
    # Both zero and FFFF avoid native special types 36/10. Original E10514
    # overwrites this temporary and E10516 overwrites its comparison flags.
    return 0


def write(machine, address, width, value):
    _fail(machine, 'virtual no-child type has no write or storage protocol')


def summary():
    return dict(policy=POLICY, address=ADDRESS, width=2, value=0,
        scope='Strict native leaf-child type lookahead only; physical memory identity UNKNOWN',
        storage=False, elapsed_time=False, irq=False)
