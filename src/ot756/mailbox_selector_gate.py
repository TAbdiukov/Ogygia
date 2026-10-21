"""Original queued-packet enqueue scopes share already-backed4008 zero.

Shared InterruptSetup backing remains unchanged. With explicit DSP opt-in,
the exact original F6 store records one of three bounded positive-epoch TXready
trigger. Native flag/release/return instructions still execute.
"""
ADDRESS, BASE = 0x06004008, 0x06004000
READ, WRITE, LR = 0x03B725EE, 0x03B725F6, 0x03B725E1
STACK, SIZE, ENTRY, SP = 0x0314FA78, 0x3E8, 0x03CC6E75, 0x0314FDB8
SECOND_STACK,SECOND_SIZE,SECOND_ENTRY,SECOND_SP,SECOND_TCB=0x0314BC28,0x640,0x03B3D6A1,0x0314C180,0x1F7C
SECOND_FRAME={4:SECOND_SP+0x20,8:2,0x1C:0x03B4D259,0x34:0x03B4D0B5,
              0x4C:0x03B4D089,0x64:0x03B4D29F,0x74:0x03B4D4ED}
SECOND_CODE=((0x03B4D02A,0x60),(0x03B4D260,0xA0),(0x03B4D4AA,0x62),
             (0x03B4D1C8,0x18),(0x03B8490C,0x10),(0x03B3D6A0,0x44))
SECOND_NATIVE_RETURNS={0x1C:0x03B4D259,0x34:0x03B4D0B5,
                       0x4C:0x03B4D1B5,0x64:0x03B284C1,0x74:0x03B2B299}
SECOND_NATIVE_CODE=((0x03B4D140,0x78),(0x03B284A6,0x36),
                    (0x03B286B0,4),(0x03B286D0,8),(0x03B2B292,8))
THIRD_STACK,THIRD_SIZE,THIRD_ENTRY,THIRD_SP,THIRD_TCB=0x0314BC28,0x640,0x03B3D6A1,0x0314C168,0x1F7C
THIRD_PAYLOAD=bytes.fromhex('5e0300030000')
THIRD_FRAME={4:THIRD_SP+0x20,8:3,0x1C:0x03B2BF0F,0x2C:0x03B27D59,0x44:0x03B2AFE7}
THIRD_CODE=((0x03B2AF9A,0x5C),(0x03B27D1E,0x5A),(0x03B27ED8,0x3C),
            (0x03B2BEF6,0x1A),(0x03B2BFF8,4),(0x03B851EA,8),
            (0x03B2B2F8,0x14),(0x03B852DA,4),
            (0x03B8490C,0x10),(0x03B3D6A0,0x44))
RING, END, META = 0x03166B30, 0x03166E28, 0x03166E28
PAYLOAD = b'\x7C\x02\x06\xFF'
FRAME = {4:SP+0x20, 8:2, 0x1C:0x03B4D259, 0x34:0x03B4D0B5,
         0x4C:0x03B4D13F, 0x5C:0x03CB1C03, 0x64:0x1C5B3}
CODE = ((0x03B7255C,0xC4), (0x03B4D218,0x88), (0x03B4D08A,0xB6),
        (0x03CB1BFC,8), (0x1C59E,0x20), (0x1C3BC,0x31C),
        (0x03CCC89C,0x20), (0x03CCAB4C,0x10), (0x03CC6E74,0x48),
        (0x03B849DC,0x10), (0x03C00960,0x10), (0x03C009F8,8))


def second_native_sp(sp):
    """Scalar archive bound; live admission additionally proves five returns."""
    return (type(sp) is int and sp%4==0 and SECOND_STACK+4<=sp
            and sp+0x78<=SECOND_STACK+SECOND_SIZE-12 and sp!=THIRD_SP)


def ready_trigger_sp(generation,sp,tcb):
    """Accepted origins remain scalar after their native enqueue frame expires."""
    if generation==1:return sp==SP
    if generation==2:return sp==SECOND_SP or tcb==SECOND_TCB and second_native_sp(sp)
    return generation==3 and sp==THIRD_SP


def owns_site(machine,address):
    return (type(address) is int and address==ADDRESS
            and machine.cpu.reg(15) in (READ,WRITE))


def _source(machine,pc,*,write=False):
    from phoneemu.errors import Trap
    from .board import Board
    from .interrupt_setup import InterruptSetup
    from .interrupts import InterruptController
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    m=machine;b=m.board;c=m.cpu;lib=m.rom_library;setup=b.interrupt_setup;irq=b.interrupts
    def fail(reason):raise Trap(f'OT756 native selector stored4008 RMW {reason}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(lib) is not RomLibrary or lib.machine is not m
            or type(setup) is not InterruptSetup or setup.machine is not m
            or type(irq) is not InterruptController):fail('typed Board/library/shared setup ownership')
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(ADDRESS,ADDRESS+2)):
        fail('no foreign transaction; exact original Board STRH lease only')
    # The done012B branch is scalar-only and accepts an unrelated exact write
    # lease. Do not clear the lease or reopen its expired task/frame/ring.
    try:setup.validate_state()
    except ValueError as error:fail(f'invalid original shared setup: {error}')
    if (setup.step!=2 or setup.owner is not None or setup.mailbox_phase!='done'
            or setup.mailbox_owner is not None or type(setup.configuration.get(ADDRESS)) is not int
            or setup.configuration[ADDRESS]!=0):fail('completed012B scalar ownership and stored0 required')
    third=(c.reg(10),c.reg(13))==(THIRD_STACK,THIRD_SP)
    second=c.reg(10)==SECOND_STACK and not third
    native_second=second and c.reg(13)!=SECOND_SP
    stack,size,entry,sp,frame=((THIRD_STACK,THIRD_SIZE,THIRD_ENTRY,THIRD_SP,THIRD_FRAME) if third else
        (SECOND_STACK,SECOND_SIZE,SECOND_ENTRY,SECOND_SP,SECOND_FRAME) if second else (STACK,SIZE,ENTRY,SP,FRAME))
    if native_second:
        sp=c.reg(13)
        if not second_native_sp(sp):fail('bounded aligned native D140 enqueue stack')
        frame={4:sp+0x20,8:2,**SECOND_NATIVE_RETURNS,stack+size-12-sp:0x03B80EF3}
    source=RING+10 if third else RING+6 if second else RING+2
    start,end,commands=(RING+10,RING+16,1) if third else (RING+6,RING+10,1) if second else (RING,RING+6,2)
    payload=THIRD_PAYLOAD if third else PAYLOAD
    if (m.remapped is not True or c.cpsr&0x3F!=0x33
            or (c.reg(15),c.reg(14),c.reg(13),c.reg(10),c.reg(1))!=(pc,LR,sp,stack,BASE)
            or (c.reg(4),c.reg(5),c.reg(6),c.reg(7))!=(source,META+8,RING+0x2C0,RING)
            or type(irq.depth) is not int or irq.depth!=1):
        fail('exact native selector ThumbSVC frame/base/gate')
    lib._image()
    for address,extent in CODE+(THIRD_CODE if third else SECOND_CODE if second else ())+(SECOND_NATIVE_CODE if native_second else ()):
        lib._original(address,extent)
    lib._ram(0x660,12,'selector native TCB geometry');lib._ram(0x2D30,8,'selector current task')
    lib._ram(stack,size,'selector declared task stack');lib._ram(sp,max(frame)+4,'selector sparse ancestry')
    lib._ram(start,end-start,'selector allocated owned queue');lib._ram(META,0x12,'selector cursor/count metadata')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized ordinary current TCB')
    lib._ram(tcb,0x40,'selector current TCB')
    if (u32(tcb+0x18)!=stack or u32(tcb+0x1C)!=size or u32(stack)!=entry or (second or third) and tcb!=SECOND_TCB
            or any(stack<a+n and a<stack+size for a,_,n in COPY_RANGES)
            or any(u32(sp+offset)!=value for offset,value in frame.items())
            or m.read(sp+0x20,len(payload))!=payload):fail('native fixed packet and initialized sparse caller ancestry')
    if (tuple(u32(META+o) for o in (0,4,8,12))!=(end,start,end,END)
            or m.read(META+16,2)!=bytes((commands,0)) or m.read(start,end-start)!=(THIRD_PAYLOAD if third else PAYLOAD if second else b'\x2B\x01'+PAYLOAD)):
        fail('native contiguous allocated input queue/cursors/packet counts')
    return setup


def read(machine,address,width):
    from phoneemu.errors import Trap
    if type(address) is not int or type(width) is not int or (address,width)!=(ADDRESS,2):
        raise Trap('OT756 selector4008 requires exact original halfword read')
    return _source(machine,READ).configuration[ADDRESS]


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if (type(address) is not int or type(width) is not int or (address,width)!=(ADDRESS,2)
            or type(value) is not int or value!=0):
        raise Trap('OT756 selector4008 requires original stored0&~1 halfword')
    setup=_source(machine,WRITE,write=True)
    if (machine.cpu.reg(2),machine.cpu.reg(3))!=(0,0xFFFFFFFE):
        raise Trap('OT756 selector4008 native mask/result registers changed')
    if getattr(machine.profile,'virtual_dsp_mailbox',False) is True:
        from .dsp_mailbox import DspMailbox
        peer=machine.board.dsp_mailbox
        if type(peer) is not DspMailbox or peer.machine is not machine:
            raise Trap('OT756 selector4008 requires its typed independent mailbox owner')
        peer.accept_ready_trigger()  # All proofs precede trigger/backing mutation.
    setup.configuration[ADDRESS]=value  # Shared idempotent backing; native flag follows.
