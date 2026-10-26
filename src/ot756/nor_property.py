"""Virtual eight-byte NOR query consumed by the original D47E18 wrapper.

The known wrapper copies exactly eight bytes and returns its own success value.
Its input/output buffers may belong to any ordinary caller. The physical query
identity and unconsumed eight-byte tail remain unknown; no NOR command, clock,
IRQ, task or application state is synthesized.
"""
from collections import deque

from phoneemu.errors import Trap

POLICY = 'ot756-general-nor-property-eight-byte-input-v2'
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
    def ordinary_extent(address, size):
        from .machine import LOW_RAM_END, MAIN_RAM_END
        return (integer(address) and integer(size,1) and address+size<=1<<32
                and any(a<=address<address+size<=z for a,z in
                        ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END))))

    @staticmethod
    def bounded_sp(sp):
        return integer(sp) and not sp&3 and NorPropertyService.ordinary_extent(sp,0x18)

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
                    or not self.ordinary_extent(record['material'],COUNT+1)
                    or record['material']<record['sp']+0x18 and record['sp']<record['material']+COUNT+1
                    or not integer(record['tcb'])
                    or (record['count'],record['native_capacity'],record['result'])!=(COUNT,NATIVE_CAPACITY,16)
                    or value is None or type(record['data_hex']) is not str
                    or record['data_hex']!=bytes.fromhex(value).hex()):
                raise ValueError('Invalid retired NOR-property entry record')
        # No scratch/frame/TCB/code/image reads for retired scalar validation.

    def _prove(self, value, library):
        from .flash import NorFlash, UNLOCK_UNITS
        from .firmware import IMAGE_SHA256
        from .flash_execute import FlashExecute
        from .machine import COPY_RANGES
        from .copied_data import COPY_RANGE
        machine,cpu=self.machine,self.machine.cpu
        flash,view=machine.flash,machine.flash_execute
        if (machine.remapped is not True or machine.device_transaction is not None
                or machine.pending is not None
                or cpu.cpsr&0x3F!=0x33 or cpu.reg(15)!=SITE or cpu.reg(14)!=LR
                or cpu.reg(0)!=cpu.reg(13)):
            self._fail('hardware entry/ThumbSVC/known eight-byte consumer/transaction')
        sp,material=cpu.reg(13),cpu.reg(4)
        if not self.bounded_sp(sp) or not self.ordinary_extent(material,COUNT+1):
            self._fail('bounded ordinary scratch frame/material output')
        if material<sp+0x18 and sp<material+COUNT+1:
            self._fail('material overlaps live native scratch/control frame')
        instructions=tuple(span for span in COPY_RANGES if span!=COPY_RANGE)
        if any(p<a+n and a<p+size for p,size in ((sp,0x18),(material,COUNT+1))
               for a,_,n in instructions):
            self._fail('scratch/material overlaps copied instructions')
        # Ordinary buffers may be unaligned, and neither old scratch contents,
        # saved opaque registers, future material bytes nor task metadata are
        # prerequisites. The wrapper's real PUSH/copy/POP remain guest code.
        library._ram(sp,0x18,'NOR-property live native scratch/control frame')
        library._mapped(sp,0x18,'r','NOR-property scratch read backing')
        library._ram(material,COUNT+1,'NOR-property native material output')
        library._mapped(material,COUNT+1,'r','NOR-property material backing')
        if (type(flash) is not NorFlash or library.nor is not flash
                or type(flash._baseline) is not bytes or flash.firmware_sha256!=IMAGE_SHA256
                or type(flash.unlocked) is not set
                or any(type(v)is not int or v not in UNLOCK_UNITS for v in flash.unlocked)
                or flash.phase_address is not None
                or type(view) is not FlashExecute or view.machine is not machine
                or view._mapped_flash is not flash or view._canonical is not flash._baseline):
            self._fail('canonical NOR/library/execute backing owner')
        library._image()
        view._idle()
        try:view.assert_clean()
        except ValueError as error:self._fail(str(error))
        # This exact wrapper is a consumption boundary, not a task/caller
        # whitelist: unknown sixteen-byte consumers have no known tail input.
        for address,length in CODE[:2]:library._original(address,length)
        protection=dict(read_only=flash.read_only,unlocked=tuple(sorted(flash.unlocked)),
            completed_operations=flash.completed_operations,status=flash.status,
            status_address=flash.status_address)
        if (type(protection['read_only']) is not bool
                or not integer(protection['completed_operations'],upper=(1<<63)-1)
                or not integer(protection['status'],upper=0xFFFF)
                or protection['status_address'] is not None and not integer(protection['status_address'])):
            self._fail('typed idle lower-NOR protection snapshot')
        # Existing history field retained as descriptive metadata, without a
        # native task-slot predicate or an expired-TCB lifetime dependency.
        tcb=machine.u32(0x2D30)
        return dict(cpu=cpu.snapshot(),sp=sp,material=material,tcb=tcb,
                    frame=b'',data=bytes.fromhex(value),configuration=value,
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
