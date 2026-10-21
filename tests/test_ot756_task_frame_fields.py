"""Controlled original fullframe getter; synthetic task/clock prerequisites."""
from copy import deepcopy
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from ot756 import task_frame_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,arm,advance,PERIOD
from test_ot756_flash_execute import until


def progress(m,ticks):
    advance(m,ticks)
    m.board.source1_sample.observe_epoch();m.board.queued_timer.observe_epoch();m.board.source0_timer.observe_epoch()


def query(m,frame=1327):
    seed(m);arm(m)
    progress(m,frame*PERIOD)
    m.board.interrupts.mask|=2  # Isolated pending source1, no native in-service claim.
    tcb=0x1AFC;m.w32(0x2D30,tcb);m.w32(tcb+0x18,fields.STACK);m.w32(tcb+0x1C,fields.SIZE)
    m.write(fields.STACK,b'\xA5'*fields.SIZE);m.w32(fields.STACK,fields.ENTRY)
    m.w32(fields.SP+0x3C,0x03CC6EB5);m.w32(fields.SP+0x44,0x03B80EF3)
    m.write(0x03167EA4,b'\0\0')  # Consumed once by original cached/hardware branch.
    for r,v in ((0,0x3296D19),(10,fields.STACK),(13,fields.SP+0x28),(14,0x03CB1B27)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x1D2F9);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


@pytest.mark.parametrize('frame,archive',((1327,False),(0x297000-1,True)))
def test_original_four_reads_native_inverse_and_partial_archive(controlled_library,tmp_path,frame,archive):
    m=query(controlled_library,frame)
    if archive:
        until(m,0x1553A,quantum=1000);old=m
        before=export_context(old.cpu.save(),old.cpu),deepcopy(old.board.interrupts.snapshot())
        path=tmp_path/'CONTROLLED-frame-query.state';save_state(old,path);m=load_state(old,path)
        assert m is not old and export_context(m.cpu.save(),m.cpu)==before[0]
    until(m,0x155AC,quantum=1000)
    output=fields.SP+0x10;f=frame%0x297000
    assert m.u32(output)==f
    assert m.read(output+4,2)==bytes((f%51,f%26))
    assert int.from_bytes(m.read(output+6,2),'little')==f//1326
    assert m.read(output+8,2)==bytes((f%104,f%102))
    assert m.cpu.reg(13)==fields.SP and m.board.source0_timer.phase=='idle'
    assert m.board.queued_timer.active is m.board.queued_timer.due is None
    if archive:assert (export_context(old.cpu.save(),old.cpu),old.board.interrupts.snapshot())==before


def test_original_h38_retry_resamples_after_one_existing_epoch(controlled_library):
    m=query(controlled_library,1327);until(m,0x1553E,quantum=1000)
    prior=m.cpu.reg(1);progress(m,PERIOD)
    assert m.board.frame_clock.frames==1328
    until(m,0x155AC,quantum=1000)
    assert m.u32(fields.SP+0x10)==1328 and m.cpu.reg(15)==0x155AC
    assert prior!=((1328%13)|(((1328//13)&1)<<4)|(((1328//13)&7)<<8))


@pytest.mark.parametrize('changed',('width','frame','task','irq'))
def test_query_preserves_passive_input_across_ordinary_frame_and_task_changes(controlled_library,changed):
    m=query(controlled_library);until(m,0x15538,quantum=1000)
    width=2
    if changed=='width':width=4
    elif changed=='frame':m.w32(fields.SP+0x24,0x03CB1B29)
    elif changed=='task':m.w32(0x1AFC+0x1C,fields.SIZE+4)
    else:m.write(0x2D35,b'\x01')
    before=export_context(m.cpu.save(),m.cpu),m.read(fields.STACK,fields.SIZE),m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks
    if changed=='width':
        with pytest.raises(Trap):fields.read(m,fields.H38,width)
    else:
        assert fields.read(m,fields.H38,width)==((1327%13)|(((1327//13)&1)<<4)|(((1327//13)&7)<<8))
    assert (export_context(m.cpu.save(),m.cpu),m.read(fields.STACK,fields.SIZE),m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks)==before
