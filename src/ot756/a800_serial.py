"""Native channel1 byte bank with an explicit disconnected peer.

STATUS10 means receiver empty, transmitter not full and open/close not busy.
It is a virtual disconnected/idle policy, not recovered physical status. TX
bytes drain immediately to a trace-only sink. No RX byte, error, notification,
interrupt or software return is supplied. Original driver/ring/timers run.
"""
POLICY='ot756-native-channel1-a800-disconnected-byte-bank-v1'
BASE,STATE=0x0600A800,0x031656C4
STATUS,CONTROL=BASE+0x18,BASE+0x14
REGISTERS=frozenset((BASE+8,BASE+0xC,BASE+0x10,CONTROL))
STACK,SIZE,ENTRY=0x0314C524,0x3E8,0x03B476DD
# PC -> (direction,address,base register,stored source register,routine)
OPERATIONS={
 0x03B71A18:('read',STATUS,0,None,'open'),
 0x03B71A20:('read',CONTROL,0,None,'open'),
 0x03B71A26:('write',CONTROL,0,1,'open'),
 0x03B71436:('write',BASE+0x10,1,0,'config'),
 0x03B7143E:('write',BASE+0xC,1,0,'config'),
 0x03B7147A:('write',BASE+8,1,0,'config'),
 0x03B71ADE:('read',CONTROL,0,None,'opened'),
 0x03B71AFE:('write',CONTROL,0,1,'opened'),
 0x03B71914:('read',STATUS,0,None,'tx'),
 0x03B71922:('write',BASE,0,7,'tx'),
 0x03B71740:('read',STATUS,0,None,'close'),
 0x03B71768:('read',STATUS,0,None,'close'),
 0x03B71770:('read',CONTROL,0,None,'close'),
 0x03B71776:('write',CONTROL,0,1,'close'),
 0x03B71970:('read',STATUS,0,None,'busy'),
 0x03B716BC:('read',STATUS,1,None,'empty'),
}
CODE=((0x03B713B0,0xDC),(0x03B716B0,0x40),(0x03B71728,0xB4),
      (0x03B717DC,0x80),(0x03B71904,0x88),(0x03B719A0,0x18C),
      (0x03B77834,0x2C),(0x03B778F0,0x6C),(0x03B77C3C,0x10),
      (0x03B77D18,0xE4),(0x03B42114,4),(0x03B38DD6,2),
      (0x03C00960,0x10),(0x03C009F8,8),
      (0x03B8492C,0x10),(0x03B476DC,0xC4))


def owns_site(machine,address):
    if type(address) is not int or address not in (BASE,STATUS,*REGISTERS):return False
    operation=OPERATIONS.get(machine.context()['pc'])
    return operation is not None and address==operation[1]


def validate_configuration(machine):
    configuration=machine.board.configuration
    if type(configuration) is not dict:
        raise ValueError('Invalid OT756 A800 configuration dictionary')
    present=frozenset(a for a in configuration if a in REGISTERS)
    prefixes=(frozenset(),frozenset((CONTROL,)),frozenset((CONTROL,BASE+0x10)),
              frozenset((CONTROL,BASE+0x10,BASE+0xC)),REGISTERS)
    if (present not in prefixes
            or any(type(configuration[a]) is not int or not 0<=configuration[a]<=255 for a in present)
            or CONTROL in present and configuration[CONTROL]&1 and present!=REGISTERS):
        raise ValueError('Invalid OT756 A800 stored byte prefix/enabled configuration')


def _source(machine,address,width,direction,value=None):
    from phoneemu.errors import Trap
    from .board import Board
    from .interrupts import InterruptController
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library;pc=c.reg(15);sp=c.reg(13)
    def fail(why):raise Trap(f'OT756 A800 disconnected byte bank: {why}; {m.context()}')
    op=OPERATIONS.get(pc)
    if (type(address) is not int or type(width) is not int or width!=1 or op is None
            or (direction,address)!=(op[0],op[1])
            or type(b) is not Board or b.machine is not m
            or type(lib) is not RomLibrary or lib.machine is not m
            or type(b.interrupts) is not InterruptController
            or m.remapped is not True or m.pending is not None or c.cpsr&0x3F!=0x33
            or c.reg(10)!=STACK or sp&3 or type(b.interrupts.depth) is not int
            or b.interrupts.depth not in (0,1) or c.reg(op[2])!=BASE):
        fail('original ordinary task1008 ThumbSVC byte driver/width/base')
    lease=m.device_transaction
    if lease is not None and (direction!='write' or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(address,address+1)):
        fail('no foreign transaction; exact Board STRB lease only')
    if direction=='write' and (type(value) is not int or not 0<=value<=255 or value!=(c.reg(op[3])&255)):
        fail('original stored source low byte')
    try:validate_configuration(m)
    except ValueError as error:fail(str(error))
    lib._image()
    for a,n in CODE:lib._original(a,n)
    for a,n in ((0x660,12),(0x2D30,8),(STACK,SIZE),(STATE,4)):
        lib._ram(a,n,'A800 native task/driver ownership')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized current ordinary native TCB')
    lib._ram(tcb,0x40,'A800 current TCB')
    kind=op[4];frame={'open':0x40,'opened':0x40,'config':0x38,'tx':0x18,
                     'close':0x18,'busy':4,'empty':8}[kind]
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or not STACK+4<=sp<sp+frame<=STACK+SIZE
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or u32(STATE)!=BASE):
        fail('declared profile/stack and native published channel1 bank')
    if kind in ('open','opened'):
        if ((c.reg(4),c.reg(5),c.reg(6))!=(STATE,1,1)
                or u32(sp+0x20)!=1 or u32(sp+0x3C)!=0x03B77DC1
                or b.interrupts.depth!=1
                or c.reg(14) not in ((0x03B71A0D,) if kind=='open' else (0x03B71431,))):
            fail('original open frame/channel/call and acquired gate')
    elif kind=='config':
        if (u32(sp+0x14)!=1 or u32(sp+0xC)!=STATE or u32(sp+0x10)!=STATE
                or u32(sp+0x34) not in (0x03B7184D,0x03B7785D) or c.reg(14)!=0x03B71431):
            fail('original configuration frame/channel/native copied parameters')
    elif kind=='tx':
        if ((c.reg(4),c.reg(5))!=(STATE,1)
                or pc==0x03B71914 and (b.interrupts.depth!=0 or u32(sp+0x14)!=c.reg(14))
                or pc==0x03B71922 and (b.interrupts.depth!=1 or c.reg(14)!=0x03B7191F)):
            fail('original byte transmitter/gate/initialized saved return')
    elif kind=='close':
        if ((c.reg(4),c.reg(6))!=(STATE,1) or u32(sp+0x14)!=0x03B77951
                or b.interrupts.depth!=0
                or c.reg(14)!=(0x03B77951 if pc==0x03B71740 else 0x03B71767)):
            fail('original channel1 close frame and ordinary gate')
    elif kind=='busy':
        if c.reg(14)!=0x03B77C47:fail('original busy-query caller')
    elif kind=='empty':
        if c.reg(0)!=STATE or u32(sp+4)!=0x03B42119 or c.reg(14)!=0x03B42119:
            fail('original empty-query caller/frame')
    if kind in ('opened','tx','close','busy','empty'):
        if not REGISTERS.issubset(b.configuration) or not b.requested_clock_mask&8:
            fail('complete native byte configuration and requested channel1 clock3 required after initialization')
    if kind=='config':
        preceding={BASE+0x10:(CONTROL,),BASE+0xC:(CONTROL,BASE+0x10),
                   BASE+8:(CONTROL,BASE+0x10,BASE+0xC)}[address]
        if not all(a in b.configuration for a in preceding):
            fail('original configuration requires its preceding stored byte prefix')
    if direction=='write' and address==CONTROL:
        stored=b.configuration.get(CONTROL,0)
        expected=(stored|0x79) if kind=='opened' else (stored&0xFE)
        if value!=expected:fail('native stored CONTROL RMW result')
    return b


def read(machine,address,width):
    board=_source(machine,address,width,'read')
    return 0x10 if address==STATUS else board.configuration.get(address,0)


def write(machine,address,width,value):
    board=_source(machine,address,width,'write',value)
    if address==BASE:
        machine.trace('serial','a800_disconnected_tx',policy=POLICY,byte=value)
    else:
        board.configuration[address]=value
