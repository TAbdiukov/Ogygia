"""Known ARM CP14 output instruction with a virtual immediate drain.

The recognized MCR consumes opaque R0 at any executable mapped ARM address.
Application buffers, formatting, polls, locks and returns remain native; no
caller, task, stack, packet interpretation or receive value is supplied.
Other coprocessor instructions retain the backend's normal diagnostics.
"""
from phoneemu.errors import Trap

POLICY='ot756-cp14-output-opcode-immediate-drain-v4'
# Original leaf and callers are evidence/fixture anchors, not admission lists.
ENTRY,SITE,WORD=0x03FC9678,0x03FC967C,0xEE010E10
CALLS=(0x03FC94C0,0x03FC94EC,0x03FC94FA,0x03FC9508,
       0x03FC953E,0x03FC954C,0x03FC9572,0x03FC9580,0x03FC9596)
RETURNS=frozenset(call+5 for call in CALLS)
ARM_MODES=frozenset((0x10,0x11,0x12,0x13,0x17,0x1B,0x1F))


def owns_site(address):
    """Historical leaf anchor; runtime routing uses recognizes()."""
    return type(address) is int and address==SITE


def recognizes(machine,address,width):
    # No speculative device reads: only complete readable executable mappings
    # can contain an instruction. Recognition does not consume R0 or data RAM.
    if (type(address) is not int or address&3 or not 0<=address<=(1<<32)-4
            or type(width) is not int or width!=4 or machine.cpu.cpsr&0x20):
        return False
    end=address+4
    for region in machine.memory.descriptors:
        if (region.base<=address and end<=region.base+region.size
                and 'r' in region.permissions and 'x' in region.permissions):
            return machine.read(address,4)==WORD.to_bytes(4,'little')
    return False


def prepare(machine,address,width):
    from .rom_library import RomLibrary
    from .board import Board
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library
    def fail(reason):raise Trap(f'OT756 CP14 output instruction {reason}; {m.context()}')
    if (type(b) is not Board or b.machine is not m
            or type(lib) is not RomLibrary or lib.machine is not m
            or c.reg(15)!=address or c.cpsr&0x1F not in ARM_MODES
            or m.device_transaction is not None or m.pending is not None
            or not recognizes(m,address,width)):
        fail('known mapped ARM MCR required without a foreign transaction or assist')
    lib._image()
    return dict(registers=tuple(c.reg(i) for i in range(16)),cpsr=c.cpsr)


def apply(machine,packet):
    if (type(packet) is not dict or set(packet)!={'registers','cpsr'}
            or type(packet['registers']) is not tuple or len(packet['registers'])!=16
            or any(type(v) is not int or not 0<=v<1<<32 for v in packet['registers'])
            or type(packet['cpsr']) is not int or not 0<=packet['cpsr']<1<<32
            or prepare(machine,packet['registers'][15],4)!=packet):
        raise Trap('OT756 CP14 output instruction typed prepare/apply context changed')
    machine.trace('debug_channel','virtual_word',word=packet['registers'][0],
                  caller=packet['registers'][14],policy=POLICY,physical_completion=False)
    # MCR changes no GPR or flags. The following guest instruction remains native.
    machine.cpu.set_reg(15,(packet['registers'][15]+4)&0xFFFFFFFF)
