"""Controlled original task5000 1C1C4/header fragment, not native startup.

Task/outer-stack, prior fallback cursor and one native eligibility-table record
are explicit synthetic prerequisites. Original 1C1C4 constructs the descriptor
and calls the original selector, allocator and four-read header getter.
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


STACK, SIZE, ENTRY = 0x03150D38, 0x1770, 0x03CE1347
SP, TCB = STACK+SIZE-0xD8, 0x227C
ARENA, PACKET = 0x033C1300, 0x033C1378
CURSOR, REMAINING, ELIGIBILITY = 0x031699F0, 0x031699F2, 0x0315E2E4


def architecture(m):
    value=export_context(m.cpu.save())
    value['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return value


def protected(m):
    return (architecture(m), m.read(ARENA, 0x640), m.read(STACK, SIZE),
            m.read(CURSOR, 4), deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks, m.board.timers.epochs, m.device_transaction)


def query(m, frame=407):
    seed(m); arm(m); progress(m, frame*PERIOD); m.board.interrupts.mask |= 2
    m.w32(0x2D30, TCB); m.w32(TCB+0x18, STACK); m.w32(TCB+0x1C, SIZE)
    m.write(STACK, b'\xA5'*SIZE); m.w32(STACK, ENTRY)
    m.w32(SP+0xCC, 0x03B80EF3)
    m.write(ARENA, b'\xCC'*0x640)
    m.write(CURSOR, (0x78).to_bytes(2, 'little'))
    m.write(REMAINING, (0x5C8).to_bytes(2, 'little'))
    # Native 1BFBC uses the original configuration pointer and record0's
    # unselected bit40. This is input data, never a substituted selector return.
    assert m.u32(0x03B84B90) == ELIGIBILITY
    m.write(ELIGIBILITY, bytes(6))
    for register, value in ((0, 0), (1, 0x1234), (2, 0x56789ABC),
            (3, 0xA5A5A5A5), (7, 0x5A5A5A5A), (10, STACK),
            (13, SP+0x60), (14, 0x50001)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x1C1C5); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return m


def expected(frame):
    f=frame%0x297000
    return bytes(((f//1326)&255, ((f//1326)>>8)&7, f%26, f%51))


@pytest.mark.parametrize('boundary', (0x1565C, 0x1565E, 0x15664))
def test_original_copied_caller_allocates_task5000_header_and_archive(controlled_library, tmp_path, boundary):
    m=query(controlled_library); until(m, boundary, quantum=1000)
    assert m.read(PACKET, 2) == b'\x40\x18'
    assert m.read(CURSOR, 4) == b'\x90\0\xB0\x05'
    assert m.u32(SP+8) == m.u32(SP+0x14) == SP+0x48
    assert m.u32(SP+0x44) == 0x1C1E1
    old=m; before=protected(old); packet_before=m.read(PACKET, 0x18)
    path=tmp_path/f'CONTROLLED-task5000-header-{boundary:x}.ppst'
    save_state(old, path); m=load_state(old, path)
    assert m is not old and protected(m) == before
    until(m, 0x1BF88, quantum=1000)
    after=m.read(PACKET, 0x18)
    assert after[9:13] == expected(407)
    assert after[:9] == packet_before[:9] and after[13:] == packet_before[13:]
    assert m.cpu.reg(13) == SP+0x10 and m.board.interrupts.depth == 0
    assert m.read(CURSOR, 4) == b'\x90\0\xB0\x05'
    assert protected(old) == before


@pytest.mark.parametrize('changed', ('old-caller', 'old-length', 'later-allocation', 'entry', 'code'))
def test_counter_read_ignores_task5000_caller_entry_and_allocation_history(controlled_library, changed):
    m=query(controlled_library); until(m, 0x1565C, quantum=1000)
    if changed == 'old-caller':
        m.w32(SP+8, SP+0x4C); m.w32(SP+0x14, SP+0x4C); m.w32(SP+0x44, 0x03B7E92D)
    elif changed == 'old-length': m.write(PACKET, b'\x40\x16')
    elif changed == 'later-allocation':
        m.write(CURSOR, (0xA8).to_bytes(2, 'little')); m.write(REMAINING, (0x598).to_bytes(2, 'little'))
    elif changed == 'entry': m.w32(STACK, 0x03CF05EB)
    else:
        value=m.read(0x1C1DA, 1)[0]; m.write(0x1C1DA, bytes((value^1,)))
    before=protected(m)
    assert fields.read(m, fields.H38, 2) == (((407%13)|(((407//13)&1)<<4)|(((407//13)&7)<<8)))
    assert protected(m) == before


def test_task5000_header_does_not_read_word4_or_future_output(controlled_library, monkeypatch):
    m=query(controlled_library); until(m, 0x1565C, quantum=1000)
    m.write(PACKET+2, b'\xA5'*0x16)
    read=m.read; u32=m.u32
    def checked(address, size):
        assert not (address < PACKET+0x18 and PACKET+2 < address+size)
        return read(address, size)
    def checked_word(address):
        assert not (address < PACKET+0x18 and PACKET+2 < address+4)
        return u32(address)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', checked); patch.setattr(m, 'u32', checked_word)
        assert fields.read(m, fields.H38, 2) == ((407%13)|(((407//13)&1)<<4)|(((407//13)&7)<<8))
    until(m, 0x1BF88, quantum=1000)
    assert m.read(PACKET+9, 4) == expected(407)
    assert m.read(PACKET+2, 7) == b'\xA5'*7
    assert m.read(PACKET+13, 0xB) == b'\xA5'*0xB


def test_task5000_native_h38_retry_uses_next_existing_epoch(controlled_library):
    m=query(controlled_library); until(m, 0x15662, quantum=1000)
    first=m.cpu.reg(1); progress(m, PERIOD)
    until(m, 0x1BF88, quantum=1000)
    assert first != ((408%13)|(((408//13)&1)<<4)|(((408//13)&7)<<8))
    assert m.read(PACKET+9, 4) == expected(408)
    assert m.read(CURSOR, 4) == b'\x90\0\xB0\x05'
