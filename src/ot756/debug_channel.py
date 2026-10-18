"""Bounded original CP14 output leaf with a virtual immediate drain.

The coprocessor consumes opaque R0 at the exact original MCR. Nine original
Thumb BL call sites reach its BXPC wrapper. Native packet selection, formatting,
polls, locks and returns execute; no packet data, task ABI or receive value is
supplied or inspected by this hardware endpoint.
"""
from phoneemu.errors import Trap

POLICY='ot756-original-cp14-output-leaf-immediate-drain-v3'
ENTRY,SITE,WORD=0x03FC9678,0x03FC967C,0xEE010E10
CALLS=(0x03FC94C0,0x03FC94EC,0x03FC94FA,0x03FC9508,
       0x03FC953E,0x03FC954C,0x03FC9572,0x03FC9580,0x03FC9596)
RETURNS=frozenset(call+5 for call in CALLS)


def owns_site(address):return type(address) is int and address==SITE


def prepare(machine,address,width):
    from phoneemu.firmware import FirmwareImage
    from .rom_library import RomLibrary
    from .board import Board
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library
    def fail(reason):raise Trap(f'OT756 native CP14 output leaf {reason}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(lib) is not RomLibrary or lib.machine is not m
            or type(address) is not int or address!=SITE or type(width) is not int or width!=4
            or c.reg(15)!=SITE or c.cpsr&0x3F!=0x13 or c.reg(14) not in RETURNS
            or m.device_transaction is not None or m.pending is not None):
        fail('exact original ARM/SVC MCR/caller and no foreign transaction')
    image=m.firmware
    if (type(image) is not FirmwareImage or type(image.data) is not bytes or image.data is not image.file_data):
        fail('canonical immutable original image owner required')
    lib._image();lib._original(ENTRY,12)
    if int.from_bytes(m.read(SITE,4),'little')!=WORD:fail('original CP14 MCR opcode changed')
    call=(c.reg(14)&~1)-4
    raw=lib._original(call,4)
    hi,lo=int.from_bytes(raw[:2],'little'),int.from_bytes(raw[2:],'little')
    delta=((hi&0x7FF)<<12)|((lo&0x7FF)<<1)
    if hi&0x400:delta-=1<<23
    if hi&0xF800!=0xF000 or lo&0xF800!=0xF800 or call+4+delta!=ENTRY:
        fail('original finite Thumb BL does not target the BXPC wrapper')
    sp=c.reg(13)
    if type(sp) is not int or sp&3:fail('native stack must be word aligned')
    lib._ram(sp,4,'native CP14 call stack')
    if (not any(r.base<=sp<sp+4<=r.base+r.size and 'r' in r.permissions and 'w' in r.permissions
                for r in m.memory.descriptors)
            or any(sp<a+n and a<sp+4 for a,_,n in COPY_RANGES)):
        fail('ordinary readable/writable stack cannot overlap copied code')
    # Neither SP contents nor R0's application meaning is an input to MCR.
    return dict(registers=tuple(c.reg(i) for i in range(16)),cpsr=c.cpsr)


def apply(machine,packet):
    if (type(packet) is not dict or set(packet)!={'registers','cpsr'}
            or type(packet['registers']) is not tuple or len(packet['registers'])!=16
            or any(type(v) is not int or not 0<=v<1<<32 for v in packet['registers'])
            or type(packet['cpsr']) is not int or not 0<=packet['cpsr']<1<<32
            or prepare(machine,SITE,4)!=packet):
        raise Trap('OT756 native CP14 output leaf typed prepare/apply context changed')
    machine.trace('debug_channel','virtual_word',word=packet['registers'][0],
                  caller=packet['registers'][14],policy=POLICY,physical_completion=False)
    # MCR changes no GPR or flags. The original following ARM BXLR executes.
    machine.cpu.set_reg(15,SITE+4)
