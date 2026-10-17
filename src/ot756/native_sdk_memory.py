"""Owned native SDK allocator/setter memory imports across declared tasks.

No allocator result, application field, callback or scheduler state is written.
"""
PROFILE,PROFILE_SIZE=0x03B848CC,0x200
MODULE,MODULE_SIZE=0x032F3650,0x80C
SLOTS,STRIDE,QUANTITY=0x032F3664,0x38,35
CODE=((0x02ED2228,0x88),(0x02ED23C0,0x54),(0x02EC06D8,0x14),
      (0x02ED1C4C,0x10),(0x02ED19B4,0x10),(0x10E8C,0x3C))


def caller(library,saved_return,target):
    if type(saved_return) is not int or not saved_return&1:
        library._fail('SDK parent must retain an original Thumb BL return')
    pc=(saved_return&~1)-4;code=library._original(pc,4)
    a,b=int.from_bytes(code[:2],'little'),int.from_bytes(code[2:],'little')
    delta=((a&0x7FF)<<12)|((b&0x7FF)<<1)
    if a&0x400:delta-=1<<23
    if a&0xF800!=0xF000 or b&0xF800!=0xF800 or pc+4+delta!=target:
        library._fail('SDK nearest original caller does not call the native routine')


def owner(library,sp,extent):
    from .rom_library import RomLibrary
    from .machine import COPY_RANGES
    m=library.machine;c=m.cpu
    fail=lambda why:library._fail('native SDK memory '+why)
    if (type(library) is not RomLibrary or getattr(m,'rom_library',None) is not library
            or m.remapped is not True or m.device_transaction is not None
            or type(sp) is not int or sp&3 or c.reg(13)!=sp or c.cpsr&0x3F!=0x33):
        fail('typed library/current aligned ThumbSVC frame')
    library._image();library._nor(0x02ED1C4C,0x10)
    try:library.validate_state()
    except ValueError as error:fail('retired import accounting: '+str(error))
    for a,n in (*CODE,(PROFILE,PROFILE_SIZE)):library._original(a,n)
    library._ram(0x660,12,'native TCB geometry');library._ram(0x2D30,4,'native current TCB')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,0x32,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40):fail('initialized native TCB pool')
    library._ram(tcb,0x40,'current native TCB')
    base,size=u32(tcb+0x18),u32(tcb+0x1C)
    table=m.firmware.data[PROFILE-0x03000000:PROFILE-0x03000000+PROFILE_SIZE]
    matches=[o for o in range(0,len(table),16)
             if int.from_bytes(table[o+4:o+8],'little')==size
             and int.from_bytes(table[o+8:o+12],'little')==base]
    if len(matches)!=1 or c.reg(10)!=base or not base<=sp<sp+extent<=base+size:
        fail('current frame/R10 must fit one exact immutable native task profile')
    library._ram(base,size,'declared profile stack');library._ram(MODULE,MODULE_SIZE,'fixed SDK module')
    if (any(base<a+n and a<base+size for a,_,n in COPY_RANGES)
            or base<tcb+0x40 and tcb<base+size
            or base<MODULE+MODULE_SIZE and MODULE<base+size):fail('stack overlaps module/TCB/copied backing')
    entry=u32(base)
    if not entry or not entry&1 and entry&3:fail('native task entry alignment')
    library._original(entry&~1,2 if entry&1 else 4)
    if m.read(MODULE,1)!=b'\1':fail('native initialized SDK module required')
    return base,base+size


def slot_fill(library,operation,caller_pc,destination,source,count,sp):
    m=library.machine;c=m.cpu
    owner(library,sp,0x10)
    if (operation!='fill8' or caller_pc!=0x02ED2254 or any(type(v) is not int for v in (destination,source,count))
            or source!=0 or count!=STRIDE or not SLOTS<=destination<SLOTS+STRIDE*QUANTITY
            or (destination-SLOTS)%STRIDE or c.reg(15)!=0x10E9A or c.reg(14)!=caller_pc+5
            or c.reg(3)!=0x0400EC11 or c.reg(12)!=0x10E99 or c.reg(4)!=destination or c.reg(5)!=SLOTS):
        library._fail('SDK exact native selected-slot fill tuple')
    caller(library,m.u32(sp+0xC),0x02ED2228)
    index=(destination-SLOTS)//STRIDE
    if (m.read(destination+0x2B,1)[0]&1
            or any(not m.read(SLOTS+i*STRIDE+0x2B,1)[0]&1 for i in range(index))):
        library._fail('SDK native first-free slot/preceding allocation bits')


def name_copy(library,operation,destination,source,count,sp):
    m=library.machine;c=m.cpu
    base,end=owner(library,sp,0x18);record=c.reg(5)
    if (operation!='copy8' or any(type(v) is not int for v in (destination,source,count))
            or not SLOTS<=record<SLOTS+STRIDE*QUANTITY or (record-SLOTS)%STRIDE
            or destination!=record+0x2D or not 1<=count<=10
            or c.reg(15)!=0x10E8E or c.reg(14)!=0x02ED23ED or c.reg(3)!=0x0400E769
            or c.reg(12)!=0x10E8D or c.reg(4)!=count or c.reg(6)!=source or c.reg(7)!=MODULE+8
            or not m.read(record+0x2B,1)[0]&1):library._fail('SDK exact native allocated-slot name tuple')
    parent=m.u32(sp+0x14);caller(library,parent,0x02ED23C0)
    if parent==0x02ED229B:
        index=(record-SLOTS)//STRIDE
        expected=bytes((0x30+index//10,0x30+index%10,0))
        if (source!=sp+0x18 or count!=2 or sp+0x28>end or not base<=source<source+3<=end
                or m.read(source,3)!=expected):library._fail('SDK initialized allocator decimal-local source')
        caller(library,m.u32(sp+0x24),0x02ED2228)
    else:
        extent=count+(count<10)
        if not (0x03800000<=source<source+extent<=0x04000000
                or 0x02EC0000<=source<source+extent<=0x03000000):
            library._fail('SDK other setter sources require canonical immutable ROM')
        library._original(source,extent)
        data=m.read(source,extent)
        if not all(data[:count]) or count<10 and data[count]!=0:
            library._fail('SDK original strlen/clamp source prefix is inconsistent')
