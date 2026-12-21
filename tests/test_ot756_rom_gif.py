"""Controlled GIF import fragments, not handset startup or genuine heap allocation.

The original B756D8 InputFunc and import veneers execute in the guest. Tiny RAM
allocator/free stubs stand in for a declared, correctly tagged native lease;
real pool allocation is deliberately left to the separate firmware resume.
"""
from copy import deepcopy
from struct import pack
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import gif_abi as abi
from ot756.rom_gif import ARENA_SIZE, BLOCK_BUFFER, GifLibrary
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_flash_execute import until
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_machine import firmware  # noqa: F401


USER, SOURCE = 0x50000, 0x51000
ALLOC, FREE, RETURN = 0x52000, 0x52020, 0x52400
PREVIOUS, CLASS, POOL = 0x52500, 0x52600, 0x52680
OUT, ERROR, ROW = 0x52700, 0x52710, 0x52720
POINTER, STACK = 0x53024, 0x58000
HEADER = b'GIF89a' + pack('<HHBBB', 1, 1, 0x80, 0, 0) + b'\0\0\0\xff\xff\xff'
DESCRIPTOR = pack('<HHHHB', 0, 0, 1, 1, 0)
# Independent fixed stream: LSB-first 3-bit clear4, pixel0, end5.
TINY_GIF = HEADER + b',' + DESCRIPTOR + b'\x02\x02\x44\x01\0;'


def architecture(machine):
    result = export_context(machine.cpu.save())
    result['cp15'] = {name: machine.uc.reg_read(UC_ARM_REG_CP_REG, reg)
                      for name, reg in CP15.items()}
    return result


def controlled_stream(machine, monkeypatch, data=TINY_GIF):
    """Declare only a synthetic allocator lease and an already buffered stream."""
    assert len(data) < 0x1000
    machine.write(USER, pack('<IHHH', SOURCE, len(data), 0, len(data)) + bytes(10))
    machine.write(SOURCE, data)
    machine.write(ERROR, bytes(4))
    # LDR r0,literal; STR r0,[r3]; MOV r0,0; BX lr; allocation pointer.
    machine.memory.write_code(ALLOC, bytes.fromhex('0148186000207047') + pack('<I', POINTER))
    # LDR r1,literal; SUB r0,14h; STRH r1,[r0]; MOV r0,1; BX lr.
    machine.memory.write_code(FREE, bytes.fromhex('02491438018001207047c046') + pack('<I', 0x3CBB))
    machine.memory.write_code(RETURN, bytes.fromhex('fee7'))
    monkeypatch.setattr(abi, 'NATIVE_ALLOCATE', ALLOC | 1)
    monkeypatch.setattr(abi, 'NATIVE_FREE', FREE | 1)
    machine.write(abi.POOL_WORD, pack('<I', POOL))
    header, page = POINTER - 0x14, (POINTER - 0x14) & ~0xFFF
    machine.write(page, pack('<H', 0x3BAA))
    machine.write(page + 0xC, pack('<I', CLASS))
    machine.write(CLASS, bytes(0x28))
    machine.write(CLASS + 0x20, pack('<I', 0xE00))
    machine.write(header, pack('<HHIIII', 0x3CBC, ARENA_SIZE, 0, PREVIOUS, 0, 0))
    machine.write(PREVIOUS + 4, pack('<I', header))
    machine.write(POINTER + ARENA_SIZE, pack('<H', 0x3CBC))
    machine.write(STACK - 0x80, b'\xA7' * 0x80)
    return machine


def enter_api(machine, operation, arguments):
    """Run the actual copied-open thunk or original Thumb interworking veneer."""
    machine.pending = None  # Clear only the previous controlled until() boundary.
    for register in range(4, 12):
        machine.cpu.set_reg(register, 0x12340000 + register)
    for register, value in enumerate(tuple(arguments) + (0,) * (4-len(arguments))):
        machine.cpu.set_reg(register, value)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, RETURN | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    bridge = next(site for site, target in abi.THUMB_BRIDGES.items()
                  if target == abi.API_TARGETS[operation])
    machine.cpu.branch((abi.OPEN_COPIED_ENTRY if operation == 'DGifOpen' else bridge) | 1)
    return bridge


def call_api(machine, operation, *arguments):
    enter_api(machine, operation, arguments)
    before = architecture(machine)
    saved = machine.read(STACK - 0x10, 0x10)
    until(machine, RETURN, budget=80, quantum=100)
    result = machine.cpu.reg(0)
    expected = deepcopy(before)
    expected['shared'][0] = result
    # R8-R12 are shared by every non-FIQ bank; the actual veneer loads R12.
    for mode, bank in expected['banks'].items():
        if int(mode) != 0x11: bank['registers'][4] = abi.API_TARGETS[operation]
    expected['pc'] = RETURN
    assert architecture(machine) == expected
    assert machine.read(STACK - 0x10, 0x10) == saved
    assert machine.gif_library.active is None
    machine.pending = None
    return result


def opened(machine, monkeypatch, data=TINY_GIF):
    controlled_stream(machine, monkeypatch, data)
    assert call_api(machine, 'DGifOpen', USER, abi.READ_CALLBACK, ERROR, 32) == POINTER
    assert machine.u32(ERROR) == 0
    return machine


def descriptor(machine):
    assert call_api(machine, 'DGifGetRecordType', POINTER, OUT) == 1
    assert machine.u32(OUT) == abi.RECORD_IMAGE
    assert call_api(machine, 'DGifGetImageDesc', POINTER) == 1


def protected(machine):
    return (architecture(machine), deepcopy(machine.gif_library.summary()),
            deepcopy(machine.gif_library.sessions), machine.read(USER, 20),
            machine.read(POINTER - 0x14, ARENA_SIZE + 0x16),
            machine.read(OUT, 0x40), machine.read(STACK - 0x80, 0x80),
            machine.device_transaction, machine.pending)


def test_original_input_callback_opens_decodes_and_native_free_stub_retires_lease(
        controlled_library, monkeypatch):
    machine = controlled_stream(controlled_library, monkeypatch)
    reads, allocations = [], []
    def observe(uc, pc, width, data):
        if pc == (abi.READ_CALLBACK & ~1):
            reads.append(tuple(machine.cpu.reg(i) for i in range(3)))
        elif pc == ALLOC:
            allocations.append(tuple(machine.cpu.reg(i) for i in range(4)))
    hooks = [machine.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
             for pc in (abi.READ_CALLBACK & ~1, ALLOC)]
    try:
        assert call_api(machine, 'DGifOpen', USER, abi.READ_CALLBACK, ERROR, 32) == POINTER
        assert machine.read(POINTER, 20) == pack('<5I', 1, 1, 1, 0, POINTER + 0x40)
        assert machine.u32(POINTER + 0x34) == USER
        assert machine.read(POINTER + 0x4C, 6) == b'\0\0\0\xff\xff\xff'
        assert int.from_bytes(machine.read(USER + 6, 2), 'little') == len(HEADER)
        descriptor(machine)
        machine.write(ROW - 1, b'\xA5\xA5\xA5')
        assert call_api(machine, 'DGifGetLine', POINTER, ROW, 1) == 1
        assert machine.read(ROW - 1, 3) == b'\xA5\0\xA5'
        assert call_api(machine, 'DGifGetRecordType', POINTER, OUT) == 1
        assert machine.u32(OUT) == abi.RECORD_TERMINATE
        assert machine.gif_library.bytes_read == len(TINY_GIF)
        assert int.from_bytes(machine.read(USER + 6, 2), 'little') == len(TINY_GIF)
        assert allocations == [(POOL, 0, ARENA_SIZE, STACK - 0x10)]
        assert reads and all(p == POINTER and q == POINTER + 0x800 and 0 < n <= 256
                             for p, q, n in reads)
        assert machine.rom_library.calls > 0  # Native InputFunc executes its real memcpy bridge.
        machine.gif_library.validate_state()
        assert call_api(machine, 'DGifCloseFile', POINTER) == 1
        assert not machine.gif_library.sessions
        assert machine.read(POINTER - 0x14, 2) == b'\xBB\x3C'
        machine.gif_library.validate_state()
    finally:
        for hook in hooks: machine.uc.hook_del(hook)


def test_extension_and_raw_code_metadata_route(controlled_library, monkeypatch):
    extension = b'!\xF9\x04\x01\x02\x03\x04\0'
    machine = opened(controlled_library, monkeypatch, HEADER + extension + TINY_GIF[len(HEADER):])
    assert call_api(machine, 'DGifGetRecordType', POINTER, OUT) == 1
    assert machine.u32(OUT) == abi.RECORD_EXTENSION
    assert call_api(machine, 'DGifGetExtension', POINTER, OUT, OUT + 4) == 1
    assert machine.u32(OUT) == 0xF9
    assert machine.u32(OUT + 4) == POINTER + BLOCK_BUFFER
    assert machine.read(POINTER + BLOCK_BUFFER, 5) == extension[2:7]
    assert call_api(machine, 'DGifGetExtensionNext', POINTER, OUT + 4) == 1
    assert machine.u32(OUT + 4) == 0
    descriptor(machine)
    assert call_api(machine, 'DGifGetCode', POINTER, OUT, OUT + 4) == 1
    assert machine.u32(OUT) == 2
    assert machine.read(machine.u32(OUT + 4), 3) == b'\x02\x44\x01'
    assert call_api(machine, 'DGifGetCodeNext', POINTER, OUT + 4) == 1
    assert machine.u32(OUT + 4) == 0
    assert call_api(machine, 'DGifGetRecordType', POINTER, OUT) == 1
    assert machine.u32(OUT) == abi.RECORD_TERMINATE
    machine.gif_library.validate_state()


def test_local_map_free_and_null_then_native_descriptor_clear(controlled_library, monkeypatch):
    local = pack('<HHHHB', 0, 0, 1, 1, 0x80) + b'\xff\0\0\0\xff\0'
    machine = opened(controlled_library, monkeypatch,
                     HEADER + b',' + local + b'\x02\x02\x44\x01\0;')
    descriptor(machine)
    palette = POINTER + 0x350
    assert machine.u32(POINTER + 0x2C) == palette
    assert call_api(machine, 'FreeMapObject', 0) == 0
    assert call_api(machine, 'FreeMapObject', palette) == 0
    # Original wrapper 02EC0048 MOVS r0,0 / 004A STR r0,[r4,2C]
    # clears its local pointer after FreeMapObject. These two original bytes
    # are backed by raw 6C0048, not raw EC0048 (the protected NOR bank alias).
    machine.cpu.set_reg(4, POINTER)
    machine.cpu.branch(0x02EC0049)
    until(machine, 0x02EC004C, budget=4, quantum=1)
    machine.pending = None
    assert machine.u32(POINTER + 0x2C) == 0
    machine.gif_library.validate_state()
    enter_api(machine, 'FreeMapObject', (palette,))
    site = next(s for s, t in abi.ARM_IMPORT_SITES.items() if t == abi.API_TARGETS['FreeMapObject'])
    machine.cpu.branch(site)
    machine.cpu.set_reg(12, abi.API_TARGETS['FreeMapObject'])
    before = protected(machine)
    with pytest.raises(Trap, match='freed GIF color-map'):
        machine.gif_library.prepare(site, 4)
    assert protected(machine) == before
    assert call_api(machine, 'DGifCloseFile', POINTER) == 1


def test_invalid_signature_returns_real_decoder_error_and_executes_free(controlled_library, monkeypatch):
    machine = controlled_stream(controlled_library, monkeypatch, b'NOTGIF' + TINY_GIF[6:])
    assert call_api(machine, 'DGifOpen', USER, abi.READ_CALLBACK, ERROR, 32) == 0
    assert machine.u32(ERROR) == 103
    assert not machine.gif_library.sessions and machine.gif_library.bytes_read == 13
    assert machine.read(POINTER - 0x14, 2) == b'\xBB\x3C'
    assert machine.gif_library.history[-1]['error'] == 103


@pytest.mark.parametrize('boundary', ['open', 'descriptor', 'pixels'])
def test_completed_session_archive_uses_returned_replacement(controlled_library, monkeypatch, tmp_path, boundary):
    machine = opened(controlled_library, monkeypatch)
    if boundary in ('descriptor', 'pixels'): descriptor(machine)
    if boundary == 'pixels': assert call_api(machine, 'DGifGetLine', POINTER, ROW, 1) == 1
    path = tmp_path / ('gif-' + boundary + '.ppst')
    save_state(machine, path)
    replacement = load_state(machine, path)
    assert replacement is not machine
    machine = replacement
    machine.gif_library.validate_state()
    if boundary == 'open': descriptor(machine)
    if boundary != 'pixels': assert call_api(machine, 'DGifGetLine', POINTER, ROW, 1) == 1
    assert machine.read(ROW, 1) == b'\0'
    assert call_api(machine, 'DGifCloseFile', POINTER) == 1


def at_import(machine, operation='DGifOpen', arguments=(USER, abi.READ_CALLBACK, ERROR, 32)):
    enter_api(machine, operation, arguments)
    site = next(s for s, t in abi.ARM_IMPORT_SITES.items() if t == abi.API_TARGETS[operation])
    machine.cpu.branch(site)
    machine.cpu.set_reg(12, abi.API_TARGETS[operation])
    return site


@pytest.mark.parametrize('corruption', ['width', 'target', 'thumb', 'code', 'callback',
                                      'error-output', 'frame-output', 'bus', 'heap-tag', 'userdata'])
def test_invalid_import_or_lease_rejects_before_effects(controlled_library, monkeypatch, corruption):
    machine = controlled_stream(controlled_library, monkeypatch)
    operation = 'DGifOpen'
    if corruption in ('heap-tag', 'userdata'):
        assert call_api(machine, 'DGifOpen', USER, abi.READ_CALLBACK, ERROR, 32) == POINTER
        operation = 'DGifGetRecordType'
    site = at_import(machine, operation, (POINTER, OUT) if operation != 'DGifOpen'
                     else (USER, abi.READ_CALLBACK, ERROR, 32))
    width = 4
    if corruption == 'width': width = 2
    elif corruption == 'target': machine.cpu.set_reg(12, 0x04001940)
    elif corruption == 'thumb': machine.cpu.branch(site | 1)
    elif corruption == 'code': machine.memory.write_code(0x03C01584, bytes(2))
    elif corruption == 'callback': machine.cpu.set_reg(1, 0x06000001)
    elif corruption == 'error-output': machine.cpu.set_reg(2, 0x06000000)
    elif corruption == 'frame-output': machine.cpu.set_reg(2, STACK - 4)
    elif corruption == 'bus': machine.device_transaction = ('unowned',)
    elif corruption == 'heap-tag': machine.write(POINTER - 0x14, b'\xBB\x3C')
    elif corruption == 'userdata': machine.write(POINTER + 0x34, pack('<I', USER + 4))
    before = protected(machine)
    with pytest.raises(Trap): machine.gif_library.prepare(site, width)
    assert protected(machine) == before


def test_changed_prepared_arguments_are_atomic(controlled_library, monkeypatch):
    machine = controlled_stream(controlled_library, monkeypatch)
    site = at_import(machine)
    ticket = machine.gif_library.prepare(site, 4)
    machine.cpu.set_reg(0, USER + 4)
    before = protected(machine)
    with pytest.raises(Trap, match='changed before completion'): machine.gif_library.apply(ticket)
    assert protected(machine) == before


def test_active_native_callback_cannot_be_saved_or_recursively_replaced(controlled_library, monkeypatch, tmp_path):
    machine = controlled_stream(controlled_library, monkeypatch)
    site = at_import(machine)
    machine.gif_library.apply(machine.gif_library.prepare(site, 4))
    assert machine.gif_library.active['stage'] == 'allocate'
    with pytest.raises(ValueError, match='GIF|continuation'): machine.gif_library.validate_state()
    with pytest.raises(ValueError, match='GIF|continuation'): save_state(machine, tmp_path / 'active.ppst')
    site = at_import(machine, 'FreeMapObject', (0,))
    before = protected(machine)
    with pytest.raises(Trap, match='concurrent or recursive'): machine.gif_library.prepare(site, 4)
    assert protected(machine) == before


@pytest.mark.parametrize("sp", [0x0315AC70, 0x0315AC74])
def test_gif_host_continuation_preserves_the_native_word_aligned_stack(monkeypatch, sp):
    """Drive the host service through allocator and InputFunc returns without a CPU run."""
    registers = [USER, abi.READ_CALLBACK, ERROR, 32, *range(4, 13), sp, abi.OPEN_RETURN, 0]
    target = abi.API_TARGETS["DGifOpen"]
    site = next(address for address, value in abi.ARM_IMPORT_SITES.items() if value == target)
    registers[12], registers[15] = target, site
    ram = {}

    def read(address, size):
        return bytes(ram.get(address + offset, 0) for offset in range(size))

    def write(address, data):
        ram.update({address + offset: value for offset, value in enumerate(data)})

    def branch(address):
        registers[15] = address & ~1
        cpu.cpsr = (cpu.cpsr & ~0x20) | ((address & 1) << 5)

    def set_status(_register, value):
        cpu.cpsr = value

    def return_call(value):
        registers[0] = value
        branch(registers[14])

    cpu = SimpleNamespace(cpsr=0x13, reg=registers.__getitem__, set_reg=registers.__setitem__,
                          snapshot=lambda: dict(registers=list(registers), cpsr=cpu.cpsr),
                          branch=branch, return_call=return_call,
                          uc=SimpleNamespace(reg_write=set_status))
    machine = SimpleNamespace(cpu=cpu, read=read, context=cpu.snapshot,
                              u32=lambda address: int.from_bytes(read(address, 4), "little"),
                              memory=SimpleNamespace(write_code=write), remapped=True,
                              pending=None, device_transaction=None,
                              profile=SimpleNamespace(rom_library_hle=True),
                              rom_library=SimpleNamespace(_image=lambda: None), trace=lambda *_, **__: None)
    library = machine.gif_library = GifLibrary(machine)
    for method in ("_span", "_code", "_ram", "_heap"):
        monkeypatch.setattr(library, method, lambda *_: None)
    write(sp - 32, bytes(range(48)))
    write(abi.POOL_WORD, pack("<I", POOL))
    stack_before = read(sp - 32, 48)
    origin = cpu.snapshot()
    frame = (sp - 16) & ~7
    for bad_sp, error in [(sp - 2, "stack alignment"), (sp, "overlaps continuation frame")]:
        registers[13] = bad_sp
        registers[2] = frame
        with pytest.raises(Trap, match=error):
            library.prepare(site, 4)
        assert read(sp - 32, 48) == stack_before
        assert library.active is None
    registers[:] = origin["registers"]

    library.apply(library.prepare(site, 4))
    assert registers[13] == registers[3] == frame
    assert registers[15] == abi.NATIVE_ALLOCATE & ~1
    write(frame, pack("<I", POINTER))

    gate = site - 12

    def finish_guest_call(result):
        registers[0] = result
        branch(gate | 1)
        library.apply(library.prepare(gate, 2))

    finish_guest_call(0)
    cursor = 0
    while library.active:
        assert library.active["stage"] == "read"
        assert registers[13] == frame
        assert registers[15] == abi.READ_CALLBACK & ~1
        requested = registers[2]
        chunk = HEADER[cursor:cursor + requested]
        write(registers[1], chunk)
        cursor += len(chunk)
        finish_guest_call(len(chunk))
    assert cursor == len(HEADER)
    assert registers[0] == POINTER
    assert registers[1:15] == origin["registers"][1:15]
    assert registers[15] == abi.OPEN_RETURN & ~1
    assert read(sp - 32, 48) == stack_before
