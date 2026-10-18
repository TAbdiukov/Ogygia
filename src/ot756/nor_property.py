"""Owned task1002/task5001 NOR reader entry with explicit virtual input.

Only the eight bytes consumed by D47E18 are supplied. Its native prefix/copy,
task1002 correction/hash and task5001 formatting remain original. Physical
query IDs, unused query bytes and chip identity are unknown. The historical
policy name and serialized fields remain compatible; this adds a separately
proved task5001 caller ABI without changing the virtual data or effects.
"""
from collections import deque

from phoneemu.errors import Trap

POLICY = 'ot756-task1002-owned-nor-property-entry-input-v1'
SITE, CALLER, RETURN, LR = 0x03B4D664, 0x03D47E1E, 0x03D47E22, 0x03D47E23
STACK_BASE, STACK_SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
CONTEXT, EXPECTED, OBJECT = 0x32EDC, 0x32EB4, 0x32E40
TASK5001_STACK, TASK5001_SIZE, TASK5001_ENTRY = 0x031524A8, 0x2710, 0x03CF05EB
TASK5001_PROFILE = 0x03B84A3C
COUNT, NATIVE_CAPACITY, FRAME_SIZE = 8, 16, 0x60
# base,size,entry,output offset,reserved outer-trampoline extent.
SCOPES = ((STACK_BASE,STACK_SIZE,ENTRY,0x40,0),
          (TASK5001_STACK,TASK5001_SIZE,TASK5001_ENTRY,0x34,0xC))
# Native003 original entry captured depth0; original service balances its gate.
ENTRY_GATE = 0
FRAME_WORDS = (0x10,0x14,0x18,0x20,0x24,0x28,0x34,0x3C,0x54,0x58,0x5C)
CODE = ((0x03B4D664,0x24C), (0x03D47E18,0x1E),
        (0x03CDA4C8,0xE8), (0x03CD7ED4,0xC),
        (0x03CD6FA4,0x5C), (0x03CD7000,0x96),
        (0x03CD66DA,0x2EC), (0x03CD72CC,0x1C),
        (0x03C00960,0x10), (0x03C009F8,8),
        (0x03AEEF40,0x10), (0x10E8C,0xC),
        (0x03B8499C,0x10), (0x03B486E8,4))
TASK5001_CODE = CODE[:2]+CODE[8:12]+(
    (0x03D36A32,0xA), (0x03D060C4,0x4A), (0x03D0610E,0x7E),
    (0x03D062F0,4), (0x03D06B0E,0xC0),
    (0x03D36518,4), (0x03D368C0,4),
    (0x03CF05EA,0xA4), (0x03CF0694,4), (TASK5001_PROFILE,0x10))
TASK5001_WORDS = {0x14:0x03D36A3B,0x1C:0x03D060D7,
                  0x4C:0x03D06163,0x5C:0x03D06BA7}
HISTORY_FIELDS = {'sequence','pc','caller','return_address','sp','output','material',
                  'tcb','count','native_capacity','result','data_hex'}


def integer(value, lower=0, upper=0xFFFFFFFF):
    return type(value) is int and lower <= value <= upper


def same(left, right):
    """Typed equality; bool/float numeric aliases are not prepared packets."""
    if type(left) is not type(right):return False
    if type(left) is dict:
        if len(left)!=len(right):return False
        return all(any(type(k) is type(other) and k==other for other in right)
                   and same(value,right[k]) for k,value in left.items())
    if type(left) in (list,tuple):
        return len(left)==len(right) and all(same(a,b) for a,b in zip(left,right))
    return left==right


class NorPropertyService:
    def __init__(self, machine):
        self.machine = machine
        self.calls = 0
        self.history = deque(maxlen=32)

    def _fail(self, reason):
        raise Trap(f'OT756 NOR property entry HLE: {reason}; {self.machine.context()}')

    @staticmethod
    def valid_data(value):
        return value is None or (type(value) is str and len(value)==16
                                 and all(c in '0123456789abcdefABCDEF' for c in value))

    def _configuration(self):
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        machine = self.machine
        profile = getattr(machine,'profile',None)
        library = getattr(machine,'rom_library',None)
        value = getattr(profile,'virtual_nor_property',None)
        if (type(self) is not NorPropertyService or type(profile) is not OT756Profile
                or not hasattr(profile,'virtual_nor_property') or not self.valid_data(value)
                or getattr(machine,'nor_property',None) is not self
                or type(library) is not RomLibrary or library.machine is not machine
                or getattr(getattr(machine,'board',None),'machine',None) is not machine):
            raise ValueError('Invalid optional NOR-property input/endpoint owner')
        return value,library

    @staticmethod
    def scope(sp):
        if integer(sp) and not sp&3:
            return next((scope for scope in SCOPES
                         if scope[0]+(4 if scope[4] else 0) <= sp < sp+FRAME_SIZE <= scope[0]+scope[1]-scope[4]),None)
        return None

    @staticmethod
    def bounded_sp(sp):
        return NorPropertyService.scope(sp) is not None

    def validate_state(self):
        value,_=self._configuration()
        if (set(vars(self))!={'machine','calls','history'}
                or not integer(self.calls,upper=(1<<63)-1)
                or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=min(self.calls,32)):
            raise ValueError('Invalid NOR-property HLE scalar history')
        for index,record in enumerate(self.history):
            if (type(record) is not dict or set(record)!=HISTORY_FIELDS
                    or any(not integer(v,upper=(1<<63)-1) for k,v in record.items() if k!='data_hex')
                    or record['sequence']!=self.calls-len(self.history)+index+1
                    or (record['pc'],record['caller'],record['return_address'])!=(SITE,CALLER,RETURN)
                    or not self.bounded_sp(record['sp']) or record['output']!=record['sp']
                    or record['material']!=record['sp']+self.scope(record['sp'])[3]
                    or not 0x1A3C<=record['tcb']<0x26BC or (record['tcb']-0x1A3C)%0x40
                    or (record['count'],record['native_capacity'],record['result'])!=(COUNT,NATIVE_CAPACITY,16)
                    or value is None or type(record['data_hex']) is not str
                    or record['data_hex']!=bytes.fromhex(value).hex()):
                raise ValueError('Invalid retired NOR-property entry record')
        # No scratch/frame/TCB/code/image reads for retired scalar validation.

    def _prove(self, value, library):
        from .flash import NorFlash, SECTOR_COUNT
        from .firmware import IMAGE_SHA256
        from .flash_execute import FlashExecute
        from .interrupts import InterruptController
        machine,cpu=self.machine,self.machine.cpu
        board,flash=machine.board,machine.flash
        view=machine.flash_execute
        irq=board.interrupts
        if (machine.remapped is not True or machine.device_transaction is not None
                or machine.pending is not None
                or cpu.cpsr&0x3F!=0x33 or cpu.reg(15)!=SITE or cpu.reg(14)!=LR
                or cpu.reg(0)!=cpu.reg(13)
                or type(irq) is not InterruptController or type(irq.depth) is not int
                or irq.depth!=ENTRY_GATE or machine.read(0x2D35,1)!=b'\0'):
            self._fail('exact hardware entry/ThumbSVC/caller/gate/transaction')
        sp=cpu.reg(13);scope=self.scope(sp)
        if scope is None:self._fail('owned hardware-reader stack extent')
        base,size,entry,offset,_=scope;material=sp+offset
        legacy=base==STACK_BASE
        if (cpu.reg(10)!=base or cpu.reg(4)!=material
                or legacy and cpu.reg(6)!=0):
            self._fail('owned hardware destination/native task argument')
        if (type(flash) is not NorFlash or library.nor is not flash
                or type(flash._baseline) is not bytes or flash.firmware_sha256!=IMAGE_SHA256
                or type(flash.unlocked) is not set
                or any(not integer(v,upper=SECTOR_COUNT-1) for v in flash.unlocked)
                or flash.phase_address is not None
                or type(view) is not FlashExecute or view.machine is not machine
                or view._mapped_flash is not flash or view._canonical is not flash._baseline):
            self._fail('canonical NOR/library/execute backing owner')
        library._image()
        view._idle()
        try:view.assert_clean()
        except ValueError as error:self._fail(str(error))
        for address,length in (CODE if legacy else TASK5001_CODE):library._original(address,length)
        library._ram(base,size,'NOR-property declared allocated stack')
        library._ram(sp,FRAME_SIZE,'NOR-property sparse caller frames')
        u32=machine.u32
        if (u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40):
            self._fail('initialized native TCB pool')
        tcb=u32(0x2D30)
        if not integer(tcb,0x1A3C,0x26BB) or (tcb-0x1A3C)%0x40:
            self._fail('current native declared task slot')
        library._ram(tcb,0x40,'NOR-property current TCB')
        if (u32(tcb+0x18),u32(tcb+0x1C),u32(base))!=(base,size,entry):
            self._fail('native stack allocation/profile/entry lifetime')
        expected=({0x10:material,0x14:0x03CDA4D9,0x18:0,0x20:0,
                   0x24:CONTEXT,0x28:OBJECT,0x34:0x03CD7EDD,
                   0x3C:0x03CD6FE9,0x54:EXPECTED,0x58:OBJECT,0x5C:0x03CD7069}
                  if legacy else TASK5001_WORDS)
        if not legacy:
            profile=library._original(TASK5001_PROFILE,0x10)
            if (profile != b''.join(word.to_bytes(4,'little') for word in
                                   (0x5001,TASK5001_SIZE,TASK5001_STACK,0x19))
                    or u32(base+size-0xC)!=0x03B80EF3):
                self._fail('task5001 original profile/outer trampoline')
        frame=bytearray(FRAME_SIZE)
        for offset,expected_word in expected.items():
            word=machine.read(sp+offset,4)
            if int.from_bytes(word,'little')!=expected_word:
                self._fail('exact sparse hardware/property caller ancestry')
            frame[offset:offset+4]=word
        # P..P+10h is output scratch; neither its previous contents nor future
        # H..H+9 are read. P+8..P+10h is never a manufactured query tail.
        protection=dict(read_only=flash.read_only,unlocked=tuple(sorted(flash.unlocked)),
            completed_operations=flash.completed_operations,status=flash.status,
            status_address=flash.status_address)
        if (type(protection['read_only']) is not bool
                or not integer(protection['completed_operations'],upper=(1<<63)-1)
                or not integer(protection['status'],upper=0xFFFF)
                or protection['status_address'] is not None and not integer(protection['status_address'])):
            self._fail('typed idle lower-NOR protection snapshot')
        return dict(cpu=cpu.snapshot(),sp=sp,material=material,tcb=tcb,
                    frame=bytes(frame),data=bytes.fromhex(value),configuration=value,
                    protection=protection)

    def prepare(self, address, width):
        if address!=SITE:return None
        if type(address) is not int or type(width) is not int or width!=2:
            self._fail('original hardware-reader entry width/type')
        try:
            value,library=self._configuration()
            self.validate_state()
        except ValueError as error:self._fail(str(error))
        if value is None:return None  # Original unsupported bus path remains diagnostic.
        return self._prove(value,library)

    def finish(self, prepared):
        fresh=self.prepare(SITE,2)
        if fresh is None or not same(fresh,prepared):
            self._fail('typed prepared CPU/input/frame/ownership changed before finish')
        # All fallible proofs precede these bounded effects. No MMIO, clocks,
        # gate operations, digest or expected-data write is performed.
        self.machine.memory.write_code(fresh['sp'],fresh['data'])
        self.machine.cpu.return_call(16)
        self.calls+=1
        self.history.append(dict(sequence=self.calls,pc=SITE,caller=CALLER,
            return_address=RETURN,sp=fresh['sp'],output=fresh['sp'],material=fresh['material'],
            tcb=fresh['tcb'],count=COUNT,native_capacity=NATIVE_CAPACITY,result=16,
            data_hex=fresh['data'].hex()))

    def summary(self):
        value,_=self._configuration()
        return dict(policy=POLICY,enabled=value is not None,calls=self.calls,
                    history=list(self.history),site=SITE,caller=CALLER,
                    consumed_bytes=COUNT,native_capacity=NATIVE_CAPACITY,
                    limitation='Entry HLE virtual data; original query body not executed; physical identity unknown')
