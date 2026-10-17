"""Native task1005 cold E000 configuration stores, with no status input.

The seven original STRH0 instructions initialize configuration backing only.
Original branch selection, RAM state stores, calls and scheduling stay native.
"""
BASE=0x0600E000
STORES={0x03BB9D2A:BASE,0x03BB9D2C:BASE+4,0x03BB9D2E:BASE+0xC,
        0x03BB9D30:BASE+0x1C,0x03BB9D34:BASE+0x24,
        0x03BB9D36:BASE+0x28,0x03BB9D38:BASE+0x2C}
ADDRESSES=frozenset(STORES.values())
STACK,SIZE,ENTRY=0x0314C268,0x2BC,0x03B3E2FF
SP,LR=STACK+SIZE-0x40,0x03BB9D21
STATE=0x0315F66C
CODE=((0x03BB9D18,0x36),(0x03BB9FBC,8),(0x03BB906C,0x14),(0x03BB90B8,4),
      (0x03B37796,0xA),(0x03B76EC0,0x58),(0x03B3E2FE,0x24),(0x03B8491C,0x10))


def owns_site(machine,address):
    return type(address) is int and address in ADDRESSES and machine.cpu.reg(15) in STORES


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    from .board import Board
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library
    def fail(why):raise Trap(f'OT756 native task1005 cold E000 configuration {why}; {m.context()}')
    if (type(lib) is not RomLibrary or lib.machine is not m or type(b) is not Board or b.machine is not m
            or type(address) is not int or type(width) is not int or width!=2
            or type(value) is not int or value!=0 or c.reg(15) not in STORES
            or address!=STORES[c.reg(15)] or c.cpsr&0x3F!=0x33
            or c.reg(13)!=SP or c.reg(14)!=LR or c.reg(10)!=STACK or c.reg(4)!=0
            or c.reg(0)!=(BASE if c.reg(15)<0x03BB9D32 else BASE+0x20)
            or m.remapped is not True or type(b.interrupts.depth) is not int or b.interrupts.depth!=0
            or type(b.configuration) is not dict):fail('exact native zero STRH/ordinary task context')
    lease=m.device_transaction
    if lease is not None and (type(lease) is not tuple or len(lease)!=3 or lease[0] is not b
            or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(address,address+2)):
        fail('exact Board halfword store lease required')
    lib._image()
    for start,count in CODE:lib._original(start,count)
    lib._ram(0x660,12,'task pool');lib._ram(0x2D30,8,'current task and native IRQ flag')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,0x32,0x40)
            or m.read(0x2D35,1)!=b'\0' or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40):
        fail('initialized native ordinary current TCB')
    lib._ram(tcb,0x40,'current TCB');lib._ram(STACK,SIZE,'native task1005 stack')
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or any(u32(SP+o)!=v for o,v in ((4,0x03B3779F),(0xC,0x03B76F01),
                                         (0x14,0x03B3E321),(0x34,0x03B80EF3)))):
        fail('native task1005 profile/entry and initialized sparse callers')
    # The original BB906C result already selected the cold branch. Its mutable
    # RAM clock mask is not reread here across seven stores or interrupt pauses.
    b.configuration[address]=0
