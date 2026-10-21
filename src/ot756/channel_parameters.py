"""Stored native channel parameters; physical channel identity is unknown.

The BD40 caller keeps its CC/C8 virtual-zero policy. Later original C0/C4/D0
leaf helpers read back the completed initializer snapshot until their own
stores retain a separate current value. Native masks, RAM stores and returns
execute normally. No status, sample, callback, time or IRQ is supplied here.
"""
BASE,CC,C8=0x060068C0,0x060068CC,0x060068C8
PARAMETER_REGISTERS=frozenset((CC,C8))
C0,C4,D0=BASE,BASE+4,BASE+0x10
LATE_REGISTERS=frozenset((C0,C4,D0))
REGISTERS=PARAMETER_REGISTERS|LATE_REGISTERS
# address, helper entry, original LDRH, original STRH, consumed-bit operation
LATE_HELPERS=((C0,0x03B2BC36,0x03B2BC38,0x03B2BC3E,"clear100"),
              (C4,0x03B2BC4A,0x03B2BC4C,0x03B2BC56,"low2"),
              (D0,0x03B2BC60,0x03B2BC64,0x03B2BC70,"low3"),
              (C0,0x03B2BC76,0x03B2BC78,0x03B2BC82,"low8"),
              (C0,0x03B2BDE2,0x03B2BDE4,0x03B2BDEE,"set100"))
LATE_CODE=((0x03B2BC36,0x52),(0x03B2BDE2,0x16),(0x03B2BFC8,0x10),
           (0x03B8490C,0x10),(0x03B3D6A0,0x44))
READ_CC,WRITE_CC,READ_C8,WRITE_C8=0x03B2BD44,0x03B2BD54,0x03B2BD5A,0x03B2BD6C
SITES=frozenset((READ_CC,WRITE_CC,READ_C8,WRITE_C8))
STACK,SIZE,ENTRY,TCB,LR=0x0314BC28,0x640,0x03B3D6A1,0x1F7C,0x03B27E1D
CODE=((0x03B2BD40,0x32),(0x03B2BFC8,0x18),(0x03B27DBE,0x6A),
      (0x03B27E28,0x112),(0x03B8490C,0x10),(0x03B3D6A0,0x44))


def validate_configuration(machine):
    config=machine.board.configuration
    present=set(config)&PARAMETER_REGISTERS
    if (present not in (set(),{CC},{CC,C8})
            or any(type(config[a]) is not int or config[a]!=(0 if a==CC else 0x6000) for a in present)):
        raise ValueError('Invalid OT756 stored CC/C8 native parameter prefix')
    present=set(config)&LATE_REGISTERS
    if present:
        from .channel_config import ChannelConfig
        channel=machine.board.channel_config
        if (type(channel) is not ChannelConfig or channel.machine is not machine
                or channel.step!=9 or channel.owner is not None or channel.pending is not None
                or type(channel.configuration) is not dict or D0 not in channel.configuration
                or type(channel.configuration[D0]) is not int
                or any(type(config[a]) is not int or not 0<=config[a]<=0xFFFF for a in present)
                or C0 in present and config[C0]&~0x1FF
                or C4 in present and config[C4]&~3
                or D0 in present and (config[D0]&~7)!=(channel.configuration[D0]&~7)):
            raise ValueError('Invalid OT756 retired-initializer native helper backing')


def owns_site(machine,address):
    if type(address) is not int or address not in REGISTERS:return False
    pc=machine.context()['pc']
    if address in PARAMETER_REGISTERS:return pc in SITES
    return (getattr(machine.board.channel_config,'step',None)==9
            and any(address==a and pc in (read,store) for a,_,read,store,_ in LATE_HELPERS))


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
            or b.interrupts.depth!=0 or type(b.requested_clock_mask) is not int
            or not b.requested_clock_mask&0x200):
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
        raise Trap('OT756 native channel parameters require original halfword reads')
    if address in LATE_REGISTERS:return _late_source(machine,address)
    return _source(machine,READ_CC if address==CC else READ_C8).get(address,0)


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if (type(address) is not int or type(width) is not int or width!=2 or address not in REGISTERS
            or type(value) is not int or not 0<=value<=0xFFFF):
        raise Trap('OT756 native channel parameters require original halfword stores')
    if address in LATE_REGISTERS:
        _late_source(machine,address,write=True,value=value)
        machine.board.configuration[address]=value
        return
    if value!=(0 if address==CC else 0x6000):
        raise Trap('OT756 native CC/C8 parameters require original parameter stores')
    config=_source(machine,WRITE_CC if address==CC else WRITE_C8,write=True)
    config[address]=value


def _late_source(m,address,*,write=False,value=None):
    """The original leaf owns the RMW; its retired initializer stays immutable."""
    from phoneemu.errors import Trap
    from .board import Board
    from .channel_config import ChannelConfig
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    b=m.board;c=m.cpu;lib=m.rom_library;channel=b.channel_config
    pc,sp,lr=c.reg(15),c.reg(13),c.reg(14)
    def fail(reason):raise Trap(f'OT756 native channel helper: {reason}; {m.context()}')
    helper=next((row for row in LATE_HELPERS if row[0]==address and pc==row[3 if write else 2]),None)
    if (helper is None or type(b) is not Board or b.machine is not m
            or type(channel) is not ChannelConfig or channel.machine is not m
            or type(lib) is not RomLibrary or lib.machine is not m or m.pending is not None):
        fail('typed helper/initializer ownership and exact original access')
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or (lease[1],lease[2])!=(address,address+2)):
        fail('no foreign transaction; exact original Board STRH lease only')
    try:channel.validate_state();validate_configuration(m)
    except ValueError as error:fail(str(error))
    if (channel.step!=9 or channel.pending is not None or channel.owner is not None
            or m.remapped is not True or c.cpsr&0x3F!=0x33 or c.reg(10)!=STACK
            or sp%4 or not STACK+4<=sp or sp+4>STACK+SIZE-12
            or not lr&1 or not 0x03800000<=(lr&~1)-4<0x04000000-3
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=0
            or type(b.requested_clock_mask) is not int or not b.requested_clock_mask&0x200):
        fail('retired initializer and ordinary native1007 leaf/clock/gate')
    lib._image()
    for a,n in LATE_CODE:lib._original(a,n)
    for a,n in ((0x660,12),(0x2D30,8),(TCB,0x40),(STACK,SIZE)):
        lib._ram(a,n,'native channel helper task ownership')
        if not any(r.base<=a and a+n<=r.base+r.size and 'r' in r.permissions
                   and 'w' in r.permissions for r in m.memory.descriptors):
            fail('readable/writable native task ownership extent')
    u=m.u32
    if ((u(0x660),u(0x664),u(0x668))!=(0x1A3C,50,0x40)
            or u(0x2D30)!=TCB or m.read(0x2D35,1)!=b'\0'
            or (u(TCB+0x18),u(TCB+0x1C),u(STACK),u(STACK+SIZE-12))!=(STACK,SIZE,ENTRY,0x03B80EF3)
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)):
        fail('declared native task/profile and bottom trampoline')
    call=(lr&~1)-4;lib._original(call,4)
    code=m.read(call,4);first,last=(int.from_bytes(code[i:i+2],'little') for i in (0,2))
    displacement=((first&0x7FF)<<12)|((last&0x7FF)<<1)
    if displacement&0x400000:displacement-=0x800000
    if first&0xF800!=0xF000 or last&0xF800!=0xF800 or call+4+displacement!=helper[1]:
        fail('original native BL must call this exact leaf')
    instruction=int.from_bytes(m.read(pc,2),'little')
    if (instruction&0xF000!=0x8000 or bool(instruction&0x800)==write
            or ((c.reg((instruction>>3)&7)+2*((instruction>>6)&31))&0xFFFFFFFF)!=address
            or write and (c.reg(instruction&7)&0xFFFF)!=value):
        fail('original halfword effective address/source operand')
    old=b.configuration.get(address,channel.configuration[address])
    if type(old) is not int or not 0<=old<=0xFFFF:fail('typed stored initializer/current halfword')
    kind=helper[4]
    if not write:
        if kind=='low8' and not 0<=c.reg(0)<=0xFF:fail('native byte parameter')
        if kind=='low2' and not 0<=c.reg(0)<=3:fail('native low2 parameter')
        if kind=='low3' and c.reg(0)&0x1FFFFFFF:fail('native shifted low3 parameter')
        return old
    if kind=='low8':
        valid=(c.reg(3)==0xFF00 and c.reg(1)==(old&0xFF00) and (value&0xFF00)==(old&0xFF00))
    elif kind=='low2':
        valid=(0<=c.reg(0)<=3 and c.reg(3)==0xFFFC and value==((old&0xFFFC)|c.reg(0)))
    elif kind=='low3':
        valid=(c.reg(3)==0xFFF8 and c.reg(1)==(old&0xFFF8) and (value&0xFFF8)==(old&0xFFF8))
    else:
        expected=(old&0xFEFF)+(0x100 if kind=='set100' else 0)
        valid=(c.reg(2)==0xFEFF and value==expected)
    if not valid:fail('native mask/source differs from current consumed backing')
    return old
