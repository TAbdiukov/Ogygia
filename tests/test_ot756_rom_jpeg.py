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
ROWS, ROW = BLOCK+0x100, BLOCK+0x200
CLASS, PREVIOUS, STACK = 0x56000, 0x56100, 0x58000
RETURN = 0x03B5511C


def lease(m, pointer, size, index):
    header, page = pointer-0x14, (pointer-0x14) & ~0xFFF
    m.write(page, b'\xAA\x3B')
    m.w32(page+12, CLASS+0x40*index)
    m.write(CLASS+0x40*index, bytes(0x28))
    m.w32(CLASS+0x40*index+0x20, size+2)
    m.write(header, pack('<HH4I', 0x3CBC, size, 0, PREVIOUS+index*8, 0, 0))
    m.w32(PREVIOUS+index*8+4, header)
    m.write(pointer, bytes(size))
    m.write(pointer+size, b'\xBC\x3C')


def session(m, resolution=3):
    lease(m, CINFO, abi.STRUCT_SIZE, 0)
    lease(m, MEMORY, abi.MEMORY_SIZE, 1)
    lease(m, BLOCK, 0x1000, 2)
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
    m.write(BLOCK, pack('<III', 0, 0xFF0, 4))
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


@pytest.mark.parametrize('resolution', tuple(camera.DIMENSIONS))
@pytest.mark.parametrize('denominator', (1, 2, 4, 8))
def test_native_import_start_scanlines_finish_preserve_architecture_and_boundaries(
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
    assert call(m, 'finish', CINFO) == 1
    assert m.jpeg_library.sessions[CINFO]['phase'] == 'finished'
    assert m.board.lcd.summary() == lcd
    m.jpeg_library.validate_state()


@pytest.mark.parametrize('resolution', tuple(camera.DIMENSIONS))
def test_original_ram_source_reads_exact_catalog_then_import_publishes_header(controlled_library, resolution):
    m = session(controlled_library, resolution)
    s = m.jpeg_library.sessions[CINFO]
    s.update(source=None, phase='created', resolution=None)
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


def test_original_source_cannot_decode_an_arbitrary_or_modified_jpeg(controlled_library):
    m = session(controlled_library)
    s = m.jpeg_library.sessions[CINFO]
    s.update(source=None, phase='created', resolution=None)
    m.jpeg_library.calls, m.jpeg_library.bytes_read = 1, 0
    m.jpeg_library.history.pop()
    payload = bytearray(camera.BLACK_JPEGS[3]); payload[-3] ^= 1
    user, data, buffer = 0x55100, 0x55200, BLOCK+0x400
    m.write(data, payload); m.write(user, bytes(24))
    m.w32(user+12, data); m.w32(user+16, len(payload))
    m.w32(SOURCE+28, user); m.w32(SOURCE+32, buffer)
    enter(m, 'header', CINFO, 1)
    with pytest.raises(Trap, match='outside the exact virtual-camera black JPEG catalog'):
        until(m, RETURN, budget=30, quantum=100)
    assert s['phase'] == 'created' and s['resolution'] is None
    assert m.jpeg_library.calls == 1 and m.jpeg_library.bytes_read == 0
    assert m.jpeg_library.active['stage'] == 'source_fill'


@pytest.mark.parametrize('change', ('version', 'size', 'target', 'code', 'dead_heap', 'bad_scale',
                                   'unknown_rows', 'scanline', 'early_finish'))
def test_import_rejects_incompatible_requests_before_guest_mutation(controlled_library, change):
    m = session(controlled_library)
    op, args = 'start', (CINFO,)
    if change in ('version', 'size'):
        del m.jpeg_library.sessions[CINFO]
        op, args = 'create', (CINFO, 61 if change == 'version' else 62,
                              459 if change == 'size' else 460)
    elif change == 'bad_scale':
        m.w32(CINFO+48, 3)
    elif change in ('unknown_rows', 'scanline', 'early_finish'):
        call(m, 'start', CINFO)
        m.w32(ROWS, ROW)
        op, args = ('finish', (CINFO,)) if change == 'early_finish' else ('scanlines', (CINFO, ROWS, 1))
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
