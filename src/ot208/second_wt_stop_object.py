"""Second playing-stop identity from native registration and retained sources.

No object address is supplied or whitelisted. The same first-stop allocation
has the already recorded Wood start; later checks retain pre-store R4.
"""
import struct

from phoneemu.errors import Trap
from .wt_stop_object import object_address as captured_object,followup_object,REGISTRY


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 second WT registered handle: '+detail)


def object_address(owner):
    address=captured_object(owner)
    expected=followup_object(owner._first(),live=False)
    _guard(address==expected,'current/pre-store object differs from the sealed first-stop Wood allocation')
    return address


def validate_registered(owner,address):
    _guard(owner._ordinary(0xE5D8+31,1)==b'\x1F'
        and owner._ordinary(0x40005FA4+31*12,12)==struct.pack('<3I',31,0x080E9BAD,0x08230CFC)
        and owner._u16(0xFC90)==19 and owner._u32(0xFC80)==0x080DCBB1
        and owner._u32(0xFC98)==0 and owner._u32(0xFC00)==0x080DCD15
        and owner._u32(REGISTRY)==address,
        'installed CIRQ31/WT19/HISR/task registration lost the actual captured object')
    _guard(owner._ordinary(address+8,0x20)==struct.pack('<8I',
            0,0,0x7FFFFFFF,0x1C54C,0x081B58D9,0x1C9EC,0x0813D2F9,0x0813D36D)
        and owner._u16(address+0x28)==1
        and owner._ordinary(0x1C9EC,12)==struct.pack('<3I',0x082929AC,0x84,1)
        and owner._ordinary(0x1C54C+0x234,64)==bytes(64),
        'actual registered playing Wood object, callbacks, parameters or channel state changed')
