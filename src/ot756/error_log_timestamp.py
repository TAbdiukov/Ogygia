"""Finite task1008 error-log clock inputs; original instructions own logging.

The existing opt-in frame count is virtual policy, not a recovered clock rate.
Native instructions retain primary/ring stores, marker, gates and returns.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap

POLICY = 'ot756-task1008-two-error-log-frame-pairs-v1'
BASE, HIGH, LOW = 0x06006000, 0x06006004, 0x06006000
HIGH_PC, LOW_PC, POST_LOW = 0x03B72062, 0x03B72064, 0x03B72066
SINGLE_LR, RING_LR = 0x03B5CF41, 0x03B5CFB5
STACK_BASE, STACK_SIZE, ENTRY = 0x0314C524, 0x3E8, 0x03B476DD
SP = STACK_BASE+STACK_SIZE-0xA8
OUTERS = (0x03B4A25B, 0x03B4A26D)
SINGLE, RING, INDEX, COUNT = 0x503C, 0x5064, 0x5564, 0x5565
MARKER, MARKER_VALUE, TAG, EVENT = 0x556C, 0xABBA6556, 0xC009, 0x10
MODULUS, SLOTS, STRIDE = 0x297000, 40, 0x20
WORDS = {0:1,4:EVENT,8:TAG,0xC:0,0x10:0,0x1C:EVENT,0x20:TAG,
         0x24:0x03B5CC0F,0x3C:0x03B7EB2F,0x54:0x03B47757,0x9C:0x03B80EF3}
FRAME_SIZE = 0xA0
CODE_SPANS = ((0x03B72060,0x10),(0x03B5CF04,0xF2),(0x03B5D0E0,0x18),
              (0x03B5CC04,0xC),(0x03B5CD70,6),(0x03B7EB14,0x1C),
              (0x03B499EC,0x40),(0x03B4A24A,0x84),(0x03B4A34C,4),
              (0x03B476DC,0xC4),(0x03B8492C,0x10),
              (0x03C00960,0x14),(0x03C009F8,0xC))
SCALARS = {'sequence','generation','outer_return','tcb','sp','record','index','count',
           'frame_count','frame_number','high','sampled_ticks','sampled_epoch'}
HISTORY = SCALARS | {'kind','low','completed_ticks','completed_epoch'}


class ErrorLogFrameTimestamp:
    def __init__(self,machine):
        self.machine,self.pending,self.calls = machine,None,0
        self.history = deque(maxlen=4)

    @staticmethod
    def handles(address):
        return type(address) is int and address in (HIGH,LOW)

    def owns_site(self):
        c=self.machine.context()
        return (c['pc'] in (HIGH_PC,LOW_PC) and c['lr'] in (SINGLE_LR,RING_LR)
                and c['sp']==SP)

    def _fail(self,reason):
        raise Trap(f'OT756 task1008 error-log timestamp: {reason}; {self.machine.context()}')

    @staticmethod
    def _integer(value):
        return type(value) is int and 0<=value<=0xFFFFFFFFFFFFFFFF

    def _library(self):
        from .rom_library import RomLibrary
        m=self.machine;library=getattr(m,'rom_library',None)
        if (type(self) is not ErrorLogFrameTimestamp or m.board.machine is not m
                or getattr(m.board,'error_log_timestamp',None) is not self
                or type(library) is not RomLibrary or library.machine is not m):
            self._fail('typed board/library ownership changed')
        return library

    def _read(self,address,size):
        from .machine import COPY_RANGES
        self._library()._ram(address,size,'error-log initialized source')
        if (not any(r.base<=address and address+size<=r.base+r.size and 'r' in r.permissions
                    and 'w' in r.permissions for r in self.machine.memory.descriptors)
                or any(address<a+n and a<address+size for a,_,n in COPY_RANGES)):
            self._fail('initialized source aliases copied code or lacks ordinary RW backing')
        return self.machine.read(address,size)

    def _word(self,address):
        return int.from_bytes(self._read(address,4),'little')

    def _hardware(self):
        from .frame_clock import Source1PeriodicClock
        m=self.machine;library=self._library();clock=getattr(m.board,'frame_clock',None)
        if (m.device_transaction is not None or m.remapped is not True
                or type(clock) is not Source1PeriodicClock or clock.machine is not m
                or m.profile.virtual_periodic_clock is not True):
            self._fail('foreign bus, remap or opt-in clock ownership')
        library._image()
        for address,size in CODE_SPANS:library._original(address,size)
        clock.validate_state()
        if clock.arm is None or clock.phase not in ('armed','due') or clock.handler is not None:
            self._fail('timestamp requires the existing armed frame clock outside its handler')
        return clock

    def _frame(self,outer):
        frame=bytearray(FRAME_SIZE)
        for offset,value in {**WORDS,0x44:outer}.items():
            actual=self._read(SP+offset,4)
            if int.from_bytes(actual,'little')!=value:self._fail(f'initialized ancestry +{offset:x}')
            frame[offset:offset+4]=actual
        return bytes(frame)

    def _context(self,pc,kind,outer):
        m=self.machine;c=m.context();cpu=m.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=SP
                or c['lr']!=(SINGLE_LR if kind=='single' else RING_LR)
                or any(cpu.reg(r)!=v for r,v in ((0,BASE),(4,0),(5,0 if kind=='single' else INDEX),
                    (6,0),(7,SINGLE if kind=='single' else RING),(10,STACK_BASE)))
                or m.board.interrupts.depth!=1 or self._read(0x2D35,1)!=b'\0'):
            self._fail('original task/gated leaf CPU context changed')
        if (self._word(0x660),self._word(0x664),self._word(0x668))!=(0x1A3C,50,0x40):
            self._fail('initialized native TCB pool')
        tcb=self._word(0x2D30)
        if (not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40
                or self._word(tcb+0x18)!=STACK_BASE or self._word(tcb+0x1C)!=STACK_SIZE
                or self._word(STACK_BASE)!=ENTRY):self._fail('native1008 profile/stack owner')
        self._frame(outer)
        return tcb

    def _record(self,kind,outer,tcb):
        if kind=='single':record,index,count=SINGLE,0,0
        else:
            index,count=self._read(INDEX,1)[0],self._read(COUNT,1)[0]
            if index>=SLOTS or count>SLOTS:self._fail('native log-ring geometry')
            record=RING+index*STRIDE
            prior=self.history[-1]
            if (prior['kind']!='single' or prior['outer_return']!=outer or prior['tcb']!=tcb
                    or self._word(SINGLE+4)!=prior['frame_number']
                    or self._read(SINGLE+0xA,3)!=TAG.to_bytes(2,'little')+bytes((EVENT,))
                    or self._word(MARKER)!=MARKER_VALUE):
                self._fail('native first timestamp/tag/event/marker publication')
        if self._read(record+0xA,3)!=TAG.to_bytes(2,'little')+bytes((EVENT,)):
            self._fail('native initialized error tag/event')
        return record,index,count

    def _sample(self,p,clock,pc=LOW_PC):
        from .frame_clock import PERIOD
        if (type(p) is not dict or set(p)!=SCALARS|{'kind','frame'}
                or any(not self._integer(p[k]) for k in SCALARS)
                or p['sequence']!=self.calls+1 or not 1<=p['sequence']<=4
                or p['kind']!=('single' if self.calls%2==0 else 'ring')
                or p['outer_return']!=OUTERS[self.calls//2]
                or p['sp']!=SP or type(p['frame']) is not bytes or p['frame']!=self._frame(p['outer_return'])
                or p['tcb']!=self._context(pc,p['kind'],p['outer_return'])
                or (p['record'],p['index'],p['count'])!=self._record(p['kind'],p['outer_return'],p['tcb'])
                or not 0<p['generation']<=clock.generation or not p['generation']<=p['frame_count']<=clock.frames
                or p['frame_number']!=p['frame_count']%MODULUS or p['high']!=p['frame_number']>>16
                or not clock.arm['ticks']<=p['sampled_ticks']<=clock.last_ticks
                or not clock.arm['epoch']<=p['sampled_epoch']<=clock.last_epoch
                or p['sampled_epoch']>p['sampled_ticks']
                or p['frame_count']!=(p['sampled_ticks']-clock.arm['ticks'])//PERIOD):
            self._fail('typed pending pair/live ownership or sampled clock chronology')

    def _structure(self):
        from .frame_clock import PERIOD
        if (set(vars(self))!={'machine','pending','calls','history'} or type(self.calls) is not int
                or not 0<=self.calls<=4 or type(self.history) is not deque
                or self.history.maxlen!=4 or len(self.history)!=self.calls):self._fail('finite pair journal')
        clock=getattr(self.machine.board,'frame_clock',None);arm=getattr(clock,'arm',None)
        if self.calls and (type(arm) is not dict or set(arm)!={'retired_sp','control','gate','ticks','epoch'}
                or any(not self._integer(v) for v in arm.values())
                or any(not self._integer(getattr(clock,k,None)) for k in ('frames','generation','last_ticks','last_epoch'))):
            self._fail('retired pairs lack typed scalar clock provenance')
        previous=None
        for i,r in enumerate(self.history):
            kind='single' if i%2==0 else 'ring'
            if (type(r) is not dict or set(r)!=HISTORY or r.get('kind')!=kind
                    or any(not self._integer(r[k]) for k in HISTORY-{'kind'})
                    or r['sequence']!=i+1 or r['outer_return']!=OUTERS[i//2] or r['sp']!=SP
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or (kind=='single' and (r['record'],r['index'],r['count'])!=(SINGLE,0,0))
                    or (kind=='ring' and (r['index']>=SLOTS or r['count']>SLOTS
                        or r['record']!=RING+r['index']*STRIDE or r['tcb']!=previous['tcb']))
                    or not 0<r['generation']<=clock.generation or not r['generation']<=r['frame_count']<=clock.frames
                    or r['frame_number']!=r['frame_count']%MODULUS
                    or (r['high'],r['low'])!=(r['frame_number']>>16,r['frame_number']&0xFFFF)
                    or not arm['ticks']<=r['sampled_ticks']<=r['completed_ticks']<=clock.last_ticks
                    or not arm['epoch']<=r['sampled_epoch']<=r['completed_epoch']<=clock.last_epoch
                    or r['sampled_epoch']>r['sampled_ticks'] or r['completed_epoch']>r['completed_ticks']
                    or r['frame_count']!=(r['sampled_ticks']-arm['ticks'])//PERIOD
                    or previous is not None and (r['sampled_ticks']<previous['completed_ticks']
                        or r['sampled_epoch']<previous['completed_epoch'] or r['generation']<previous['generation'])):
                self._fail('typed retired scalar pair journal')
            previous=r

    def read(self,address,width):
        if not self.handles(address) or type(width) is not int or width!=2:self._fail('only original halfword counter input')
        self._structure();clock=self._hardware()
        if self.calls>=4:self._fail('only the two finite error logs are supported')
        kind,outer=('single' if self.calls%2==0 else 'ring'),OUTERS[self.calls//2]
        tcb=self._context(HIGH_PC if address==HIGH else LOW_PC,kind,outer)
        if address==HIGH:
            if self.pending is not None:self._fail('HIGH repeats an unconsumed sample')
            record,index,count=self._record(kind,outer,tcb)
            p=dict(sequence=self.calls+1,generation=clock.generation,outer_return=outer,tcb=tcb,sp=SP,
                kind=kind,record=record,index=index,count=count,frame=self._frame(outer),frame_count=clock.frames,
                frame_number=clock.frames%MODULUS,high=(clock.frames%MODULUS)>>16,
                sampled_ticks=clock.last_ticks,sampled_epoch=clock.last_epoch)
            self._sample(p,clock,HIGH_PC)
            self.pending=p
            return p['high']
        self._sample(self.pending,clock);p=self.pending
        if self.machine.cpu.reg(1)!=p['high']:self._fail('original HIGH result changed')
        r={k:v for k,v in p.items() if k!='frame'}
        r.update(low=p['frame_number']&0xFFFF,completed_ticks=clock.last_ticks,completed_epoch=clock.last_epoch)
        self.calls+=1;self.history.append(r);self.pending=None
        return r['low']

    def write(self,address,width,value):self._fail('counter writes are unimplemented')

    def owns_timestamp_low(self):
        try:
            self._structure();clock=self._hardware();self._sample(self.pending,clock)
            return self.machine.cpu.reg(1)==self.pending['high']
        except (Trap,ValueError):return False

    def owns_post_low(self):
        """Exact retired LDRH receipt, with no expired frame/record reads."""
        try:
            self._structure();c=self.machine.context()
            r=self.history[-1] if self.history else None
            if (r is None or self.pending is not None or c['pc']!=POST_LOW
                    or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=SP
                    or c['lr']!=(SINGLE_LR if r['kind']=='single' else RING_LR)):
                return False
            self._hardware()
            return (self._word(0x2D30)==r['tcb'] and self.machine.cpu.reg(10)==STACK_BASE
                    and self.machine.cpu.reg(0)==r['low'] and self.machine.cpu.reg(1)==r['high'])
        except (Trap,ValueError):return False

    def validate_state(self):
        try:
            self._structure();c=self.machine.context()
            owned=c['state']=='Thumb' and c['mode']==0x13 and c['sp']==SP and c['lr'] in (SINGLE_LR,RING_LR)
            if self.pending is not None and not self.owns_timestamp_low():self._fail('pending archive must resume actual post-HIGH LOW')
            if self.pending is None and owned and c['pc']==LOW_PC:self._fail('unretired host LOW cannot be replayed')
            if self.pending is None and owned and c['pc']==POST_LOW:
                if not self.owns_post_low():self._fail('post-LOW scalar receipt/CPU mismatch')
        except (Trap,ValueError) as error:raise ValueError('Invalid OT756 task1008 error-log timestamp') from error

    def summary(self):
        p=None if self.pending is None else {k:v.hex() if type(v) is bytes else deepcopy(v) for k,v in self.pending.items()}
        return dict(policy=POLICY,calls=self.calls,pending=p,history=deepcopy(list(self.history)),
            input='Existing opt-in frame clock modulo297000h; physical phase/rate UNKNOWN',
            coverage='Two task1008 mode80 error logs; native single/ring stores, marker, cleanup and returns retained')
