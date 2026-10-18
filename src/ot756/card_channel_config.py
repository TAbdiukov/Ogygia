"""Native card-channel configuration and clock-clear register bank; physical role unknown.

Seed once from the completed auxiliary initializer's immutable scalar snapshot.
Original helpers compute every store and the CLOCK8 read/mask/store. This bank
supplies no status, FIFO byte, IRQ, card-presence input or reset completion.
"""
from phoneemu.errors import Trap

POLICY='ot756-native-card-channel-stored-bank-v2'
C300,C30C,C310,C31C,CLOCK8=0x0600C300,0x0600C30C,0x0600C310,0x0600C31C,0x06000008
OLD_REGISTERS=(C300,C310,C31C,CLOCK8)
REGISTERS=(C300,C30C,C310,C31C,CLOCK8)
STACK,SIZE,ENTRY=0x0314BC28,0x640,0x03B3D6A1
CONFIG_SP,RESET_SP=STACK+SIZE-0x104,STACK+SIZE-0x100
ACTIVATE_SP=STACK+SIZE-0xB8
CLEANUP_SP,NESTED_SP=STACK+SIZE-0xD0,STACK+SIZE-0xE0
CLOCK_CLEAR_SP=STACK+SIZE-0xE8
# kind, address, liveLR, SP, address-base register/value, source register
OPERATIONS={
    0x03B42AEC:('read',CLOCK8,0x03B42B79,CLOCK_CLEAR_SP,0,0x06000000,None),
    0x03B42AF2:('write',CLOCK8,0x03B42B79,CLOCK_CLEAR_SP,0,0x06000000,1),
    0x03BB962E:('write',C30C,0x03BB9C01,CLEANUP_SP,1,C300,0),
    0x03BB95DC:('write',C300,0x03BB9C01,NESTED_SP,3,C300,0),
    0x03BB95EE:('write',C30C,0x03BB9C01,NESTED_SP,3,C300,0),
    0x03BB9514:('write',C300,0x03B454F9,ACTIVATE_SP,1,C300,0),
    0x03BB9A26:('write',C300,0x03B46241,CONFIG_SP,1,C300,2),
    0x03BB9A2E:('write',C310,0x03B46241,CONFIG_SP,1,C300,0),
    0x03BB9A38:('write',C31C,0x03B46241,CONFIG_SP,1,C300,0),
    0x03BB949E:('write',C300,0x03B46247,RESET_SP,4,C300,0),
    0x03BB94A4:('write',C300,0x03B46247,RESET_SP,4,C300,0),
    0x03BB94AE:('write',C300,0x03B46247,RESET_SP,4,C300,0),
    0x03BB94C4:('write',C300,0x03BB9C01,RESET_SP,4,C300,0),
    0x03BB94D8:('write',C300,0x03BB9C01,RESET_SP,4,C300,0),
    0x03BB94DE:('read',CLOCK8,0x03BB9C01,RESET_SP,1,0x06000000,None),
    0x03BB94E2:('write',CLOCK8,0x03BB9C01,RESET_SP,1,0x06000000,0),
    0x03BB94FC:('write',C31C,0x03BB9C01,RESET_SP,4,C300,0),
}
CODE=((0x03B42AB8,0x3E),(0x03B42AF6,0x84),(0x03B42DD4,0x18),
      (0x03B4328A,0xD2),(0x03BB9764,8),(0x03BB9602,0x36),(0x03BB9572,0x90),(0x03B45410,0x50),
      (0x03B45564,0x40),(0x03B456E0,8),
      (0x03BB9500,0x18),(0x03B454DE,0x1A),(0x03B456E0,4),
      (0x03B7C828,0xE),(0x03B6AD7C,6),(0x123F0,0x10),(0x1B24C,8),
      (0x1B376,8),(0x03B5D6AE,0x10),(0x03B3D7DE,8),
      (0x03BB98D4,0x168),(0x03BB9B24,0x28),(0x03BB948C,0x74),
      (0x03BB9730,0x24),(0x03B46226,0x22),(0x03B464AC,8),
      (0x03B453C2,0xE),(0x03B8490C,0x10),(0x03B3D6A0,4),
      (0x03BB9BEE,0x14),(0x03BB9BB8,0x36),(0x03BB9C2C,4))


class CardChannelConfig:
    def __init__(self,machine):
        self.machine=machine
        self.initialized=False
        self.configuration={}
        self._restore_c30c=False  # Excluded host-only schema receipt; never archived.

    @staticmethod
    def handles(address):return type(address) is int and address in REGISTERS

    def owns_site(self,address):
        if not self.handles(address):return False
        operation=OPERATIONS.get(self.machine.context()['pc'])
        return operation is not None and operation[1]==address

    def _fail(self,why):raise Trap(f'OT756 native card-channel register bank {why}; {self.machine.context()}')

    def _attachment(self):
        from .board import Board
        b=getattr(self.machine,'board',None)
        if type(b) is not Board or b.machine is not self.machine or getattr(b,'card_channel_config',None) is not self:
            self._fail('typed Board/component ownership changed')
        return b

    def _seed(self):
        from .aux_serial_config import AuxSerialConfig,OPERATIONS as AUX_OPERATIONS
        b=self._attachment();aux=b.aux_serial_config
        if type(aux) is not AuxSerialConfig or aux.machine is not self.machine:
            self._fail('typed completed auxiliary initializer required')
        aux._structure()  # Scalar-only; completed frames are never reopened.
        if aux.step!=len(AUX_OPERATIONS) or aux.owner is not None:
            self._fail('auxiliary initialization must be fully retired')
        return {address:aux.configuration[address] for address in REGISTERS}

    def _structure(self):
        self._attachment()
        if (set(vars(self))!={'machine','initialized','configuration','_restore_c30c'}
                or self._restore_c30c is not False or type(self.initialized) is not bool or type(self.configuration) is not dict):
            self._fail('invalid stored bank schema')
        if not self.initialized:
            if self.configuration:self._fail('uninitialized bank contains data')
            return
        if (set(self.configuration)!=set(REGISTERS)
                or any(type(a) is not int or type(v) is not int or not 0<=v<=0xFFFF
                       for a,v in self.configuration.items())):
            self._fail('stored bank must contain exactly five typed halfwords')
        self._seed()

    def _complete_legacy_restore(self):
        """Consume only the adapter's prevalidated, replacement-local receipt."""
        self._attachment()
        if self._restore_c30c is False:return
        if (self._restore_c30c is not True
                or set(vars(self))!={'machine','initialized','configuration','_restore_c30c'}
                or type(self.initialized) is not bool or type(self.configuration) is not dict):
            self._fail('invalid four-register restore receipt')
        if self.initialized:
            if (set(self.configuration)!=set(OLD_REGISTERS)
                    or any(type(a) is not int or type(v) is not int or not 0<=v<=0xFFFF
                           for a,v in self.configuration.items())):
                self._fail('legacy restore must retain exactly four typed stored values')
            seed=self._seed()  # Typed Aux29 immutable snapshot; no CPU/frame/time read.
            restored=dict(self.configuration)
            restored[C30C]=seed[C30C]
            self.configuration=restored
        elif self.configuration:
            self._fail('legacy uninitialized bank must stay empty')
        self._restore_c30c=False

    def _source(self,kind,address,width,value=None):
        from .rom_library import RomLibrary
        from .interrupts import InterruptController
        from .power import PowerControl
        from .machine import COPY_RANGES
        self._structure();m=self.machine;c=m.cpu;b=m.board;lib=getattr(m,'rom_library',None)
        operation=OPERATIONS.get(c.reg(15))
        if (type(lib) is not RomLibrary or lib.machine is not m
                or type(address) is not int or type(width) is not int or width!=2
                or operation is None or operation[:2]!=(kind,address)):
            self._fail('only finite original halfword configuration/reset accesses')
        _,_,lr,sp,base_reg,base,source_reg=operation
        if (c.cpsr&0x3F!=0x33 or (c.reg(14),c.reg(13),c.reg(10),c.reg(base_reg))!=(lr,sp,STACK,base)
                or m.remapped is not True or m.pending is not None
                or type(b.interrupts) is not InterruptController
                or type(b.interrupts.depth) is not int or b.interrupts.depth!=0
                or type(b.power) is not PowerControl or b.power.machine is not m
                or b.power.phase!='idle' or b.power.owner is not None or b.power.pending is not None):
            self._fail('exact ordinary1007 helper/frame/gate and idle cold-power owner')
        if sp==CLEANUP_SP and c.reg(4)!=0:self._fail('native channel-zero cleanup argument changed')
        if kind=='write' and (type(value) is not int or not 0<=value<=0xFFFF
                              or value!=(c.reg(source_reg)&0xFFFF)):
            self._fail('original STRH source halfword changed')
        lease=m.device_transaction
        if lease is not None and (kind!='write' or type(lease) is not tuple or len(lease)!=3
                or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                or (lease[1],lease[2])!=(address,address+2)):
            self._fail('no foreign transaction; exact Board STRH lease only')
        seed=self._seed();lib._image()
        for start,count in CODE:lib._original(start,count)
        lib._ram(0x660,12,'card-bank native task pool');lib._ram(0x2D30,8,'card-bank current task')
        u32=m.u32;tcb=u32(0x2D30)
        if ((u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
                or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or m.read(0x2D35,1)!=b'\0'):
            self._fail('initialized current TCB outside native IRQ')
        lib._ram(tcb,0x40,'card-bank current TCB');lib._ram(STACK,SIZE,'card-bank native task1007 stack')
        words={CLOCK_CLEAR_SP:((0xC,0x03B42B79),(0x24,0x03B4335B),(0x44,0x03B7C835),
                              (0x4C,0x1B251),(0x64,0x1B37B),(0x7C,0x03B5D6B5),(0x84,0x03B3D7E3)),
               CONFIG_SP:((0,0),(0x10,0x03B46241),(0x20,0x03B453CD)),
               RESET_SP:((0,0),(0xC,0x03B46247),(0x1C,0x03B453CD)),
               ACTIVATE_SP:((0x14,0x03B7C835),(0x1C,0x1B251),(0x34,0x1B37B),
                            (0x4C,0x03B5D6B5),(0x54,0x03B3D7E3)),
               CLEANUP_SP:((0xC,0x03B4541D),(0x1C,0x03B45585),(0x2C,0x03B7C835),
                           (0x34,0x1B251),(0x4C,0x1B37B),(0x64,0x03B5D6B5),(0x6C,0x03B3D7E3)),
               NESTED_SP:((0,0),(0xC,0x03BB9637),(0x1C,0x03B4541D),(0x2C,0x03B45585),
                          (0x3C,0x03B7C835),(0x44,0x1B251),(0x5C,0x1B37B),
                          (0x74,0x03B5D6B5),(0x7C,0x03B3D7E3))}[sp]
        if (u32(tcb+0x18)!=STACK or u32(tcb+0x1C)!=SIZE or u32(STACK)!=ENTRY
                or any(STACK<a+n and a<STACK+SIZE for a,_,n in COPY_RANGES)
                or any(u32(sp+o)!=v for o,v in words)):
            self._fail('exact1007 profile and initialized sparse channel-zero caller chain')
        return seed

    def read(self,address,width):
        seed=self._source('read',address,width)
        if not self.initialized:self.configuration=seed;self.initialized=True
        return self.configuration[address]

    def write(self,address,width,value):
        seed=self._source('write',address,width,value)
        if not self.initialized:self.configuration=seed;self.initialized=True
        self.configuration[address]=value

    def validate_state(self):
        try:self._structure()
        except Trap as error:raise ValueError('Invalid OT756 card-channel stored bank') from error

    def summary(self):
        return dict(policy=POLICY,initialized=self.initialized,configuration=dict(self.configuration),
                    coverage='native configuration/reset/activation/cleanup and clock-clear halfwords only; no status, FIFO, IRQ or SIM result')
