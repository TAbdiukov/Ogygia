"""Source1-owned delayed quiet sample, separate from startup.

Virtual8000 means completion/type0/payload0 at this exact caller. The native
request, poll, clear, decode, stores and return execute; no physical input,
guest output, IRQ or callback is manufactured by this component.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap
from .source1_geometry import fields, keys as geometry_keys, frame_sp, same_owner, current_depth

POLICY='ot756-source1-owned-positive-epoch-quiet-sample-v2'
REQUEST,STATUS,WORD=0x06006048,0x06006028,0x8000
START,POLL,CLEAR=0x03B72364,0x03B7236A,0x03B72374
SP,OUTPUT,LR=0x3C2C0,0x3C2D0,0x03B72361
MODE,FLAGS,SHADOW=0x03163E04,0x03163E05,0x03166B1E
BASE,IRQ_BASE=0x06006040,0x06002800
CODE=((0x03B72358,0x38),(0x03B428D2,0x36),(0x03B42A10,0xC),
      (0x16ECC,0x9C),(0x12150,0x10),(0x03C00960,0x10),(0x03C009F8,8))
FRAME_WORDS={0:0x03163DF4,8:IRQ_BASE,0xC:0x03B428E3,
    0x1C:0x16F45,0x20:IRQ_BASE,0x24:0x16E57}
# SavedR5 at+4, inherited parentR4/R5 at+14/+18 and savedR3/output+10
# are initialized native PUSH data, captured unchanged but otherwise opaque.
OWNER_FIELDS={'sp','frame','generation','tcb','stack_base','command','started_ticks',
              'started_epoch','ready_ticks','ready_epoch'}
RECORD_FIELDS={'sequence','generation','tcb','stack_base','sp','command_sequence',
    'command_generation','started_ticks','started_epoch','ready_ticks','ready_epoch',
    'cleared_ticks','cleared_epoch','word','type','payload'}
RECEIPT_FIELDS={'entry','pc','value','sequence','generation','tcb','stack_base'}


def integer(value,maximum=(1<<63)-1):
    return type(value) is int and 0<=value<=maximum


class Source1Sample:
    def __init__(self,machine):
        self.machine=machine
        self.phase='idle'
        self.last_ticks=0
        self.last_epoch=0
        self.owner=None
        self.pending=None
        self.observed=False
        self.calls=0
        self.history=deque(maxlen=32)
        self.receipt=None

    def _fail(self,reason):
        raise Trap(f'OT756 source1 quiet sample: {reason}; {self.machine.context()}')

    def owns_site(self,address):
        return (type(address) is int and address in (REQUEST,STATUS)
                and (self.owner is not None or self.machine.board.frame_clock.handler is not None
                    and self.machine.cpu.reg(13)==frame_sp(self.machine.board.frame_clock,SP)
                    and self.machine.cpu.reg(15) in (START,POLL,CLEAR)))

    def _code(self):
        from .rom_library import RomLibrary
        library=self.machine.rom_library
        if type(library) is not RomLibrary or library.machine is not self.machine:
            self._fail('original image/code proof owner changed')
        library._image()
        for address,size in CODE:library._original(address,size)

    def _source(self,write_address=None,*,event=False):
        from .frame_clock import Source1PeriodicClock,SOURCE,OWNER
        from .frame_power import Source1PowerCommand
        from .interrupts import InterruptController,SOURCE_MASK
        from .timers import Timers
        from .platform_services import StartupSample
        m=self.machine;b=m.board;c=b.frame_clock;q=b.interrupts
        if (getattr(b,'source1_sample',None) is not self or b.machine is not m
                or type(b.startup_sample) is not StartupSample or b.startup_sample.machine is not m
                or b.startup_sample.active is not False
                or type(m.profile.virtual_startup_sample) is not bool
                or m.profile.virtual_startup_sample is not True
                or type(m.profile.virtual_periodic_clock) is not bool
                or m.profile.virtual_periodic_clock is not True
                or type(c) is not Source1PeriodicClock or c.machine is not m):
            self._fail('opted-in typed Board/source1 owner required')
        lease=m.device_transaction
        if write_address is None:
            if lease is not None:self._fail('read/event/archive cannot inherit a bus lease')
            try:c.validate_state()
            except ValueError as error:self._fail(str(error))
        else:
            if lease is not None and (type(lease) is not tuple or len(lease)!=3
                    or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                    or (lease[1],lease[2])!=(write_address,write_address+2)):
                self._fail('only exact native Board halfword write lease is accepted')
            # Equivalent typed clock hardware proof, accepting only our live
            # STRH lease. Never clear that lease or call its no-lease validator.
            if (type(b.timers) is not Timers or type(q) is not InterruptController
                    or type(q.owners) is not dict or q.owners.get(SOURCE)!=OWNER
                    or type(q.depth) is not int or not 0<=q.depth<=0xFFFF
                    or any(type(v) is not int or not 0<=v<=SOURCE_MASK for v in (q.mask,q.causes))
                    or type(q.configuration) is not list or len(q.configuration)!=28
                    or type(q.configuration[SOURCE]) is not int or q.configuration[SOURCE]!=0x13
                    or type(q.initialization_control) is not int or q.initialization_control!=0
                    or type(q.fiq_selection) is not int or q.fiq_selection!=0
                    or c._word(0x3C30C)!=0x16E35):
                self._fail('typed counter/source1 installation ownership changed')
            c._structure();c._clock();c._code();c._setup()
        if c.phase not in ('ack-pending','ack-ready') or c.handler is None:
            self._fail('active owned source1 handler required')
        c._handler(c.handler)
        if (not event and (self.last_ticks,self.last_epoch)!=(c.last_ticks,c.last_epoch)
                or event and (c.last_ticks<=self.last_ticks or c.last_epoch!=self.last_epoch+1)):
            self._fail('sample access/event must consume the same current source1 epoch')
        if not q.mask&2:self._fail('source1 native in-service mask missing')
        p=getattr(b,'frame_power',None)
        if type(p) is not Source1PowerCommand or p.machine is not m:
            self._fail('prior native command80 owner changed')
        p._structure();p._history_time(c)
        if (not p.history or p.receipt!=p.history[-1]
                or p.history[-1]['value']!=0x80 or p.history[-1]['flag_after']!=4
                or p.history[-1]['generation']>=c.generation):
            self._fail('prior retired command80 with retained flag4 required')
        self._code()
        return c,p.history[-1]

    def _frame(self,clock):
        m=self.machine
        sp=frame_sp(clock,SP)
        if (not clock._ram(sp,0x28) or not clock._ram(MODE,2) or not clock._ram(SHADOW,2)
                or m.read(MODE,2)!=b'\1\0'
                or m.read(SHADOW,2)!=b'\1\0'):
            self._fail('native mode1/cleared-pending0/shadow1 or ordinary low frame changed')
        frame=m.read(sp,0x28)
        if any(int.from_bytes(frame[o:o+4],'little')!=v for o,v in FRAME_WORDS.items()):
            self._fail('original sample/caller/source1 helper initialized frame')
        return frame

    def _context(self,clock,pc):
        cpu=self.machine.cpu
        if (cpu.reg(15)!=pc or cpu.cpsr&0x3F!=0x33 or cpu.reg(13)!=frame_sp(clock,SP) or cpu.reg(14)!=LR
                or cpu.reg(2)!=BASE or cpu.reg(4)!=frame_sp(clock,OUTPUT) or cpu.reg(7)!=IRQ_BASE
                or not current_depth(clock)
                or cpu.reg(8)!=0x3C2FC or cpu.reg(10)!=clock.handler['stack_base']
                or self.machine.board.interrupts.depth!=1
                or pc!=START and cpu.reg(5)!=BASE-0x20):
            self._fail('exact sample Thumb/SVC/register/gate1 context')

    def _owner(self,clock,command):
        o=self.owner
        if (self.machine.board.interrupts.depth!=1
                or o['generation']!=clock.generation or o['tcb']!=clock.handler['tcb']
                or not same_owner(clock,SP,o)
                or o['stack_base']!=clock.handler['stack_base'] or o['command']!=command
                or o['started_ticks']<clock.handler['read_ticks']
                or o['started_epoch']<clock.handler['read_epoch']
                or self._frame(clock)!=o['frame']):
            self._fail('active handler/generation/command/output/frame lifetime changed')

    def _record_receipt(self,pc,value,clock):
        self.receipt=dict(entry=self.machine.instruction_entries,pc=pc,value=value,
            sequence=self.calls+(pc!=CLEAR),generation=clock.generation,
            tcb=clock.handler['tcb'],stack_base=clock.handler['stack_base'])
        if fields(clock.handler):
            self.receipt.update(sp=frame_sp(clock,SP),**fields(clock.handler))

    def write(self,address,width,value):
        if (type(address) is not int or address!=REQUEST or type(width) is not int or width!=2
                or type(value) is not int or value not in (0,1)):
            self._fail('only native REQUEST1/0 halfword stores are owned')
        self._structure();clock,command=self._source(address)
        pc=START if value else CLEAR;self._context(clock,pc)
        if value:
            if (self.phase!='idle' or self.machine.cpu.reg(1)!=1
                    or self.history and clock.generation<=self.history[-1]['generation']):
                self._fail('one request per distinct active source1 generation')
            frame=self._frame(clock)
            self.owner=dict(sp=frame_sp(clock,SP),frame=frame,generation=clock.generation,
                tcb=clock.handler['tcb'],stack_base=clock.handler['stack_base'],command=deepcopy(command),
                started_ticks=clock.last_ticks,started_epoch=clock.last_epoch,ready_ticks=None,ready_epoch=None,
                **fields(clock.handler))
            self.pending=dict(due_ticks=clock.last_ticks+1)
            self.phase='pending';self.observed=False
        else:
            if (self.phase!='ready' or self.observed is not True
                    or self.machine.cpu.reg(1)!=WORD or self.machine.cpu.reg(3)!=0):
                self._fail('clear requires the actually observed completed sample word')
            self._owner(clock,command);o=self.owner
            record=dict(sequence=self.calls+1,generation=o['generation'],tcb=o['tcb'],
                stack_base=o['stack_base'],sp=o['sp'],command_sequence=command['sequence'],
                command_generation=command['generation'],started_ticks=o['started_ticks'],
                started_epoch=o['started_epoch'],ready_ticks=o['ready_ticks'],ready_epoch=o['ready_epoch'],
                cleared_ticks=clock.last_ticks,cleared_epoch=clock.last_epoch,word=WORD,type=0,payload=0,
                **fields(o))
            self.calls+=1;self.history.append(record)
            self.owner=self.pending=None;self.phase='idle';self.observed=False
        self._record_receipt(pc,value,clock)

    def read(self,address,width):
        if type(address) is not int or address!=STATUS or type(width) is not int or width!=2:
            self._fail('only exact owned STATUS halfword polls are defined')
        self._structure();clock,command=self._source();self._context(clock,POLL)
        if self.phase not in ('pending','ready'):self._fail('status without an owned request')
        self._owner(clock,command)
        value=WORD if self.phase=='ready' else 0
        if value:self.observed=True
        self._record_receipt(POLL,value,clock)
        return value

    def observe_epoch(self):
        timer=self.machine.board.timers;ticks,epoch=timer.elapsed_ticks,timer.epochs
        if not integer(ticks) or not integer(epoch) or epoch>ticks:
            self._fail('typed existing time required')
        if ticks==self.last_ticks and epoch==self.last_epoch:return
        if ticks<=self.last_ticks or epoch<=self.last_epoch:self._fail('nonpositive time epoch')
        # Quiet opportunities never reopen history, code or expired native frames.
        if self.owner is None:
            self.last_ticks,self.last_epoch=ticks,epoch;return
        self._structure();clock,command=self._source(event=True);self._owner(clock,command)
        if self.phase=='pending' and ticks>=self.pending['due_ticks']:
            if epoch<=self.owner['started_epoch']:self._fail('completion needs a later positive epoch')
            self.phase='ready';self.pending=None
            self.owner['ready_ticks'],self.owner['ready_epoch']=ticks,epoch
        self.last_ticks,self.last_epoch=ticks,epoch

    def _structure(self):
        if (set(vars(self))!={'machine','phase','last_ticks','last_epoch','owner','pending','observed',
                'calls','history','receipt'} or self.phase not in ('idle','pending','ready')
                or not integer(self.last_ticks) or not integer(self.last_epoch) or self.last_epoch>self.last_ticks
                or not integer(self.calls) or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=min(self.calls,32) or type(self.observed) is not bool
                or (self.owner is not None)!=(self.phase!='idle') or self.observed and self.phase!='ready'
                or (self.pending is not None)!=(self.phase=='pending')):
            self._fail('typed protocol/history structure')
        previous=None
        for i,r in enumerate(self.history):
            if (type(r) is not dict or set(r)!=geometry_keys(RECORD_FIELDS,r) or any(not integer(v) for v in r.values())
                    or r['sequence']!=self.calls-len(self.history)+i+1 or r['sequence']>r['generation']
                    or r['sp']!=frame_sp(self.machine.board.frame_clock,SP,r)
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or not 1<=r['command_sequence']<=r['command_generation']<r['generation']
                    or not 0<r['stack_base']<=0xFFFFFFFF or r['stack_base']&3
                    or not r['started_ticks']<r['ready_ticks']<=r['cleared_ticks']
                    or not r['started_epoch']<r['ready_epoch']<=r['cleared_epoch']
                    or r['cleared_ticks']>self.last_ticks or r['cleared_epoch']>self.last_epoch
                    or any(r[k+'_epoch']>r[k+'_ticks'] for k in ('started','ready','cleared'))
                    or (r['word'],r['type'],r['payload'])!=(WORD,0,0)
                    or previous is not None and (r['generation']<=previous['generation']
                        or r['started_ticks']<previous['cleared_ticks'] or r['started_epoch']<previous['cleared_epoch'])):
                self._fail('typed retired sample chronology/scalars')
            previous=r
        if self.owner is not None:
            o=self.owner
            if (type(o) is not dict or set(o)!=geometry_keys(OWNER_FIELDS,o)
                    or o['sp']!=frame_sp(self.machine.board.frame_clock,SP,o)
                    or type(o['frame']) is not bytes or len(o['frame'])!=0x28
                    or any(not integer(o[k]) for k in ('generation','tcb','stack_base','started_ticks','started_epoch'))
                    or o['started_epoch']>o['started_ticks'] or o['started_ticks']>self.last_ticks
                    or o['started_epoch']>self.last_epoch or type(o['command']) is not dict
                    or set(o['command'])!=geometry_keys({'sequence','generation','tcb','sp','lr','ticks','epoch','value','flag_after'},o['command'])
                    or any(not integer(v) for v in o['command'].values())
                    or (o['ready_ticks'] is None)!=(self.phase=='pending')
                    or (o['ready_epoch'] is None)!=(self.phase=='pending')
                    or self.phase=='ready' and (not integer(o['ready_ticks']) or not integer(o['ready_epoch'])
                        or not o['started_ticks']<o['ready_ticks']<=self.last_ticks
                        or not o['started_epoch']<o['ready_epoch']<=self.last_epoch)
                    or self.phase=='pending' and (type(self.pending) is not dict
                        or set(self.pending)!={'due_ticks'} or type(self.pending['due_ticks']) is not int
                        or self.pending['due_ticks']!=o['started_ticks']+1
                        or self.last_ticks>=self.pending['due_ticks'])):
                self._fail('typed active sample lease/completion')
        r=self.receipt
        if (r is None)!=(self.calls==0 and self.owner is None):self._fail('receipt presence')
        receipt_keys=RECEIPT_FIELDS|({'sp','irq_depth'} if type(r) is dict and 'irq_depth' in r else set())
        if r is not None and (type(r) is not dict or set(r)!=receipt_keys
                or any(not integer(v) for v in r.values()) or not integer(self.machine.instruction_entries)
                or r['entry']>self.machine.instruction_entries or r['pc'] not in (START,POLL,CLEAR)
                or r['value'] not in ((1,) if r['pc']==START else (0,) if r['pc']==CLEAR else (0,WORD))
                or r['sequence']!=self.calls+(self.owner is not None)
                or self.owner is None and r['pc']!=CLEAR
                or self.owner is not None and r['pc']==CLEAR):
            self._fail('typed immediate native receipt')
        if r is not None:
            target=self.owner if self.owner is not None else self.history[-1]
            if any(r[k]!=target[k] for k in ('generation','tcb','stack_base')):
                self._fail('receipt must refer to the current owned/retired generation')
            if (fields(r)!=fields(target) or fields(r) and r['sp']!=target['sp']):
                self._fail('receipt nested geometry differs from its owned/retired generation')
            if self.owner is not None and ((self.observed and (r['pc'],r['value'])!=(POLL,WORD))
                    or (r['pc'],r['value'])==(POLL,WORD) and (self.phase!='ready' or not self.observed)):
                self._fail('observed readiness requires its actual status receipt')

    def validate_state(self):
        try:
            self._structure();m=self.machine;b=m.board
            if (getattr(b,'source1_sample',None) is not self or b.machine is not m
                    or self.last_ticks>b.timers.elapsed_ticks or self.last_epoch>b.timers.epochs):
                self._fail('restored component owner changed')
            if self.owner is not None:
                clock,command=self._source();self._owner(clock,command)
                pc=m.cpu.reg(15)
                if pc not in (START+2,START+4,POLL,POLL+2,POLL+4,POLL+6,CLEAR-2,CLEAR):
                    self._fail('pending archive must resume the actual native sample instruction window')
                # Only r5 changes during the native literal/subtract setup.
                saved=m.cpu.reg(5)
                expected=int.from_bytes(self.owner['frame'][4:8],'little') if pc==START+2 else BASE if pc==START+4 else BASE-0x20
                if saved!=expected:self._fail('pending native r5 setup phase')
                cpu=m.cpu
                if (pc in (START+2,START+4) and cpu.reg(1)!=1
                        or pc==POLL and cpu.reg(1) not in (0,1)
                        or pc in (POLL+2,POLL+4,POLL+6) and cpu.reg(1) not in (0,WORD)
                        or pc in (CLEAR-2,CLEAR) and (cpu.reg(1)!=WORD or not self.observed)
                        or pc==POLL+4 and cpu.reg(3)!=(cpu.reg(1)>>15)
                        or pc in (POLL+6,CLEAR-2) and cpu.reg(3)!=(0x80000000 if cpu.reg(1) else 0)
                        or pc==CLEAR and cpu.reg(3)!=0):
                    self._fail('pending native sample/shift/branch register phase')
                if (cpu.cpsr&0x3F!=0x33 or cpu.reg(13)!=frame_sp(clock,SP) or cpu.reg(14)!=LR
                        or cpu.reg(2)!=BASE or cpu.reg(4)!=frame_sp(clock,OUTPUT) or cpu.reg(7)!=IRQ_BASE
                        or not current_depth(clock)
                        or cpu.reg(8)!=0x3C2FC or cpu.reg(10)!=clock.handler['stack_base']
                        or b.interrupts.depth!=1):self._fail('pending native CPU/gate ownership')
            elif self.calls:
                from .frame_clock import PERIOD
                clock=b.frame_clock;clock.validate_state()
                if not (m.profile.virtual_startup_sample is True and m.profile.virtual_periodic_clock is True):
                    self._fail('retired sample incompatible with disabled policy')
                for r in self.history:
                    if (r['generation']>clock.generation or r['started_ticks']<clock.arm['ticks']
                            or r['generation']>(r['started_ticks']-clock.arm['ticks'])//PERIOD
                            or r['cleared_ticks']>clock.last_ticks or r['cleared_epoch']>clock.last_epoch):
                        self._fail('retired sample has no causal source1 time witness')
            r=self.receipt
            if r is not None and m.instruction_entries<=r['entry']+1:
                pc=m.cpu.reg(15)
                if pc==r['pc']:self._fail('direct host callback has not retired its native instruction')
                if pc==r['pc']+2:
                    register=1 if r['pc']==POLL else 1 if r['pc']==START else 3
                    clock=b.frame_clock
                    if (clock.handler is None or clock.generation!=r['generation']
                            or not same_owner(clock,SP,{**r,'sp':r.get('sp',SP)})
                            or m.cpu.cpsr&0x3F!=0x33 or m.cpu.reg(13)!=frame_sp(clock,SP) or m.cpu.reg(14)!=LR
                            or not current_depth(clock)
                            or m.cpu.reg(register)!=r['value'] or m.cpu.reg(4)!=frame_sp(clock,OUTPUT)
                            or m.cpu.reg(10)!=r['stack_base'] or b.interrupts.depth!=1):
                        self._fail('post-MMIO native CPU receipt changed')
        except Trap as error:
            raise ValueError(str(error)) from error

    def summary(self):
        owner=None if self.owner is None else {**self.owner,'frame':self.owner['frame'].hex()}
        return dict(policy=POLICY,phase=self.phase,owner=owner,pending=deepcopy(self.pending),
            observed=self.observed,calls=self.calls,last_ticks=self.last_ticks,last_epoch=self.last_epoch,
            history=list(self.history),receipt=self.receipt,
            coverage='Exact source1 quiet8000/type0/payload0; startup9000 remains separate',
            limitation='Virtual no-event input; no physical sample, output/IRQ/callback/task writes')
