"""Controlled task1008 allocator/header fragments, not startup or callback proof.

Task/TCB, outer callers and the allocator's prior cursor are synthetic inputs.
Original B7E8D8/1C164 performs allocation/tag initialization; original 1BF6C
performs the four header reads, output stores, retry and gate release.
"""
# Counter reads are caller-independent. Altered caller/task/packet metadata
# below is inspected only by the direct endpoint independence checks;
# those checks do not resume damaged firmware/frame inputs.

from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import task_header_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed, arm, PERIOD
from test_ot756_task_header_fields import progress
from test_ot756_flash_execute import until


STACK, SIZE, ENTRY = 0x0314C524, 0x3E8, 0x03B476DD
SP, TCB = STACK+SIZE-0xF0, 0x1EFC
ARENA, CURSOR, REMAINING = 0x033C1300, 0x031699F0, 0x031699F2
PACKET = ARENA+0x30


def architecture(m):
    value=export_context(m.cpu.save())
    value['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return value


def protected(m):
    return (architecture(m), m.read(ARENA, 0x640), m.read(STACK, SIZE),
            m.read(CURSOR, 4), deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks, m.board.timers.epochs,
            deepcopy(m.board.queued_timer.summary()), m.device_transaction)


def query(m, frame=406):
    seed(m); arm(m); progress(m, frame*PERIOD)
    m.board.interrupts.mask |= 2
    m.w32(0x2D30, TCB); m.w32(TCB+0x18, STACK); m.w32(TCB+0x1C, SIZE)
    m.write(STACK, b'\xA5'*SIZE); m.w32(STACK, ENTRY)
    for offset, value in ((0x44, 0x03B7E92D), (0xE4, 0x03B80EF3)):
        m.w32(SP+offset, value)
    m.write(ARENA, b'\xA5'*0x640)
    m.write(CURSOR, (0x30).to_bytes(2, 'little'))
    m.write(REMAINING, (0x610).to_bytes(2, 'little'))
    # Direct native tag40 allocator, exactly the 12490 target. Its 22-byte
    # request is rounded by original 1C164, not by the host fixture.
    for register, value in ((0, 0x16), (10, STACK), (13, SP+0x30), (14, 0x1C241)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x03B7E8D9); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    until(m, 0x1C240, quantum=1000)
    assert m.cpu.reg(0) == PACKET and m.cpu.reg(13) == SP+0x30
    assert m.read(CURSOR, 4) == b'\x48\0\xF8\x05'
    assert m.read(PACKET, 2) == b'\x40\x16'
    assert m.read(PACKET+4, 4) == bytes(4)  # Native wrapper store, not a model guard.
    for register, value in ((0, PACKET), (1, SP+0x4C), (2, 1), (4, PACKET),
            (5, SP+0x4C), (6, 0), (7, 1), (10, STACK), (13, SP+0x30), (14, 0x1C24B)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x1BF6D); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return m


def expected(frame):
    f = frame % 0x297000
    return bytes(((f//1326)&255, ((f//1326)>>8)&7, f%26, f%51))


@pytest.mark.parametrize('boundary', (0x1565C, 0x1565E, 0x15664))
def test_original_task1008_header_getter_and_returned_archive(controlled_library, tmp_path, boundary):
    m = query(controlled_library)
    assert (fields.STACK, fields.SIZE, fields.SP) == (0x0314BC28, 0x640, 0x0314C168)
    before_packet = m.read(PACKET, 0x18)
    until(m, boundary, quantum=1000)
    old = m; before = protected(old)
    path = tmp_path/f'CONTROLLED-task1008-header-{boundary:x}.ppst'
    save_state(old, path); m = load_state(old, path)
    assert m is not old and protected(m) == before
    until(m, 0x1BF88, quantum=1000)
    after = m.read(PACKET, 0x18)
    assert after[9:13] == expected(406)
    assert after[:9] == before_packet[:9] and after[13:] == before_packet[13:]
    assert m.cpu.reg(13) == SP+0x10 and m.board.interrupts.depth == 0
    assert m.read(CURSOR, 4) == b'\x48\0\xF8\x05'
    assert protected(old) == before


def test_new_profile_h38_retry_resamples_existing_epoch(controlled_library):
    m = query(controlled_library); until(m, 0x15662, quantum=1000)
    first = m.cpu.reg(1); progress(m, PERIOD)
    until(m, 0x1BF88, quantum=1000)
    assert first != ((407%13)|(((407//13)&1)<<4)|(((407//13)&7)<<8))
    assert m.read(PACKET+9, 4) == expected(407)
    assert m.read(CURSOR, 4) == b'\x48\0\xF8\x05'


@pytest.mark.parametrize('changed', ('last-allocation', 'free', 'prefix', 'profile', 'return', 'width', 'lease'))
def test_counter_read_is_independent_of_old_header_owner_except_bus_blacklist(controlled_library, changed):
    m = query(controlled_library); until(m, 0x1565C, quantum=1000); width = 2
    if changed == 'last-allocation':
        # Later allocation history is unrelated to a passive clock register.
        m.write(CURSOR, (0x60).to_bytes(2, 'little'))
        m.write(REMAINING, (0x5E0).to_bytes(2, 'little'))
    elif changed == 'free': m.write(REMAINING, (0x5FC).to_bytes(2, 'little'))
    elif changed == 'prefix': m.write(PACKET, b'\xC0\x16')
    elif changed == 'profile': m.w32(TCB+0x1C, SIZE+4)
    elif changed == 'return': m.w32(SP+0xE4, 0x03B80EF5)
    elif changed == 'width': width = 4
    else: m.device_transaction = (m.board, fields.H38, fields.H38+2)
    before = protected(m)
    if changed in ('width', 'lease'):
        with pytest.raises(Trap): fields.read(m, fields.H38, width)
    else:
        assert fields.read(m, fields.H38, width) == (((406%13)|(((406//13)&1)<<4)|(((406//13)&7)<<8)))
    assert protected(m) == before


def test_new_route_does_not_read_future_packet_fields_padding_or_ring_flag(controlled_library, monkeypatch):
    m = query(controlled_library); until(m, 0x1565C, quantum=1000)
    m.write(PACKET+2, b'\xDE\xAD'); m.write(PACKET+4, b'\xA5'*4)
    m.write(PACKET+8, b'\x5A'*0x10)
    m.write(0x58D9, b'\xFF'); m.write(0x031658D9, b'\xFE')
    read = m.read; u32 = m.u32
    forbidden = ((PACKET+2, PACKET+0x18), (0x58D9, 0x58DA), (0x031658D9, 0x031658DA))
    def checked(address, size):
        assert not any(address < end and start < address+size for start, end in forbidden)
        return read(address, size)
    def checked_u32(address):
        assert not any(address < end and start < address+4 for start, end in forbidden)
        return u32(address)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', checked); patch.setattr(m, 'u32', checked_u32)
        assert fields.read(m, fields.H38, 2) == ((406%13)|(((406//13)&1)<<4)|(((406//13)&7)<<8))
    until(m, 0x1BF88, quantum=1000)
    assert m.read(PACKET+9, 4) == expected(406)
    assert m.read(PACKET+2, 6) == b'\xDE\xAD'+b'\xA5'*4
    assert m.read(PACKET+13, 0xB) == b'\x5A'*0xB


@pytest.mark.parametrize('address', (0x03B7E8E4, 0x1C168))
def test_counter_read_does_not_authorize_by_allocator_instruction_bytes(controlled_library, address):
    m = query(controlled_library); until(m, 0x1565C, quantum=1000)
    original = m.read(address, 1); m.write(address, bytes((original[0]^1,)))
    before = protected(m)
    assert fields.read(m, fields.H38, 2) == (((406%13)|(((406//13)&1)<<4)|(((406//13)&7)<<8)))
    assert protected(m) == before
