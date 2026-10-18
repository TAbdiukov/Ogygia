"""Task1002 native log-ring timestamp input under an explicit virtual clock.

Frame number uses the existing opt-in frame clock modulo297000h. Physical
phase/rate remain unknown. Native instructions retain all stores and returns."""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-native-task1002-log-frame-snapshot-297000-v1'
BASE, HIGH, LOW = 0x06006000, 0x06006004, 0x06006000
HIGH_PC, LOW_PC, POST_LOW = 0x03B72062, 0x03B72064, 0x03B72066
CALLER_LR = 0x03B5CFB5
STACK_BASE, STACK_SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
SP, FRAME_SIZE, FRAME_EXTENT = STACK_BASE+STACK_SIZE-0x90, 0x48, 0x90
CONTEXT, INDEX, COUNT, RING, SLOTS, STRIDE = 0x03162BD4, 0x5564, 0x5565, 0x5064, 0x28, 0x20
MODULUS = 0x297000
CALLER_RETURNS = (0x03CD6753,0x03CD6793,0x03CD67B9,0x03CD6823)
FRAME_WORDS = {0:1,0xC:0,0x10:0,0x24:0x03B5CC0F,0x34:CONTEXT,0x3C:0x03B7EB2F}
ARGUMENT_WORDS = (4,8,0x1C,0x20,0x44)
CODE_SPANS = tuple((pc,pc-0x03000000,size) for pc,size in (
    (0x03B72060,0x10),(0x03B5CF04,0xF2),(0x03B5D0EC,0xC),
    (0x03B5CC04,0xC),(0x03B5CD70,6),(0x03B7EB14,0x1C),
    (0x03CD66DA,0x2EC),(0x03CD6A08,4),(0x03B8499C,0x10),
    (0x03C00960,0x10),(0x03C009F8,8)))


class LogFrameTimestamp:
    def __init__(self,machine):
        self.machine,self.firmware=machine,None
        self.pending=None
        self.calls=0
        self.history=deque(maxlen=32)

    @staticmethod
    def _integer(value):
        return type(value) is int and value>=0

    @staticmethod
    def handles(address):
        return type(address) is int and address in (HIGH,LOW)

    def owns_site(self):
        c=self.machine.context()
        return c['pc'] in (HIGH_PC,LOW_PC) and c['lr']==CALLER_LR

    def _fail(self,reason):
        raise Trap(f'OT756 owned task1002 log timestamp: {reason}; {self.machine.context()}')

    def _ram(self,address,size):
        from .machine import COPY_RANGES,LOW_RAM_END,MAIN_RAM_END
        return (type(address) is int and type(size) is int and size>0
            and any(a<=address<address+size<=z for a,z in ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
            and any(r.base<=address and address+size<=r.base+r.size and 'r' in r.permissions
                and 'w' in r.permissions for r in self.machine.memory.descriptors)
            and not any(address<a+n and a<address+size for a,_,n in COPY_RANGES))

    def _read(self,address,size):
        if not self._ram(address,size):
            self._fail(f'ordinary owned RAM extent {address:#x}/{size:#x}')
        return self.machine.read(address,size)

    def _word(self,address):
        return int.from_bytes(self._read(address,4),'little')

    def _code(self):
        image=getattr(self.machine,'firmware',None)
        data,raw=getattr(image,'data',None),getattr(image,'file_data',None)
        immutable=type(image) is FirmwareImage and type(data) is bytes and data is raw
        cached=self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached)!=4
            or image is not cached[0] or data is not cached[1] or raw is not cached[2]
            or immutable is not cached[3]):
            self._fail('image/raw backing owner changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes,bytearray) or type(raw) not in (bytes,bytearray)
                or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                or sha256(raw).hexdigest()!=IMAGE_SHA256 or data is not raw and data!=raw
                or not immutable and getattr(image,'sha256',None)!=IMAGE_SHA256):
                self._fail('unsupported actual image identity')
            self.firmware=(image,data,raw,immutable)
        if self.machine.remapped is not True:
            self._fail('native remap lifetime ended')
        for address,offset,size in CODE_SPANS:
            original=data[offset:offset+size]
            if len(original)!=size or self.machine.read(address,size)!=original:
                self._fail(f'original log caller/leaf/literal identity at {address:#x}')

    def _clock(self):
        from .frame_clock import Source1PeriodicClock
        board=self.machine.board
        clock=getattr(board,'frame_clock',None)
        if (getattr(board,'log_timestamp',None) is not self or board.machine is not self.machine
            or self.machine.device_transaction is not None or type(clock) is not Source1PeriodicClock
            or clock.machine is not self.machine or self.machine.profile.virtual_periodic_clock is not True):
            self._fail('board/frame-clock or foreign bus ownership')
        try:
            clock.validate_state()
        except ValueError as error:
            self._fail(f'invalid existing frame clock: {error}')
        # A later epoch can latch source1 due while this gated two-read leaf is
        # pending. The FN remains the accepted HIGH sample, not the new frame.
        if clock.phase not in ('armed','due') or clock.handler is not None or clock.arm is None:
            self._fail('task-origin timestamp requires an armed clock outside a native IRQ handler')
        return clock

    def _task(self):
        tcb=self._word(0x2D30)
        if (self._word(0x660)!=0x1A3C or self._word(0x664)!=0x32 or self._word(0x668)!=0x40
            or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40 or not self._ram(tcb,0x40)
            or self._word(tcb+0x18)!=STACK_BASE or self._word(tcb+0x1C)!=STACK_SIZE
            or not self._ram(STACK_BASE,STACK_SIZE) or self._word(STACK_BASE)!=ENTRY
            or not self._ram(SP,FRAME_EXTENT)):
            self._fail(f'native1002 TCB/profile/stack owner: tcb={tcb:#x}')
        return tcb

    def _frame(self):
        frame=bytearray(FRAME_SIZE)
        for offset,expected in FRAME_WORDS.items():
            actual=self._read(SP+offset,4)
            if int.from_bytes(actual,'little')!=expected:
                self._fail(f'original sparse log ancestry +{offset:#x} changed')
            frame[offset:offset+4]=actual
        for offset in ARGUMENT_WORDS:
            frame[offset:offset+4]=self._read(SP+offset,4)
        event,tag=(int.from_bytes(frame[offset:offset+4],'little') for offset in (4,8))
        if (event>0xFF or tag>=0x8000
            or int.from_bytes(frame[0x1C:0x20],'little')!=event
            or int.from_bytes(frame[0x20:0x24],'little')!=tag
            or int.from_bytes(frame[0x44:0x48],'little') not in CALLER_RETURNS):
            self._fail('native mode0 argument widths/caller/forwarded log fields changed')
        return bytes(frame)

    def _ring(self):
        index,count=self._read(INDEX,1)[0],self._read(COUNT,1)[0]
        if index>=SLOTS or count>SLOTS or not self._ram(RING,SLOTS*STRIDE):
            self._fail(f'native log ring geometry: index={index}, count={count}')
        record=RING+index*STRIDE
        tag=int.from_bytes(self._read(record+0xA,2),'little')
        event=self._read(record+0xC,1)[0]
        if tag!=self._word(SP+8) or event!=self._word(SP+4) or tag>=0x8000:
            self._fail(f'native initialized log tag/event changed: {tag:#x}/{event:#x}')
        return dict(index=index,count=count,record=record,tag=tag,event=event)

    def _context(self,pc):
        c,cpu=self.machine.context(),self.machine.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=SP or c['lr']!=CALLER_LR
            or cpu.reg(0)!=BASE or cpu.reg(4)!=0 or cpu.reg(5)!=INDEX or cpu.reg(6)!=0
            or cpu.reg(7)!=RING or cpu.reg(10)!=STACK_BASE or self.machine.board.interrupts.depth!=1):
            self._fail('original gated Thumb/SVC log timestamp leaf/register context changed')
        return self._task()

    def _packet(self,p,clock):
        from .frame_clock import PERIOD
        keys={'sequence','generation','tcb','sp','frame','ring','frame_count','frame_number','high','sampled_ticks','sampled_epoch'}
        if (type(p) is not dict or set(p)!=keys
            or any(not self._integer(p[k]) for k in keys-{'frame','ring'})
            or type(p['ring']) is not dict or set(p['ring'])!={'index','count','record','tag','event'}
            or any(not self._integer(v) for v in p['ring'].values())
            or p['sequence']!=self.calls+1 or p['sp']!=SP or p['tcb']!=self._task()
            or type(p['frame']) is not bytes or p['frame']!=self._frame() or p['ring']!=self._ring()
            or not 0<p['generation']<=clock.generation or not p['generation']<=p['frame_count']<=clock.frames
            or p['frame_number']!=p['frame_count']%MODULUS or p['high']!=p['frame_number']>>16
            or not clock.arm['epoch']<=p['sampled_epoch']<=clock.last_epoch
            or not clock.arm['ticks']<=p['sampled_ticks']<=clock.last_ticks
            or p['sampled_epoch']>p['sampled_ticks']
            or p['frame_count']!=(p['sampled_ticks']-clock.arm['ticks'])//PERIOD):
            self._fail('invalid or changed pending log timestamp latch/owner')

    def _structure(self):
        from .frame_clock import PERIOD
        if (set(vars(self))!={'machine','firmware','pending','calls','history'}
            or not self._integer(self.calls) or type(self.history) is not deque
            or self.history.maxlen!=32 or len(self.history)!=min(self.calls,32)):
            self._fail('invalid bounded log snapshot history structure')
        previous=None
        clock=getattr(getattr(self.machine,'board',None),'frame_clock',None)
        arm=getattr(clock,'arm',None)
        if self.calls and (type(arm) is not dict or set(arm)!={'retired_sp','control','gate','ticks','epoch'}
            or any(not self._integer(v) for v in arm.values())
            or any(not self._integer(getattr(clock,k,None)) for k in ('frames','generation','last_ticks','last_epoch'))):
            self._fail('retired log history lacks its scalar clock chronology')
        keys={'sequence','generation','tcb','sp','index','count','caller_return','tag','event','frame_count','frame_number','high','low',
            'sampled_ticks','sampled_epoch','completed_ticks','completed_epoch'}
        for sequence,r in enumerate(self.history,self.calls-len(self.history)+1):
            if (type(r) is not dict or set(r)!=keys or any(not self._integer(v) for v in r.values())
                or r['sequence']!=sequence or r['sp']!=SP or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                or r['index']>=SLOTS or r['count']>SLOTS or r['caller_return'] not in CALLER_RETURNS
                or r['tag']>=0x8000 or r['event']>0xFF or not 0<r['generation']<=clock.generation
                or not r['generation']<=r['frame_count']<=clock.frames or r['frame_number']!=r['frame_count']%MODULUS
                or (r['high'],r['low'])!=(r['frame_number']>>16,r['frame_number']&0xFFFF)
                or not arm['ticks']<=r['sampled_ticks']<=r['completed_ticks']<=clock.last_ticks
                or not arm['epoch']<=r['sampled_epoch']<=r['completed_epoch']<=clock.last_epoch
                or r['sampled_epoch']>r['sampled_ticks'] or r['completed_epoch']>r['completed_ticks']
                or r['frame_count']!=(r['sampled_ticks']-arm['ticks'])//PERIOD
                or previous is not None and (r['sampled_ticks']<previous['completed_ticks']
                    or r['sampled_epoch']<previous['completed_epoch'] or r['generation']<previous['generation'])):
                self._fail('invalid retired scalar log timestamp record')
            previous=r

    def read(self,address,width):
        if type(address) is not int or type(width) is not int or width!=2 or address not in (HIGH,LOW):
            self._fail(f'only the original log-origin two halfword reads are owned: {address!r}/{width!r}')
        self._structure(); self._code()
        clock=self._clock()
        tcb=self._context(HIGH_PC if address==HIGH else LOW_PC)
        if address==HIGH:
            if self.pending is not None:
                self._fail('HIGH repeats an unconsumed log snapshot')
            p=dict(sequence=self.calls+1,generation=clock.generation,tcb=tcb,sp=SP,
                frame=self._frame(),ring=self._ring(),frame_count=clock.frames,frame_number=clock.frames%MODULUS,
                high=(clock.frames%MODULUS)>>16,sampled_ticks=clock.last_ticks,sampled_epoch=clock.last_epoch)
            self._packet(p,clock); self.pending=p
            return p['high']
        self._packet(self.pending,clock)
        p=self.pending
        if self.machine.cpu.reg(1)!=p['high']:
            self._fail('original HIGH result is not retained in r1')
        record={k:p[k] for k in p if k not in ('frame','ring')}
        record.update(index=p['ring']['index'],count=p['ring']['count'],low=p['frame_number']&0xFFFF,
            tag=p['ring']['tag'],event=p['ring']['event'],caller_return=int.from_bytes(p['frame'][0x44:0x48],'little'),
            completed_ticks=clock.last_ticks,completed_epoch=clock.last_epoch)
        self.calls+=1; self.history.append(record); self.pending=None
        return record['low']

    def write(self,address,width,value):
        self._fail(f'log timestamp writes are unimplemented: {address!r}/{width!r}/{value!r}')

    def owns_timestamp_low(self):
        try:
            self._structure(); self._code()
            clock=self._clock()
            self._context(LOW_PC); self._packet(self.pending,clock)
            return self.machine.cpu.reg(1)==self.pending['high']
        except (Trap,ValueError):
            return False

    def validate_state(self):
        try:
            self._structure()
            c=self.machine.context()
            owned=c['state']=='Thumb' and c['mode']==0x13 and c['lr']==CALLER_LR
            # Mode80's ring uses the same leaf return as this mode0 logger.
            # Delegate only a complete typed peer receipt, never the LR alone.
            if self.pending is None and owned and c['pc'] in (LOW_PC,POST_LOW):
                from .error_log_timestamp import ErrorLogFrameTimestamp
                peer=getattr(self.machine.board,'error_log_timestamp',None)
                if type(peer) is ErrorLogFrameTimestamp and peer.machine is self.machine:
                    proof=peer.owns_timestamp_low if c['pc']==LOW_PC else peer.owns_post_low
                    if proof():
                        return
            if self.pending is not None and not self.owns_timestamp_low():
                self._fail('pending snapshot cannot resume an unretired HIGH or changed native LOW')
            if self.pending is None and owned and c['pc']==LOW_PC:
                self._fail('unretired host LOW cannot resume a consumed native LDRH')
            if self.pending is None and owned and c['pc']==POST_LOW:
                if (not self.history or c['sp']!=self.history[-1]['sp']
                    or self._word(0x2D30)!=self.history[-1]['tcb']
                    or self.machine.cpu.reg(0)!=self.history[-1]['low']
                    or self.machine.cpu.reg(1)!=self.history[-1]['high']):
                    self._fail('known native post-LOW CPU result differs from retired scalar receipt')
        except Trap as error:
            raise ValueError('Invalid OT756 owned task1002 log timestamp state') from error

    def summary(self):
        pending=None if self.pending is None else {k:(v.hex() if type(v) is bytes else deepcopy(v))
            for k,v in self.pending.items()}
        return dict(policy=POLICY,calls=self.calls,pending=pending,history=deepcopy(list(self.history)),
            input='Existing opt-in source1 frame_count modulo297000h; physical phase/rate UNKNOWN',
            coverage='Only four finite native1002 mode0 no-payload log-ring callers; no guest log/status/time writes')
