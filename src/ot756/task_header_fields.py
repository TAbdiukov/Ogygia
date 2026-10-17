"""Task1007 original header-field getter on the existing virtual frame grid.

Stateless MMIO inputs only. The original four LDRHs, H38 retry, byte stores,
gate release and all native callers remain executable firmware instructions.
"""
H30,H38,H40=0x06006030,0x06006038,0x06006040
READS={0x1565C:H38,0x1565E:H30,0x15660:H40,0x15662:H38}
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
SP,LR=STACK+SIZE-0x100,0x1BF83
CODE=((0x15654,0x38),(0x1BF6C,0x50),(0x1C204,0x4C),
      (0x11724,0x20),(0x03C00960,0x10),(0x03B7E908,0x3E),
      (0x03B3D6A0,4),(0x03B8490C,0x10))


def owns_site(machine,address):
    return (type(address) is int and address in (H30,H38,H40)
            and machine.cpu.reg(15) in READS and machine.cpu.reg(14)==LR)


def read(machine,address,width):
    from .rom_library import RomLibrary
    from .frame_clock import Source1PeriodicClock
    from .source0_timer import Source0TimerIRQ
    from .queued_timer import QueuedTimerCounter
    from .deadline_timer import DeadlineTimerCounter18
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;lib=m.rom_library;b=m.board;clock=b.frame_clock
    fail=lambda why:lib._fail('task1007 native header fields '+why)
    if (type(lib) is not RomLibrary or lib.machine is not m or type(address) is not int
            or type(width) is not int or width!=2 or c.reg(15) not in READS
            or address!=READS[c.reg(15)] or c.reg(14)!=LR or c.reg(13)!=SP
            or c.cpsr&0x3F!=0x33 or c.reg(10)!=STACK
            or c.reg(5)!=H40 or c.reg(6)!=0x06006020
            or m.device_transaction is not None or m.remapped is not True or b.machine is not m
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=1):
        fail('exact original gated ThumbSVC halfword query')
    lib._image()
    for a,n in CODE:lib._original(a,n)
    if (type(clock) is not Source1PeriodicClock or clock.machine is not m
            or m.profile.virtual_periodic_clock is not True or clock.arm is None
            or clock.handler is not None or clock.phase not in ('armed','due')):
        fail('owned existing frame grid outside IRQ service required')
    q=b.queued_timer;s=b.source0_timer;d=b.deadline_timer
    if (type(q) is not QueuedTimerCounter or q.machine is not m
            or type(s) is not Source0TimerIRQ or s.machine is not m
            or type(d) is not DeadlineTimerCounter18 or d.machine is not m
            or q.pending is not None or d.pending is not None or s.handler is not None
            or s.phase not in ('idle','due') or b.frame_snapshot.pending is not None):
        fail('separate counter/IRQ leases must remain independent')
    try:clock.validate_state();q.validate_state();d.validate_state();s.validate_state()
    except ValueError as error:fail(str(error))
    lib._ram(0x660,12,'task pool');lib._ram(0x2D30,8,'current task and IRQ flags')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,0x32,0x40)
            or m.read(0x2D35,1)!=b'\0' or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40):
        fail('initialized native current TCB')
    lib._ram(tcb,0x40,'current TCB');lib._ram(STACK,SIZE,'task1007 stack')
    packet=c.reg(7);output=c.reg(0)
    lib._ram(packet,0x12,'native header destination');lib._ram(output,4,'four native output bytes')
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or output!=packet+9 or packet&3
            or not any(r.base<=packet and packet+0x12<=r.base+r.size
                       and 'r' in r.permissions and 'w' in r.permissions for r in m.memory.descriptors)
            or STACK<packet+0x12 and packet<STACK+SIZE
            or any(packet<a+n and a<packet+0x12 for a,_,n in COPY_RANGES)
            or any(u32(SP+o)!=v for o,v in ((0,packet+8),(4,1),(8,SP+0x4C),(0xC,LR),
                (0x10,packet),(0x14,SP+0x4C),(0x2C,0x1C24B),
                (0x44,0x03B7E92D),(0xF4,0x03B80EF3)))):
        fail('native task1007 profile and sparse initialized header caller chain')
    # The native loop compares the two H38 reads. Resample the existing clock
    # at each access rather than latching or advancing any model-owned time.
    frame=clock.frames%0x297000
    words={H30:frame//1326,H38:(frame%13)|(((frame//13)&1)<<4)|(((frame//13)&7)<<8),H40:frame%51}
    return words[address]
