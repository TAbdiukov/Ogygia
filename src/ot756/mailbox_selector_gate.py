"""Original queued-packet enqueue scopes share already-backed4008 zero.

Shared InterruptSetup backing remains unchanged. With explicit DSP opt-in,
the exact original F6 store records bounded positive-epoch TXready triggers. Native flag/release/return instructions still execute.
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
PARAMETER_CODE=((0x03B2BE5A,0x20),(0x03B2BFF4,4),(0x03B27B74,0x1E),
                (0x03B27BEC,0x12),(0x03B27ED8,4),(0x03B2BEF6,0x1A),(0x03B2BFF8,4),(0x03B27D1E,0x5A),
                (0x03B27DBE,0x19A),(0x03B851EA,24),(0x03B852DE,6))
MAX_PARAMETER_GENERATION=31  # All publications remain in the32-record journal.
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
    if generation==3:return sp==THIRD_SP
    return (4<=generation<=MAX_PARAMETER_GENERATION and tcb==THIRD_TCB
            and type(sp) is int and sp%4==0 and THIRD_STACK+4<=sp
            and sp+0x48<=THIRD_STACK+THIRD_SIZE-12)


def parameter_packet_valid(packet):
    return (type(packet) is tuple and all(type(v) is int and 0<=v<=0xFFFF for v in packet)
            and (len(packet)==3 and packet[0]==0x035E
                 or len(packet)==2 and packet[0]==0x0243 and packet[1]>>8 in (0xE0,0xE1)))


def parameter_source(generation,packets):
    if (type(generation) is not int or not 4<=generation<=MAX_PARAMETER_GENERATION
            or type(packets) is not tuple or len(packets)!=generation-4
            or any(not parameter_packet_valid(packet) for packet in packets)):
        raise ValueError('Unsupported retained, nonwrapping native parameter ancestry')
    source=RING+0x10+sum(2*len(packet) for packet in packets)
    if not RING<=source<META:raise ValueError('Native parameter source outside ring')
    return source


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
    peer=getattr(b,'dsp_mailbox',None)
    generation=getattr(peer,'ready_generation',None)
    parameter=(getattr(m.profile,'virtual_dsp_mailbox',False) is True
               and type(generation) is int and generation>=3)
    if parameter:
        from .dsp_mailbox import DspMailbox
        if type(peer) is not DspMailbox or peer.machine is not m:fail('typed native035E transport peer')
        generation+=1
        if not ready_trigger_sp(generation,c.reg(13),THIRD_TCB):fail('bounded retained native035E producer frame')
    third=not parameter and (c.reg(10),c.reg(13))==(THIRD_STACK,THIRD_SP)
    second=c.reg(10)==SECOND_STACK and not third and not parameter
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
    if parameter:
        stack,size,entry,sp=THIRD_STACK,THIRD_SIZE,THIRD_ENTRY,c.reg(13)
        count=m.u32(sp+8)
        if count not in (2,3):fail('native parameter producer count')
        source=peer._parameter_source(generation);start,end,commands=source,source+2*count,1
        frame={4:sp+0x20,8:count,0x1C:0x03B2BF0F if count==3 else 0x03B2BE79,
               stack+size-12-sp:0x03B80EF3}
    if (m.remapped is not True or c.cpsr&0x3F!=0x33
            or (c.reg(15),c.reg(14),c.reg(13),c.reg(10),c.reg(1))!=(pc,LR,sp,stack,BASE)
            or (c.reg(4),c.reg(5),c.reg(6),c.reg(7))!=(source,META+8,RING+0x2C0,RING)
            or type(irq.depth) is not int or irq.depth!=1):
        fail('exact native selector ThumbSVC frame/base/gate')
    lib._image()
    for address,extent in CODE+(THIRD_CODE if third or parameter else SECOND_CODE if second else ())+(SECOND_NATIVE_CODE if native_second and not parameter else ())+(PARAMETER_CODE if parameter else ()):
        lib._original(address,extent)
    lib._ram(0x660,12,'selector native TCB geometry');lib._ram(0x2D30,8,'selector current task')
    lib._ram(stack,size,'selector declared task stack');lib._ram(sp,max(frame)+4,'selector sparse ancestry')
    lib._ram(start,end-start,'selector allocated owned queue');lib._ram(META,0x12,'selector cursor/count metadata')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized ordinary current TCB')
    lib._ram(tcb,0x40,'selector current TCB')
    if parameter:
        payload=m.read(sp+0x20,2*count)
        packet=tuple(int.from_bytes(payload[i:i+2],'little') for i in range(0,2*count,2))
        if not parameter_packet_valid(packet):fail('native parameter header/count/uint16 words')
        def original_bl(return_address,target,label):
            call=(return_address&~1)-4
            if not return_address&1 or not 0x03800000<=call<0x04000000-3:
                fail(f'original native {label} caller range')
            lib._original(call,4)
            code=m.read(call,4);first,last=int.from_bytes(code[:2],'little'),int.from_bytes(code[2:],'little')
            displacement=((first&0x7FF)<<12)|((last&0x7FF)<<1)
            if displacement&0x400000:displacement-=0x800000
            if first&0xF800!=0xF000 or last&0xF800!=0xF800 or call+4+displacement!=target:
                fail(f'initialized original BL ancestry into native {label}')
        if count==2:
            # B27B74 retains its bool mode in saved R4; the constructor retains
            # only the low input byte. Do not reopen the original resource.
            original_bl(u32(sp+0x24),0x03B2BE5A,'0243 constructor')
            original_bl(u32(sp+0x34),0x03B27B74,'bool parameter wrapper')
            mode=u32(sp+0xC)
            if mode not in (0,1) or packet[1]>>8!=(0xE0|mode):
                fail('native0243 bool mode and payload high byte')
        else:
            lib._ram(0x03163B34,4,'initialized native035E shadow')
            if m.read(0x03163B34,4)!=payload[2:]:fail('native035E shadow/local copy changed')
            parent=u32(sp+0x2C)
            original_bl(parent,0x03B2BEF6,'035E shadow-copy producer')
            if parent==0x03B27D59:
                outer=u32(sp+0x44)
                original_bl(outer,0x03B27D1E,'row selector')
                if outer==0x03B27E25:
                    if sp+0x60>stack+size-12 or (u32(sp+0x34),u32(sp+0x5C))!=(4,0x03B27F39):
                        fail('native active-mode4 parent ancestry')
    if (u32(tcb+0x18)!=stack or u32(tcb+0x1C)!=size or u32(stack)!=entry or (second or third or parameter) and tcb!=SECOND_TCB
            or any(stack<a+n and a<stack+size for a,_,n in COPY_RANGES)
            or any(u32(sp+offset)!=value for offset,value in frame.items())
            or m.read(sp+0x20,len(payload))!=payload):fail('native fixed packet and initialized sparse caller ancestry')
    if (tuple(u32(META+o) for o in (0,4,8,12))!=(end,start,end,END)
            or m.read(META+16,2)!=bytes((commands,0)) or m.read(start,end-start)!=(payload if parameter else THIRD_PAYLOAD if third else PAYLOAD if second else b'\x2B\x01'+PAYLOAD)):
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
