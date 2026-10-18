"""Native channel-zero PIN81C idempotent setter; no physical card input.

The completed initializer stores8. Original B44B44 clears bit3, shifts the
native argument1 and stores8 again. Only this observed pair is supported;
no pin getter, selector1, other value, status or presence is supplied.
"""
POLICY='ot756-native-channel0-pin81c-idempotent8-v1'
ADDRESS,BASE=0x0600081C,0x06000800
READ,WRITE,LR=0x03B44B4A,0x03B44B66,0x03B43325
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
SP=STACK+SIZE-0xC0
RECORD=0x03164070
WORDS=((0x1C,0x03B7C835),(0x24,0x1B251),(0x3C,0x1B37B),
       (0x54,0x03B5D6B5),(0x5C,0x03B3D7E3))
CODE=((0x03B44B44,0x26),(0x03B44C10,4),(0x03B4328A,0x9A),(0x03B43604,0xC),
      (0x03B7C828,0xE),(0x03B6AD7C,6),(0x123F0,0x10),(0x1B24C,8),
      (0x1B376,8),(0x03B5D6AE,0x10),(0x03B3D7DE,8),
      (0x03B8490C,0x10),(0x03B3D6A0,4))


def owns_site(machine,address):
    return (type(address) is int and address==ADDRESS
            and machine.context()['pc'] in (READ,WRITE))


def _source(machine,address,width,*,write=False,value=None):
    from phoneemu.errors import Trap
    from .board import Board
    from .rom_library import RomLibrary
    from .aux_serial_config import AuxSerialConfig,OPERATIONS
    from .interrupts import InterruptController
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library;aux=b.aux_serial_config
    def fail(why):raise Trap(f'OT756 native PIN81C idempotent setter {why}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(lib) is not RomLibrary or lib.machine is not m
            or type(aux) is not AuxSerialConfig or aux.machine is not m
            or type(b.interrupts) is not InterruptController
            or type(address) is not int or type(width) is not int or (address,width)!=(ADDRESS,2)
            or c.cpsr&0x3F!=0x33 or m.remapped is not True or m.pending is not None
            or (c.reg(15),c.reg(14),c.reg(13),c.reg(10),c.reg(2),c.reg(5))
                !=(WRITE if write else READ,LR,SP,STACK,BASE,RECORD)
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=0
            or aux.step!=len(OPERATIONS) or aux.owner is not None):
        fail('exact ordinary1007 native channel-zero setter/frame/gate')
    if write:
        if (type(value) is not int or value!=8 or (c.reg(0),c.reg(1),c.reg(3))!=(8,8,0xFFFFFFF7)):
            fail('only original idempotent bit3 result8')
    elif (c.reg(0),c.reg(1))!=(0,1):
        fail('only native selector0/set-bit argument1')
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3 or lease[0] is not b
            or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(ADDRESS,ADDRESS+2)):
        fail('no foreign transaction; exact Board STRH lease only')
    aux._structure()
    if type(aux.configuration.get(ADDRESS)) is not int or aux.configuration[ADDRESS]!=8:
        fail('typed completed initializer PIN81C stored8 required')
    lib._image()
    for a,n in CODE:lib._original(a,n)
    lib._ram(0x660,12,'PIN81C task geometry');lib._ram(0x2D30,8,'PIN81C current task')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized current TCB outside native IRQ')
    lib._ram(tcb,0x40,'PIN81C current TCB');lib._ram(STACK,SIZE,'PIN81C declared task1007 stack')
    lib._ram(RECORD+0x10,1,'PIN81C native copied channel byte')
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or any(u32(SP+o)!=v for o,v in WORDS) or m.read(RECORD+0x10,1)!=b'\0'):
        fail('exact1007 profile/sparse callers and copied channel0')
    return 8


def read(machine,address,width):
    return _source(machine,address,width)


def write(machine,address,width,value):
    _source(machine,address,width,write=True,value=value)
