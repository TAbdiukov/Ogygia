"""Opt-in backing for the original Openwave allocator."""

from dataclasses import replace
from struct import pack, unpack

from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from .firmware import IMAGE_SHA256


BASE, SIZE = 0x04000000, 0x100000
END = BASE + SIZE
REGION = MemoryRegion(BASE, SIZE, 'OT756 virtual Openwave arena', 'rw', 0)
HEAP = 0x03398628
FREE_LIST = HEAP + 0x10
WALK_HEAD = HEAP + 0x20
HANDLE_BYTES = 0x7800
BLOCK_HEADER = 12
END_TAG = 2
MAIN_INIT = 0x03ECBAD0
MAIN_READY, AUX_READY = 0x03ECBB30, 0x03ECBACA
# Original POP sites, saved LR offsets and their direct BL callers.
REGISTRATION = {
    MAIN_READY: (20, 0x03EBBA31, MAIN_INIT, 0x74),
    AUX_READY: (4, 0x03F03C47, 0x03ECBA90, 0x40),
}


def owns_span(machine, start, size):
    return (BASE <= start < start + size <= END - 4
            and getattr(getattr(machine, 'profile', None), 'large_openwave_heap', False)
            and REGION in machine.memory.descriptors and machine.u32(END - 4) == END_TAG)


def stock_ranges(machine):
    main, main_size, auxiliary, auxiliary_size = unpack('<4I', machine.read(HEAP, 16))
    ranges = ((main + HANDLE_BYTES, main + main_size - 4), (auxiliary, auxiliary + auxiliary_size - 4))
    if (main_size != 614400 or auxiliary_size != 262144 or main < 0x03000000
            or any(start % 4 or not 0x03000000 <= start < end < 0x033CEBB8 for start, end in ranges)
            or not (ranges[0][1] < ranges[1][0] or ranges[1][1] < main)):
        raise ValueError('Openwave arena requires both original disjoint browser regions')
    return ranges


def _terminal(machine, ranges):
    first, second = ranges
    head = machine.u32(WALK_HEAD)
    if head == second[0]:
        first, second = second, first
    if head != first[0] or machine.u32(first[1]) != (second[0] | END_TAG):
        raise ValueError('Openwave browser region chain differs from the original two-region layout')
    return second[1]


def _free_tail(machine, ranges):
    prior, entry = FREE_LIST, machine.u32(FREE_LIST + 8)
    seen = set()
    while entry != FREE_LIST:
        if (entry in seen or entry % 4
                or not any(start <= entry <= end - BLOCK_HEADER for start, end in ranges)):
            raise ValueError('Invalid Openwave free-list block address')
        seen.add(entry)
        size, previous, following = unpack('<3I', machine.read(entry, BLOCK_HEADER))
        if (size % 4 or size < BLOCK_HEADER or previous != prior
                or not any(start <= entry < entry + size <= end for start, end in ranges)):
            raise ValueError('Invalid Openwave free-list block header')
        prior, entry = entry, following
    if machine.u32(FREE_LIST + 4) != prior:
        raise ValueError('Invalid Openwave free-list tail')
    return prior


def validate(machine):
    if not getattr(getattr(machine, 'profile', None), 'large_openwave_heap', False):
        return
    if machine.firmware.sha256 != IMAGE_SHA256 or REGION not in machine.memory.descriptors:
        raise ValueError('Saved Openwave arena requires its TH42V-3EALRU1 mapping')
    marker = machine.u32(END - 4)
    if marker == 0 and machine.read(HEAP + 8, 8) == bytes(8):
        return  # Enabled before the original auxiliary region exists.
    ranges = stock_ranges(machine)
    if (not machine.remapped or marker != END_TAG
            or machine.u32(_terminal(machine, ranges)) != (BASE | END_TAG)):
        raise ValueError('Saved Openwave arena is detached from the native allocator chain')
    _free_tail(machine, ranges + ((BASE, END - 4),))


def _link(machine):
    ranges = stock_ranges(machine)
    terminal = _terminal(machine, ranges)
    if machine.u32(terminal) != END_TAG:
        raise ValueError('Openwave stock allocator chain has an unexpected continuation')
    tail = _free_tail(machine, ranges)
    prior_header = machine.read(BASE, BLOCK_HEADER)
    prior_marker = machine.u32(END - 4)
    try:
        machine.write(BASE, pack('<3I', SIZE - 4, tail, FREE_LIST))
        machine.w32(END - 4, END_TAG)
        machine.w32(terminal, BASE | END_TAG)
        machine.w32(tail + 8, BASE)
        machine.w32(FREE_LIST + 4, BASE)
        validate(machine)
    except BaseException:
        machine.w32(FREE_LIST + 4, tail)
        machine.w32(tail + 8, FREE_LIST)
        machine.w32(terminal, END_TAG)
        machine.write(BASE, prior_header)
        machine.w32(END - 4, prior_marker)
        raise


def _registered(machine, address, width):
    from .machine import LOW_RAM_END, MAIN_RAM_END

    offset, caller, start, length = REGISTRATION[address]
    cpu = machine.cpu
    sp = cpu.reg(13)
    end = sp + offset + 4
    if (width != 2 or cpu.cpsr & 0x3F != 0x33 or not machine.remapped
            or machine.device_transaction is not None or sp % 4
            or not (0x1000 <= sp < end <= LOW_RAM_END or 0x03000000 <= sp < end <= MAIN_RAM_END)
            or machine.u32(sp + offset) != caller):
        raise ValueError('Openwave arena requires the original allocator registration return')
    machine.rom_library._original(start, length)
    machine.rom_library._original((caller & ~1) - 4, 4)
    if address == MAIN_READY:
        # The original main initializer clears the auxiliary owner and
        # resets the handle table. Retire the old extension with that heap.
        if machine.read(HEAP + 8, 8) != bytes(8):
            raise ValueError('Openwave main allocator kept an unexpected auxiliary region')
        if machine.u32(END - 4) != 0:
            machine.w32(END - 4, 0)
    else:
        _link(machine)
        machine.trace('host', 'openwave_arena_extended', base=BASE, bytes=SIZE)


def install(machine):
    """Map the configured arena and link it when native registration commits."""
    machine.memory.map(REGION)
    hooks = []

    def observe(uc, address, width, _data):
        if machine.pending is not None:
            return
        try:
            _registered(machine, address, width)
        except (Trap, ValueError) as error:
            machine.pending = ('trap', str(error))
            uc.emu_stop()

    try:
        for address in REGISTRATION:
            hooks.append(machine.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address))
    except BaseException:
        for hook in hooks:
            machine.uc.hook_del(hook)
        machine.memory.unmap(BASE)
        raise
    machine._openwave_heap_hooks = tuple(hooks)


def uninstall(machine):
    machine.memory.unmap(BASE)
    for hook in machine._openwave_heap_hooks:
        machine.uc.hook_del(hook)
    machine._openwave_heap_hooks = ()


def extend(machine):
    """Append a free extent at a stopped, idle browser boundary."""
    if machine.profile.large_openwave_heap:
        validate(machine)
        return
    if (machine.firmware.sha256 != IMAGE_SHA256 or not machine.remapped
            or machine.pending is not None or machine.device_transaction is not None
            or machine._frame_poll_run is not None or machine.halted is not None):
        raise ValueError('Openwave arena requires the stopped, original TH42V-3EALRU1 browser')
    profile = machine.profile
    machine.memory.map(REGION)
    try:
        machine.profile = replace(profile, large_openwave_heap=True)
        _link(machine)
    except BaseException:
        machine.profile = profile
        machine.memory.unmap(BASE)
        raise
    machine.trace('host', 'openwave_arena_extended', base=BASE, bytes=SIZE)
