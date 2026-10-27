"""Finite Source0 IRQTask cleanup sample; virtual quiet8000, not sensor data.

The original five PUSHs, gate operations, request/poll/clear, decode and returns
remain firmware work. This owner never reopens the retired Source0 body frame.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap

POLICY='ot756-source0-mailbox-tx-irqtask-reset-quiet-sample-v1'
REQUEST,STATUS,WORD=0x06006048,0x06006028,0x8000
START,POLL,CLEAR,LR=0x03B72364,0x03B7236A,0x03B72374,0x03B72361
SP,OUTPUT,FRAME_SIZE=0x3C260,0x3C270,0x38
TCB,STACK_BASE,STACK_SIZE,ENTRY=0x1AFC,0x0314FA78,0x3E8,0x03CC6E75
MODE,FLAGS,SHADOW,BASE=0x03163E04,0x03163E05,0x03166B1C,0x06006040
FRAME_WORDS={0:0x03163DF4,0xC:0x03B428E3,0x14:1,0x1C:0x03B4293B,
             0x24:0x03CD248B,0x2C:0x03CA9DB9,0x34:0x1C913}
CODE=((0x1C90A,8),(0x1252C,0x10),(0x03CA9DB2,0x12),(0x03CD2484,0x12),
      (0x03CD2498,4),(0x03B428D2,0x72),(0x03B42A10,8),
      (0x03B72358,0x38),(0x03C00960,0x10),(0x03C009F8,8))
FIELDS=frozenset(('machine','phase','last_ticks','last_epoch','owner','pending',
                  'observed','calls','history','receipt'))
OWNER_FIELDS=frozenset(('sp','frame','generation','tcb','stack_base','source0_handler',
    'source0_event','started_ticks','started_epoch','ready_ticks','ready_epoch'))
RECORD_FIELDS=frozenset(('sequence','generation','tcb','stack_base','sp','started_ticks',
    'started_epoch','ready_ticks','ready_epoch','cleared_ticks','cleared_epoch','word','type','payload'))
RECEIPT_FIELDS=frozenset(('entry','pc','value','sequence','generation','tcb','stack_base','sp'))
POST_REQUEST=(START+2,START+4,POLL,POLL+2,POLL+4,POLL+6,CLEAR-2,CLEAR)
EVENT_FIELDS=frozenset(('generation','due_frame','due_ticks','observed_ticks','observed_epoch'))


def integer(value):return type(value) is int and 0<=value<1<<63


class Source0Sample:
    def __init__(self,machine):
        self.machine=machine;self.phase='idle';self.last_ticks=self.last_epoch=0
        self.owner=self.pending=self.receipt=None;self.observed=False
        self.calls=0;self.history=deque(maxlen=32)

    def _fail(self,reason):
        raise Trap(f'OT756 source0 cleanup quiet sample: {reason}; {self.machine.context()}')

    def owns_site(self,address):
        # Board.write calls this before SERVICE: nonowned addresses must be a
        # pure false predicate, without CPU, device-owner or memory access.
        if type(address) is not int or address not in (REQUEST,STATUS):return False
        return (self.owner is not None or self._callback_scope() and self.machine.cpu.reg(13)==SP
                and self.machine.cpu.reg(15) in (START,POLL,CLEAR)
                and self.machine.cpu.reg(14)==LR)

    def _callback_scope(self):
        """Finite owner selection; nested Source1 can use the identical SP."""
        from .source0_timer import Source0TimerIRQ
        from .frame_clock import Source1PeriodicClock
        from .source1_sample import Source1Sample
        m=self.machine;b=m.board;s=getattr(b,'source0_timer',None)
        c=getattr(b,'frame_clock',None);peer=getattr(b,'source1_sample',None)
        return (type(s) is Source0TimerIRQ and s.machine is m
                and s.kind=='mailbox-tx' and s.phase=='ack-ready' and type(s.handler) is dict
                and(s.handler.get('tcb'),s.handler.get('stack_base'),s.handler.get('stack_size'))
                    ==(TCB,STACK_BASE,STACK_SIZE)
                and type(c) is Source1PeriodicClock and c.machine is m and c.handler is None
                and type(peer) is Source1Sample and peer.machine is m and peer.owner is None)

    def _code(self):
        from .rom_library import RomLibrary
        lib=self.machine.rom_library
        if type(lib) is not RomLibrary or lib.machine is not self.machine:
            self._fail('original image/code proof owner changed')
        lib._image()
        for address,size in CODE:lib._original(address,size)

    def _source(self,write_address=None,*,event=False):
        from .board import Board
        from .frame_clock import Source1PeriodicClock
        from .source0_timer import Source0TimerIRQ,handler_fields
        from .source1_sample import Source1Sample
        from .platform_services import StartupSample
        from .power import PowerControl
        from .interrupts import InterruptController,SOURCE_MASK
        from .timers import Timers
        m=self.machine;b=m.board;s=getattr(b,'source0_timer',None);c=getattr(b,'frame_clock',None);q=b.interrupts
        if (type(b) is not Board or b.machine is not m or getattr(b,'source0_sample',None) is not self
                or type(s) is not Source0TimerIRQ or s.machine is not m
                or type(c) is not Source1PeriodicClock or c.machine is not m
                or m.profile.virtual_startup_sample is not True
                or m.profile.virtual_periodic_clock is not True or m.profile.virtual_dsp_mailbox is not True
                or type(b.startup_sample) is not StartupSample or b.startup_sample.machine is not m
                or b.startup_sample.phase!='done' or b.startup_sample.active is not False
                or type(b.source1_sample) is not Source1Sample or b.source1_sample.machine is not m
                or b.source1_sample.owner is not None or b.source1_sample.phase!='idle'
                or b.source1_sample.pending is not None
                or type(b.power) is not PowerControl or b.power.phase!='idle' or b.power.pending is not None):
            self._fail('typed independent sample/power/Source0 owners required')
        lease=m.device_transaction
        if lease is not None and (write_address is None or type(lease) is not tuple or len(lease)!=3
                or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                or lease[1:]!=(write_address,write_address+2)):
            self._fail('only the exact native Board REQUEST halfword lease is accepted')
        # Pure installed hardware proof accepting only that STRH lease. Never
        # clear a lease or call the no-lease full Source0 validator through it.
        if (type(b.timers) is not Timers or type(q) is not InterruptController
                or type(q.owners) is not dict or q.owners.get(0)!='queued-timer-expiry'
                or q.owners.get(1)!='periodic-frame-clock'
                or any(type(v) is not int or not 0<=v<=SOURCE_MASK for v in(q.mask,q.causes))
                or type(q.depth) is not int or not 0<=q.depth<=0xFFFF
                or type(q.configuration) is not list or len(q.configuration)!=28
                or type(q.configuration[0]) is not int or q.configuration[0]!=0xB
                or type(q.configuration[1]) is not int or q.configuration[1]!=0x13
                or type(q.initialization_control) is not int or q.initialization_control!=0
                or type(q.fiq_selection) is not int or q.fiq_selection!=0
                or not q.mask&1 or c._word(0x3C308)!=0x16BD5 or c._word(0x3C30C)!=0x16E35):
            self._fail('native Source0 installation/controller/in-service mask changed')
        c._structure();c._clock();c._code();c._setup()
        s._structure();s._code();s._event()
        if (s.kind!='mailbox-tx' or s.phase!='ack-ready' or s.handler is None or c.handler is not None
                or s.inputs!={'power_done':False,'first30':True,'body_done':True,'header':3,
                              'header_frame':None,'last30':False,'stamp':None}):
            self._fail('current completed-body/header Source0 TX callback lease required')
        s._handler(c)  # Live IRQ/task frame only; never s._body() or an expired header frame.
        h=s.handler
        if (set(h)!=handler_fields(h)
                or (h['tcb'],h['stack_kind'],h['stack_base'],h['stack_size'])!=(TCB,'task',STACK_BASE,STACK_SIZE)
                or m.read(0x2D35,1)!=b'\1' or m.u32(0x2D30)!=TCB
                or m.read(TCB+0x18,8)!=STACK_BASE.to_bytes(4,'little')+STACK_SIZE.to_bytes(4,'little')
                or m.read(STACK_BASE,4)!=ENTRY.to_bytes(4,'little')):
            self._fail('exact native IRQTask constructor/entry/depth changed')
        if ((s.last_ticks,s.last_epoch)!=(c.last_ticks,c.last_epoch)
                or not event and (self.last_ticks,self.last_epoch)!=(s.last_ticks,s.last_epoch)
                or event and (s.last_ticks<=self.last_ticks or s.last_epoch!=self.last_epoch+1)):
            self._fail('sample must consume the same positive Source0/board epoch')
        self._code()
        return s

    def _frame(self):
        m=self.machine;c=m.board.frame_clock
        if (not c._ram(SP,FRAME_SIZE) or not c._ram(MODE,2) or not c._ram(SHADOW,2)
                or m.read(MODE,2)!=b'\1\0' or m.read(SHADOW,2)!=b'\1\0'):
            self._fail('native cleanup mode1/flags0/Source0shadow1 changed')
        frame=m.read(SP,FRAME_SIZE)
        if any(int.from_bytes(frame[o:o+4],'little')!=v for o,v in FRAME_WORDS.items()):
            self._fail('five current original PUSH frames/caller returns/gate token changed')
        return frame

    def _context(self,pc):
        m=self.machine;cpu=m.cpu
        if (cpu.reg(15)!=pc or cpu.cpsr&0x3F!=0x33 or cpu.reg(13)!=SP or cpu.reg(14)!=LR
                or cpu.reg(2)!=BASE or cpu.reg(4)!=OUTPUT or cpu.reg(8)!=0x3C2FC
                or cpu.reg(10)!=STACK_BASE or m.board.interrupts.depth!=2
                or pc!=START and cpu.reg(5)!=BASE-0x20):
            self._fail('exact native sample Thumb/SVC/register/gate2 context')

    def _owner(self,source):
        o=self.owner
        if (self.machine.board.interrupts.depth!=2 or o['generation']!=source.mailbox_generation
                or o['source0_handler']!=source.handler or o['source0_event']!=source.event
                or o['source0_handler'] is source.handler or o['source0_event'] is source.event
                or o['started_ticks']<source.handler['first_ticks']
                or o['started_epoch']<source.handler['first_epoch'] or self._frame()!=o['frame']):
            self._fail('active Source0 generation/event/current callback frame lifetime changed')

    def _receipt(self,pc,value,source):
        self.receipt=dict(entry=self.machine.instruction_entries,pc=pc,value=value,
            sequence=self.calls+(self.owner is not None),generation=source.mailbox_generation,
            tcb=TCB,stack_base=STACK_BASE,sp=SP)

    def write(self,address,width,value):
        if (type(address) is not int or address!=REQUEST or type(width) is not int or width!=2
                or type(value) is not int or value not in(0,1)):
            self._fail('only native REQUEST1/0 halfword stores are owned')
        self._structure();s=self._source(address);pc=START if value else CLEAR;self._context(pc)
        if value:
            if (self.phase!='idle' or self.machine.cpu.reg(1)!=1
                    or self.history and s.mailbox_generation<=self.history[-1]['generation']):
                self._fail('one native cleanup request per distinct Source0 TX generation')
            frame=self._frame()
            self.owner=dict(sp=SP,frame=frame,generation=s.mailbox_generation,tcb=TCB,stack_base=STACK_BASE,
                source0_handler=deepcopy(s.handler),source0_event=deepcopy(s.event),
                started_ticks=s.last_ticks,started_epoch=s.last_epoch,ready_ticks=None,ready_epoch=None)
            self.pending=dict(due_ticks=s.last_ticks+1);self.phase='pending';self.observed=False
        else:
            if (self.phase!='ready' or self.observed is not True
                    or self.machine.cpu.reg(1)!=WORD or self.machine.cpu.reg(3)!=0):
                self._fail('clear requires the actually observed completed sample word')
            self._owner(s);o=self.owner
            self.history.append(dict(sequence=self.calls+1,generation=o['generation'],tcb=TCB,
                stack_base=STACK_BASE,sp=SP,started_ticks=o['started_ticks'],started_epoch=o['started_epoch'],
                ready_ticks=o['ready_ticks'],ready_epoch=o['ready_epoch'],cleared_ticks=s.last_ticks,
                cleared_epoch=s.last_epoch,word=WORD,type=0,payload=0))
            self.calls+=1;self.owner=self.pending=None;self.phase='idle';self.observed=False
        self._receipt(pc,value,s)

    def read(self,address,width):
        if type(address) is not int or address!=STATUS or type(width) is not int or width!=2:
            self._fail('only the native STATUS halfword poll is owned')
        self._structure();s=self._source();self._context(POLL)
        if self.phase not in('pending','ready'):self._fail('status without an owned request')
        self._owner(s);value=WORD if self.phase=='ready' else 0
        if value:self.observed=True
        self._receipt(POLL,value,s)
        return value

    def observe_epoch(self):
        t=self.machine.board.timers;ticks,epoch=t.elapsed_ticks,t.epochs
        if not integer(ticks) or not integer(epoch) or epoch>ticks:self._fail('typed existing board time required')
        if(ticks,epoch)==(self.last_ticks,self.last_epoch):return
        if ticks<=self.last_ticks or epoch<=self.last_epoch:self._fail('nonpositive board epoch')
        if self.owner is None:self.last_ticks,self.last_epoch=ticks,epoch;return
        self._structure();s=self._source(event=True);self._owner(s)
        if self.phase=='pending' and ticks>=self.pending['due_ticks']:
            if epoch<=self.owner['started_epoch']:self._fail('completion needs a later positive epoch')
            self.phase='ready';self.pending=None;self.owner['ready_ticks']=ticks;self.owner['ready_epoch']=epoch
        self.last_ticks,self.last_epoch=ticks,epoch

    def _structure(self):
        from .source0_timer import handler_fields
        if (set(vars(self))!=FIELDS or self.phase not in('idle','pending','ready')
                or not integer(self.last_ticks) or not integer(self.last_epoch) or self.last_epoch>self.last_ticks
                or not integer(self.calls) or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=min(self.calls,32) or type(self.observed) is not bool
                or (self.owner is not None)!=(self.phase!='idle')
                or (self.pending is not None)!=(self.phase=='pending') or self.observed and self.phase!='ready'):
            self._fail('typed protocol/history/clocks')
        previous=None
        for i,r in enumerate(self.history):
            if (type(r) is not dict or set(r)!=RECORD_FIELDS or any(not integer(v) for v in r.values())
                    or (r['sp'],r['tcb'],r['stack_base'])!=(SP,TCB,STACK_BASE)
                    or r['sequence']!=self.calls-len(self.history)+i+1 or not 0<r['sequence']<=r['generation']
                    or not r['started_ticks']<r['ready_ticks']<=r['cleared_ticks']<=self.last_ticks
                    or not r['started_epoch']<r['ready_epoch']<=r['cleared_epoch']<=self.last_epoch
                    or any(r[k+'_epoch']>r[k+'_ticks']for k in('started','ready','cleared'))
                    or (r['word'],r['type'],r['payload'])!=(WORD,0,0)
                    or previous is not None and (r['generation']<=previous['generation']
                        or r['started_ticks']<previous['cleared_ticks'] or r['started_epoch']<previous['cleared_epoch'])):
                self._fail('typed retired cleanup sample chronology/scalars')
            previous=r
        packets=[r for r in self.history]
        if self.owner is not None:
            o=self.owner
            if (type(o) is not dict or set(o)!=OWNER_FIELDS
                    or any(not integer(o[k])for k in('sp','generation','tcb','stack_base','started_ticks','started_epoch'))
                    or(o['sp'],o['tcb'],o['stack_base'])!=(SP,TCB,STACK_BASE) or o['generation']==0
                    or type(o['frame']) is not bytes or len(o['frame'])!=FRAME_SIZE
                    or type(o['source0_handler']) is not dict or set(o['source0_handler'])!=handler_fields(o['source0_handler'])
                    or any(not integer(o['source0_handler'][k])for k in handler_fields(o['source0_handler'])-{
                        'frame','interrupted_frame','stack_kind'})
                    or type(o['source0_handler']['stack_kind']) is not str
                    or o['source0_handler']['stack_kind']!='task'
                    or type(o['source0_handler']['frame']) is not bytes or len(o['source0_handler']['frame'])!=16
                    or type(o['source0_handler']['interrupted_frame']) is not bytes
                    or len(o['source0_handler']['interrupted_frame'])!=0x34
                    or o['source0_handler']['power_before']>255 or o['source0_handler']['flag_before']>0xFFFF
                    or 'power_native_before'in o['source0_handler'] and o['source0_handler']['power_native_before']>255
                    or type(o['source0_event']) is not dict or set(o['source0_event'])!=EVENT_FIELDS
                    or any(not integer(v)for v in o['source0_event'].values())
                    or o['source0_event']['generation']!=o['generation']
                    or o['started_epoch']>o['started_ticks'] or o['started_ticks']>self.last_ticks
                    or o['started_epoch']>self.last_epoch
                    or(o['ready_ticks'] is None)!=(self.phase=='pending')
                    or(o['ready_epoch'] is None)!=(self.phase=='pending')
                    or self.phase=='ready' and(not integer(o['ready_ticks'])or not integer(o['ready_epoch'])
                        or not o['started_ticks']<o['ready_ticks']<=self.last_ticks
                        or not o['started_epoch']<o['ready_epoch']<=self.last_epoch)):
                self._fail('typed active cleanup sample lease/completion')
            packets.extend((o,o['source0_handler'],o['source0_event']))
        if self.pending is not None:
            if(type(self.pending) is not dict or set(self.pending)!={'due_ticks'}
                    or type(self.pending['due_ticks']) is not int
                    or self.pending['due_ticks']!=self.owner['started_ticks']+1
                    or self.last_ticks>=self.pending['due_ticks']):self._fail('pending positive epoch fence')
            packets.append(self.pending)
        r=self.receipt
        if(r is None)!=(self.calls==0 and self.owner is None):self._fail('actual receipt presence')
        if r is not None:
            if(type(r) is not dict or set(r)!=RECEIPT_FIELDS or any(not integer(v)for v in r.values())
                    or not integer(self.machine.instruction_entries) or r['entry']>self.machine.instruction_entries
                    or(r['sp'],r['tcb'],r['stack_base'])!=(SP,TCB,STACK_BASE)
                    or r['pc']not in(START,POLL,CLEAR)
                    or r['value']not in((1,)if r['pc']==START else(0,)if r['pc']==CLEAR else(0,WORD))
                    or r['sequence']!=self.calls+(self.owner is not None)
                    or self.owner is None and r['pc']!=CLEAR or self.owner is not None and r['pc']==CLEAR):
                self._fail('typed actual native receipt')
            target=self.owner if self.owner is not None else self.history[-1]
            if (r['generation']!=target['generation'] or self.observed and(r['pc'],r['value'])!=(POLL,WORD)
                    or self.owner is not None and(r['pc'],r['value'])==(POLL,WORD)
                        and(self.phase!='ready' or not self.observed)):
                self._fail('actual receipt/generation/observed word')
            packets.append(r)
        if len({id(p)for p in packets})!=len(packets):self._fail('mutable sample packet alias')

    def validate_state(self):
        try:
            self._structure();m=self.machine;b=m.board
            if(getattr(b,'source0_sample',None) is not self or b.machine is not m
                    or self.last_ticks>b.timers.elapsed_ticks or self.last_epoch>b.timers.epochs):
                self._fail('restored cleanup sample owner/clock changed')
            if self.owner is not None:
                s=self._source();self._owner(s);cpu=m.cpu;pc=cpu.reg(15)
                if pc not in POST_REQUEST:self._fail('pending archive must resume the actual native sample window')
                expected=int.from_bytes(self.owner['frame'][4:8],'little')if pc==START+2 else BASE if pc==START+4 else BASE-0x20
                if(cpu.reg(5)!=expected or cpu.cpsr&0x3F!=0x33 or cpu.reg(13)!=SP or cpu.reg(14)!=LR
                        or cpu.reg(2)!=BASE or cpu.reg(4)!=OUTPUT or cpu.reg(8)!=0x3C2FC
                        or cpu.reg(10)!=STACK_BASE or b.interrupts.depth!=2
                        or pc in(START+2,START+4)and cpu.reg(1)!=1
                        or pc==POLL and cpu.reg(1)not in(0,1)
                        or pc in(POLL+2,POLL+4,POLL+6)and cpu.reg(1)not in(0,WORD)
                        or pc in(CLEAR-2,CLEAR)and(cpu.reg(1)!=WORD or not self.observed)
                        or pc==POLL+4 and cpu.reg(3)!=cpu.reg(1)>>15
                        or pc in(POLL+6,CLEAR-2)and cpu.reg(3)!=(0x80000000 if cpu.reg(1) else 0)
                        or pc==CLEAR and cpu.reg(3)!=0):self._fail('pending native CPU/register/shift phase')
            elif self.calls:
                from .source0_timer import Source0TimerIRQ
                s=b.source0_timer
                if type(s) is not Source0TimerIRQ or s.machine is not m:
                    self._fail('retired cleanup sample has a foreign Source0 owner')
                s._structure()  # Scalar causal witness; no expired native frames.
                if(m.profile.virtual_startup_sample is not True or m.profile.virtual_periodic_clock is not True
                        or m.profile.virtual_dsp_mailbox is not True
                        or any(r['generation']>s.mailbox_generation or r['cleared_ticks']>s.last_ticks
                            or r['cleared_epoch']>s.last_epoch for r in self.history)):
                    self._fail('retired cleanup sample lacks its causal Source0 time witness')
            elif(self._callback_scope() and m.cpu.reg(13)==SP and m.cpu.reg(14)==LR
                    and m.cpu.reg(15)in POST_REQUEST):
                self._fail('dormant owner cannot hide an already requested cleanup sample')
            r=self.receipt
            if r is not None and m.instruction_entries<=r['entry']+1:
                pc=m.cpu.reg(15)
                if pc==r['pc']:self._fail('host callback has not retired its native instruction')
                if pc==r['pc']+2:
                    s=self._source();register=3 if r['pc']==CLEAR else 1
                    if(s.mailbox_generation!=r['generation'] or m.cpu.cpsr&0x3F!=0x33
                            or m.cpu.reg(13)!=SP or m.cpu.reg(14)!=LR or m.cpu.reg(register)!=r['value']
                            or m.cpu.reg(4)!=OUTPUT or b.interrupts.depth!=2):
                        self._fail('immediately post-MMIO native receipt changed')
        except Trap as error:raise ValueError(str(error))from error

    def summary(self):
        owner=deepcopy(self.owner)
        if owner is not None:
            owner['frame']=owner['frame'].hex()
            for key in('frame','interrupted_frame'):
                owner['source0_handler'][key]=owner['source0_handler'][key].hex()
        return dict(policy=POLICY,phase=self.phase,last_ticks=self.last_ticks,last_epoch=self.last_epoch,
            owner=owner,pending=deepcopy(self.pending),observed=self.observed,calls=self.calls,
            history=list(self.history),receipt=deepcopy(self.receipt),
            coverage='Exact Source0 TX IRQTask cleanup quiet8000/type0/payload0 with native decode/return',
            limitation='Virtual quiet input; no physical sensor, guest output/IRQ/callback/task writes')
