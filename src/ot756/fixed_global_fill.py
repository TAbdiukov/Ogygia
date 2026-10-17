"""Owned strict task3003 constructor and declared-task native slot fills.

No allocation, module initialization, callback or UI result is supplied here.
The existing RomLibrary ABI performs constructor and owned slot clears.
"""

CALLS={0x02ED21AE:(0x032F3664,0x7A8),0x02ED21B8:(0x032F3E0C,0x10)}
SLOT_CALLER=0x02ED2254
CALLERS=(*CALLS,SLOT_CALLER)
SLOT_BASE,SLOT_SIZE,SLOT_COUNT=0x032F3664,0x38,35
SLOT_RETURNS=(0x02ECA9AF,0x02ECA9B7,0x02ECA9BF,0x02ECA9C7,0x02ECA9CF,0x02ECA9D7)
BRIDGE=0x02ED1C4C
MODULE,MODULE_SIZE=0x032F3650,0x80C
STACK_BASE,STACK_SIZE,ENTRY=0x03150A18,0x320,0x03C60B8D
SP=STACK_BASE+STACK_SIZE-0x48
FRAME_WORDS={0xC:0x02ED2239,0x1C:0x02ECA9AF,0x2C:0x03C8371B,
             0x34:0x03C60BF9,0x3C:0x03B80EF3}
CODE=((0x02ED2198,0x44),(0x02ED2228,0x88),(0x02ECA998,0xD8),
      (BRIDGE,0x10),(0x03C8299C,0x10),(0x03C836F8,0x22),
      (0x03C60B8C,0x7C),(0x03B84A1C,0x10),(0x03B83CC0,4),
      (0x10E8C,0x3C))


def validate(library,operation,caller,destination,source,count,sp):
    """Pure admission for constructor calls or the exact native slot-clear caller."""
    if caller==SLOT_CALLER:
        from .native_sdk_memory import slot_fill
        return slot_fill(library,operation,caller,destination,source,count,sp)
    from ot756.flash_execute import FlashExecute
    from ot756.rom_library import RomLibrary
    m=library.machine;cpu=m.cpu
    fail=lambda why:library._fail('task3003 fixed-global fill '+why)
    if (type(library) is not RomLibrary or getattr(m,'rom_library',None) is not library
            or type(caller) is not int or caller not in CALLS or type(operation) is not str or operation!='fill8'
            or any(type(v) is not int for v in (destination,source,count,sp))
            or (destination,count)!=CALLS[caller] or source!=0 or sp!=SP
            or m.remapped is not True or m.device_transaction is not None
            or cpu.reg(15)!=0x10E9A or cpu.cpsr&0x3F!=0x33
            or cpu.reg(14)!=caller+5 or cpu.reg(3)!=0x0400EC11
            or cpu.reg(4)!=MODULE or cpu.reg(5)!=0x02EC09B5
            or cpu.reg(10)!=STACK_BASE or cpu.reg(12)!=0x10E99):
        fail('exact operation/arguments/original import/register lifetime')
    library._image()
    view=getattr(m,'flash_execute',None)
    if (type(view) is not FlashExecute or view.machine is not m
            or view.flash is not library.nor or view._mapped_flash is not library.nor
            or view._pending or view._ram_pending or view._crossing or view._retry is not None):
        fail('canonical protected execute owner or unfinished repair')
    view._idle()
    library._nor(BRIDGE,0x10)
    try:library.validate_state()
    except ValueError as error:fail('retired import accounting: '+str(error))
    for address,size in CODE:library._original(address,size)
    library._ram(STACK_BASE,STACK_SIZE,'task3003 declared stack')
    library._ram(MODULE,MODULE_SIZE,'native fixed module globals')
    library._ram(0x660,12,'native TCB pool geometry')
    library._ram(0x2D30,4,'native current TCB pointer')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,0x32,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40):
        fail('initialized native TCB pool/current owner')
    library._ram(tcb,0x40,'task3003 current TCB')
    if (u32(tcb+0x18)!=STACK_BASE or u32(tcb+0x1C)!=STACK_SIZE
            or u32(STACK_BASE)!=ENTRY
            or any(u32(sp+offset)!=value for offset,value in FRAME_WORDS.items())):
        fail('profile3003/entry/stack or original sparse caller returns')
    from ot756.machine import COPY_RANGES
    if (MODULE<STACK_BASE+STACK_SIZE and STACK_BASE<MODULE+MODULE_SIZE
            or any(MODULE<a+n and a<MODULE+MODULE_SIZE
                   or STACK_BASE<a+n and a<STACK_BASE+STACK_SIZE for a,_,n in COPY_RANGES)):
        fail('module/stack overlaps live copied backing')
    # The branch consumes only this preinitialization byte. Other header,
    # object payload and allocator state bytes are deliberately not inspected.
    if m.read(MODULE,1)!=b'\0':fail('original native module initialization flag is already set')
    if caller==0x02ED21B8:
        expected=dict(operation='fill8',destination=0x032F3664,source=0,count=0x7A8,
            size=0x7A8,caller=0x02ED21AE,return_address=0x02ED21B2,status=0)
        if not library.history or library.history[-1]!=expected:
            fail('second native fill must follow its completed first fill')
