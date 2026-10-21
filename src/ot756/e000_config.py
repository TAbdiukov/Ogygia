"""Seven stored E000 configuration registers, with virtual zero reset.

The seven original STRH0 instructions initialize configuration backing only.
Original branch selection, RAM state stores, calls and scheduling stay native.
"""
BASE=0x0600E000
STORES={0x03BB9D2A:BASE,0x03BB9D2C:BASE+4,0x03BB9D2E:BASE+0xC,
        0x03BB9D30:BASE+0x1C,0x03BB9D34:BASE+0x24,
        0x03BB9D36:BASE+0x28,0x03BB9D38:BASE+0x2C}
ADDRESSES=frozenset(STORES.values())
STACK,SIZE,ENTRY=0x0314C268,0x2BC,0x03B3E2FF
SP,LR=STACK+SIZE-0x40,0x03BB9D21
STATE=0x0315F66C
CODE=((0x03BB9D18,0x36),(0x03BB9FBC,8),(0x03BB906C,0x14),(0x03BB90B8,4),
      (0x03B37796,0xA),(0x03B76EC0,0x58),(0x03B3E2FE,0x24),(0x03B8491C,0x10))


def owns_site(machine,address):
    return type(address) is int and address in ADDRESSES


def read(machine,address,width):
    from phoneemu.errors import Trap
    if not owns_site(machine,address):raise Trap('OT756 unknown E000 configuration register')
    return machine.board._stored_read(address,width)


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if not owns_site(machine,address):raise Trap('OT756 unknown E000 configuration register')
    machine.board._storage_guard(address,width,write=True,value=value)
    machine.board.configuration[address]=value
