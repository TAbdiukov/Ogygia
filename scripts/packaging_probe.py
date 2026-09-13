"""Standalone frozen-runtime probe; no firmware data is loaded."""
import sys
import struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_BLOCK
from unicorn.arm_const import *
print('PROBE START',sys.version,'frozen',getattr(sys,'frozen',False),flush=True)
u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
u.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
u.mem_map(0x1000,0x1000)
u.mem_map(0x1000000,0x100000)
u.mem_map(0x8000000,0x100000)
u.mem_write(0x1000,struct.pack('<5I',0xE4912004,0xE4802004,0xE1500003,0x3AFFFFFB,0xEAFFFFFE))
u.mem_write(0x1000000,b'abcdefgh'*(0x100000//8))
u.reg_write(UC_ARM_REG_R0,0x8000000)
u.reg_write(UC_ARM_REG_R1,0x1000000)
u.reg_write(UC_ARM_REG_R3,0x8100000)
u.reg_write(UC_ARM_REG_PC,0x1000)
u.hook_add(UC_HOOK_MEM_READ,lambda *args:None)
u.hook_add(UC_HOOK_BLOCK,lambda *args:None)
try:
    for i in range(12):
        print('BEFORE',i,hex(u.reg_read(UC_ARM_REG_PC)),hex(u.reg_read(UC_ARM_REG_R0)),flush=True)
        u.emu_start(u.reg_read(UC_ARM_REG_PC),0,count=100000)
        print('AFTER',i,hex(u.reg_read(UC_ARM_REG_PC)),hex(u.reg_read(UC_ARM_REG_R0)),flush=True)
    assert bytes(u.mem_read(0x8000000,0x100000)) == bytes(u.mem_read(0x1000000,0x100000))
    print('PROBE PASS',flush=True)
finally:
    print('PROBE FINALLY',flush=True)
