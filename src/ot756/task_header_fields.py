"""Four fixed task frames and three native task header ABIs on the virtual frame grid.

Stateless MMIO inputs only. The original four LDRHs, H38 retry, byte stores,
gate release and all native callers remain executable firmware instructions.
"""
H30,H38,H40=0x06006030,0x06006038,0x06006040
READS={0x1565C:H38,0x1565E:H30,0x15660:H40,0x15662:H38}
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
SP,LR=STACK+SIZE-0x100,0x1BF83
TASK1008_STACK,TASK1008_SIZE,TASK1008_ENTRY=0x0314C524,0x3E8,0x03B476DD
TASK1008_SP=TASK1008_STACK+TASK1008_SIZE-0xF0
TASK5000_STACK,TASK5000_SIZE,TASK5000_ENTRY=0x03150D38,0x1770,0x03CE1347
TASK5000_SP=TASK5000_STACK+TASK5000_SIZE-0xD8
TASK5001_STACK,TASK5001_SIZE,TASK5001_ENTRY=0x031524A8,0x2710,0x03CF05EB
TASK5001_SP=TASK5001_STACK+TASK5001_SIZE-0xB8
TASK6000_STACK,TASK6000_SIZE,TASK6000_ENTRY=0x34CF8,0x1F40,0x03E3D585
TASK6000_SP=TASK6000_STACK+TASK6000_SIZE-0x1A8  # first observed GUI frame, not an admission key
TASK9000_STACK,TASK9000_SIZE,TASK9000_ENTRY=0x0315913C,0x2EE0,0x03E82DDD
TASK9000_SP=TASK9000_STACK+TASK9000_SIZE-0xE0  # first observed9000 frame, not an admission key
TASK1007_HEADER17_SP=STACK+SIZE-0x1F8  # first available-path frame, not an admission key
# stack,size,entry,outer-return offset,descriptor offset,header caller,request
SCOPES={SP:(STACK,SIZE,ENTRY,0xF4,0x4C,0x03B7E92D,0x16),
        TASK1008_SP:(TASK1008_STACK,TASK1008_SIZE,TASK1008_ENTRY,0xE4,0x4C,0x03B7E92D,0x16),
        TASK5000_SP:(TASK5000_STACK,TASK5000_SIZE,TASK5000_ENTRY,0xCC,0x48,0x1C1E1,0x18),
        TASK5001_SP:(TASK5001_STACK,TASK5001_SIZE,TASK5001_ENTRY,0xAC,0x48,0x1C1E1,0x18)}
ARENA,ARENA_SIZE,CURSOR,REMAINING=0x033C1300,0x640,0x031699F0,0x031699F2
PACKET_LENGTH,ALLOCATION=0x16,0x18
TASK1008_CODE=((0x03B476DC,0xC4),(0x03B8492C,0x10),
    (0x12490,0x10),(0x03B7E8D8,0x1A),(0x03B6B25C,0x10),(0x1C164,0x4C))
TASK5000_CODE=TASK1008_CODE[2:]+((0x03CE1346,0xBA),(0x03B84A2C,0x10),
    (0x03CF0698,4),(0x1C1C4,0x40),(0x1BFBC,0x64),(0x03B84B7C,0x18))
TASK5001_CODE=TASK1008_CODE[2:]+((0x03CF05EA,0xA4),(0x03B84A3C,0x10),
    (0x03CF0694,4),(0x1C1C4,0x40),(0x1BFBC,0x64),(0x03B84B7C,0x18))
TASK6000_CODE=TASK1008_CODE[2:]+((0x03E3D584,0x30),(0x03B84A5C,0x10),
    (0x1C1C4,0x40),(0x1BFBC,0x64),(0x03B84B7C,0x18))
TASK9000_CODE=TASK1008_CODE[2:]+((0x03E82DDC,0xC4),(0x03B84AFC,0x10),
    (0x1C1C4,0x40),(0x1BFBC,0x64),(0x03B84B7C,0x18))
TASK1007_HEADER17_CODE=((0x03B3D6A0,0x44),(0x03B8490C,0x10),
    (0x03B2509E,0x36),(0x03B6AFFC,0x10),(0x1C060,0x68),(0x1C164,0x4C),
    (0x1BFBC,0x64),(0x03B84B7C,0x18))
# Exact immutable task profiles and constructors; the original fixed16 route
# retains precedence over the distinct task1007 S48/header17 constructor.
ABI_PROFILES={TASK6000_STACK:(TASK6000_SIZE,TASK6000_ENTRY,TASK6000_CODE),
              TASK9000_STACK:(TASK9000_SIZE,TASK9000_ENTRY,TASK9000_CODE),
              STACK:(SIZE,ENTRY,TASK1007_HEADER17_CODE)}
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
    fail=lambda why:lib._fail('finite native task header fields '+why)
    sp=c.reg(13)
    abi=ABI_PROFILES.get(c.reg(10)) if sp not in SCOPES else None
    prefix=0x40
    if abi is not None:
        stack=c.reg(10);size,entry,profile_code=abi
        end=stack+size
        if type(sp) is not int or sp&3 or not stack+4<=sp or sp+0x60>end-0xC:
            fail('native header ABI exceeds its exact declared task stack')
        outer_return,descriptor=end-0xC-sp,0x48
        if stack==STACK:
            header_return,request,prefix=0x03B250BD,0x17,0xC0
        else:
            header_return,request=0x1C1E1,0x18
    else:
        if sp not in SCOPES:fail('no exact declared caller stack/frame profile')
        stack,size,entry,outer_return,descriptor,header_return,request=SCOPES[sp]
    if (type(lib) is not RomLibrary or lib.machine is not m or type(address) is not int
            or type(width) is not int or width!=2 or c.reg(15) not in READS
            or address!=READS[c.reg(15)] or c.reg(14)!=LR
            or c.cpsr&0x3F!=0x33 or c.reg(10)!=stack
            or c.reg(5)!=H40 or c.reg(6)!=0x06006020
            or m.device_transaction is not None or m.remapped is not True or b.machine is not m
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=1):
        fail('exact original gated ThumbSVC halfword query')
    lib._image()
    proof=CODE[:5]+profile_code if abi is not None else (CODE if sp==SP else (CODE[:-2]+TASK1008_CODE if sp==TASK1008_SP
                              else CODE[:5]+(TASK5000_CODE if sp==TASK5000_SP else
                                  TASK5001_CODE)))
    for a,n in proof:lib._original(a,n)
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
    lib._ram(tcb,0x40,'current TCB');lib._ram(stack,size,'finite native task stack')
    packet=c.reg(7);output=c.reg(0)
    lib._ram(packet,0x12,'native header destination');lib._ram(output,4,'four native output bytes')
    if (u32(tcb+0x18)!=stack or u32(tcb+0x1C)!=size or u32(stack)!=entry
            or any(stack<a+n and a<stack+size for a,_,n in COPY_RANGES)
            or output!=packet+9 or packet&3
            or not any(r.base<=packet and packet+0x12<=r.base+r.size
                       and 'r' in r.permissions and 'w' in r.permissions for r in m.memory.descriptors)
            or stack<packet+0x12 and packet<stack+size
            or any(packet<a+n and a<packet+0x12 for a,_,n in COPY_RANGES)
            or any(u32(sp+o)!=v for o,v in ((0,packet+8),(4,1),(8,sp+descriptor),(0xC,LR),
                (0x10,packet),(0x14,sp+descriptor),(0x2C,0x1C24B),
                (0x44,header_return),(outer_return,0x03B80EF3)))):
        fail('exact selected profile and sparse initialized header caller chain')
    if sp!=SP:
        lib._ram(ARENA,ARENA_SIZE,'native fallback packet arena')
        lib._ram(CURSOR,4,'native fallback cursor/free halfwords')
        cursor=int.from_bytes(m.read(CURSOR,2),'little')
        remaining=int.from_bytes(m.read(REMAINING,2),'little')
        # 12490/B7E8D8 stores tag40; the native1C060 fallback stores tagC0.
        # 1C164 rounds these finite requests to18h; normal and wrap branches
        # leave this last allocation ending at cursor. No packet output,
        # padding, word4 or optional-ring flag is an admission input.
        if (cursor&3 or remaining&3 or not ALLOCATION<=cursor<=ARENA_SIZE
                or cursor+remaining!=ARENA_SIZE or packet!=ARENA+cursor-ALLOCATION
                or m.read(packet,2)!=bytes((prefix,request))):
            fail('selected exact most recent native fallback allocation/prefix')
    # The native loop compares the two H38 reads. Resample the existing clock
    # at each access rather than latching or advancing any model-owned time.
    frame=clock.frames%0x297000
    words={H30:frame//1326,H38:(frame%13)|(((frame//13)&1)<<4)|(((frame//13)&7)<<8),H40:frame%51}
    return words[address]
