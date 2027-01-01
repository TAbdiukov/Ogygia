"""Owned bounded source1/source0 deadline18 program and native604C storage.

Virtual expiry uses the already opted-in frame grid and native absolute target
FN. All native list/flag/callback/data stores execute. No physical rate claim.
"""
from .time_grid import frames_since, ticks_for_frame
from collections import deque
from copy import deepcopy
from hashlib import sha256
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .source1_geometry import fields as source1_fields, frame_sp, current_depth
from .scalar_checks import nonnegative_integer_fields

POLICY='ot756-owned-native-deadline18-absolute-frame-program-v5'
READ_POLICY='ot756-deadline18-passive-framegrid-readback-v1'
LOW,HIGH,CONFIG=0x06006014,0x06006018,0x0600604C
WRITE_LOW,WRITE_HIGH=0x176BE,0x176C0
SP,CALLER_LR,SAVED_LR=0x3C2C8,0x1765F,0x16EE3
FRAME_SIZE,CAPTURE_SIZE=0x18,0x20
CONTROL,PENDING,RECORD_BASE=0x03167E9C,0x03167EAC,0x03167C60
MODULUS=0x297000
COLLECTOR_SP=0x3C2B0
FRAME_KEYS={'handler_sp','irq_depth'}
CODE_SPANS=((0x17384,0xFD68E0,0x360),(0x11724,0xFD0C80,0x20),
 (0x03C00960,0xC00960,0x10),(0x03C009F8,0xC009F8,8),
 (0x121A0,0xFD16FC,0x10),(0x03B429CE,0xB429CE,8),(0x03B42A10,0xB42A10,4),
 (0x03B42230,0xB42230,0xA8))
PROGRAM_KEYS={'generation','loaded','absolute_fn','native_frame','decrement','origin','kind',
 'commit_frame','commit_ticks','commit_epoch','due_frame','due_ticks','arm_ticks','arm_epoch',
 'node','index','tcb','sp','source1_generation'}
RECORD_KEYS={'sequence','generation','tcb','sp','first_ticks','first_epoch',
 'retired_ticks','retired_epoch','low','high','gate'}
_PROGRAM_INTEGERS=tuple(sorted(PROGRAM_KEYS-{'origin'}))
_RECORD_INTEGERS=tuple(sorted(RECORD_KEYS))
_PROGRAM_SCHEMAS=(PROGRAM_KEYS,PROGRAM_KEYS|FRAME_KEYS,PROGRAM_KEYS|{'irq_depth'})
_RECORD_SCHEMAS=(RECORD_KEYS,RECORD_KEYS|{'program'},RECORD_KEYS|FRAME_KEYS,
                 RECORD_KEYS|FRAME_KEYS|{'program'},RECORD_KEYS|{'irq_depth'},
                 RECORD_KEYS|{'irq_depth','program'})

class DeadlineTimerCounter18:
    def __init__(self,machine):
        self.machine=machine;self.firmware=None
        self.pending=self.completed=self.active=self.due=self.counter_event=None
        self.writes=self.acknowledged_generation=0
        self.history=deque(maxlen=32)

    @staticmethod
    def handles(address):return address in (LOW,HIGH)

    def owns_site(self,address):
        return address==CONFIG and self.machine.cpu.reg(15) in (0x17698,0x176A6,0x17604,0x17612)

    def _fail(self, reason):
        raise Trap(f'OT756 native disabled18 pair: {reason}; {self.machine.context()}')


    @staticmethod
    def _integer(value):
        return type(value) is int and value >= 0


    def _ram(self, address, size):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and type(size) is int and size > 0
                and any(start <= address < address+size <= end for start,end in
                        ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
                and any(r.base <= address and address+size <= r.base+r.size
                        and 'r' in r.permissions and 'w' in r.permissions
                        for r in self.machine.memory.descriptors)
                and not any(address < start+count and start < address+size
                            for start,_,count in COPY_RANGES))


    def _word(self, address):
        if not self._ram(address,4): self._fail('ordinary RAM word extent')
        return int.from_bytes(self.machine.read(address,4),'little')


    def _attachment(self):
        if (getattr(self.machine.board,'deadline_timer',None) is not self
                or self.machine.board.machine is not self.machine):
            self._fail('Board/component owner changed')


    def _code(self):
        image=getattr(self.machine,'firmware',None)
        data,raw=getattr(image,'data',None),getattr(image,'file_data',None)
        immutable=type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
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
            self._fail('copied native updater/gate lifetime ended')
        for address,offset,size in CODE_SPANS:
            original=data[offset:offset+size]
            if len(original)!=size or self.machine.read(address,size)!=original:
                self._fail(f'original updater/gate/bridge/literal identity at {address:#x}')




    def _geometry(self, record, *, origin=None):
        # A retired collector keeps only the original IRQ stack geometry.
        # Neither its PUSH bytes nor an expired task/IRQ frame is reopened.
        fields=set(record)&FRAME_KEYS
        source=record.get('origin') if origin is None else origin
        if source=='source1':
            if fields not in (set(),{'irq_depth'}):self._fail('source1 updater geometry shape')
            return frame_sp(self.machine.board.frame_clock,SP,record)
        if fields and (fields!=FRAME_KEYS or source!='source0'):
            self._fail('collector geometry belongs only to source0')
        if source!='source0':self._fail('unknown18 geometry origin')
        if not fields:return COLLECTOR_SP  # Exact legacy scalar record schema.
        if (type(record['handler_sp']) is not int or type(record['irq_depth']) is not int
                or record['irq_depth']<=1):
            self._fail('nested collector geometry requires typed depth above one')
        from .source0_timer import Source0TimerIRQ
        peer=self.machine.board.source0_timer
        if type(peer) is not Source0TimerIRQ or peer.machine is not self.machine:
            self._fail('collector geometry has a foreign source0 owner')
        return peer._frame_sp(COLLECTOR_SP,record)

    @staticmethod
    def _frame_fields(owner):
        return ({key:owner[key] for key in FRAME_KEYS if key in owner} if type(owner) is dict
                and type(owner.get('irq_depth')) is int and owner['irq_depth']>1 else {})

    def _frame(self):
        sp=frame_sp(self.machine.board.frame_clock,SP)
        if not self._ram(sp,CAPTURE_SIZE):
            self._fail('source1 six-word updater and parent helper frame extent')
        frame=self.machine.read(sp,CAPTURE_SIZE)
        words=tuple(int.from_bytes(frame[i:i+4],'little') for i in range(0,CAPTURE_SIZE,4))
        if tuple(words[i] for i in (1,2,4,5,6,7))!=(
                0x06004000,0x03166B1E,0x06002800,SAVED_LR,0x06002800,0x16E57):
            self._fail('original six-word updater/helper saved returns or bases changed')
        # Saved r3 and r6 (words0/3) are opaque native PUSH values. Full bytes
        # are captured only while this pair remains active; no constants guessed.
        return frame


    def _trace(self, event, **fields):
        self.machine.trace('deadline18_disabled_pair',event,writes=self.writes,**fields)


    def _clock(self,write_address=None):
        from .frame_clock import Source1PeriodicClock,SOURCE,OWNER
        from .interrupts import InterruptController,SOURCE_MASK
        from .timers import Timers
        self._attachment();m=self.machine;b=m.board;q=b.interrupts;c=b.frame_clock
        if (type(c) is not Source1PeriodicClock or c.machine is not m
                or m.profile.virtual_periodic_clock is not True):self._fail('owned opted-in frame clock')
        lease=m.device_transaction
        if write_address is None:
            if lease is not None:self._fail('no foreign bus lease')
            try:c.validate_state()
            except ValueError as e:self._fail(str(e))
        else:
            if lease is not None and (type(lease) is not tuple or len(lease)!=3 or lease[0] is not b
                    or type(lease[1]) is not int or type(lease[2]) is not int
                    or (lease[1],lease[2])!=(write_address,write_address+2)):
                self._fail('exact Board STRH lease only')
            if (type(b.timers) is not Timers or type(q) is not InterruptController
                    or type(q.owners) is not dict or q.owners.get(SOURCE)!=OWNER
                    or type(q.depth) is not int or not 0<=q.depth<=0xFFFF
                    or any(type(v) is not int or not 0<=v<=SOURCE_MASK for v in (q.mask,q.causes))
                    or type(q.configuration) is not list or len(q.configuration)!=28
                    or type(q.configuration[1]) is not int or q.configuration[1]!=0x13
                    or type(q.initialization_control) is not int or q.initialization_control!=0
                    or type(q.fiq_selection) is not int or q.fiq_selection!=0
                    or self._word(0x3C30C)!=0x16E35):self._fail('typed source1 clock ownership')
            c._structure();c._clock();c._code();c._setup()
        return c

    def _controller(self):
        if not self._ram(CONTROL+4,2) or not self._ram(PENDING,2):self._fail('head/count/flags extent')
        head,count=self.machine.read(CONTROL+4,2);ac,ad=self.machine.read(PENDING,2)
        result=dict(head=head,count=count,flag_ac=ac,flag_ad=ad)
        if ac or ad:self._fail('original pending flags not cleared')
        if not count:
            if head!=0xFF:self._fail('empty native head')
            return result
        if not 0<head+1<=0x30 or not 0<count<=0x30:self._fail('bounded native48 deadline records')
        node=RECORD_BASE+12*head
        if not self._ram(node,12):self._fail('selected record extent')
        active,nxt,kind=self.machine.read(node,3)
        target=self._word(node+4);remaining=self._word(node+8)
        if (active!=1 or nxt!=0xFF and not 0<=nxt<0x30 or kind not in (0,1)
                or not 0<=target<MODULUS or not 0<=remaining<=0x3FFFF):self._fail('native active record schema')
        result['record']=dict(active=active,next=nxt,kind=kind,target=target,remaining=remaining)
        return result

    def _origin(self,pc,address=None):
        m=self.machine;c=m.cpu;clock=self._clock(address);self._code()
        if (c.cpsr&0x3F!=0x33 or c.reg(8)!=0x3C2FC
                or type(m.board.interrupts.depth) is not int):self._fail('native ThumbSVC/base context')
        source1=pc in (0x17698,0x176A6,0x176BE,0x176C0)
        ctrl=self._controller();record=ctrl.get('record');kind=record['kind'] if record else 0
        if source1:
            if clock.handler is None or clock.phase not in ('ack-pending','ack-ready'):
                self._fail('owned source1 handler required')
            clock._handler(clock.handler);self._frame()
            if (m.read(0x03166B1E,2)!=b'\1\0' or c.reg(13)!=frame_sp(clock,SP)
                    or not current_depth(clock)
                    or m.board.interrupts.depth!=1 or c.reg(6)!=0 or not m.board.interrupts.mask&2
                    or c.reg(5)!=1 or c.reg(7)!=0x06006000):self._fail('source1 updater gate/frame')
            expected_lr=(0x176B1 if kind and pc in (0x176BE,0x176C0) else CALLER_LR)
            if c.reg(14)!=expected_lr:self._fail('source1 native return')
            owner=clock.handler['tcb'];frame=m.read(frame_sp(clock,SP),CAPTURE_SIZE);origin='source1'
        else:
            from .source0_timer import Source0TimerIRQ
            peer=m.board.source0_timer
            if (pc not in (0x17604,0x17612,0x1762E,0x17630) or type(peer) is not Source0TimerIRQ
                    or peer.machine is not m or clock.handler is not None or self.due is None
                    or type(peer.handler) is not dict
                    or m.board.interrupts.depth!=0 or c.reg(5)!=0x06006000):
                self._fail('owned source0 original collector scope')
            peer._deadline_reprogram_proof()
            collector=peer._frame_sp(COLLECTOR_SP)
            if c.reg(13)!=collector:self._fail('owned source0 collector stack')
            expected_lr=0x1761F if kind and pc in (0x1762E,0x17630) else 0x16D0B
            if c.reg(14)!=expected_lr:self._fail('source0 native collector return')
            if not self._ram(collector,0x18) or self._word(collector+0x14)!=0x16D0B:
                self._fail('live native collector PUSH extent/return')
            owner=peer.handler['tcb'];frame=m.read(collector,0x18);origin='source0'
        if c.reg(15)!=pc:self._fail('exact native instruction')
        if record and c.reg(4)!=RECORD_BASE+12*ctrl['head']:self._fail('selected native record register')
        if not record and source1 and c.reg(4)!=RECORD_BASE+12*0xFF:self._fail('empty dead pointer arithmetic')
        return clock,ctrl,origin,owner,frame

    def _configuration(self,pc,clock,ctrl,origin,value=None):
        b=self.machine.board;c=self.machine.cpu;r=ctrl.get('record')
        stored=b.configuration.get(CONFIG)
        if (type(stored) is not int or stored&0xFF7F!=0x270 or r is None
                or c.reg(2 if origin=='source1' else 1)!=0x06006040):self._fail('original initialized604C backing/base')
        kind=r['kind']
        if pc in (0x17698,0x17604):return stored
        expected=(stored&0xFF7F)|(kind<<7)
        register=1 if origin=='source1' else 0
        if type(value) is not int or value!=expected or c.reg(register)!=expected:
            self._fail('original604C bit7 RMW result')
        b.configuration[CONFIG]=value

    def _program(self,program,clock,max_generation=None):
        if (type(program) is not dict or program.keys() not in _PROGRAM_SCHEMAS
                or program.get('origin') not in ('source1','source0')
                or not nonnegative_integer_fields(program,_PROGRAM_INTEGERS)):
            self._fail('typed active18 program')
        p=program;bound=self.writes if max_generation is None else max_generation;offset=(p['absolute_fn']-p['native_frame'])%MODULUS
        distance=(p['absolute_fn']-p['commit_frame']%MODULUS)%MODULUS
        if (not 0<p['generation']<=bound or not 0<=p['loaded']<=0x3FFFF
                or not 0<=p['absolute_fn']<MODULUS or not 0<=p['native_frame']<MODULUS
                or p['kind'] not in (0,1) or p['decrement'] not in (0,1) or p['origin']=='source0' and p['decrement']!=1
                or offset!=p['loaded']+p['decrement'] or not 0<=distance<=0x3FFFF
                or p['due_frame']!=p['commit_frame']+distance
                or p['arm_ticks']!=clock.arm['ticks'] or p['arm_epoch']!=clock.arm['epoch']
                or p['commit_frame']!=frames_since(clock,p['commit_ticks'],p['arm_ticks'])
                or p['due_ticks']!=ticks_for_frame(clock,p['due_frame'],p['arm_ticks'])
                or not p['arm_ticks']<=p['commit_ticks']<=clock.last_ticks
                or not p['arm_epoch']<=p['commit_epoch']<=clock.last_epoch
                or not 0<p['commit_epoch']<=p['commit_ticks']
                or not 0<p['source1_generation']<=clock.generation
                or p['source1_generation']>p['commit_frame']
                or not 0<=p['index']<0x30 or p['node']!=RECORD_BASE+12*p['index']
                or not 0x1A3C<=p['tcb']<0x26BC or (p['tcb']-0x1A3C)%0x40
                or p['sp']!=self._geometry(p)):
            self._fail('active18 native absolute-FN/grid provenance')

    def _structure(self):
        keys={'machine','firmware','pending','completed','writes','history','active','due','counter_event','acknowledged_generation'}
        if (set(vars(self))!=keys or not self._integer(self.writes) or not self._integer(self.acknowledged_generation)
                or self.acknowledged_generation>self.writes or type(self.history) is not deque
                or self.history.maxlen!=32 or len(self.history)!=min(self.writes,32)
                or (self.completed is None)!=(self.writes==0) or (self.counter_event is None)!=(self.due is None)):
            self._fail('bounded18 structure')
        clock=self.machine.board.frame_clock
        if not self.writes:
            if any(x is not None for x in (self.active,self.due,self.counter_event)) or self.acknowledged_generation:
                self._fail('unprogrammed18 state')
            return
        from .frame_clock import Source1PeriodicClock
        if (type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or any(not self._integer(getattr(clock,k,None)) for k in ('generation','frames','last_ticks','last_epoch'))
                or type(clock.arm) is not dict or any(not self._integer(clock.arm.get(k)) for k in ('ticks','epoch'))):
            self._fail('owned18 grid chronology')
        from .irq_history import deadline_accepts
        previous=None
        rows=() if deadline_accepts(self,clock) else self.history
        for sequence,r in enumerate(rows,self.writes-len(self.history)+1):
            if (type(r) is not dict or r.keys() not in _RECORD_SCHEMAS
                    or not nonnegative_integer_fields(r,_RECORD_INTEGERS) or r['sequence']!=sequence
                    or not 0<=r['low']<=0xFFFF or not 0<=r['high']<=0xFFFF
                    or not 0<r['generation']<=clock.generation or r['gate'] not in (0,1)
                    or r['sp']!=self._geometry(r,origin='source1' if r['gate'] else 'source0')
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or not clock.arm['ticks']<=r['first_ticks']<=r['retired_ticks']<=clock.last_ticks
                    or not clock.arm['epoch']<=r['first_epoch']<=r['retired_epoch']<=clock.last_epoch
                    or not 0<r['first_epoch']<=r['first_ticks'] or r['retired_epoch']>r['retired_ticks']
                    or r['generation']>frames_since(clock,r['first_ticks'],clock.arm['ticks'])
                    or previous is not None and (r['first_ticks']<previous['retired_ticks']
                        or r['first_epoch']<previous['retired_epoch'])):self._fail('typed retired18 history')
            if 'program' in r:
                self._program(r['program'],clock);p=r['program']
                if (p['generation']!=sequence or p['loaded']!=(r['low']|(r['high']<<16))
                        or r['high']>3 or p['commit_ticks']!=r['retired_ticks']
                        or p['commit_epoch']!=r['retired_epoch'] or p['sp']!=r['sp'] or p['tcb']!=r['tcb']
                        or self._frame_fields(p)!=self._frame_fields(r)):
                    self._fail('retired18 program/STRH join')
            elif (r['low'],r['high'])!=(0,0x8000):self._fail('disabled18 words')
            previous=r
        if (type(self.completed) is not dict or self.completed!=self.history[-1]
                or any(not self._integer(self.completed.get(k)) for k in RECORD_KEYS)):
            self._fail('latest18 backing')
        if 'program' in self.completed:self._program(self.completed['program'],clock)
        expected=self.completed.get('program')
        if self.active!=expected:self._fail('active18 differs from latest native program')
        if self.active is not None:self._program(self.active,clock)
        if self.due is not None:
            self._program(self.counter_event,clock);e=self.due;p=self.counter_event
            if (type(e) is not dict or set(e)!={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
                    or any(not self._integer(v) for v in e.values())
                    or e['generation']!=p['generation'] or e['generation']<=self.acknowledged_generation
                    or e['due_frame']!=p['due_frame'] or e['due_ticks']!=p['due_ticks']
                    or not max(e['due_ticks'],p['commit_ticks'])<=e['observed_ticks']<=clock.last_ticks
                    or not p['commit_epoch']<=e['observed_epoch']<=clock.last_epoch
                    or not 0<e['observed_epoch']<=e['observed_ticks']):self._fail('latched18 due provenance')
            retained=next((r for r in self.history if r['sequence']==p['generation']),None)
            if retained is not None and retained.get('program')!=p:self._fail('due18 original journal join')
        if self.acknowledged_generation:
            peer=self.machine.board.source0_timer
            records=getattr(peer,'history',())
            if (type(getattr(peer,'counter_acknowledged_generation',None)) is not int
                    or peer.counter_acknowledged_generation!=self.acknowledged_generation
                    or type(getattr(peer,'counter_serviced',None)) is not int or peer.counter_serviced<=0):
                self._fail('18ACK lacks independent scalar source0 retirement')
            retained=[r for r in records if type(r) is dict and r.get('kind')=='deadline18'
                      and r.get('deadline_generation')==self.acknowledged_generation]
            if retained and any(r.get('status_final')!=0x8000 for r in retained):
                self._fail('retained18 ACK record disagrees')

    def _packet(self,p,clock):
        keys={'sequence','generation','tcb','sp','frame','controller','first_ticks','first_epoch','origin'}
        if (type(p) is not dict or set(p) not in (keys,keys|FRAME_KEYS,keys|{'irq_depth'}) or p.get('origin') not in ('source1','source0')
                or any(not self._integer(p[k]) for k in keys-{'frame','controller','origin'})
                or type(p['frame']) is not bytes or type(p['controller']) is not dict
                or any(type(v) is not int for k,v in p['controller'].items() if k!='record')
                or 'record' in p['controller'] and (type(p['controller']['record']) is not dict
                    or any(type(v) is not int for v in p['controller']['record'].values()))
                or p['sequence']!=self.writes+1 or p['generation']!=clock.generation
                or not clock.arm['ticks']<=p['first_ticks']<=clock.last_ticks
                or not clock.arm['epoch']<=p['first_epoch']<=clock.last_epoch):self._fail('staged18 packet')
        pc=WRITE_HIGH if p['origin']=='source1' else 0x17630
        c,ctrl,origin,tcb,frame=self._origin(pc,HIGH)
        fields=self._frame_fields(self.machine.board.source0_timer.handler) if origin=='source0' else source1_fields(c.handler)
        if ((p['origin'],p['tcb'],p['sp'],p['frame'],p['controller'])!=(origin,tcb,self.machine.cpu.reg(13),frame,ctrl)
                or p['sp']!=self._geometry(p) or self._frame_fields(p)!=fields):
            self._fail('staged18 source/frame/controller changed')

    def _pair_context(self,pc,clock,ctrl,origin):
        c=self.machine.cpu;r=ctrl.get('record')
        if r is None:
            expected=(0,0x8000)
            if origin=='source1' and (c.reg(2),c.reg(3))!=(PENDING,1):self._fail('empty18 native registers')
        else:expected=(r['remaining']&0xFFFF,r['remaining']>>16)
        registers=(r['remaining'],r['remaining']>>16) if r else expected
        if (c.reg(0),c.reg(1))!=registers:self._fail('native remaining18 pair registers')
        return expected

    def write(self,address,width,value):
        if (type(address) is not int or type(width) is not int or width!=2
                or type(value) is not int or not 0<=value<=0xFFFF):self._fail('exact native halfword write')
        self._structure();pc=self.machine.cpu.reg(15)
        allowed=(0x176A6,0x17612) if address==CONFIG else ((WRITE_LOW,0x1762E) if address==LOW else (WRITE_HIGH,0x17630))
        if address not in (CONFIG,LOW,HIGH) or pc not in allowed:self._fail('finite native store sites')
        clock,ctrl,origin,tcb,frame=self._origin(pc,address)
        if address==CONFIG:return self._configuration(pc,clock,ctrl,origin,value)
        words=self._pair_context(pc,clock,ctrl,origin)
        if value!=words[address==HIGH]:self._fail('native low/high remaining word')
        if address==LOW:
            if self.pending is not None:self._fail('overlapping18 low')
            self.pending=dict(sequence=self.writes+1,generation=clock.generation,tcb=tcb,sp=self.machine.cpu.reg(13),
                frame=frame,controller=ctrl,first_ticks=clock.last_ticks,first_epoch=clock.last_epoch,origin=origin)
            if origin=='source0':self.pending.update(self._frame_fields(self.machine.board.source0_timer.handler))
            else:self.pending.update(source1_fields(clock.handler))
            self._trace('native_low_staged',value=value);return
        self._packet(self.pending,clock);p=self.pending
        record={k:p[k] for k in ('sequence','generation','tcb','sp','first_ticks','first_epoch')}
        record.update(self._frame_fields(p))
        record.update(retired_ticks=clock.last_ticks,retired_epoch=clock.last_epoch,low=words[0],high=words[1],gate=1 if origin=='source1' else 0)
        r=ctrl.get('record');program=None
        if r:
            native_frame=self._word(CONTROL+12)
            decrement=1 if origin=='source0' else int(int.from_bytes(self.machine.read(CONTROL+8,2),'little')!=1)
            loaded=r['remaining'];distance=(r['target']-clock.frames%MODULUS)%MODULUS
            program=dict(generation=self.writes+1,loaded=loaded,absolute_fn=r['target'],native_frame=native_frame,
                decrement=decrement,origin=origin,kind=r['kind'],commit_frame=clock.frames,commit_ticks=clock.last_ticks,commit_epoch=clock.last_epoch,
                due_frame=clock.frames+distance,due_ticks=ticks_for_frame(clock,clock.frames+distance,clock.arm['ticks']),
                arm_ticks=clock.arm['ticks'],arm_epoch=clock.arm['epoch'],node=RECORD_BASE+12*ctrl['head'],index=ctrl['head'],
                tcb=tcb,sp=p['sp'],source1_generation=clock.generation)
            program.update(self._frame_fields(p))
            # Validate before any state mutation, allowing this new sequence.
            self._program(program,clock,max_generation=self.writes+1)
            record['program']=program
        self.writes+=1;self.history.append(record);self.completed=deepcopy(record);self.active=deepcopy(program);self.pending=None
        self._trace('native_active_pair_committed' if program else 'native_disabled_pair_committed',value=value)

    def read(self,address,width):
        if type(address) is int and address in (LOW,HIGH):
            return self._read_count(address,width)
        if (type(address) is not int or address!=CONFIG or type(width) is not int or width!=2
                or self.machine.cpu.reg(15) not in (0x17698,0x17604)):self._fail('only original604C RMW read')
        self._structure();pc=self.machine.cpu.reg(15)
        clock,ctrl,origin,_,_=self._origin(pc)
        return self._configuration(pc,clock,ctrl,origin)

    def _read_count(self,address,width):
        """Passive register input; reject unsafe transactions, not new callers.

        The existing absolute-frame deadline owns progress. A read creates no
        epoch, expiry, acknowledgment or journal entry, and needs no live
        updater/collector stack. Native LOW/HIGH/LOW snapshots remain stable
        until an ordinary device epoch advances the same grid.
        """
        if type(width) is not int or width!=2:self._fail('counter read requires exact halfword')
        self._attachment();self._structure()
        clock=self._clock()
        if self.pending is not None:self._fail('counter read during unfinished native pair')
        if self.completed is None:self._fail('counter read before native initialization')
        if self.active is None:
            return self.completed['high' if address==HIGH else 'low']
        p=self.active
        remaining=min(p['loaded'],max(0,p['due_frame']-clock.frames))
        return (remaining>>(16 if address==HIGH else 0))&0xFFFF

    def observe_epoch(self):
        self._structure()
        if self.active is None:return
        clock=self._clock();p=self.active
        if clock.frames>=p['due_frame'] and p['generation']>self.acknowledged_generation:
            if self.due is None and self._acknowledged_this_epoch(clock):return
            if self.due is None:
                self.counter_event=deepcopy(p)
                self.due=dict(generation=p['generation'],due_frame=p['due_frame'],due_ticks=p['due_ticks'],
                    observed_ticks=clock.last_ticks,observed_epoch=clock.last_epoch)
                self._trace('owned_absolute_frame_due',due_frame=p['due_frame'])
            # One owned pending cause retains its first immutable event.
            # Native reprogramming changes active, not the already latched IRQ.
            # After the real ACK a later epoch re-evaluates the latest program.

    def acknowledge_due(self,generation):
        from .source0_timer import Source0TimerIRQ
        self._structure();peer=self.machine.board.source0_timer
        if (type(generation) is not int or self.due is None or generation!=self.due['generation']
                or type(peer) is not Source0TimerIRQ or peer.machine is not self.machine):self._fail('owned18 ACK')
        peer._ack_deadline_proof(generation,self.due)
        self.acknowledged_generation=generation;self.due=self.counter_event=None

    def _acknowledged_this_epoch(self, clock):
        # An ACK clears the latch during a native read. A still-expired newer
        # program is observed on the next ordinary epoch, never while loading.
        from .source0_timer import Source0TimerIRQ
        peer=self.machine.board.source0_timer
        if (type(peer) is not Source0TimerIRQ or peer.machine is not self.machine
                or self.acknowledged_generation<=0
                or type(peer.counter_acknowledged_generation) is not int
                or peer.counter_acknowledged_generation!=self.acknowledged_generation
                or type(peer.history) is not deque or peer.history.maxlen!=32):
            return False
        return any(type(r) is dict and r.get('kind')=='deadline18'
            and type(r.get('deadline_generation')) is int and type(r.get('generation')) is int
            and r.get('deadline_generation')==self.acknowledged_generation
            and r.get('generation')==self.acknowledged_generation
            and r.get('status_final')==0x8000
            and type(r.get('retired_ticks')) is int and r['retired_ticks']==clock.last_ticks
            and type(r.get('retired_epoch')) is int and r['retired_epoch']==clock.last_epoch
            for r in peer.history)

    def validate_state(self):
        try:
            self._attachment()
            if self.machine.device_transaction is not None:self._fail('unretired bus lease in18 archive')
            self._structure();c=self.machine.cpu;pc=c.reg(15)
            if (self.active is not None and self.active['generation']>self.acknowledged_generation
                    and self.due is None and self.machine.board.frame_clock.frames>=self.active['due_frame']
                    and self.machine.board.frame_clock.last_epoch>self.active['commit_epoch']
                    and not self._acknowledged_this_epoch(self.machine.board.frame_clock)):
                self._fail('unobserved active18 expiry epoch')
            if self.pending is not None:
                clock=self._clock();self._packet(self.pending,clock)
            elif self.writes and c.cpsr&0x3F==0x33:
                if pc in (WRITE_HIGH,0x17630):self._fail('unretired accepted host high')
                if pc in (WRITE_HIGH+2,0x17632):
                    origin='source1' if pc==WRITE_HIGH+2 else 'source0'
                    r=self.completed;p=r.get('program');expected=self._geometry(r,origin=origin)
                    lr=(0x176B1 if p and p['kind'] else CALLER_LR) if origin=='source1' else (0x1761F if p and p['kind'] else 0x16D0B)
                    if (c.reg(13)!=expected or c.reg(14)!=lr
                            or (c.reg(0),c.reg(1))!=(r['low']|(r['high']<<16),r['high'])
                                and 'program' in r
                            or 'program' not in r and (c.reg(0),c.reg(1))!=(0,0x8000)
                            or type(self.machine.board.interrupts.depth) is not int or self.machine.board.interrupts.depth!=r['gate']
                            or origin=='source1' and (not current_depth(self.machine.board.frame_clock,r)
                                or (c.reg(5),c.reg(6),c.reg(7))!=(1,0,0x06006000)
                                or c.reg(4)!=(p['node'] if p else RECORD_BASE+12*0xFF))):
                        self._fail('immediately retired18 native CPU/gate')
        except Trap as e:raise ValueError('Invalid OT756 owned deadline18 state') from e

    def summary(self):
        def plain(x):
            if type(x) is bytes:return x.hex()
            if type(x) is dict:return {k:plain(v) for k,v in x.items()}
            if type(x) is list:return [plain(v) for v in x]
            return deepcopy(x)
        return dict(policy=POLICY,read_policy=READ_POLICY,writes=self.writes,pending=plain(self.pending),completed=plain(self.completed),
            active=plain(self.active),due=plain(self.due),counter_event=plain(self.counter_event),
            acknowledged_generation=self.acknowledged_generation,history=plain(list(self.history)),
            backing=None if self.completed is None else dict(low=self.completed['low'],high=self.completed['high']),
            coverage='finite native source1 updater/source0 collector; original604C storage; native absolute target FN on existing virtual grid',
            effects='no guest RAM/callback/queue/time writes; due latched only, Source0 owns cause4')
