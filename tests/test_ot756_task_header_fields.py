"""Controlled task1007 caller; task/pool/clock prerequisites are synthetic."""
from copy import deepcopy
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from ot756 import task_header_fields as fields
from phoneemu.errors import Trap
from phoneemu.savestates import export_context,save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,arm,advance,PERIOD
from test_ot756_flash_execute import until

PACKET=0x033C1300


def progress(m,ticks):
    advance(m,ticks)
    m.board.source1_sample.observe_epoch();m.board.deadline_timer.observe_epoch()
    m.board.queued_timer.observe_epoch();m.board.source0_timer.observe_epoch()


def query(m,frame=406):
    seed(m);arm(m);progress(m,frame*PERIOD);m.board.interrupts.mask|=2
    tcb=0x1F7C;m.w32(0x2D30,tcb);m.w32(tcb+0x18,fields.STACK);m.w32(tcb+0x1C,fields.SIZE)
    m.write(fields.STACK,b'\xA5'*fields.SIZE);m.w32(fields.STACK,fields.ENTRY)
    for offset,value in ((0x44,0x03B7E92D),(0xF4,0x03B80EF3)):
        m.w32(fields.SP+offset,value)
    m.write(PACKET,b'\xCC'*0x12)
    for r,v in ((0,PACKET),(1,fields.SP+0x4C),(2,1),(4,PACKET),
                (5,fields.SP+0x4C),(6,0),(7,1),(10,fields.STACK),
                (13,fields.SP+0x30),(14,0x1C24B)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x1BF6D);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


@pytest.mark.parametrize('frame,archive',((406,False),(0x297000-1,True)))
def test_original_header_caller_four_reads_stores_release_and_archive(controlled_library,tmp_path,frame,archive):
    m=query(controlled_library,frame)
    if archive:
        until(m,0x15662,quantum=1000);old=m
        before=export_context(old.cpu.save(),old.cpu),old.read(PACKET,0x12),deepcopy(old.board.interrupts.snapshot())
        path=tmp_path/'CONTROLLED-header-query.state';save_state(old,path);m=load_state(old,path)
        assert m is not old and export_context(m.cpu.save(),m.cpu)==before[0]
    until(m,0x1BF88,quantum=1000)
    f=frame%0x297000;t1=f//1326
    assert m.read(PACKET+9,4)==bytes((t1&255,(t1>>8)&7,f%26,f%51))
    assert m.read(PACKET,9)==b'\xCC'*9 and m.read(PACKET+13,5)==b'\xCC'*5
    assert m.cpu.reg(13)==fields.SP+0x10 and m.board.interrupts.depth==0
    if archive:assert (export_context(old.cpu.save(),old.cpu),old.read(PACKET,0x12),old.board.interrupts.snapshot())==before


def test_original_h38_retry_uses_new_epoch_without_endpoint_clock_effect(controlled_library):
    m=query(controlled_library,406);until(m,0x15662,quantum=1000)
    old=m.cpu.reg(1);progress(m,PERIOD)
    until(m,0x1BF88,quantum=1000)
    assert old!=((407%13)|(((407//13)&1)<<4)|(((407//13)&7)<<8))
    assert m.read(PACKET+9,4)==bytes((0,0,407%26,407%51))


@pytest.mark.parametrize('changed',('width','return','task','irq','lease'))
def test_header_query_preserves_passive_input_across_ordinary_contexts(controlled_library,changed):
    m=query(controlled_library);until(m,0x1565C,quantum=1000);width=2
    if changed=='width':width=4
    elif changed=='return':m.w32(fields.SP+0x2C,0x1C24D)
    elif changed=='task':m.w32(0x1F7C+0x1C,fields.SIZE+4)
    elif changed=='irq':m.write(0x2D35,b'\1')
    else:m.device_transaction=(m.board,fields.H38,fields.H38+2)
    before=export_context(m.cpu.save(),m.cpu),m.read(PACKET,0x12),m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks
    if changed in ('width','lease'):
        with pytest.raises(Trap):fields.read(m,fields.H38,width)
    else:
        assert fields.read(m,fields.H38,width)==((406%13)|(((406//13)&1)<<4)|(((406//13)&7)<<8))
    assert (export_context(m.cpu.save(),m.cpu),m.read(PACKET,0x12),m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks)==before
