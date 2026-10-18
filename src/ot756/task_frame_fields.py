"""Owned task2001 original full-frame-counter getter input.

The finite producer and callback-drain callers use the same existing frame
grid. Original H38 retry and all
RAM stores/formatting execute; no packet, IRQ, clock or guest write is supplied.
"""
POLICY='ot756-task2001-native-frame-fields-from-existing-clock-v1'
H30,H38,H40=0x06006030,0x06006038,0x06006040
READS={0x15538:H38,0x1553A:H30,0x1553C:H40,0x1553E:H38}
STACK,SIZE,ENTRY=0x0314FA78,0x3E8,0x03CC6E75
SP,LR=STACK+SIZE-0x50,0x1D303
CALLBACK_SP=STACK+SIZE-0x68
ORIGINS={SP:((0xC,LR),(0x24,0x03CB1B27),(0x3C,0x03CC6EB5),(0x44,0x03B80EF3)),
         CALLBACK_SP:((0xC,LR),(0x24,0x1C521),(0x4C,0x03CCC8B1),
                   (0x54,0x03CC6EB9),(0x5C,0x03B80EF3))}
CALLBACK_CODE=((0x1C3BC,0x31C),(0x03CCC89C,0x20),(0x03CCAB4C,0x10))
CODE=((0x15528,0x98),(0x1D2F8,0x50),(0x03CCAA8C,0x10),
      (0x03CB1B00,0x2C),(0x03CC6E74,0x48),(0x03B849DC,0x10),(0x03B83CB4,4))


def owns_site(machine,address):
    return (type(address) is int and address in (H30,H38,H40)
            and machine.cpu.reg(15) in READS and machine.cpu.reg(14)==LR)


def read(machine,address,width):
    from .rom_library import RomLibrary
    from .frame_clock import Source1PeriodicClock
    from .source0_timer import Source0TimerIRQ
    from .queued_timer import QueuedTimerCounter
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;lib=m.rom_library;clock=m.board.frame_clock;sp=c.reg(13)
    fail=lambda why:lib._fail('task2001 native frame fields '+why)
    if (type(lib) is not RomLibrary or lib.machine is not m or type(address) is not int
            or type(width) is not int or width!=2 or c.reg(15) not in READS
            or address!=READS[c.reg(15)] or c.reg(14)!=LR or sp not in ORIGINS
            or c.cpsr&0x3F!=0x33 or c.reg(0)!=sp+0x10 or c.reg(10)!=STACK
            or c.reg(5)!=H40 or c.reg(6)!=0x06006020
            or m.device_transaction is not None or m.remapped is not True or m.board.machine is not m
            or m.board.interrupts.depth!=0):fail('exact original ThumbSVC halfword query/frame/base registers')
    lib._image()
    for a,n in CODE+(CALLBACK_CODE if sp==CALLBACK_SP else ()):lib._original(a,n)
    if (type(clock) is not Source1PeriodicClock or clock.machine is not m
            or m.profile.virtual_periodic_clock is not True or clock.arm is None or clock.handler is not None):
        fail('owned existing frame grid required')
    q=m.board.queued_timer;s=m.board.source0_timer
    if (type(q) is not QueuedTimerCounter or q.machine is not m
            or type(s) is not Source0TimerIRQ or s.machine is not m
            or sp!=CALLBACK_SP and q.active is not None
            or q.due is not None or q.pending is not None
            or s.phase!='idle' or s.handler is not None or s.event is not None):
        fail('separate counter/IRQ lease scope required')
    try:clock.validate_state();q.validate_state();s.validate_state()
    except ValueError as error:fail(str(error))
    lib._ram(0x660,12,'task pool');lib._ram(0x2D30,8,'current task and IRQ flags');u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,0x32,0x40)
            or m.read(0x2D35,1)!=b'\0' or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40):fail('initialized native current TCB')
    lib._ram(tcb,0x40,'current TCB');lib._ram(STACK,SIZE,'task2001 stack')
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or any(u32(sp+o)!=v for o,v in ORIGINS[sp])):
        fail('native task2001 profile/entry/sparse live getter callers')
    # Do not reopen FLAG3167EA4: native branch already selected this hardware
    # route and a legitimate IRQ may change the cache mode between fields.
    frame=clock.frames%0x297000
    words={H30:frame//1326,H38:(frame%13)|(((frame//13)&1)<<4)|(((frame//13)&7)<<8),H40:frame%51}
    return words[address]
