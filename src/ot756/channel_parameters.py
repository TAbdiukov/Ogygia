"""Stored CC/C8 parameters through the original task1007 BD40 caller.

Physical channel identity/reset values are unknown. Scoped missing backing is
virtual zero; original instructions replace CC and configure C8. No readiness,
sample, transfer, callback, clock advance or interrupt is supplied here.
"""
BASE,CC,C8=0x060068C0,0x060068CC,0x060068C8
REGISTERS=frozenset((CC,C8))
READ_CC,WRITE_CC,READ_C8,WRITE_C8=0x03B2BD44,0x03B2BD54,0x03B2BD5A,0x03B2BD6C
SITES=frozenset((READ_CC,WRITE_CC,READ_C8,WRITE_C8))
STACK,SIZE,ENTRY,TCB,LR=0x0314BC28,0x640,0x03B3D6A1,0x1F7C,0x03B27E1D
CODE=((0x03B2BD40,0x32),(0x03B2BFC8,0x18),(0x03B27DBE,0x6A),
      (0x03B27E28,0x112),(0x03B8490C,0x10),(0x03B3D6A0,0x44))


def validate_configuration(machine):
    config=machine.board.configuration
    present=set(config)&REGISTERS
    if (present not in (set(),{CC},{CC,C8})
            or any(type(config[a]) is not int or config[a]!=(0 if a==CC else 0x6000) for a in present)):
        raise ValueError('Invalid OT756 stored CC/C8 native parameter prefix')


def owns_site(machine,address):
    return type(address) is int and address in REGISTERS and machine.context()['pc'] in SITES


def _source(m,pc,*,write=False):
    from phoneemu.errors import Trap
    from .board import Board
    from .channel_config import ChannelConfig
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    b=m.board;c=m.cpu;lib=m.rom_library;channel=b.channel_config;s=c.reg(13)
    def fail(reason):raise Trap(f'OT756 native CC/C8 parameters: {reason}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(channel) is not ChannelConfig or channel.machine is not m
            or type(lib) is not RomLibrary or lib.machine is not m or m.pending is not None):
        fail('typed component ownership and no unfinished assist')
    address=CC if pc in (READ_CC,WRITE_CC) else C8
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or (lease[1],lease[2])!=(address,address+2)):
        fail('no foreign transaction; exact original Board STRH lease only')
    try:
        channel.validate_state();validate_configuration(m)
    except ValueError as error:fail(str(error))
    if (channel.step!=9 or channel.pending is not None or channel.owner is not None
            or m.remapped is not True or c.cpsr&0x3F!=0x33
            or (c.reg(15),c.reg(14),c.reg(10),c.reg(5))!=(pc,LR,STACK,BASE)
            or s%4 or not STACK+4<=s or s+0x28>STACK+SIZE-12
            or b.interrupts.depth!=0 or not b.requested_clock_mask&0x200):
        fail('retired initialization and exact native task/caller/base/clock/gate')
    lib._image()
    for a,n in CODE:lib._original(a,n)
    for a,n in ((0x660,12),(0x2D30,8),(TCB,0x40),(STACK,SIZE)):
        lib._ram(a,n,'native CC/C8 task ownership')
    u=m.u32
    if ((u(0x660),u(0x664),u(0x668))!=(0x1A3C,50,0x40)
            or u(0x2D30)!=TCB or m.read(0x2D35,1)!=b'\0'
            or (u(TCB+0x18),u(TCB+0x1C),u(STACK))!=(STACK,SIZE,ENTRY)
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or (u(s),u(s+12),u(s+0x24),u(STACK+SIZE-12))!=(4,LR,0x03B27F39,0x03B80EF3)):
        fail('initialized sparse caller frame and declared task profile')
    if pc in (READ_C8,WRITE_C8) and CC not in b.configuration:
        fail('C8 configuration follows original CC store')
    if pc==READ_CC:
        expected={0:1,1:1,2:0,3:0}
    elif pc in (WRITE_CC,READ_C8):
        expected={0:1,1:1,2:0,3:0,4:0,6:0}
    else:
        expected={0:0x6000,1:0x2000,2:b.configuration.get(C8,0)&0xDFFF,3:0xDFFF,4:0,6:0}
    if any(c.reg(r)!=value for r,value in expected.items()):fail('original parameter/mask/source operands')
    return b.configuration


def read(machine,address,width):
    from phoneemu.errors import Trap
    if type(address) is not int or type(width) is not int or width!=2 or address not in REGISTERS:
        raise Trap('OT756 native CC/C8 parameters require original halfword reads')
    return _source(machine,READ_CC if address==CC else READ_C8).get(address,0)


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if (type(address) is not int or type(width) is not int or width!=2 or address not in REGISTERS
            or type(value) is not int or value!=(0 if address==CC else 0x6000)):
        raise Trap('OT756 native CC/C8 parameters require original parameter stores')
    config=_source(machine,WRITE_CC if address==CC else WRITE_C8,write=True)
    config[address]=value
