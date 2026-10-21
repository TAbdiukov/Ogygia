"""Stored configuration0810, with a virtual zero reset.

Stateless module: no Board field/class, new state graph node or old-checkpoint
schema change. Original mask/set/store runs; no physical/SIM status is claimed.
"""
POLICY='ot756-pin0810-stored-uint16-virtual-zero-v2'
ADDRESS,BASE=0x06000810,0x06000800
READ,WRITE,LR=0x03B46586,0x03B46590,0x03B47753
STACK,SIZE,ENTRY=0x0314C524,0x3E8,0x03B476DD
SP=STACK+SIZE-0x58
FRAME_WORDS={4:LR,0x4C:0x03B80EF3}
CODE=((0x03B46582,0x66),(0x03B476DC,0xC4),(0x03B8492C,0x10),
      (0x03B80ED8,0x20))


def owns_site(machine,address):
    return type(address) is int and address==ADDRESS


def read(machine,address,width):
    from phoneemu.errors import Trap
    if not owns_site(machine,address):raise Trap('OT756 unknown pin810 configuration register')
    return machine.board._stored_read(address,width)


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    if not owns_site(machine,address):raise Trap('OT756 unknown pin810 configuration register')
    machine.board._storage_guard(address,width,write=True,value=value)
    machine.board.configuration[ADDRESS]=value
