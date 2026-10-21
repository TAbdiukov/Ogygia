"""Controlled read-only callback getter beside an accepted future queued timer.

The timer updater executes original instructions. Source1 protocol retirement
and ordinary-task installation are explicit controlled prerequisites; the clock
is never reseeded and no active/due dictionary or timer result is manufactured.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import task_frame_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_queued_timer_active import seed_active, enter_original, RETURN as QUEUED_RETURN
from test_ot756_frame_clock import retire
from test_ot756_task_frame_fields_drain import expected, S, STACK, SIZE, ENTRY, OUTPUT, RETURN
from test_ot756_flash_execute import until


def queue_state(m):
    return deepcopy({k:v for k,v in vars(m.board.queued_timer).items()
                     if k not in ('machine', 'firmware')})


def architecture(m): return export_context(m.cpu.save(), m.cpu)


def accepted_future_timer(m):
    seed_active(m, loaded=4); enter_original(m, loaded=4)
    until(m, QUEUED_RETURN, quantum=1000)
    q = m.board.queued_timer
    assert q.active['loaded'] == 4 and q.active['duration_frames'] == 5
    assert q.writes == 1 and q.pending is q.due is None
    retire(m)  # Existing component protocol helper, not an IRQ-epilogue claim.
    m.cpu.set_reg(0, 0x8000); m.cpu.branch(0x16E5D)
    m.write(0x2D35, b'\0')  # Explicit ordinary-task ownership after retirement.
    q.observe_epoch(); m.board.source0_timer.observe_epoch()
    assert m.board.frame_clock.handler is None and m.board.source0_timer.phase == 'idle'
    assert q.active['due_frame'] > m.board.frame_clock.frames
    return m


def getter(m, *, producer=False):
    # Install a distinct ordinary task after the accepted hardware program;
    # scalar timer ownership is intentionally not rebound to the current task.
    tcb = 0x1AFC
    m.w32(0x2D30, tcb); m.w32(tcb+0x18, STACK); m.w32(tcb+0x1C, SIZE)
    m.write(STACK, b'\xA5'*SIZE); m.w32(STACK, ENTRY)
    sp = fields.SP if producer else S
    outer = ((0x3C, 0x03CC6EB5), (0x44, 0x03B80EF3)) if producer else (
        (0x4C, 0x03CCC8B1), (0x54, 0x03CC6EB9), (0x5C, 0x03B80EF3))
    for offset, value in outer: m.w32(sp+offset, value)
    m.write(OUTPUT, b'\xA5'*11); m.write(0x03167EA4, b'\0\0')
    for register, value in ((0, OUTPUT), (10, STACK), (13, sp+0x28),
                            (14, 0x03CB1B27 if producer else 0x1C521)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x1D2F9); m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return m


@pytest.mark.parametrize('archive', (False, True))
def test_original_callback_clock_preserves_an_accepted_non_due_timer_and_archive(
        controlled_library, tmp_path, archive):
    m = getter(accepted_future_timer(controlled_library))
    frame = m.board.frame_clock.frames
    timer_before, irq_before = queue_state(m), deepcopy(m.board.interrupts.snapshot())
    until(m, 0x1553A, quantum=1000)
    old = m
    before = architecture(m), m.read(STACK, SIZE), queue_state(m), m.board.interrupts.snapshot()
    if archive:
        path = tmp_path/'CONTROLLED-callback-future-queued-timer.ppst'
        save_state(m, path); m = load_state(m, path)
        assert m is not old
        assert (architecture(m), m.read(STACK, SIZE), queue_state(m), m.board.interrupts.snapshot()) == before
    until(m, RETURN, quantum=1000)
    assert m.read(OUTPUT, 11) == expected(frame)
    assert m.board.frame_clock.frames == frame
    assert queue_state(m) == timer_before  # Includes immutable program, writes/reads/due/history.
    assert m.board.interrupts.snapshot() == irq_before
    assert m.board.source0_timer.phase == 'idle' and m.board.source0_timer.handler is None
    m.board.queued_timer.validate_state()
    if archive:
        assert (architecture(old), old.read(STACK, SIZE), queue_state(old), old.board.interrupts.snapshot()) == before


def test_producer_origin_also_reads_beside_the_same_accepted_active_timer(controlled_library):
    m = getter(accepted_future_timer(controlled_library), producer=True)
    until(m, 0x15538, quantum=1000)
    before = architecture(m), queue_state(m), m.read(STACK, SIZE), m.board.interrupts.snapshot()
    frame=m.board.frame_clock.frames
    assert fields.read(m,fields.H38,2)==((frame%13)|(((frame//13)&1)<<4)|(((frame//13)&7)<<8))
    assert (architecture(m), queue_state(m), m.read(STACK, SIZE), m.board.interrupts.snapshot()) == before
