"""Controlled original callback-drain frame getter with synthetic task ancestry.

The clock and declared task use the existing controlled fixture. Original
1D2F8/15528 execute all reads, retry, inverse formatting and publication; the
outer worker/callback/task returns are initialized inputs, not a boot claim.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import task_frame_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_task_frame_fields import query, progress, PERIOD
from test_ot756_flash_execute import until

STACK, SIZE, ENTRY = 0x0314FA78, 0x3E8, 0x03CC6E75
S, OUTPUT, RETURN, MODULUS = STACK+SIZE-0x68, 0x03296D28, 0x1C520, 0x297000


def architecture(m): return export_context(m.cpu.save(), m.cpu)


def drain_query(m, frame=1327):
    query(m, frame)  # Honest existing arm/grid; declared task setup is synthetic.
    for offset, value in ((0x4C, 0x03CCC8B1), (0x54, 0x03CC6EB9), (0x5C, 0x03B80EF3)):
        m.w32(S+offset, value)
    m.write(OUTPUT, b'\xA5'*11)
    for register, value in ((0, OUTPUT), (10, STACK), (13, S+0x28), (14, 0x1C521)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x1D2F9); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return m


def expected(frame):
    f = frame % MODULUS
    return (f.to_bytes(4, 'little') + bytes((f%51, f%26)) +
            (f//1326).to_bytes(2, 'little') + bytes((f%104, f%102, f%52)))


def protected(m):
    return (architecture(m), m.read(STACK, SIZE), m.read(OUTPUT, 11),
            deepcopy(m.board.interrupts.snapshot()), m.board.timers.elapsed_ticks,
            m.board.timers.epochs, m.device_transaction)


@pytest.mark.parametrize('frame', (1327, MODULUS-1))
def test_original_callback_getter_reads_inverse_and_native_publication(controlled_library, frame):
    m = drain_query(controlled_library, frame)
    until(m, 0x15538, quantum=1000)
    assert m.u32(S+0xC) == 0x1D303 and m.u32(S+0x24) == 0x1C521
    until(m, 0x155AC, quantum=1000)
    assert m.u32(S+0x10) == frame % MODULUS
    until(m, RETURN, quantum=1000)
    assert m.read(OUTPUT, 11) == expected(frame)
    assert m.cpu.reg(13) == S+0x28 and m.cpu.reg(0) == 0
    assert m.u32(0x0329B848) == 0  # Original status store, no forced API return.
    assert m.board.source0_timer.phase == 'idle'
    assert m.board.queued_timer.active is m.board.queued_timer.due is None


@pytest.mark.parametrize('boundary', (0x1553A, 0x15540))
def test_actual_callback_getter_read_boundaries_archive_and_continue_replacement(
        controlled_library, tmp_path, boundary):
    m = drain_query(controlled_library)
    until(m, boundary, quantum=1000)
    before = protected(m)
    path = tmp_path/'CONTROLLED-callback-frame-getter.ppst'
    save_state(m, path); restored = load_state(m, path)
    assert restored is not m and protected(restored) == before
    until(restored, RETURN, quantum=1000)
    assert restored.read(OUTPUT, 11) == expected(1327)
    assert restored.cpu.reg(13) == S+0x28 and restored.cpu.reg(0) == 0
    assert protected(m) == before


def test_original_callback_h38_retry_repeats_all_fields_on_next_existing_frame(controlled_library):
    m = drain_query(controlled_library)
    until(m, 0x1553E, quantum=1000)
    prior = m.cpu.reg(1)
    progress(m, PERIOD)
    assert m.board.frame_clock.frames == 1328
    until(m, RETURN, quantum=1000)
    assert m.read(OUTPUT, 11) == expected(1328)
    assert prior != ((1328%13)|(((1328//13)&1)<<4)|(((1328//13)&7)<<8))


@pytest.mark.parametrize('changed', ('old-B5', 'producer-return', 'outer-entry', 'width', 'task', 'irq'))
def test_callback_counter_read_does_not_require_a_caller_or_task_catalog(
        controlled_library, changed):
    m = drain_query(controlled_library); until(m, 0x15538, quantum=1000)
    width = 2
    if changed == 'old-B5': m.w32(S+0x54, 0x03CC6EB5)
    elif changed == 'producer-return': m.w32(S+0x24, 0x03CB1B27)
    elif changed == 'outer-entry': m.w32(S+0x5C, 0x03B80EF1)
    elif changed == 'width': width = 4
    elif changed == 'task': m.w32(0x1AFC+0x1C, SIZE+4)
    else: m.write(0x2D35, b'\1')
    before = protected(m)
    if changed=='width':
        with pytest.raises(Trap): fields.read(m, fields.H38, width)
    else:
        assert fields.read(m,fields.H38,width)==((1327%13)|(((1327//13)&1)<<4)|(((1327//13)&7)<<8))
    assert protected(m) == before


@pytest.mark.parametrize('address', (0x1C3BC, 0x03CCC89C, 0x03CCAB4C))
def test_callback_caller_code_is_not_a_passive_register_requirement(controlled_library, address):
    m = drain_query(controlled_library); until(m, 0x15538, quantum=1000)
    m.memory.write_code(address, b'\0\0')
    before = protected(m)
    assert fields.read(m,fields.H38,2)==((1327%13)|(((1327//13)&1)<<4)|(((1327//13)&7)<<8))
    assert protected(m) == before
