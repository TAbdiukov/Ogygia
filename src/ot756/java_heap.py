"""Opt-in JBlend launch buffer in the gap between native RAM and upper ROM."""

from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion


BASE, END = 0x03400000, 0x03800000
SIZE = END - BASE
REGION = MemoryRegion(BASE, SIZE, 'OT756 virtual JBlend arena', 'rw', 0)
CACHE = 0x033C0F78  # Native cached pointer followed by its capacity.
ALLOCATE, RELEASE = 0x03B1959C, 0x03B1955E
LAUNCH_CALL = 0x03B077E4
LAUNCH_RETURN = (LAUNCH_CALL + 4) | 1
STOCK_SIZE = 0x80000
CODE = ((0x03B19554, 0x60), (0x03B1963C, 8), (0x03B077E0, 12))


def cached(machine):
    return machine.u32(CACHE), machine.u32(CACHE + 4)


def owns_span(machine, address, size):
    return (BASE <= address < address + size <= END and machine.profile.large_java_heap
            and cached(machine) == (BASE, SIZE))


def install(machine):
    machine.memory.map(REGION)
    hooks = []
    try:
        for address, handler in ((ALLOCATE, _allocate), (RELEASE, _release)):
            def observe(uc, pc, width, data, handler=handler):
                if machine.pending is None:
                    try:
                        handler(machine, width)
                    except Trap as error:
                        machine.pending = ('trap', str(error))
                        uc.emu_stop()
            hooks.append(machine.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address))
    except BaseException:
        for hook in hooks:
            machine.uc.hook_del(hook)
        machine.memory.unmap(BASE)
        raise
    machine._java_heap_hooks = tuple(hooks)


def uninstall(machine):
    machine.memory.unmap(BASE)
    for hook in machine._java_heap_hooks:
        machine.uc.hook_del(hook)
    machine._java_heap_hooks = ()


def validate_cache(machine):
    if not machine.profile.large_java_heap:
        return
    pointer, capacity = cached(machine)
    if BASE <= pointer < END and (pointer, capacity) != (BASE, SIZE):
        raise ValueError('Invalid OT756 JBlend arena ownership')
    if capacity == SIZE and pointer not in (0, BASE):
        raise ValueError('Invalid OT756 JBlend arena capacity')


def _verify(machine, width):
    if (width != 4 or machine.cpu.cpsr & 0x3F != 0x33
            or machine.device_transaction is not None or REGION not in machine.memory.descriptors
            or any(machine.read(start, count) != machine.firmware.data[start - 0x03000000:
                   start - 0x03000000 + count] for start, count in CODE)):
        raise Trap('OT756 JBlend arena requires the original native buffer wrapper')


def _allocate(machine, width):
    cpu = machine.cpu
    if cpu.reg(0) != STOCK_SIZE or cpu.reg(4) != STOCK_SIZE:
        return  # The separate mode-0 parser request uses the stock allocator.
    from .machine import LOW_RAM_END, MAIN_RAM_END
    sp = cpu.reg(13)
    if sp & 3 or not (0 <= sp < sp + 0xEC <= LOW_RAM_END
                      or 0x03000000 <= sp < sp + 0xEC <= MAIN_RAM_END):
        raise Trap('OT756 JBlend arena requires an aligned native launch frame')
    if machine.u32(sp + 0x14) != LAUNCH_RETURN:
        return
    _verify(machine, width)
    if (cpu.reg(5), cpu.reg(1), cpu.reg(6), cpu.reg(7)) != (sp + 0xE4, CACHE, CACHE, CACHE + 4):
        raise Trap('OT756 JBlend arena allocation has an unexpected native caller frame')
    if cached(machine) != (0, 0):
        raise Trap('OT756 JBlend arena allocation requires an empty native cache')
    machine.write(CACHE, BASE.to_bytes(4, 'little') + SIZE.to_bytes(4, 'little'))
    cpu.set_reg(4, SIZE)
    _return_from_bl(cpu, ALLOCATE)
    machine.trace('hle', 'jblend_arena_allocated', base=BASE, size=SIZE, caller=LAUNCH_RETURN)


def _release(machine, width):
    cpu = machine.cpu
    if cpu.reg(0) != BASE:
        return
    _verify(machine, width)
    if cpu.reg(4) != CACHE or cached(machine) != (BASE, SIZE):
        raise Trap('OT756 JBlend arena release lacks its native cache owner')
    # Original wrapper clears both cache words after returning from the free.
    _return_from_bl(cpu, RELEASE)
    machine.trace('hle', 'jblend_arena_released', base=BASE, size=SIZE)


def _return_from_bl(cpu, address):
    cpu.set_reg(14, (address + 4) | 1)
    cpu.return_call(0)
