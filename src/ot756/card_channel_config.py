"""One current five-word card-controller bank, independent of callers.

The actual Aux29 initializer retains its transaction. Once retired its snapshot
seeds this authoritative bank; the byte transport observes subsequent stores.
No second shadow can override current controller configuration.
"""
from phoneemu.errors import Trap

POLICY='ot756-general-card-channel-stored-bank-v3'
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


def aux_owns(machine,address):
    """Select the real unfinished initializer before any generic endpoint.

    Failure of its selected read/store never falls through to storage/transport.
    Completed Aux history is immutable; it no longer owns the current bank.
    """
    from .aux_serial_config import AuxSerialConfig,OPERATIONS
    if type(address)is not int or address not in (0x06000800,0x0600C314,0x0600081C,*REGISTERS):
        return False
    aux=getattr(getattr(machine,'board',None),'aux_serial_config',None)
    if type(aux) is not AuxSerialConfig or aux.machine is not machine:
        raise Trap('OT756 card bank has a foreign auxiliary initializer')
    return (aux.owner is not None or aux.step!=len(OPERATIONS)) and aux.owns_site(address)


class CardChannelConfig:
    def __init__(self,machine):
        self.machine=machine
        self.initialized=False
        self.configuration={}
        self._restore_c30c=False

    @staticmethod
    def handles(address):return type(address) is int and address in REGISTERS

    def owns_site(self,address):
        return self.handles(address) and not aux_owns(self.machine,address)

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

    def read(self,address,width):
        return self.machine.board.card_channel_transport.read(address,width)

    def write(self,address,width,value):
        return self.machine.board.card_channel_transport.write(address,width,value)

    def validate_state(self):
        try:self._structure()
        except Trap as error:raise ValueError('Invalid OT756 card-channel stored bank') from error

    def summary(self):
        return dict(policy=POLICY,initialized=self.initialized,configuration=dict(self.configuration),
                    coverage='authoritative halfword bank; transfer/status/IRQ owned by card transport')
