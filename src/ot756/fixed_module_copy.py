"""Owned bounded task3003 allocated-object name setter copy proof."""
from . import fixed_global_fill as fill

CALLER,BRIDGE=0x02ED23E8,0x02ED19B4
PARENT=0x032F5320
# Historical3003 fixture catalog, not the SDK authorization table.
# Saved return: immutable original source, payload count, native pointer field.
ROM_NAMES={0x02ECA9E5:(0x02ECAA84,10,PARENT+0x10),
           0x02ECA9EF:(0x02ECAA90,10,PARENT+0x14),
           0x02ECA9F9:(0x02ECAA9C,10,PARENT+8),
           0x02ECAA03:(0x02ECAAA8,10,PARENT+0xC),
           0x02ECAA0D:(0x02ECAAB4,7,PARENT+0x20),
           0x02ECAA17:(0x02ECAABC,7,PARENT+0x24)}


def validate(library,operation,destination,source,count,sp):
    from .native_sdk_memory import name_copy
    return name_copy(library,operation,destination,source,count,sp)
