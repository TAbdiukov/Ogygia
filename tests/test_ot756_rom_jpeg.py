"""Controlled blank-JPEG import ABI, separate from native application evidence.

Pool/heap leases below are explicitly synthetic inputs. Actual allocation,
filesystem source and cleanup execution are checked by the retained native
Camera continuation; these fixtures do not claim to boot a phone.
"""
from copy import deepcopy
from struct import pack

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import camera, jpeg_abi as abi
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_rom_gif import architecture
from test_ot756_flash_execute import until

CINFO, MEMORY, BLOCK = 0x50024, 0x51024, 0x52024
ERROR, SOURCE = 0x55000, BLOCK+12
LARGE = 0x5A024
ROWS, ROW = BLOCK+0x100, LARGE+16
CLASS, PREVIOUS, STACK = 0x56000, 0x56100, 0x58000
RETURN = 0x03B5511C


def lease(m, pointer, size, index):
    header, page = pointer-0x14, (pointer-0x14) & ~0xFFF
    m.write(page, b'\xAA\x3B')
    m.write(page+2, bytes([(size+36+4095)//4096]))
    m.w32(page+12, CLASS+0x40*index)
    m.write(CLASS+0x40*index, bytes(0x28))
    m.w32(CLASS+0x40*index+0x20, 0xFEFDC if size >= 4096 else size+2)
    if size >= 4096:
        m.write(CLASS+0x40*index+0x26, b'\x01')
    m.write(header, pack('<HH4I', 0x3CBC, size & 0xFFF, 0, PREVIOUS+index*8, 0, 0))
    m.w32(PREVIOUS+index*8+4, header)
    m.write(pointer, bytes(size))
    if size < 4096 or (size+36) & 0xFFF not in (0, 0xFFF):
        m.write(pointer+size+(size & 1), b'\xBC\x3C')


def session(m, resolution=3):
    lease(m, CINFO, abi.STRUCT_SIZE, 0)
    lease(m, MEMORY, abi.MEMORY_SIZE, 1)
    lease(m, BLOCK, 0xD00, 2)
    lease(m, LARGE, 0x800, 3)
    m.write(ERROR, bytes(132))
    m.w32(CINFO, ERROR)
    m.w32(CINFO+4, MEMORY)
    m.write(CINFO+16, b'\x01')
    m.w32(CINFO+20, 202)
    m.w32(CINFO+24, SOURCE)
    m.write(CINFO+28, pack('<3I', *camera.DIMENSIONS[resolution], 3))
    m.w32(CINFO+44, 1)
    m.w32(CINFO+48, 1)
    m.write(CINFO+41, b'\x02')
    m.write(MEMORY, pack('<11I', *abi.MEMORY_CALLBACKS))
    m.w32(MEMORY+52, BLOCK)
    m.w32(MEMORY+56, BLOCK)
    m.w32(MEMORY+64, LARGE)
    m.write(BLOCK, pack('<III', 0, 0xCF0, 4))
    m.write(LARGE, pack('<III', 0, 0x7F4, 0))
    m.write(SOURCE, bytes(40))
    m.w32(SOURCE+8, 0x03B759E1)
    m.w32(SOURCE+12, 0x03B75925)
    m.w32(SOURCE+24, 0x03B75AD9)
    s = dict(pointer=CINFO, error=ERROR, memory=MEMORY, source=SOURCE,
             phase='header', resolution=resolution, denominator=1, row=0)
    m.jpeg_library.sessions[CINFO] = s
    m.jpeg_library.calls = 2
    m.jpeg_library.bytes_read = len(camera.BLACK_JPEGS[resolution])
    m.jpeg_library.history.extend([dict(operation='create', result=0, pointer=CINFO),
                                  dict(operation='header', result=1, pointer=CINFO)])
    return m


def enter(m, operation, *args):
    m.pending = None
    for i in range(4, 12):
        m.cpu.set_reg(i, 0x12340000+i)
    for i, v in enumerate(args+(0,)*(4-len(args))):
        m.cpu.set_reg(i, v)
    m.cpu.set_reg(13, STACK)
    m.cpu.set_reg(14, RETURN | 1)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    site = next(site for site, (_, name) in abi.APIS.items() if name == operation)
    m.cpu.branch((site-12) | 1)
    return site


def call(m, operation, *args):
    site = enter(m, operation, *args)
    before = architecture(m)
    saved = m.read(STACK-0x10, 0x10)
    until(m, RETURN, budget=30, quantum=100)
    expected = deepcopy(before)
    expected['shared'][0] = m.cpu.reg(0)
    expected['pc'] = RETURN
    for mode, bank in expected['banks'].items():
        if int(mode) != 0x11:
            bank['registers'][4] = abi.APIS[site][0]
    assert architecture(m) == expected
    assert m.read(STACK-0x10, 0x10) == saved
    assert m.jpeg_library.active is None
    m.pending = None
    return m.cpu.reg(0)


def discard_controlled_image_pool(m):
    """Declare empty synthetic image pools before real native free_pool runs.

    These tests never executed allocation, so they cannot claim native free of
    those leases. Full native source/row-pool cleanup has separate evidence.
    """
    m.w32(MEMORY+56, 0)
    m.w32(MEMORY+64, 0)


@pytest.mark.parametrize('resolution', tuple(camera.DIMENSIONS))
@pytest.mark.parametrize('denominator', (1, 2, 4, 8))
def test_native_import_start_scanlines_abort_preserve_architecture_and_boundaries(
        controlled_library, resolution, denominator):
    m = session(controlled_library, resolution)
    m.w32(CINFO+48, denominator)
    lcd = deepcopy(m.board.lcd.summary())
    assert call(m, 'start', CINFO) == 1
    w, h = camera.DIMENSIONS[resolution]
    w, h = (w+denominator-1)//denominator, (h+denominator-1)//denominator
    assert (m.u32(CINFO+108), m.u32(CINFO+112), m.u32(CINFO+120)) == (w, h, 3)
    m.w32(ROWS, ROW)
    for n in range(h):
        m.write(ROW-1, b'\xA5'*(w*3+2))
        assert call(m, 'scanlines', CINFO, ROWS, 1) == 1
        assert m.read(ROW-1, w*3+2) == b'\xA5'+bytes(w*3)+b'\xA5'
        assert m.u32(CINFO+136) == n+1
    assert call(m, 'scanlines', CINFO, ROWS, 1) == 0
    discard_controlled_image_pool(m)
    assert call(m, 'abort', CINFO) == 0
    assert m.jpeg_library.sessions[CINFO]['phase'] == 'created'
    assert m.u32(CINFO+136) == h  # Abort did not invent more decoded rows.
    assert m.board.lcd.summary() == lcd
    m.jpeg_library.validate_state()


@pytest.mark.parametrize('decoded_rows', (0, 1))
def test_original_abort_frees_image_pool_without_finishing_or_source_termination(controlled_library, decoded_rows):
    from unicorn import UC_HOOK_CODE
    m = session(controlled_library)
    if decoded_rows:
        call(m, 'start', CINFO)
        m.w32(ROWS, ROW)
        call(m, 'scanlines', CINFO, ROWS, 1)
    discard_controlled_image_pool(m)
    entries = []
    def observe(uc, pc, width, user): entries.append(pc)
    hooks = [m.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
             for pc in (0x03B56EC8, 0x03B75AD8)]
    try:
        assert call(m, 'abort', CINFO) == 0
        assert entries == [0x03B56EC8]
        assert m.u32(CINFO+20) == 200 and m.u32(CINFO+136) == decoded_rows
        assert m.jpeg_library.sessions[CINFO]['phase'] == 'created'
        assert m.jpeg_library.sessions[CINFO]['resolution'] is None
        assert m.jpeg_library.history[-1]['operation'] == 'abort'
        m.jpeg_library.validate_state()
    finally:
        for hook in hooks: m.uc.hook_del(hook)


@pytest.mark.parametrize('resolution', tuple(camera.DIMENSIONS))
def test_original_ram_source_reads_exact_catalog_then_import_publishes_header(controlled_library, resolution):
    m = session(controlled_library, resolution)
    s = m.jpeg_library.sessions[CINFO]
    s.update(source=None, phase='created', resolution=None)
    m.w32(CINFO+20, 200)
    m.jpeg_library.calls = 1
    m.jpeg_library.bytes_read = 0
    m.jpeg_library.history.pop()
    payload = camera.BLACK_JPEGS[resolution]
    user, data, buffer = 0x55100, 0x55200, BLOCK+0x400
    m.write(data, payload)
    m.write(user, bytes(24))
    m.w32(user+12, data)
    m.w32(user+16, len(payload))
    m.w32(SOURCE+28, user)
    m.w32(SOURCE+32, buffer)
    assert call(m, 'header', CINFO, 1) == 1
    assert m.read(buffer, len(payload)) == payload
    assert m.u32(user+12) == data+len(payload) and m.u32(user+16) == 0
    assert (m.u32(SOURCE), m.u32(SOURCE+4)) == (buffer+len(payload), 0)
    assert (m.u32(CINFO+28), m.u32(CINFO+32), m.u32(CINFO+36)) == (*camera.DIMENSIONS[resolution], 3)
    assert m.jpeg_library.bytes_read == len(payload)
    assert m.rom_library.calls > 0  # Original fill_input_buffer executes its memcpy bridge.
    m.jpeg_library.validate_state()


def test_original_source_rejects_unsupported_progressive_frame(controlled_library):
    m = session(controlled_library)
    s = m.jpeg_library.sessions[CINFO]
    s.update(source=None, phase='created', resolution=None)
    m.w32(CINFO+20, 200)
    m.jpeg_library.calls, m.jpeg_library.bytes_read = 1, 0
    m.jpeg_library.history.pop()
    payload = bytearray(camera.BLACK_JPEGS[3])
    frame = payload.index(b'\xff\xc0')
    payload[frame+1] = 0xC2
    user, data, buffer = 0x55100, 0x55200, BLOCK+0x400
    m.write(data, payload); m.write(user, bytes(24))
    m.w32(user+12, data); m.w32(user+16, len(payload))
    m.w32(SOURCE+28, user); m.w32(SOURCE+32, buffer)
    enter(m, 'header', CINFO, 1)
    with pytest.raises(Trap, match='outside bounded baseline support'):
        until(m, RETURN, budget=30, quantum=100)
    assert s['phase'] == 'created' and s['resolution'] is None
    assert m.jpeg_library.calls == 1 and m.jpeg_library.bytes_read == 0
    assert m.jpeg_library.active['stage'] == 'source_fill'


@pytest.mark.parametrize('size', (4096, 8100, 8155, 8156, 8157, 12200))
def test_native_multipage_heap_tail_reconstructs_real_extent_and_footer(controlled_library, size):
    m = controlled_library
    lease(m, BLOCK, size, 2)
    assert int.from_bytes(m.read(BLOCK-18, 2), 'little') == size & 0xFFF
    assert m.jpeg_library._heap(BLOCK, size) == size
    if (size+36) & 0xFFF in (0, 0xFFF):
        # The native allocator deliberately has no footer in the last zero or
        # one spare byte of an exact page extent.
        m.write(BLOCK+size+(size & 1), b'\xA5\xA5')
        assert m.jpeg_library._heap(BLOCK, size) == size
    else:
        m.write(BLOCK+size+(size & 1), b'\xA5\xA5')
        with pytest.raises(Trap, match='allocation trailer'):
            m.jpeg_library._heap(BLOCK, size)


@pytest.mark.parametrize('change', ('page-count', 'requested-capacity', 'tail-bits'))
def test_malformed_native_multipage_allocation_rejects(controlled_library, change):
    m = controlled_library
    lease(m, BLOCK, 12200, 2)
    if change == 'page-count':
        m.write((BLOCK-20 & ~0xFFF)+2, b'\0')
    elif change == 'tail-bits':
        m.write(BLOCK-18, pack('<H', 0x1FA8))
    with pytest.raises(Trap):
        m.jpeg_library._heap(BLOCK, 12201 if change == 'requested-capacity' else 12)


@pytest.mark.parametrize('alias', ('object', 'rows', 'pixels'))
def test_native_outputs_cannot_alias_borrowed_continuation_frame(controlled_library, alias):
    m = session(controlled_library)
    assert call(m, 'start', CINFO) == 1
    m.w32(ROWS, ROW)
    site = enter(m, 'scanlines', CINFO, ROWS, 1)
    m.cpu.branch(site)
    m.cpu.set_reg(12, abi.APIS[site][0])
    m.cpu.set_reg(13, ({'object': CINFO, 'rows': ROWS, 'pixels': ROW}[alias]+16) & ~7)
    before = architecture(m), m.read(CINFO, 460), m.read(ROW, 384), deepcopy(m.jpeg_library.sessions)
    with pytest.raises(Trap, match='borrowed continuation frame'):
        m.jpeg_library.prepare(site, 4)
    assert (architecture(m), m.read(CINFO, 460), m.read(ROW, 384), m.jpeg_library.sessions) == before


@pytest.mark.parametrize('change', ('version', 'size', 'target', 'code', 'dead_heap', 'bad_scale',
                                   'unknown_rows', 'scanline', 'global-state', 'session-cap'))
def test_import_rejects_incompatible_requests_before_guest_mutation(controlled_library, change):
    m = session(controlled_library)
    op, args = 'start', (CINFO,)
    if change in ('version', 'size'):
        del m.jpeg_library.sessions[CINFO]
        op, args = 'create', (CINFO, 61 if change == 'version' else 62,
                              459 if change == 'size' else 460)
    elif change == 'bad_scale':
        m.w32(CINFO+48, 3)
    elif change == 'global-state':
        m.w32(CINFO+20, 205)
    elif change == 'session-cap':
        del m.jpeg_library.sessions[CINFO]
        m.jpeg_library.sessions.update({n: {} for n in range(4)})
        op, args = 'create', (CINFO, 62, 460)
    elif change in ('unknown_rows', 'scanline'):
        call(m, 'start', CINFO)
        m.w32(ROWS, ROW)
        op, args = 'scanlines', (CINFO, ROWS, 1)
        if change == 'unknown_rows':
            m.w32(ROWS, 0x57000)
        elif change == 'scanline':
            m.w32(CINFO+136, 1)
    site = enter(m, op, *args)
    m.cpu.branch(site)
    m.cpu.set_reg(12, abi.APIS[site][0])
    if change == 'target':
        m.cpu.set_reg(12, abi.APIS[site][0]+4)
    elif change == 'code':
        m.memory.write_code(site, bytes(4))
    elif change == 'dead_heap':
        m.write(CINFO-0x14, b'\xBB\x3C')
    before = (architecture(m), deepcopy({k: v for k, v in vars(m.jpeg_library).items() if k != 'machine'}),
              m.read(CINFO-0x14, 0x300), m.read(ROW, 384))
    with pytest.raises(Trap):
        m.jpeg_library.prepare(site, 4)
    after = (architecture(m), {k: v for k, v in vars(m.jpeg_library).items() if k != 'machine'},
             m.read(CINFO-0x14, 0x300), m.read(ROW, 384))
    assert before == after
