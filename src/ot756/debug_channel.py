"""Exact native task5000 CP14 initializer writes to a virtual drain.

Only four original MCR instructions receive the named hardware substitution.
The virtual debugger consumes each word immediately; it has no guest RX or
persistent queue. Native CP14 reads, polls, branches, stores and BXLR execute.
"""
POLICY='ot756-task5000-native-cp14-init-immediate-drain-v1'
SITE,WORD=0x03FC967C,0xEE010E10
STACK,SIZE,ENTRY=0x03150D38,0x1770,0x03CE1347
SP=STACK+SIZE-0x78
WRITES={0x03FC94C5:0x4D,0x03FC94F1:0x41,0x03FC94FF:0x59,0x03FC950D:0x4F}
FRAME=((0xC,0x03FC9603),(0x1C,0x03CE1243),(0x34,0x03CE12A9),
       (0x54,0x03CE13FF),(0x6C,0x03B80EF3))
CODE=((0x03FC9448,0xC6),(0x03FC95EE,0x4C),(0x03FC9660,0x6C),
      (0x03CE121E,0x54),(0x03CE1272,0xCE),(0x03CE1346,0xBA),
      (0x03B84A2C,0x10),(0x03CF0698,4),
      (0x03EA60DC,0x10),(0x1B788,0x64),(0x03B848A8,0x20),
      (0x03B7BF4C,0x18),(0x03B80888,0x10))


def owns_site(address): return type(address) is int and address==SITE


def prepare(machine,address,width):
    from .rom_library import RomLibrary
    from .board import Board
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;lib=m.rom_library;b=m.board
    fail=lambda why:lib._fail('native task5000 CP14 initializer '+why)
    if (type(lib) is not RomLibrary or lib.machine is not m
            or type(b) is not Board or b.machine is not m or m.remapped is not True
            or type(address) is not int or address!=SITE or type(width) is not int or width!=4
            or c.reg(15)!=SITE or c.cpsr&0x3F!=0x13 or c.reg(13)!=SP or c.reg(10)!=STACK
            or c.reg(14) not in WRITES or c.reg(0)!=WRITES[c.reg(14)]
            or (c.reg(4),c.reg(5),c.reg(6))!=(0x1235,0x5640,1)
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=0
            or m.device_transaction is not None or m.pending is not None):
        fail('exact original ARM/SVC write/return/value and no foreign pending transaction')
    lib._image()
    for a,n in CODE:lib._original(a,n)
    if int.from_bytes(m.read(SITE,4),'little')!=WORD:fail('exact original MCR opcode')
    lib._ram(0x660,12,'native task geometry');lib._ram(0x2D30,8,'native current task/IRQ flags')
    tcb=m.u32(0x2D30)
    if ((m.u32(0x660),m.u32(0x664),m.u32(0x668))!=(0x1A3C,0x32,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized ordinary native current TCB')
    lib._ram(tcb,0x40,'native current TCB');lib._ram(STACK,SIZE,'task5000 declared stack')
    lib._ram(0x5640,0x24,'native debugger initializer configuration')
    if (m.u32(tcb+0x18)!=STACK or m.u32(tcb+0x1C)!=SIZE or m.u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or any(m.u32(SP+o)!=value for o,value in FRAME)
            or m.read(0x5640,1)!=b'\1' or m.u32(0x5660)!=1):
        fail('exact profile/sparse native initializer callers and initialized control words')
    # Opaque CPU registers are captured, never pinned to fabricated constants.
    # No guest instruction may run between this prepare and its application.
    return dict(registers=tuple(c.reg(i) for i in range(16)),cpsr=c.cpsr)


def apply(machine,packet):
    lib=machine.rom_library
    if (type(packet) is not dict or set(packet)!= {'registers','cpsr'}
            or type(packet['registers']) is not tuple or len(packet['registers'])!=16
            or any(type(v) is not int or not 0<=v<1<<32 for v in packet['registers'])
            or type(packet['cpsr']) is not int or not 0<=packet['cpsr']<1<<32
            or prepare(machine,SITE,4)!=packet):
        lib._fail('native CP14 initializer typed prepare/apply context changed')
    # The model run loop has cleared its pending marker and advanced ordinary
    # opportunity accounting. MCR changes no GPR/condition flag. No CP14 read,
    # packet, native status flag, callback or task return is supplied here.
    machine.trace('debug_channel','virtual_init_word',word=packet['registers'][0],
                  caller=packet['registers'][14],policy=POLICY,physical_completion=False)
    machine.cpu.set_reg(15,SITE+4)
