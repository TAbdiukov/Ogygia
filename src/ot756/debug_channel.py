"""Finite original CP14 writes to a virtual debugger drain.

Only the finite original MCR callers receive the named hardware substitution.
The virtual debugger consumes each word immediately; it has no guest RX or
persistent queue. Native CP14 reads, polls, branches, stores and BXLR execute.
"""
POLICY='ot756-native-cp14-init-and-task5001-stream-immediate-drain-v2'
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

STREAM_STACK,STREAM_SIZE,STREAM_ENTRY=0x031524A8,0x2710,0x03CF05EB
STREAM_SP=STREAM_STACK+STREAM_SIZE-0xF8
STREAM_FRAME=((0x14,0x03FC95E7),(0x24,0x03CEF073),(0x4C,0x03CEAC63),(0xEC,0x03B80EF3))
STREAM_RETURNS=(0x03FC9543,0x03FC9551,0x03FC9577,0x03FC9585,0x03FC959B)
STREAM_CODE=((0x03FC9522,0x80),(0x03FC95A2,0x4C),(0x03FC9660,0x6C),
    (0x03B7BF04,0x60),(0x03CEF000,0x84),(0x03CEAC5E,4),
    (0x03CF05EA,0xA4),(0x03B84A3C,0x10),(0x03CF0694,4))


def owns_site(address): return type(address) is int and address==SITE


def prepare(machine,address,width):
    from .rom_library import RomLibrary
    from .board import Board
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;lib=m.rom_library;b=m.board
    fail=lambda why:lib._fail('finite native CP14 drain '+why)
    init=c.reg(13)==SP
    stream=c.reg(13)==STREAM_SP
    stack,size,entry=(STACK,SIZE,ENTRY) if init else (STREAM_STACK,STREAM_SIZE,STREAM_ENTRY)
    if (type(lib) is not RomLibrary or lib.machine is not m
            or type(b) is not Board or b.machine is not m or m.remapped is not True
            or type(address) is not int or address!=SITE or type(width) is not int or width!=4
            or c.reg(15)!=SITE or c.cpsr&0x3F!=0x13 or not (init or stream) or c.reg(10)!=stack
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=0
            or m.device_transaction is not None or m.pending is not None):
        fail('exact finite original ARM/SVC scope and no foreign pending transaction')
    lib._image()
    for a,n in (CODE if init else STREAM_CODE):lib._original(a,n)
    if int.from_bytes(m.read(SITE,4),'little')!=WORD:fail('exact original MCR opcode')
    lib._ram(0x660,12,'native task geometry');lib._ram(0x2D30,8,'native current task/IRQ flags')
    tcb=m.u32(0x2D30)
    if ((m.u32(0x660),m.u32(0x664),m.u32(0x668))!=(0x1A3C,0x32,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized ordinary native current TCB')
    lib._ram(tcb,0x40,'native current TCB');lib._ram(stack,size,'finite declared task stack')
    lib._ram(0x5640,0x24,'native debugger initializer configuration')
    frame=FRAME if init else STREAM_FRAME
    sp=c.reg(13)
    if (m.u32(tcb+0x18)!=stack or m.u32(tcb+0x1C)!=size or m.u32(stack)!=entry
            or any(stack<a+n and a<stack+size for a,_,n in COPY_RANGES)
            or any(m.u32(sp+o)!=value for o,value in frame)
            or m.read(0x5640,1)!=b'\1' or m.u32(0x5660)!=1):
        fail('exact profile/sparse native callers and initialized control words')
    if init:
        if (c.reg(14) not in WRITES or c.reg(0)!=WRITES[c.reg(14)]
                or (c.reg(4),c.reg(5),c.reg(6))!=(0x1235,0x5640,1)):
            fail('exact native initializer return/value/registers')
    else:
        base=m.u32(sp+4)
        lib._ram(base,16,'live native sender packet extent')
        if (base&3 or m.u32(sp+8)!=0x5640 or m.u32(sp+0x28)!=base or c.reg(7)!=0x5654
                or not any(r.base<=base<base+16<=r.base+r.size and 'r' in r.permissions
                           and 'w' in r.permissions for r in m.memory.descriptors)
                or stack<base+16 and base<stack+size or tcb<base+16 and base<tcb+0x40
                or any(base<a+n and a<base+16 for a,_,n in COPY_RANGES)
                or int.from_bytes(m.read(base+6,2),'little')!=16
                or int.from_bytes(m.read(base+8,2),'little') not in {
                    int.from_bytes(m.read(a,2),'little') for a in (0x5642,0x5644,0x564E,0x564C,0x5650)}
                or c.reg(14) not in STREAM_RETURNS):
            fail('exact original sender packet/caller/selected filter and finite16-byte extent')
        lr,remaining,next_byte,value=c.reg(14),c.reg(4),c.reg(6),c.reg(0)
        if lr in (0x03FC9543,0x03FC9551):
            expected=0x10 if lr==0x03FC9543 else 0x11
            if (remaining,next_byte,c.reg(5),value)!=(16,base,0x11,expected):
                fail('original stream delimiter/type provenance')
        else:
            if not 1<=remaining<=16 or next_byte!=base+16-remaining+1:
                fail('original stream remaining-count and already-consumed-byte pointer')
            byte=m.read(next_byte-1,1)[0]  # LDRSB has already consumed only this byte.
            signed=byte if byte<0x80 else byte|0xFFFFFF00
            if lr==0x03FC959B:
                if byte==0x10 or (c.reg(5),value)!=(signed,signed):
                    fail('original normal payload signed LDRSB provenance')
            elif (byte,c.reg(5),value)!=(0x10,0x10,0x10):
                fail('original escaped10 payload provenance')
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
        lib._fail('native CP14 drain typed prepare/apply context changed')
    # The model run loop has cleared its pending marker and advanced ordinary
    # opportunity accounting. MCR changes no GPR/condition flag. No CP14 read,
    # packet, native status flag, callback or task return is supplied here.
    machine.trace('debug_channel','virtual_word',word=packet['registers'][0],
                  caller=packet['registers'][14],policy=POLICY,physical_completion=False)
    machine.cpu.set_reg(15,SITE+4)
