"""Finite native channel-zero command pulses, without a peripheral result.

Original BB9518, timeout-cleanup and terminal helpers write0200/0100, delay through
the existing counter and release their IRQ gate. This stateless command
observation changes no backing,
power state, IRQ, clock, card-presence input or subsequent C300 bus contract.
"""
POLICY='ot756-native-card-channel-command-pulse-observation-v2'
BASE,WRITE,LR=0x06000800,0x03BB9524,0x03B46237
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
SP=STACK+SIZE-0xF8
CLEANUP_SP,NESTED_SP=STACK+SIZE-0xD0,STACK+SIZE-0xE0
TERMINAL_SP=STACK+SIZE-0xE8
# command, SP, live LR, BASE register, gate-base register
OPERATIONS={0x03BB953E:(0x100,TERMINAL_SP,0x03B44B97,1,4),
    WRITE:(0x200,SP,LR,1,4),
    0x03BB9612:(0x200,CLEANUP_SP,0x03B4541D,1,5),
    0x03BB95A4:(0x200,NESTED_SP,0x03BB9C01,6,4),
    0x03BB95F4:(0x100,NESTED_SP,0x03BB9C01,6,4)}
WORDS={TERMINAL_SP:((0,0),(4,0x03B44B97),(0xC,0x03B42B83),(0x24,0x03B4335B),
                    (0x44,0x03B7C835),(0x4C,0x1B251),(0x64,0x1B37B),
                    (0x7C,0x03B5D6B5),(0x84,0x03B3D7E3)),
    SP:((0,0),(4,LR),(0x14,0x03B453CD)),
    CLEANUP_SP:((0xC,0x03B4541D),(0x1C,0x03B45585),(0x2C,0x03B7C835),
                (0x34,0x1B251),(0x4C,0x1B37B),(0x64,0x03B5D6B5),(0x6C,0x03B3D7E3)),
    NESTED_SP:((0,0),(0xC,0x03BB9637),(0x1C,0x03B4541D),(0x2C,0x03B45585),
               (0x3C,0x03B7C835),(0x44,0x1B251),(0x5C,0x1B37B),
               (0x74,0x03B5D6B5),(0x7C,0x03B3D7E3))}
CODE=((0x03BB9532,0x1A),(0x03B44B90,8),(0x03B42B70,0x12),(0x03B43350,0xC),
      (0x03BB9764,8),(0x03BB9602,0x36),(0x03BB9572,0x90),(0x03B45410,0x50),
      (0x03B45564,0x40),(0x03B456E0,8),(0x03B7C828,0xE),(0x03B6AD7C,6),
      (0x123F0,0x10),(0x1B24C,8),(0x1B376,8),(0x03B5D6AE,0x10),(0x03B3D7DE,8),
      (0x03BB9518,0x1A),(0x03BB9730,8),(0x03B46226,0x22),
      (0x03B464AC,8),(0x03B4532A,0xE6),(0x03B8490C,0x10),
      (0x03B3D6A0,4),(0x03BB9BEE,0x14),(0x03BB9BB8,0x36),
      (0x03BB9C2C,4))


def owns_site(machine,address):
    # Existing synthetic cold-power fixtures need only their context API.
    return type(address) is int and address==BASE and machine.context()['pc'] in OPERATIONS


def write(machine,address,width,value):
    from phoneemu.errors import Trap
    from .board import Board
    from .power import PowerControl
    from .aux_serial_config import AuxSerialConfig,OPERATIONS as AUX_OPERATIONS
    from .rom_library import RomLibrary
    from .interrupts import InterruptController
    from .machine import COPY_RANGES
    m=machine;c=m.cpu;b=m.board;lib=m.rom_library;power=b.power;aux=b.aux_serial_config
    def fail(why):raise Trap(f'OT756 native card-channel command pulse {why}; {m.context()}')
    operation=OPERATIONS.get(c.reg(15))
    if operation is None:fail('unknown native command pulse site')
    command,sp,lr,base_register,gate_register=operation
    if (type(b) is not Board or b.machine is not m or type(lib) is not RomLibrary or lib.machine is not m
            or type(power) is not PowerControl or power.machine is not m
            or type(aux) is not AuxSerialConfig or aux.machine is not m
            or type(b.interrupts) is not InterruptController
            or type(address) is not int or type(width) is not int or (address,width)!=(BASE,2)
            or type(value) is not int or value!=command
            or c.cpsr&0x3F!=0x33 or (c.reg(14),c.reg(13),c.reg(10))!=(lr,sp,STACK)
            or (c.reg(0),c.reg(base_register),c.reg(gate_register))!=(command,BASE,0x060028C0)
            or type(b.interrupts.depth) is not int or b.interrupts.depth!=1 or m.remapped is not True
            or m.pending is not None
            or type(b.configuration) is not dict or b.configuration.get(BASE)!=0x14
            or power.phase!='idle' or power.owner is not None or power.pending is not None
            or aux.step!=len(AUX_OPERATIONS) or aux.owner is not None):
        fail('exact ordinary1007/channel-zero STRH and native gate/idle peers')
    if sp==CLEANUP_SP and c.reg(4)!=0:fail('native channel-zero cleanup argument changed')
    lease=m.device_transaction
    if lease is not None and (type(lease) is not tuple or len(lease)!=3 or lease[0] is not b
            or type(lease[1]) is not int or type(lease[2]) is not int
            or (lease[1],lease[2])!=(BASE,BASE+2)):
        fail('no foreign transaction; exact current Board halfword lease only')
    aux._structure()
    try:power.validate_state()
    except ValueError as error:fail(str(error))
    lib._image()
    for start,count in CODE:lib._original(start,count)
    lib._ram(0x660,12,'channel-command native task pool');lib._ram(0x2D30,8,'channel-command current task')
    u32=m.u32;tcb=u32(0x2D30)
    if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
        fail('initialized current TCB outside native IRQ')
    lib._ram(tcb,0x40,'channel-command current TCB');lib._ram(STACK,SIZE,'channel-command task1007 stack')
    if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
            or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
            or any(u32(sp+o)!=v for o,v in WORDS[sp])):
        fail('declared1007 profile and initialized channel-zero sparse callers')
    m.trace('card_channel','command_pulse',command=value,policy=POLICY,
            hardware_effect='UNKNOWN; no status, IRQ, clock or SIM input supplied')
