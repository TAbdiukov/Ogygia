"""Declared IRQTask/dispatcher inputs; original TX wrapper and five PUSHs run.

These controlled fragments do not execute reset, task creation or shutdown.
Native sample output/clear/decode/returns are never supplied by the fixture.
"""
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import source0_sample as sample
from test_ot756_platform_services import e2_complete,sample_done
from test_ot756_mailbox_source0_generic import seed,request,native_to
from test_ot756_source0_timer import original_entry


def seed_source(m):
    m.write(0x2A24,bytes(0x70));m.w32(0x2A40,0x03B48DA5)
    e2_complete(m);m.board.configuration[0x06000800]=0x14
    m.w32(0x3C334,0x03B3768D);m.board.interrupts.mask&=~0x800
    m.w32(0x2A40,0x03B48DAD);m.w32(0x2A30,0x03B46845)
    sample_done(m)
    seed(m)
    # Declared real IRQTask constructor geometry; no task creation is claimed.
    m.write(sample.TCB,bytes(0x40));m.w32(sample.TCB+0x18,sample.STACK_BASE)
    m.w32(sample.TCB+0x1C,sample.STACK_SIZE);m.w32(sample.STACK_BASE,sample.ENTRY)
    m.w32(0x2D30,sample.TCB)
    interrupted=sample.STACK_BASE+sample.STACK_SIZE-0x80
    m.write(interrupted,bytes(0x34));m.w32(interrupted,0x33)
    m.w32(interrupted+0x30,0x16394);m.w32(0x3C3F8,interrupted)
    request(m);m.board.source0_sample.observe_epoch()
    original_entry(m);m.cpu.set_reg(10,sample.STACK_BASE)
    native_to(m,0x16DE2)
    assert m.board.source0_timer.inputs=={'power_done':False,'first30':True,
        'body_done':True,'header':3,'header_frame':None,'last30':False,'stamp':None}
    # Explicit callback selector/register prerequisites. All56 bytes below this
    # SP are poisoned until the five original PUSHs initialize them.
    m.write(sample.SP,b'\xA5'*sample.FRAME_SIZE)
    m.write(sample.MODE,b'\0\1');m.write(0x03163E0B,b'\xA5')
    for register,value in ((3,0x6655A5C7),(4,6),(5,0x03296CF4),(6,0x03296BE0),
            (7,1),(8,0x3C2FC),(10,sample.STACK_BASE),(13,sample.SP+sample.FRAME_SIZE),
            (14,0x16DC9)):
        m.cpu.set_reg(register,value)
    m.board.interrupts.depth=0;m.cpu.branch(0x1C90F);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    native_to(m,sample.START)
    assert m.board.interrupts.depth==2 and m.read(sample.MODE,2)==b'\1\0'
    assert m.read(sample.OUTPUT,4)==b'\xC7\xA5\x55\x66'
    for offset,value in sample.FRAME_WORDS.items():assert m.u32(sample.SP+offset)==value
    return m


def begin_request(m):
    cpu_to(m,sample.START+2)
    assert m.board.source0_sample.phase=='pending'
    return m


def cpu_to(m,pc):
    """Retire original CPU work without supplying a device-time epoch."""
    hook=m.uc.hook_add(UC_HOOK_CODE,lambda uc,*args:uc.emu_stop(),begin=pc,end=pc)
    try:m.cpu.run(1000)
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==pc and m.pending is None


def complete(m):
    # Original status loop waits for the machine's next existing epoch. The
    # endpoint supplies only its quiet status; firmware performs every store.
    native_to(m,0x1C912)
    assert m.board.source0_sample.phase=='idle' and m.board.source0_sample.calls==1
    assert m.board.interrupts.depth==0
    assert m.read(sample.OUTPUT,4)==b'\0\xA5\0\0'
    assert m.board.source0_timer.phase=='ack-ready'
    return m
