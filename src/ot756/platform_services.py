"""Bounded original platform initialization and explicit virtual sample input.

E2 initialization's discarded read is a no-event policy. Command80 completion
and sample9000 are separately named virtual success choices, not error replies.
All data decoding, guest stores, gate handling and native returns remain code.
"""
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

E2_POLICY='ot756-e2-init-only-discard-no-event-v1'
SAMPLE_POLICY='ot756-initial-command80-delayed-type1-payload0-v1'
E2_REGISTERS=(0x0600E298,0x0600E29C)+tuple(0x0600E258+4*n for n in range(16))
E2_STATUS=0x0600E210
COMMAND,COMMAND_STATUS,CONFIGURATION=0x06000800,0x06000804,0x06000814
REQUEST,SAMPLE_STATUS=0x06006048,0x06006028
SAMPLE_WORD,COMPLETION_TICKS=0x9000,1
E2_SPANS=((0x03BBA032,0x26),(0x03B376A0,0x46),(0x03B376F0,0x28),(0x03B48D9C,0x10))
SAMPLE_SPANS=((0x03B46824,0x3E),(0x03B46A80,4),(0x03B72358,0x32),
              (0x03B7238C,4),(0x03C00960,0xE),(0x03C009F8,8),
              (0x03B5E6A8,0x40),(0x03B5E720,4),(0x03B48DA8,4),
              (0x03B48830,0xA))


class _OriginalPlatform:
    def _fail(self,reason):
        raise Trap(f'OT756 {type(self).__name__}: {reason}; {self.machine.context()}')

    def _ram(self,address,size):
        from .machine import COPY_RANGES,LOW_RAM_END,MAIN_RAM_END
        return (type(address) is int and type(size) is int and size>0
            and any(start<=address and address+size<=end for start,end in ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
            and any(r.base<=address and address+size<=r.base+r.size and 'r' in r.permissions and 'w' in r.permissions
                    for r in self.machine.memory.descriptors)
            and not any(address<start+length and start<address+size for start,_,length in COPY_RANGES))

    def _code(self,spans):
        image=getattr(self.machine,'firmware',None)
        data,raw=getattr(image,'data',None),getattr(image,'file_data',None)
        immutable=type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached=getattr(self,'firmware',None)
        if cached is not None and (type(cached) is not tuple or len(cached)!=4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2] or immutable is not cached[3]):
            self._fail('image/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes,bytearray) or type(raw) not in (bytes,bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest()!=IMAGE_SHA256 or data is not raw and data!=raw
                    or not immutable and getattr(image,'sha256',None)!=IMAGE_SHA256):
                self._fail('unsupported actual raw image identity')
            self.firmware=(image,data,raw,immutable)
        for address,size in spans:
            offset=address-0x03000000
            if self.machine.read(address,size)!=data[offset:offset+size]:
                self._fail(f'original routine/literal identity at{address:#x}')


class E2Initialization(_OriginalPlatform):
    def __init__(self,machine):
        self.machine=machine;self.firmware=None
        self.phase='reset';self.owner=None;self.next_write=0
        self.registers={};self.discarded_reads=0;self.retired_sp=None

    @staticmethod
    def handles(address):return address in E2_REGISTERS or address==E2_STATUS

    def _frame(self,sp):
        if (type(sp) is not int or sp&3 or not self._ram(sp,0x10)
                or int.from_bytes(self.machine.read(sp+0xC,4),'little')!=0x03B48DA5):
            self._fail('original initializer frame/platform caller')

    def _context(self,address,width,pc):
        c=self.machine.context()
        if (width!=2 or c['pc']!=pc or c['lr']!=0x03B376A9 or c['state']!='Thumb' or c['mode']!=0x13
                or self.machine.cpu.reg(4)!=0 or self.machine.board.e2_init is not self):
            self._fail(f'unsupported init-only access{address:#x} width={width}')
        self._code(E2_SPANS);self._frame(c['sp'])
        if self.owner is not None and self.owner!={'sp':c['sp']}:self._fail('foreign initializer frame')
        return c

    def write(self,address,width,value):
        if self.next_write>=len(E2_REGISTERS):self._fail('extra or repeated initialization store')
        index=self.next_write;pc=0x03BBA038 if index==0 else 0x03BBA03A if index==1 else 0x03BBA042
        c=self._context(address,width,pc)
        if (address!=E2_REGISTERS[index] or type(value) is not int or value!=0 or self.machine.cpu.reg(2)!=0
                or index<2 and self.machine.cpu.reg(0)!=0x0600E280
                or index>=2 and (self.machine.cpu.reg(0)!=index-2 or self.machine.cpu.reg(1)!=address)
                or self.phase not in ('reset','clearing')):
            self._fail('unproved value/order/source for native E2 zero store')
        if self.owner is None:self.owner={'sp':c['sp']}
        self.registers[address]=0;self.next_write+=1;self.phase='clearing'

    def read(self,address,width):
        c=self._context(address,width,0x03BBA050)
        if (address!=E2_STATUS or self.phase!='clearing' or self.next_write!=18
                or self.machine.cpu.reg(0)!=0x0600E200 or self.machine.cpu.reg(1)!=0x0600E298
                or self.machine.cpu.reg(2)!=0):
            self._fail('only the final locally discarded initialization status is supported')
        self.discarded_reads=1;self.retired_sp=c['sp'];self.owner=None;self.phase='initialized'
        return 0  # Explicit virtual no-event value; native return is unconsumed.

    def validate_state(self):
        if not hasattr(self,'firmware'):self.firmware=None
        if (set(vars(self))!={'machine','firmware','phase','owner','next_write','registers','discarded_reads','retired_sp'}
                or self.phase not in ('reset','clearing','initialized') or type(self.next_write) is not int
                or not 0<=self.next_write<=18 or type(self.registers) is not dict
                or self.registers!={a:0 for a in E2_REGISTERS[:self.next_write]}
                or any(type(a) is not int or type(v) is not int for a,v in self.registers.items())
                or type(self.discarded_reads) is not int or self.discarded_reads!=(self.phase=='initialized')
                or self.phase=='reset' and (self.next_write!=0 or self.owner is not None or self.retired_sp is not None)
                or self.phase=='clearing' and (self.next_write==0 or self.retired_sp is not None)
                or self.phase=='initialized' and (self.next_write!=18 or self.owner is not None
                    or type(self.retired_sp) is not int or self.retired_sp&3 or not self._ram(self.retired_sp,0x10))):
            raise ValueError('Invalid OT756 E2 init state')
        if self.phase=='clearing':
            if type(self.owner) is not dict or set(self.owner)!={'sp'}:raise ValueError('Invalid OT756 E2 init owner')
            try:self._code(E2_SPANS);self._frame(self.owner['sp'])
            except Trap as error:raise ValueError('Invalid OT756 E2 native initialization ownership') from error

    def summary(self):
        return dict(policy=E2_POLICY,phase=self.phase,owner=self.owner,next_write=self.next_write,
            registers=dict(self.registers),discarded_reads=self.discarded_reads,retired_sp=self.retired_sp,
            coverage='ordered native zero stores and one discarded virtual no-event read; no IRQ11/ACK model')


class StartupSample(_OriginalPlatform):
    PHASES=('reset','command-pending','command-ready','sample-pending','sample-ready','sample-cleared','config-read','done')
    MARKS=('command-start','command-ready','sample-start','sample-ready','sample-clear','config-read','done')

    def __init__(self,machine):
        self.machine=machine;self.firmware=None;self.phase='reset';self.owner=None;self.pending=None
        self.elapsed_ticks=self.epochs=0;self.marks={};self.command_observed=self.sample_observed=False
        self.latched_sample=None;self.sample_gate_depth=None;self.output_before=None
        self.configuration=0;self.completed_count=0;self.retired_sp=None

    @property
    def active(self):return self.phase not in ('reset','done')

    def owns_site(self,address):
        return address in (REQUEST,SAMPLE_STATUS,CONFIGURATION) or address in (COMMAND,COMMAND_STATUS) and (
            self.active or self.machine.context()['pc'] in (0x03B46830,0x03B46832))

    def _lease(self):
        b=self.machine.board
        if (b.startup_sample is not self or b.power.phase!='idle' or b.power.pending is not None
                or not self.machine.profile.virtual_startup_sample
                or b.e2_init.phase!='initialized' or b.configuration.get(COMMAND)!=0x14
                or self.machine.u32(0x3C334)!=0x03B3768D or b.interrupts.mask&0x800
                or b.interrupts.causes&0x800):
            self._fail('native E2 initialization/handler/unmask/priorinit or separate power ownership')

    def _frame(self,sp):
        if (type(sp) is not int or sp&3 or not self._ram(sp,0x60)
                or type(self.machine.board.e2_init.retired_sp) is not int or self.machine.board.e2_init.retired_sp!=sp
                or int.from_bytes(self.machine.read(sp+0xC,4),'little')!=0x03B48DAD):
            self._fail('full original command80/platform frame')
        if self.phase in ('sample-pending','sample-ready','sample-cleared','config-read') and (
                type(self.output_before) is not bytes or len(self.output_before)!=4):
            self._fail('owned original sample output snapshot missing')
        if self.output_before is not None:
            current=self.machine.read(sp,4);old=self.output_before
            if self.phase in ('sample-pending','sample-ready') and (
                    type(self.sample_gate_depth) is not int or not 1<=self.sample_gate_depth<=0xFFFF
                    or self.machine.board.interrupts.depth!=self.sample_gate_depth):
                self._fail('native sample lost its held gate before decode')
            if self.phase in ('sample-pending','sample-ready') and current!=old:
                self._fail('native sample output changed before decode')
            if self.phase in ('sample-cleared','config-read'):
                if (current[1]!=old[1] or current[0] not in (old[0],1)
                        or current[2:] not in (old[2:],bytes(2))
                        or current[2:]!=old[2:] and current[0]!=1):
                    self._fail('native sample decode order/untouched byte1')
            if self.phase=='config-read' and (current[0]!=1 or current[2:]!=bytes(2)):
                self._fail('configuration read state precedes completed native sample decode')

    def _context(self,address,width,pc,lr,*,sample=False):
        c=self.machine.context()
        if not self.machine.profile.virtual_startup_sample:self._fail('virtual command80/sample policy disabled')
        if width!=2 or c['pc']!=pc or c['lr']!=lr or c['state']!='Thumb' or c['mode']!=0x13:
            self._fail(f'unsupported original transaction{address:#x} width={width}')
        self._code(SAMPLE_SPANS);self._lease()
        sp=c['sp']+0x10 if sample else c['sp']
        self._frame(sp)
        if self.owner is not None and self.owner!={'sp':sp}:self._fail('foreign platform transaction frame')
        if sample:
            if (not self._ram(c['sp'],0x70) or self.machine.u32(c['sp']+0xC)!=0x03B46845
                    or self.machine.cpu.reg(4)!=sp or self.machine.cpu.reg(2)!=0x06006040
                    or self.machine.board.interrupts.depth<=0
                    or self.sample_gate_depth is not None and self.machine.board.interrupts.depth!=self.sample_gate_depth
                    or pc!=0x03B72364 and self.machine.cpu.reg(5)!=0x06006020):
                self._fail('original single-sample frame/output/register/gate ownership')
        elif self.machine.cpu.reg(4)!=COMMAND:self._fail('original command/status base register')
        return c,sp

    def _mark(self,name):self.marks[name]=[self.elapsed_ticks,self.epochs]

    def _start(self,kind):
        self.pending=dict(kind=kind,remaining_ticks=COMPLETION_TICKS,
            started_ticks=self.elapsed_ticks,started_epoch=self.epochs)

    def write(self,address,width,value):
        if type(value) is not int or not 0<=value<=0xFFFF:self._fail('halfword source value')
        if address==COMMAND:
            _,sp=self._context(address,width,0x03B46830,0x03B4682D)
            if value!=0x80 or self.machine.cpu.reg(0)!=value or self.phase!='reset':self._fail('only initial native command80')
            self.owner={'sp':sp};self.phase='command-pending';self._mark('command-start');self._start('command');return
        if address==REQUEST:
            pc=0x03B72364 if value==1 else 0x03B72374
            _,sp=self._context(address,width,pc,0x03B72361,sample=True)
            if value==1:
                if self.phase!='command-ready' or not self.command_observed or self.machine.cpu.reg(1)!=1:
                    self._fail('sample requires completed/observed command80')
                self.output_before=self.machine.read(sp,4);self.sample_gate_depth=self.machine.board.interrupts.depth
                self.phase='sample-pending';self._mark('sample-start');self._start('sample');return
            if (value!=0 or self.machine.cpu.reg(3)!=0 or self.phase!='sample-ready' or not self.sample_observed
                    or self.machine.cpu.reg(1)!=self.latched_sample):self._fail('sample clear requires retained observed ready word')
            self.phase='sample-cleared';self._mark('sample-clear');return
        if address!=CONFIGURATION:self._fail('unimplemented platform write')
        _,sp=self._context(address,width,0x03B4685E,0x03B72387)
        if (self.phase!='config-read' or value!=self.configuration&0xFFFA or self.machine.cpu.reg(0)!=value
                or self.machine.read(sp,1)!=b'\x01' or self.machine.read(sp+2,2)!=bytes(2)):
            self._fail('native post-sample stored RMW retirement')
        self.configuration=value;self._mark('done');self.phase='done';self.retired_sp=sp;self.owner=None;self.completed_count=1

    def read(self,address,width):
        if address==COMMAND_STATUS:
            self._context(address,width,0x03B46832,0x03B4682D)
            if self.phase=='command-pending':return 0
            if self.phase=='command-ready':self.command_observed=True;return 1
            self._fail('command status without an owned command80 wait')
        if address==SAMPLE_STATUS:
            self._context(address,width,0x03B7236A,0x03B72361,sample=True)
            if self.phase=='sample-pending':return 0
            if self.phase=='sample-ready':self.sample_observed=True;return self.latched_sample
            self._fail('sample status without an owned request')
        if address!=CONFIGURATION:self._fail('unimplemented platform read')
        _,sp=self._context(address,width,0x03B46852,0x03B72387)
        if (self.phase!='sample-cleared' or self.machine.read(sp,1)!=b'\x01'
                or self.machine.read(sp+2,2)!=bytes(2)):self._fail('configuration read before native sample decode')
        self.phase='config-read';self._mark('config-read');return self.configuration

    def advance(self,ticks):
        if type(ticks) is not int or ticks<0:raise ValueError('OT756 startup sample ticks must be nonnegative integers')
        if not ticks:return
        if self.pending is not None:
            expected='command' if self.phase=='command-pending' else 'sample' if self.phase=='sample-pending' else None
            p=self.pending
            mark=self.marks.get(expected+'-start') if expected is not None else None
            if (type(p) is not dict or set(p)!={'kind','remaining_ticks','started_ticks','started_epoch'}
                    or p['kind']!=expected or expected is None or type(p['remaining_ticks']) is not int
                    or p['remaining_ticks']!=1 or type(p['started_ticks']) is not int or type(p['started_epoch']) is not int
                    or p['started_ticks']!=self.elapsed_ticks or p['started_epoch']!=self.epochs
                    or type(mark) is not list or len(mark)!=2 or any(type(v) is not int for v in mark)
                    or mark!=[p['started_ticks'],p['started_epoch']]
                    or type(self.owner) is not dict or set(self.owner)!={'sp'}):
                self._fail('unowned or overdue pending completion')
            self._code(SAMPLE_SPANS);self._lease();self._frame(self.owner['sp'])
        self.elapsed_ticks+=ticks;self.epochs+=1
        if self.pending is None:return
        kind=self.pending['kind'];self.pending=None
        if kind=='command':self.phase='command-ready';self._mark('command-ready')
        else:self.phase='sample-ready';self.latched_sample=SAMPLE_WORD;self._mark('sample-ready')

    def validate_state(self):
        if not hasattr(self,'firmware'):self.firmware=None
        fields={'machine','firmware','phase','owner','pending','elapsed_ticks','epochs','marks','command_observed',
                'sample_observed','latched_sample','sample_gate_depth','output_before','configuration','completed_count','retired_sp'}
        integer=lambda value:type(value) is int and value>=0
        if (set(vars(self))!=fields or self.phase not in self.PHASES or not integer(self.elapsed_ticks)
                or not integer(self.epochs) or self.epochs>self.elapsed_ticks or type(self.marks) is not dict
                or type(self.command_observed) is not bool or type(self.sample_observed) is not bool
                or type(self.configuration) is not int or self.configuration!=0
                or type(self.completed_count) is not int or self.completed_count!=(self.phase=='done')):
            raise ValueError('Invalid OT756 startup sample fields/clocks/configuration')
        index=self.PHASES.index(self.phase)
        if set(self.marks)!=set(self.MARKS[:index]):raise ValueError('Invalid OT756 startup sample phase marks')
        previous=[0,0]
        for key in self.MARKS[:index]:
            mark=self.marks[key]
            if (type(mark) is not list or len(mark)!=2 or any(not integer(v) for v in mark)
                    or mark[1]>mark[0] or mark[0]<previous[0] or mark[1]<previous[1]
                    or mark[0]>self.elapsed_ticks or mark[1]>self.epochs):raise ValueError('Invalid OT756 startup completion chronology')
            previous=mark
        for start,end in (('command-start','command-ready'),('sample-start','sample-ready')):
            if end in self.marks and any(a>=b for a,b in zip(self.marks[start],self.marks[end])):
                raise ValueError('Invalid OT756 instantaneous startup completion')
        sampled=index>=3
        if (self.command_observed and index<2 or index>=3 and not self.command_observed
                or self.sample_observed and index<4 or index>=5 and not self.sample_observed
                or (self.latched_sample is not None)!=(index>=4)
                or index>=4 and (type(self.latched_sample) is not int or self.latched_sample!=SAMPLE_WORD)
                or (self.output_before is not None)!=sampled or sampled and (type(self.output_before) is not bytes or len(self.output_before)!=4)
                or (self.sample_gate_depth is not None)!=sampled or sampled and (type(self.sample_gate_depth) is not int or not 1<=self.sample_gate_depth<=0xFFFF)
                or (self.pending is not None)!=(self.phase in ('command-pending','sample-pending'))
                or (self.retired_sp is not None)!=(self.phase=='done')):
            raise ValueError('Invalid OT756 startup sample observation/latch/pending state')
        if self.pending is not None:
            p=self.pending;kind='command' if index==1 else 'sample'
            if (type(p) is not dict or set(p)!={'kind','remaining_ticks','started_ticks','started_epoch'} or p['kind']!=kind
                    or type(p['remaining_ticks']) is not int or p['remaining_ticks']!=1
                    or type(p['started_ticks']) is not int or p['started_ticks']!=self.elapsed_ticks
                    or type(p['started_epoch']) is not int or p['started_epoch']!=self.epochs
                    or self.marks[kind+'-start']!=[p['started_ticks'],p['started_epoch']]):
                raise ValueError('Invalid OT756 pending startup completion epoch')
        if self.active:
            if type(self.owner) is not dict or set(self.owner)!={'sp'}:raise ValueError('Invalid OT756 startup frame owner')
            try:self._code(SAMPLE_SPANS);self._lease();self._frame(self.owner['sp'])
            except Trap as error:raise ValueError('Invalid OT756 native startup ownership') from error
        elif self.owner is not None or self.phase=='done' and (
                type(self.retired_sp) is not int or self.retired_sp&3 or not self._ram(self.retired_sp,0x60)
                or self.retired_sp!=self.machine.board.e2_init.retired_sp or not self.machine.profile.virtual_startup_sample):
            raise ValueError('Invalid OT756 retired startup owner')

    def summary(self):
        return dict(policy=SAMPLE_POLICY,phase=self.phase,owner=self.owner,pending=self.pending,
            elapsed_ticks=self.elapsed_ticks,epochs=self.epochs,marks=deep_marks(self.marks),
            command_observed=self.command_observed,sample_observed=self.sample_observed,
            latched_sample=self.latched_sample,output_before=None if self.output_before is None else self.output_before.hex(),
            configuration=self.configuration,completed_count=self.completed_count,retired_sp=self.retired_sp,
            sample_gate_depth=self.sample_gate_depth,virtual_choice_enabled=self.machine.profile.virtual_startup_sample,
            coverage='virtual delayed command80 completion and type1/payload0 input; native decode/return; no IRQ/audio identity')


def deep_marks(marks):return {key:list(value) for key,value in marks.items()}
