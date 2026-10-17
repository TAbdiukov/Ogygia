"""Native task1008 configuration0810 RMW, virtual cold0 only.

Stateless module: no Board field/class, new state graph node or old-checkpoint
schema change. Original mask/set/store runs; no physical/SIM status is claimed.
"""
POLICY='ot756-task1008-native0810-cold0-set-bit0-v1'
ADDRESS,BASE=0x06000810,0x06000800
READ,WRITE,LR=0x03B46586,0x03B46590,0x03B47753
STACK,SIZE,ENTRY=0x0314C524,0x3E8,0x03B476DD
SP=STACK+SIZE-0x58
FRAME_WORDS={4:LR,0x4C:0x03B80EF3}
CODE=((0x03B46582,0x66),(0x03B476DC,0xC4),(0x03B8492C,0x10),
      (0x03B80ED8,0x20))


def owns_site(machine,address):
    return (type(address) is int and address==ADDRESS
            and machine.cpu.reg(15) in (READ,WRITE))


def _source(machine,pc,*,write=False):
    from phoneemu.errors import Trap
    from .board import Board
    from .rom_library import RomLibrary
    from .interrupts import InterruptController
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library;irq=b.interrupts
    def fail(reason):raise Trap(f'OT756 native task1008 configuration0810 {reason}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(lib) is not RomLibrary
            or lib.machine is not m or type(b.configuration) is not dict):
        fail('typed Board/library/configuration owner')
    value=b.configuration.get(ADDRESS,0)
    if type(value) is not int or value not in (0,1):fail('typed cold0/native1 backing')
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(ADDRESS,ADDRESS+2)):
        fail('no foreign transaction; exact original Board STRH lease only')
    if (m.remapped is not True or type(irq) is not InterruptController
            or type(irq.depth) is not int or irq.depth!=0 or c.cpsr&0x3F!=0x33
            or (c.reg(15),c.reg(14),c.reg(13),c.reg(10),c.reg(0))!=(pc,LR,SP,STACK,BASE)):
        fail('exact native task1008 ThumbSVC RMW caller/frame/gate')
    lib._image()
    lib._ram(0x660,12,'native0810 TCB geometry');lib._ram(0x2D30,8,'native0810 current task')
    for address,size in CODE:lib._original(address,size)
    lib._ram(STACK,SIZE,'native0810 declared task stack')
    lib._ram(SP,0x50,'native0810 sparse caller extent')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40
            or m.read(0x2D35,1)!=b'\0'):
        fail('initialized current TCB outside native IRQ')
    lib._ram(tcb,0x40,'native0810 current TCB')
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or any(u32(SP+o)!=v for o,v in FRAME_WORDS.items())):
        fail('exact task1008 profile/entry and initialized sparse ancestry')
    return value


def read(machine,address,width):
    from phoneemu.errors import Trap
    if type(address) is not int or type(width) is not int or (address,width)!=(ADDRESS,2):
        raise Trap('OT756 native0810 requires exact original halfword read')
    return _source(machine,READ)


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if (type(address) is not int or type(width) is not int or (address,width)!=(ADDRESS,2)
            or type(value) is not int or value!=1):
        raise Trap('OT756 native0810 requires original bit0-set halfword')
    _source(machine,WRITE,write=True)
    if (machine.cpu.reg(1),machine.cpu.reg(2))!=(1,0xFFFFFFFE):
        raise Trap('OT756 native0810 original mask/set register result changed')
    machine.board.configuration[ADDRESS]=1
