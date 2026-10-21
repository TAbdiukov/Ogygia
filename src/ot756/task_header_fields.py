"""Passive halfword fields from the existing model-owned frame grid.

The registers are available to ordinary callers regardless of task, stack,
constructor or CPU mode. Historical fixture geometry below is not admission
policy. Active Source0 reads retain their receipt-owning interrupt endpoint.
An unarmed clock exposes a frozen zero frame; reads never arm or advance it.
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
# Historical task profiles and constructors retained as fixture anchors only.
ABI_PROFILES={TASK6000_STACK:(TASK6000_SIZE,TASK6000_ENTRY,TASK6000_CODE),
              TASK9000_STACK:(TASK9000_SIZE,TASK9000_ENTRY,TASK9000_CODE),
              STACK:(SIZE,ENTRY,TASK1007_HEADER17_CODE)}
PROFILE,PROFILE_SIZE,TASK_RECORDS=0x03B848CC,0x2A0,0x033C9AF8
COMMON18_CODE=TASK1008_CODE[2:]+((0x1C1C4,0x40),(0x1BFBC,0x64),(0x03B84B7C,0x18))


CODE=((0x15654,0x38),(0x1BF6C,0x50),(0x1C204,0x4C),
      (0x11724,0x20),(0x03C00960,0x10),(0x03B7E908,0x3E),
      (0x03B3D6A0,4),(0x03B8490C,0x10))


# These original instructions have receipt side effects only while Source0
# actually owns an active service. Outside that owner they are ordinary reads.
SOURCE0_FIELD_PCS=frozenset((0x16C48,0x03B7248C,0x03B7248E,0x03B72494,0x16DE2))


def _source0_reserved(machine):
    from .source0_timer import Source0TimerIRQ
    source=getattr(machine.board,'source0_timer',None)
    return (type(source) is Source0TimerIRQ and source.machine is machine
            and source.phase in ('ack-pending','ack-ready') and source.handler is not None
            and machine.cpu.reg(15) in SOURCE0_FIELD_PCS)


def owns_site(machine,address):
    # Width is checked by the selected endpoint, never used for fall-through.
    return type(address) is int and address in (H30,H38,H40) and not _source0_reserved(machine)


def read(machine,address,width):
    from .rom_library import RomLibrary
    from .frame_clock import Source1PeriodicClock
    from .source0_timer import Source0TimerIRQ
    m=machine;lib=m.rom_library;b=m.board;clock=b.frame_clock
    from phoneemu.errors import Trap
    def fail(why):raise Trap(f'OT756 passive frame counter fields: {why}; {m.context()}')
    if (type(lib) is not RomLibrary or lib.machine is not m or b.machine is not m
            or type(address) is not int or address not in (H30,H38,H40)
            or type(width) is not int or width!=2 or m.device_transaction is not None):
        fail('owned registers require halfword reads without a foreign bus transaction')
    source=getattr(b,'source0_timer',None)
    if type(source) is not Source0TimerIRQ or source.machine is not m:
        fail('source0 field ownership attachment changed')
    if _source0_reserved(m):
        fail('active source0 instruction belongs to its native receipt protocol')
    if type(clock) is not Source1PeriodicClock or clock.machine is not m:
        fail('existing frame clock attachment changed')
    lib._image()
    # Validate the clock domain, not the caller or unrelated timer receipts.
    # Avoid validate_state's immediate-status CPU check: this passive aperture
    # does not retire or re-enter the separate source1 STATUS instruction.
    clock._structure();clock._hardware(armed=clock.arm is not None);clock._clock()
    if clock.arm is not None:clock._code();clock._setup()
    if clock.handler is not None:clock._handler(clock.handler)
    frame=clock.frames%0x297000
    return {H30:frame//1326,
            H38:(frame%13)|(((frame//13)&1)<<4)|(((frame//13)&7)<<8),
            H40:frame%51}[address]
