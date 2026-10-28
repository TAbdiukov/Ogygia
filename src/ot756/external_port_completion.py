"""Native post-A8 CONTROL bit13 configuration; hardware identity unknown.

This shares ExternalPort's stored halfword. It supplies no ready input,
transfer result, command reply, interrupt, callback or native return.
"""
CONTROL,FIELD=0x0600E800,0x0600E810
READ,WRITE,LR=0x03B27D2E,0x03B27D3A,0x03B27E25
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
TCB=0x1F7C
CODE=((0x03B27D1E,0x5A),(0x03B27DBE,0x6A),(0x03B27ED8,0x3C),
      (0x03B8490C,0x10),(0x03B3D6A0,0x44))


def owns_site(machine,address):
    return type(address) is int and address==CONTROL and machine.context()['pc'] in (READ,WRITE)


def _source(machine,pc,*,write=False):
    from phoneemu.errors import Trap
    from .board import Board
    from .external_port import ExternalPort
    from .channel_config import ChannelConfig
    from .interrupts import InterruptController
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    m=machine;b=m.board;c=m.cpu;port=b.external_port;channel=b.channel_config;library=m.rom_library
    def fail(reason):raise Trap(f'OT756 native external CONTROL configuration: {reason}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(port) is not ExternalPort or port.machine is not m
            or type(channel) is not ChannelConfig or channel.machine is not m
            or type(library) is not RomLibrary or library.machine is not m
            or type(b.interrupts) is not InterruptController):
        fail('typed shared register/Board/library owners')
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(CONTROL,CONTROL+2)):
        fail('no foreign transaction; exact original Board STRH lease only')
    try:port.validate_state();channel.validate_state()
    except ValueError as error:fail(f'invalid shared stored configuration: {error}')
    if (port.stage not in ('unavailable','available') or port.probe_count<=0
            or port.stage=='available' and (not m.profile.virtual_external_port or m.u32(0x3C330)!=0x03B24CE7)
            or port.configuration not in ({FIELD:0x2000,CONTROL:0x80},{FIELD:0x2000,CONTROL:0x2080})
            or channel.step not in (0,9) or channel.owner is not None or channel.pending is not None):
        fail('completed inactive startup/BC88 register owners')
    sp=c.reg(13)
    if (m.remapped is not True or m.pending is not None or c.cpsr&0x3F!=0x33
            or (c.reg(15),c.reg(14),c.reg(10),c.reg(2))!=(pc,LR,STACK,CONTROL)
            or type(sp) is not int or sp&3
            or (c.reg(4),c.reg(5),c.reg(6),c.reg(7))!=(0x1928,0x1928,0x031639A8,0x031639C8)
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=0):
        fail('original ordinary task1007 ThumbSVC RMW context')
    library._image()
    for address,size in CODE:library._original(address,size)
    for address,size,label in ((0x660,12,'TCB geometry'),(0x2D30,8,'current task'),
                               (STACK,SIZE,'declared task1007 stack')):
        library._ram(address,size,'external CONTROL '+label)
    tcb=m.u32(0x2D30)
    if ((m.u32(0x660),m.u32(0x664),m.u32(0x668))!=(0x1A3C,50,0x40)
            or tcb!=TCB or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40
            or m.read(0x2D35,1)!=b'\0'):
        fail('initialized native task pool/current ordinary task')
    library._ram(tcb,0x40,'external CONTROL current TCB')
    if (m.u32(tcb+0x18)!=STACK or m.u32(tcb+0x1C)!=SIZE or m.u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or not STACK+4<=sp<sp+0x18<=STACK+SIZE
            or not any(r.base<=STACK and STACK+SIZE<=r.base+r.size
                       and 'r' in r.permissions and 'w' in r.permissions for r in m.memory.descriptors)
            or m.u32(sp+0x14)!=LR):
        fail('declared profile and initialized original B27E20 BL return')
    if write:
        if c.reg(1)!=0x2000:fail('original native bit13 mask operand')
    elif c.reg(1)!=0x1928:
        fail('original special1928 branch argument')
    return port


def read(machine,address,width):
    from phoneemu.errors import Trap
    if type(address) is not int or type(width) is not int or (address,width)!=(CONTROL,2):
        raise Trap('OT756 external CONTROL requires its original halfword read')
    return _source(machine,READ).configuration[CONTROL]


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if (type(address) is not int or type(width) is not int or (address,width)!=(CONTROL,2)
            or type(value) is not int or not 0<=value<=0xFFFF):
        raise Trap('OT756 external CONTROL requires its original halfword store')
    port=_source(machine,WRITE,write=True)
    expected=(port.configuration[CONTROL]&0xDFFF)+0x2000
    if value!=expected or machine.cpu.reg(0)!=value:
        raise Trap('OT756 external CONTROL store differs from native bit13 RMW')
    port.configuration[CONTROL]=value
