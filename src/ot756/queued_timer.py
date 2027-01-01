"""Native source1 queued25 stores/readback and virtual frame-grid countdown.

Active policy: loaded+1 frames on the existing virtual source1 arm/PERIOD grid.
No physical frequency, reset input, guest RAM/node/callback or IRQ0 effect.
Source0TimerIRQ alone owns line0 and retires due through a proved final poll.
"""
from .time_grid import frames_since, ticks_for_frame
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .source1_geometry import fields, keys as geometry_keys, frame_sp, same_owner, current_depth
from . import queued_error_disable as error_disable

POLICY = 'ot756-source1-inclusive-framegrid-queued25-counter-v5'
LOW, HIGH = 0x0600601C, 0x06006020
WRITE_LOW, WRITE_HIGH = 0x1BD1E, 0x1BD20
READ_LOW, READ_HIGH = 0x1BD24, 0x1BD26
SP, CALLER_LR, CONTROLLER = 0x3C2D0, 0x16EE7, 0x03169D40
FRAME_SIZE = 16
CODE_SPANS = ((0x1BCDC, 0xFDB238, 0x64),)
ACTIVE_LOW, ACTIVE_HIGH = 0x1BD0E, 0x1BD16
MAX_LOADED, SLOT_BASE, SLOT_END, SLOT_SIZE = 0x1FFFFFF, 0x58E8, 0x5E48, 0x20
SLOT_CODE_SPANS = ((0x03B7DC98,0xB7DC98,0x40), (0x03B7E0B8,0xB7E0B8,0x80))
PROGRAM_KEYS = frozenset(('generation','loaded','prior_delta','commit_frame','commit_ticks','commit_epoch',
                'duration_frames','due_frame','due_ticks','arm_ticks','arm_epoch','node','handle',
                'tcb','sp','source1_generation'))
# Retired scalar grammar is immutable; values are still checked on every call.
_LEGACY_RECORD_FIELDS = frozenset(('sequence','operation','write_sequence','generation','tcb','sp',
    'first_ticks','first_epoch','retired_ticks','retired_epoch','low','high'))
_LEGACY_RECORD_INTEGERS = tuple(sorted(_LEGACY_RECORD_FIELDS-{'operation'}))
_ACTIVE_WRITE_FIELDS = _LEGACY_RECORD_FIELDS|{'program'}
_ACTIVE_READ_FIELDS = _ACTIVE_WRITE_FIELDS|{'sampled_frame','sampled_word'}
_ACTIVE_WRITE_INTEGERS = tuple(sorted(_ACTIVE_WRITE_FIELDS-{'operation','program'}))
_ACTIVE_READ_INTEGERS = tuple(sorted(_ACTIVE_READ_FIELDS-{'operation','program'}))


class QueuedTimerCounter:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.pending = self.completed = None
        self.writes = self.reads = 0
        self.history = deque(maxlen=32)
        self.active = self.due = self.counter_event = None
        self.acknowledged_generation = 0

    @staticmethod
    def handles(address):
        return address in (LOW,HIGH)

    def _fail(self, reason):
        raise Trap(f'OT756 owned queued25 counter: {reason}; {self.machine.context()}')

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
        if (getattr(self.machine.board,'queued_timer',None) is not self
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
            self._fail('copied native programmer/getter lifetime ended')
        for address,offset,size in CODE_SPANS:
            original=data[offset:offset+size]
            if len(original)!=size or self.machine.read(address,size)!=original:
                self._fail(f'original programmer/getter/pool identity at {address:#x}')

    def _source(self, *, write_address=None):
        from .frame_clock import Source1PeriodicClock,SOURCE,OWNER
        from .interrupts import InterruptController,SOURCE_MASK
        from .timers import Timers
        self._attachment()
        b=self.machine.board; clock=getattr(b,'frame_clock',None); irq=b.interrupts
        if (type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or type(self.machine.profile.virtual_periodic_clock) is not bool
                or self.machine.profile.virtual_periodic_clock is not True):
            self._fail('opted-in native source1 clock owner required')
        lease=self.machine.device_transaction
        if write_address is None:
            if lease is not None: self._fail('read/archive cannot own a foreign bus lease')
            try:
                clock.validate_state()
            except ValueError as error:
                self._fail(f'invalid source1 clock: {error}')
        else:
            if lease is not None and (type(lease) is not tuple or len(lease)!=3
                    or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                    or (lease[1],lease[2])!=(write_address,write_address+2)):
                self._fail('only the exact native Board halfword write lease is owned')
            # Clock._hardware normally rejects every live device_transaction.
            # Preserve this already-proved Board STRH lease; never clear it.
            # Equivalent typed clock hardware proof, with only that exception.
            if (type(b.timers) is not Timers or type(irq) is not InterruptController
                    or type(irq.owners) is not dict or irq.owners.get(SOURCE)!=OWNER
                    or type(irq.depth) is not int or not 0<=irq.depth<=0xFFFF
                    or any(type(v) is not int or not 0<=v<=SOURCE_MASK for v in (irq.mask,irq.causes))
                    or type(irq.configuration) is not list or len(irq.configuration)!=28
                    or type(irq.configuration[SOURCE]) is not int or irq.configuration[SOURCE]!=0x13
                    or type(irq.initialization_control) is not int or irq.initialization_control!=0
                    or type(irq.fiq_selection) is not int or irq.fiq_selection!=0
                    or self._word(0x3C30C)!=0x16E35):
                self._fail('typed clock/counter/source1 installation ownership changed')
            clock._structure(); clock._clock(); clock._code(); clock._setup()
        if clock.phase not in ('ack-pending','ack-ready') or clock.handler is None:
            self._fail('the native source1 handler is not active')
        # Reused at native write while its Board tuple remains live, and at
        # read after normal clock validation. This checks active IRQ/TCB/frame
        # ownership without constraining arbitrary nested current PC or SP.
        clock._handler(clock.handler)
        if not self._ram(0x03166B1E,2) or self.machine.read(0x03166B1E,2)!=b'\x01\x00':
            self._fail('native first-status shadow is not1')
        return clock

    def _frame(self):
        if error_disable.candidate(self.machine):
            return error_disable.frame(self,self.machine.board.frame_clock)
        sp=frame_sp(self.machine.board.frame_clock,SP)
        if not self._ram(sp,FRAME_SIZE+8):
            self._fail('source1 programmer/helper frame extent')
        frame=self.machine.read(sp,FRAME_SIZE)
        words=tuple(int.from_bytes(frame[i:i+4],'little') for i in range(0,16,4))
        if ((words[0],words[1],words[3])!=(0x06004000,0x03166B1E,CALLER_LR)
                or self._word(sp+0x10)!=0x06002800 or self._word(sp+0x14)!=0x16E57):
            self._fail('original source1 programmer/helper saved returns or words changed')
        return frame                  # Saved r6 is captured, not initialized by us.

    def _controller(self, operation):
        if not self._ram(CONTROLLER,0x18):
            self._fail('native controller consumed-field extent')
        head=self._word(CONTROLLER+4)
        dirty=self.machine.read(CONTROLLER+2,1)[0]
        if head!=0 or dirty!=0:
            self._fail('only the exact empty, clean native list is owned')
        result=dict(head=head,dirty=dirty)
        if operation=='write':
            result.update(cancel=self.machine.read(CONTROLLER+3,1)[0],cache=self._word(CONTROLLER+0x14))
            if result['cancel']!=0 or result['cache']!=0x1FFFFFF:
                self._fail('native disabled-branch flag/cache stores have not retired')
        # Getter does not consume the previous cache. Native1BD2E changes it
        # to0 after decoding0/8000; future reads must not freeze old sentinel.
        return result

    def _context(self, pc, operation, clock):
        if error_disable.candidate(self.machine):
            error_disable.context(self,pc,operation,clock)
            return
        c,cpu=self.machine.context(),self.machine.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13
                or c['sp']!=frame_sp(clock,SP) or c['lr']!=CALLER_LR or not current_depth(clock)
                or cpu.reg(8)!=0x3C2FC
                or type(self.machine.board.interrupts.depth) is not int
                or self.machine.board.interrupts.depth!=0
                or (cpu.reg(1),cpu.reg(2),cpu.reg(3))!=(CONTROLLER,HIGH,0x06006000)):
            self._fail('original Thumb/SVC caller/base/frame/gate context changed')
        expected=(0x1FFFFFF,0,0x8000) if operation=='write' else (0,0x06004000,0x03166B1E)
        if (cpu.reg(0),cpu.reg(4),cpu.reg(5))!=expected:
            self._fail('original disabled store/getter full source registers changed')

    def _packet(self, packet, clock):
        keys={'operation','write_sequence','generation','tcb','sp','frame','controller','first_ticks','first_epoch'}
        driver=type(packet) is dict and error_disable.FIELD in packet
        if driver:keys=keys|{error_disable.FIELD}
        if (type(packet) is not dict or set(packet)!=geometry_keys(keys,packet) or type(packet['operation']) is not str
                or packet['operation'] not in ('write','read')
                or any(not self._integer(packet[k]) for k in keys-{'operation','frame','controller'})
                or packet['write_sequence']!=self.writes+(packet['operation']=='write')
                or packet['generation']!=clock.generation or packet['tcb']!=clock.handler['tcb']
                or not (error_disable.packet_owner(self,clock,packet) if driver else same_owner(clock,SP,packet))
                or type(packet['frame']) is not bytes or packet['frame']!=self._frame()
                or type(packet['controller']) is not dict
                or any(type(k) is not str or not self._integer(v) for k,v in packet['controller'].items())
                or packet['controller']!=self._controller(packet['operation'])
                or not clock.handler['read_ticks']<=packet['first_ticks']<=clock.last_ticks
                or not clock.handler['read_epoch']<=packet['first_epoch']<=clock.last_epoch
                or not 0<packet['first_epoch']<=packet['first_ticks']
                or packet['generation']>frames_since(clock,packet['first_ticks'],clock.arm['ticks'])
                or self.history and (packet['first_ticks']<self.history[-1]['retired_ticks']
                    or packet['first_epoch']<self.history[-1]['retired_epoch'])):
            self._fail('invalid or changed staged native pair owner')

    def _new_packet(self, operation, clock):
        driver=error_disable.candidate(self.machine)
        packet=dict(operation=operation,write_sequence=self.writes+(operation=='write'),
            generation=clock.generation,tcb=clock.handler['tcb'],sp=error_disable.SP if driver else frame_sp(clock,SP),frame=self._frame(),
            controller=self._controller(operation),first_ticks=clock.last_ticks,first_epoch=clock.last_epoch,
            **fields(clock.handler))
        if driver:packet[error_disable.FIELD]=error_disable.RETURN
        self._packet(packet,clock)
        return packet

    def _legacy_record(self, record, clock):
        keys=_LEGACY_RECORD_FIELDS
        driver=type(record) is dict and error_disable.FIELD in record
        if driver:keys=keys|{error_disable.FIELD}
        if (type(record) is not dict or set(record)!=geometry_keys(keys,record) or type(record['operation']) is not str
                or record['operation'] not in ('write','read')
                or type(record['first_epoch']) is not int or record['first_epoch']<0
                or type(record['first_ticks']) is not int or record['first_ticks']<0
                or type(record['generation']) is not int or record['generation']<0
                or type(record['high']) is not int or record['high']<0
                or type(record['low']) is not int or record['low']<0
                or type(record['retired_epoch']) is not int or record['retired_epoch']<0
                or type(record['retired_ticks']) is not int or record['retired_ticks']<0
                or type(record['sequence']) is not int or record['sequence']<0
                or type(record['sp']) is not int or record['sp']<0
                or type(record['tcb']) is not int or record['tcb']<0
                or type(record['write_sequence']) is not int or record['write_sequence']<0
                or not 0<record['sequence']<=self.writes+self.reads
                or not 0<record['write_sequence']<=self.writes
                or not 0<record['generation']<=clock.generation
                or record['sp']!=(error_disable.scalar(self,record) if driver else frame_sp(clock,SP,record))
                or not 0x1A3C<=record['tcb']<0x26BC or (record['tcb']-0x1A3C)%0x40
                or not 0<record['first_epoch']<=record['retired_epoch']<=clock.last_epoch
                or not 0<record['first_ticks']<=record['retired_ticks']<=clock.last_ticks
                or record['first_epoch']>record['first_ticks'] or record['retired_epoch']>record['retired_ticks']
                or type(clock.arm) is not dict
                or not clock.arm['ticks']<=record['first_ticks']
                or not clock.arm['epoch']<=record['first_epoch']
                or record['generation']>frames_since(clock,record['first_ticks'],clock.arm['ticks'])
                or (record['low'],record['high'])!=(0,0x8000)):
            self._fail('invalid retired scalar disabled pair record')

    def _structure(self):
        from .frame_clock import Source1PeriodicClock
        if (set(vars(self))!={'machine','firmware','pending','completed','writes','reads','history','active','due','counter_event','acknowledged_generation'}
                or any(not self._integer(v) for v in (self.writes,self.reads))
                or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=min(self.writes+self.reads,32)
                or (self.completed is None)!=(self.writes==0) or self.reads and not self.writes
                or (self.counter_event is None)!=(self.due is None)):
            self._fail('invalid bounded queued25 counter structure')
        clock=getattr(self.machine.board,'frame_clock',None)
        if self.writes:
            if (type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                    or any(not self._integer(getattr(clock,k,None)) for k in ('generation','last_ticks','last_epoch'))
                    or type(clock.arm) is not dict or set(clock.arm)!={'retired_sp','control','gate','ticks','epoch'}
                    or any(not self._integer(v) for v in clock.arm.values())):
                self._fail('retired pair lacks its scalar source1 chronology')
            self._scalar_record(self.completed,clock)
            if self.completed['operation'] not in ('write','active-write') or self.completed['write_sequence']!=self.writes:
                self._fail('completed backing must be the latest exact native write')
        from .timer_history import accepts
        native_history = bool(self.history) and accepts(self,clock)
        previous=self.history[-1] if native_history else None
        for sequence,record in (() if native_history else enumerate(self.history,self.writes+self.reads-len(self.history)+1)):
            self._scalar_record(record,clock)
            if (record['sequence']!=sequence
                    or previous is not None and (record['first_ticks']<previous['retired_ticks']
                        or record['first_epoch']<previous['retired_epoch']
                        or record['generation']<previous['generation']
                        or record['write_sequence']!=previous['write_sequence']+(record['operation'] in ('write','active-write')))):
                self._fail('retired queued25 sequence or chronology changed')
            previous=record
        if previous is not None and previous['write_sequence']!=self.writes:
            self._fail('latest retired transaction does not own the completed backing')
        if self.completed is not None and self.history and self.completed['sequence']>=self.history[0]['sequence']:
            live_record=self.history[self.completed['sequence']-self.history[0]['sequence']]
            if live_record!=self.completed:
                self._fail('retained completed write and scalar journal disagree')
        if self.writes+self.reads<=32 and (sum(r['operation'] in ('write','active-write') for r in self.history)!=self.writes
                or sum(r['operation'] in ('read','active-read') for r in self.history)!=self.reads):
            self._fail('retained transaction accounting changed')
        self._active_structure(clock)

    def _retire(self, clock):
        p=self.pending
        record={k:p[k] for k in ('operation','write_sequence','generation','tcb','sp','first_ticks','first_epoch')}
        record.update(fields(p))
        record.update(error_disable.metadata(p))
        record.update(sequence=self.writes+self.reads+1,retired_ticks=clock.last_ticks,
                      retired_epoch=clock.last_epoch,low=0,high=0x8000)
        if p['operation']=='write':
            self.writes+=1; self.completed=deepcopy(record)
            self.active=self.due=None
        else:
            self.reads+=1
        self.history.append(record)
        self.pending=None             # No expired frame/controller lease remains.

    def _disabled_write(self, address, width, value):
        if (type(address) is not int or address not in (LOW,HIGH) or type(width) is not int or width!=2
                or type(value) is not int or value!=(0 if address==LOW else 0x8000)):
            self._fail('only ordered native halfword disabled words0/8000 are owned')
        self._structure(); self._code()
        clock=self._source(write_address=address)
        self._can_reprogram(clock=clock)
        self._context(WRITE_LOW if address==LOW else WRITE_HIGH,'write',clock)
        if address==LOW:
            if self.pending is not None: self._fail('low store repeats an unretired pair')
            self.pending=self._new_packet('write',clock)
            self._trace('disabled_low_staged',value=0)
            return
        if type(self.pending) is not dict or self.pending.get('operation')!='write':
            self._fail('high store has no owned prior low store')
        self._packet(self.pending,clock); self._retire(clock)
        self._trace('disabled_pair_committed',value=0x8000)

    def _disabled_read(self, address, width):
        if type(address) is not int or address not in (LOW,HIGH) or type(width) is not int or width!=2:
            self._fail('only ordered native halfword known-pair readback is owned')
        self._structure(); self._code()
        clock=self._source()
        self._context(READ_LOW if address==LOW else READ_HIGH,'read',clock)
        if self.completed is None:
            self._fail('initial disabled/reset read value is unknown')
        if address==LOW:
            if self.pending is not None: self._fail('low read repeats an unretired pair')
            self.pending=self._new_packet('read',clock)
            self._trace('known_disabled_low_latched',returned=0)
            return 0
        if type(self.pending) is not dict or self.pending.get('operation')!='read':
            self._fail('high read has no owned prior low read')
        self._packet(self.pending,clock); self._retire(clock)
        self._trace('known_disabled_readback_retired',returned=0x8000)
        return 0x8000

    def _legacy_validate_state(self):
        try:
            self._attachment()
            if self.machine.device_transaction is not None:
                self._fail('an archive cannot retain any live bus lease')
            self._structure()
            c=self.machine.context()
            if self.pending is not None:
                self._code(); clock=self._source(); self._packet(self.pending,clock)
                operation=self.pending['operation']
                # Exact adjacent-instruction retirement: host callbacks at
                #1BD1E/24 cannot create a resumable accepted half transaction.
                self._context(WRITE_HIGH if operation=='write' else READ_HIGH,operation,clock)
            elif c['state']=='Thumb' and c['mode']==0x13:
                if (self.writes and c['pc']==WRITE_HIGH) or (self.reads and c['pc']==READ_HIGH):
                    self._fail('unretired host high callback cannot resume an already accepted half')
                if self.writes and c['pc']==WRITE_HIGH+2:
                    if error_disable.FIELD in self.completed:
                        self._code();clock=self._source()
                        error_disable.scalar(self,self.completed)
                        error_disable.context(self,WRITE_HIGH+2,'write',clock)
                    elif (not current_depth(self.machine.board.frame_clock,self.completed)
                            or (c['sp'],c['lr'])!=(frame_sp(self.machine.board.frame_clock,SP,self.completed),CALLER_LR) or tuple(self.machine.cpu.reg(i) for i in (0,1,2,3,4,5))!=(
                            0x1FFFFFF,CONTROLLER,HIGH,0x06006000,0,0x8000)):
                        self._fail('immediately-post-high native store registers changed')
                if self.reads and c['pc']==READ_HIGH+2:
                    if (not current_depth(self.machine.board.frame_clock,self.history[-1])
                            or (c['sp'],c['lr'])!=(frame_sp(self.machine.board.frame_clock,SP,self.history[-1]),CALLER_LR) or tuple(self.machine.cpu.reg(i) for i in (0,1,2,3,4,5))!=(
                            0,CONTROLLER,0x8000,0x06006000,0x06004000,0x03166B1E)):
                        self._fail('immediately-post-high native read result changed')
        except Trap as error:
            raise ValueError('Invalid OT756 known-disabled queued25 state') from error

    def _trace(self, event, **fields):
        self.machine.trace('queued25_counter',event,writes=self.writes,reads=self.reads,**fields)

    def _legacy_summary(self):
        pending=None if self.pending is None else {k:(v.hex() if type(v) is bytes else deepcopy(v))
                                                  for k,v in self.pending.items()}
        return dict(policy=POLICY,writes=self.writes,reads=self.reads,pending=pending,
            completed=deepcopy(self.completed),history=deepcopy(list(self.history)),
            backing=None if self.completed is None else {'low':0,'high':0x8000},
            scope='source1 empty-list disabled pair/readback only; initial state UNKNOWN',
            effects='stored words only; no clock advance/countdown/source0 cause/callback/guest RAM write')


    def _program(self, p, clock):
        if (type(p) is not dict or set(p)!=geometry_keys(PROGRAM_KEYS,p) or any(type(v) is not int or v<0 for v in p.values())
                or not 0<p['generation']<=self.writes or not 0<=p['loaded']<=MAX_LOADED
                or not 0<=p['prior_delta']<=MAX_LOADED+1 or p['loaded']!=max(p['prior_delta']-1,0)
                or p['duration_frames']!=p['loaded']+1 or not 1<=p['duration_frames']<=0x2000000
                or p['due_frame']!=p['commit_frame']+p['duration_frames']
                or p['due_ticks']!=ticks_for_frame(clock,p['due_frame'],p['arm_ticks'])
                or type(clock.arm) is not dict or (p['arm_ticks'],p['arm_epoch'])!=(clock.arm['ticks'],clock.arm['epoch'])
                or not 0<p['arm_epoch']<=p['commit_epoch']<=clock.last_epoch
                or not p['arm_ticks']<=p['commit_ticks']<=clock.last_ticks
                or p['commit_epoch']>p['commit_ticks']
                or p['commit_frame']!=frames_since(clock,p['commit_ticks'],p['arm_ticks'])
                or not 0<p['source1_generation']<=p['commit_frame']
                or p['sp']!=frame_sp(clock,SP,p) or not 0x1A3C<=p['tcb']<0x26BC or (p['tcb']-0x1A3C)%0x40
                or not SLOT_BASE<=p['node']<SLOT_END or (p['node']-SLOT_BASE)%SLOT_SIZE
                or not 0<=p['handle']<=0xFFFF or p['handle']&0xFF!=(p['node']-SLOT_BASE)//SLOT_SIZE):
            self._fail('invalid immutable active program provenance')

    def _active_structure(self, clock):
        if not self._integer(self.acknowledged_generation) or self.acknowledged_generation>self.writes:
            self._fail('invalid acknowledged hardware generation')
        if self.active is None:
            if self.due is not None or self.completed is not None and self.completed['operation']=='active-write':
                self._fail('due/active backing has no active program')
        else:
            self._program(self.active,clock)
            if (self.active['generation']!=self.writes or type(self.completed) is not dict
                    or self.completed['operation']!='active-write' or self.completed['program']!=self.active):
                self._fail('active program and latest committed write disagree')
        if self.due is not None:
            d=self.due;p=self.counter_event;self._program(p,clock)
            if (type(d) is not dict or set(d)!={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
                    or any(not self._integer(v) for v in d.values())
                    or (d['generation'],d['due_frame'],d['due_ticks'])!=(p['generation'],p['due_frame'],p['due_ticks'])
                    or not self.acknowledged_generation<d['generation']
                    or not d['due_ticks']<=d['observed_ticks']<=clock.last_ticks
                    or not p['commit_epoch']<=d['observed_epoch']<=clock.last_epoch
                    or d['observed_epoch']>d['observed_ticks']):
                self._fail('invalid one-generation scalar due event')
            retained=next((r for r in self.history if r['operation']=='active-write'
                           and r['write_sequence']==p['generation']),None)
            if retained is not None and retained['program']!=p:
                self._fail('latched queued25 program differs from original retired write')
        from .source0_timer import Source0TimerIRQ
        peer=getattr(self.machine.board,'source0_timer',None)
        # Selected generation may advance while its previous final-POLL ACK
        # has aged out of the shared mixed-kind journal. Preserve the exact
        # completed generation independently of that new selected event.
        if (type(peer) is not Source0TimerIRQ or peer.machine is not self.machine
                or not self._integer(getattr(peer,'queued_acknowledged_generation',None))):
            self._fail('counter acknowledgement differs from stable source0 queued25 ACK')
        if self.acknowledged_generation:
            if (type(peer) is not Source0TimerIRQ or peer.machine is not self.machine
                    or type(peer.history) is not deque or peer.history.maxlen!=32 or not peer.history
                    or not self._integer(peer.generation) or not self.acknowledged_generation<=peer.generation<=self.writes
                    or not self._integer(peer.serviced) or not 0<peer.serviced<=peer.generation
                    or not self._integer(peer.counter_serviced)
                    or not self._integer(peer.mailbox_serviced)
                    or not self._integer(peer.rx_serviced)
                    or any(type(r) is not dict or r.get('kind') not in ('queued25','deadline18','mailbox-tx','mailbox-rx')
                        or not self._integer(r.get('generation')) for r in peer.history)):
                self._fail('counter acknowledgement lacks typed source0 scalar proof')
            # The mixed journal may end in an independent deadline18 ACK.
            # Select only the latest queued25 service; never reread old frames.
            queued=next((r for r in reversed(peer.history) if r['kind']=='queued25'),None)
            if queued is not None:
                if (queued['generation']!=self.acknowledged_generation
                        or type(queued.get('status_first')) is not int or queued['status_first']!=8
                        or type(queued.get('status_final')) is not int or queued['status_final']!=0x8000):
                    self._fail('counter acknowledgement differs from latest retired queued25 service')
            elif len(peer.history)!=32 or peer.serviced+peer.counter_serviced+peer.mailbox_serviced+peer.rx_serviced<=32:
                self._fail('aged queued25 acknowledgement lacks a full mixed service journal')
        if peer.queued_acknowledged_generation!=self.acknowledged_generation:
            self._fail('counter acknowledgement differs from stable source0 queued25 ACK')

    def _scalar_record(self, r, clock):
        if type(r) is dict and type(r.get('operation')) is str and r['operation'] in ('active-write','active-read'):
            keys=_ACTIVE_WRITE_FIELDS if r['operation']=='active-write' else _ACTIVE_READ_FIELDS
            integers=_ACTIVE_WRITE_INTEGERS if r['operation']=='active-write' else _ACTIVE_READ_INTEGERS
            if (set(r)!=geometry_keys(keys,r) or any(type(r[k]) is not int or r[k]<0 for k in integers)
                    or not 0<r['sequence']<=self.writes+self.reads or not 0<r['write_sequence']<=self.writes
                    or not 0<r['generation']<=clock.generation or r['sp']!=frame_sp(clock,SP,r)
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or not 0<r['first_epoch']<=r['retired_epoch']<=clock.last_epoch
                    or not 0<r['first_ticks']<=r['retired_ticks']<=clock.last_ticks
                    or r['first_epoch']>r['first_ticks'] or r['retired_epoch']>r['retired_ticks']
                    or r['generation']>frames_since(clock,r['first_ticks'],clock.arm['ticks'])):
                self._fail('invalid active scalar transaction record')
            self._program(r['program'],clock)
            p=r['program']
            if p['generation']!=r['write_sequence']:
                self._fail('transaction names a different hardware program')
            if r['operation']=='active-write':
                if ((r['low'],r['high'])!=(p['loaded']&0xFFFF,p['loaded']>>16)
                        or p['source1_generation']!=r['generation'] or p['tcb']!=r['tcb']
                        or p['sp']!=r['sp'] or fields(p)!=fields(r)
                        or (p['commit_ticks'],p['commit_epoch'])!=(r['retired_ticks'],r['retired_epoch'])):
                    self._fail('active store journal differs from its commit')
            elif (r['sampled_frame']!=frames_since(clock,r['first_ticks'],p['arm_ticks'])
                    or r['sampled_frame']<p['commit_frame']
                    or r['sampled_word']!=max(0,p['due_frame']-r['sampled_frame']-1)
                    or not 0<=r['sampled_word']<=MAX_LOADED
                    or (r['low'],r['high'])!=(r['sampled_word']&0xFFFF,r['sampled_word']>>16)):
                self._fail('active read journal differs from its sampled frame')
            return
        self._legacy_record(r,clock)

    def _clock_for_events(self):
        from .frame_clock import Source1PeriodicClock
        self._attachment()
        clock=getattr(self.machine.board,'frame_clock',None)
        if type(clock) is not Source1PeriodicClock or clock.machine is not self.machine:
            self._fail('active countdown lost its source1 grid owner')
        try: clock.validate_state()
        except ValueError as error: self._fail(f'invalid scalar clock owner: {error}')
        if type(self.machine.profile.virtual_periodic_clock) is not bool or not self.machine.profile.virtual_periodic_clock or clock.arm is None:
            self._fail('active countdown needs the opted-in established frame grid')
        return clock

    def _event_coherence(self, clock):
        if (self.active is not None and self.active['generation']>self.acknowledged_generation
                and clock.frames>=self.active['due_frame'] and self.due is None
                and not self._acknowledged_this_epoch(clock)):
            self._fail('positive frame crossing was not observed by queued25')

    def observe_epoch(self):
        self._attachment(); self._structure()
        if self.active is None: return
        clock=self._clock_for_events(); self._code()
        p=self.active
        if p['generation']<=self.acknowledged_generation or self.due is not None or clock.frames<p['due_frame']: return
        if self.pending is not None and self.pending.get('operation') in ('write','active-write'):
            self._fail('old expiry during staged reprogram is unresolved')
        if self._acknowledged_this_epoch(clock):return
        self.counter_event=deepcopy(p)
        self.due=dict(generation=p['generation'],due_frame=p['due_frame'],due_ticks=p['due_ticks'],
                      observed_ticks=clock.last_ticks,observed_epoch=clock.last_epoch)
        self._trace('active_due_scalar_latched',generation=p['generation'])

    def _can_reprogram(self, *, clock, active=False):
        if self.active is not None:
            self._event_coherence(clock)
        if self.due is not None:
            # A real Source1 update may reload the countdown before the
            # dispatcher enters the already selected Source0 generation.
            # Its scalar IRQ latch is independent of the new counter words.
            from .source0_timer import Source0TimerIRQ
            peer=getattr(self.machine.board,'source0_timer',None)
            if (not active or type(peer) is not Source0TimerIRQ or peer.machine is not self.machine
                    or peer.kind!='queued25' or peer.phase!='due' or peer.handler is not None
                    or peer.inputs is not None or peer.ack is not None or peer.event!=self.due
                    or peer.generation!=self.due['generation']
                    or not self.machine.board.interrupts.causes&1):
                self._fail('due reload requires the exact selected, not-yet-entered queued25 interrupt')
            peer._structure();peer._event()

    def _acknowledged_this_epoch(self, clock):
        # Re-evaluate a newer expired active program on the next ordinary
        # epoch after the genuine old final-POLL ACK, never during loading.
        from .source0_timer import Source0TimerIRQ
        peer=self.machine.board.source0_timer
        if (type(peer) is not Source0TimerIRQ or peer.machine is not self.machine
                or self.acknowledged_generation<=0
                or type(peer.queued_acknowledged_generation) is not int
                or peer.queued_acknowledged_generation!=self.acknowledged_generation
                or type(peer.history) is not deque or peer.history.maxlen!=32):return False
        return any(type(r) is dict and r.get('kind')=='queued25'
            and type(r.get('generation')) is int
            and r.get('generation')==self.acknowledged_generation and r.get('status_final')==0x8000
            and type(r.get('retired_ticks')) is int and type(r.get('retired_epoch')) is int
            and r.get('retired_ticks')==clock.last_ticks and r.get('retired_epoch')==clock.last_epoch
            for r in peer.history)

    def _active_owner(self):
        if not self._ram(CONTROLLER,0x18): self._fail('active controller extent')
        head=self._word(CONTROLLER+4)
        if not SLOT_BASE<=head<SLOT_END or (head-SLOT_BASE)%SLOT_SIZE or not self._ram(head,SLOT_SIZE):
            self._fail('active head is outside the43 native slots')
        loaded=self._word(head+4); handle=int.from_bytes(self.machine.read(head+0x14,2),'little')
        prior=self.machine.cpu.reg(6)
        result=dict(head=head,dirty=self.machine.read(CONTROLLER+2,1)[0],cancel=self.machine.read(CONTROLLER+3,1)[0],
                    cache=self._word(CONTROLLER+0x14),loaded=loaded,handle=handle,allocated=self.machine.read(head+0x18,1)[0])
        if (result['dirty']!=0 or result['cancel']!=0 or result['cache']!=loaded or result['allocated']!=0
                or handle&0xFF!=(head-SLOT_BASE)//SLOT_SIZE or not 0<=loaded<=MAX_LOADED
                or not 0<=prior<=MAX_LOADED+1 or loaded!=max(prior-1,0)):
            self._fail('native active head allocation/delta/cache ownership changed')
        for address,offset,size in SLOT_CODE_SPANS:
            if self.machine.read(address,size)!=self.machine.firmware.data[offset:offset+size]:
                self._fail('native slot initializer/allocator/free schema changed')
        return result

    def _active_context(self, pc, clock, owner):
        c,cpu=self.machine.context(),self.machine.cpu
        expected0=owner['head'] if pc in (ACTIVE_LOW,ACTIVE_LOW+2) else owner['loaded'] if pc==ACTIVE_LOW+4 else owner['loaded']>>16
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=frame_sp(clock,SP) or c['lr']!=CALLER_LR
                or not current_depth(clock)
                or tuple(cpu.reg(i) for i in (0,1,2,3,4,5))!=(expected0,owner['loaded'],HIGH,0x06006000,CONTROLLER,0x8000)
                or cpu.reg(8)!=0x3C2FC
                or type(self.machine.board.interrupts.depth) is not int or self.machine.board.interrupts.depth!=0):
            self._fail('original active source1 native store/register context')

    def _active_packet(self, p, clock):
        common={'operation','write_sequence','generation','tcb','sp','frame','controller','first_ticks','first_epoch'}
        if type(p) is not dict or type(p.get('operation')) is not str or p['operation'] not in ('active-write','active-read'):
            self._fail('invalid active packet operation')
        write=p['operation']=='active-write'
        keys=common|({'prior_delta'} if write else {'program','sampled_frame','sampled_word'})
        if (set(p)!=geometry_keys(keys,p) or any(not self._integer(p[k]) for k in keys-{'operation','frame','controller','program'})
                or p['write_sequence']!=self.writes+write or p['generation']!=clock.generation
                or p['tcb']!=clock.handler['tcb'] or not same_owner(clock,SP,p) or type(p['frame']) is not bytes or p['frame']!=self._frame()
                or type(p['controller']) is not dict
                or any(type(k) is not str or not self._integer(v) for k,v in p['controller'].items())
                or not clock.handler['read_ticks']<=p['first_ticks']<=clock.last_ticks
                or not clock.handler['read_epoch']<=p['first_epoch']<=clock.last_epoch
                or p['generation']>frames_since(clock,p['first_ticks'],clock.arm['ticks'])
                or self.history and (p['first_ticks']<self.history[-1]['retired_ticks'] or p['first_epoch']<self.history[-1]['retired_epoch'])):
            self._fail('invalid active pair chronology/frame ownership')
        if write:
            if p['controller']!=self._active_owner() or p['prior_delta']!=self.machine.cpu.reg(6):
                self._fail('staged active node/handle/delta changed')
        else:
            self._program(p['program'],clock)
            if (self.active!=p['program'] or p['controller']!=dict(dirty=0)
                    or not self._ram(CONTROLLER+2,1) or self.machine.read(CONTROLLER+2,1)!=b'\0'
                    or p['sampled_frame']!=frames_since(clock,p['first_ticks'],clock.arm['ticks'])
                    or not self.active['commit_frame']<=p['sampled_frame']<=clock.frames
                    or p['sampled_word']!=max(0,self.active['due_frame']-p['sampled_frame']-1)):
                self._fail('active sampled value/program changed')

    def _active_write(self, address, width, value):
        if type(address) is not int or address not in (LOW,HIGH) or type(width) is not int or width!=2 or type(value) is not int:
            self._fail('active programming requires native halfword access')
        self._structure(); self._code(); clock=self._source(write_address=address)
        self._can_reprogram(clock=clock,active=True)
        owner=self._active_owner(); self._active_context(ACTIVE_LOW if address==LOW else ACTIVE_HIGH,clock,owner)
        if value!=(owner['loaded']&0xFFFF if address==LOW else owner['loaded']>>16):
            self._fail('active bus value differs from full original source register')
        if address==LOW:
            if self.pending is not None: self._fail('active low repeats an unretired pair')
            p=dict(operation='active-write',write_sequence=self.writes+1,generation=clock.generation,tcb=clock.handler['tcb'],sp=frame_sp(clock,SP),
                frame=self._frame(),controller=owner,prior_delta=self.machine.cpu.reg(6),first_ticks=clock.last_ticks,first_epoch=clock.last_epoch,
                **fields(clock.handler))
            self._active_packet(p,clock); self.pending=p; return
        self._active_packet(self.pending,clock)
        if self.pending['operation']!='active-write': self._fail('active high needs active low')
        p=self.pending; loaded=owner['loaded']; frame=clock.frames
        program=dict(generation=self.writes+1,loaded=loaded,prior_delta=p['prior_delta'],commit_frame=frame,
            commit_ticks=clock.last_ticks,commit_epoch=clock.last_epoch,duration_frames=loaded+1,
            due_frame=frame+loaded+1,due_ticks=ticks_for_frame(clock,frame+loaded+1,clock.arm['ticks']),
            arm_ticks=clock.arm['ticks'],arm_epoch=clock.arm['epoch'],node=owner['head'],handle=owner['handle'],
            tcb=p['tcb'],sp=p['sp'],source1_generation=p['generation'],**fields(p))
        record={k:p[k] for k in ('operation','write_sequence','generation','tcb','sp','first_ticks','first_epoch')}
        record.update(fields(p))
        record.update(sequence=self.writes+self.reads+1,retired_ticks=clock.last_ticks,retired_epoch=clock.last_epoch,
                      low=loaded&0xFFFF,high=loaded>>16,program=deepcopy(program))
        self.writes+=1; self.history.append(record); self.completed=deepcopy(record); self.active=program; self.pending=None
        self._trace('active_framegrid_program_committed',loaded=loaded,due_frame=program['due_frame'])

    def _read_active_context(self, pc, clock, low=0):
        c,cpu=self.machine.context(),self.machine.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=frame_sp(clock,SP) or c['lr']!=CALLER_LR
                or not current_depth(clock)
                or tuple(cpu.reg(i) for i in range(6))!=(low,CONTROLLER,HIGH,0x06006000,0x06004000,0x03166B1E)
                or cpu.reg(8)!=0x3C2FC
                or type(self.machine.board.interrupts.depth) is not int or self.machine.board.interrupts.depth!=0):
            self._fail('original active counter getter context')

    def _active_read(self, address, width):
        if type(address) is not int or address not in (LOW,HIGH) or type(width) is not int or width!=2:
            self._fail('active readback requires original halfword pair')
        self._structure(); self._code(); clock=self._source(); self._event_coherence(clock)
        if address==LOW:
            self._read_active_context(READ_LOW,clock)
            if self.pending is not None: self._fail('active low read repeats a pair')
            word=max(0,self.active['due_frame']-clock.frames-1)
            p=dict(operation='active-read',write_sequence=self.writes,generation=clock.generation,tcb=clock.handler['tcb'],sp=frame_sp(clock,SP),
                frame=self._frame(),controller=dict(dirty=0),program=deepcopy(self.active),sampled_frame=clock.frames,
                sampled_word=word,first_ticks=clock.last_ticks,first_epoch=clock.last_epoch,**fields(clock.handler))
            self._active_packet(p,clock); self.pending=p; return word&0xFFFF
        self._active_packet(self.pending,clock)
        if self.pending['operation']!='active-read': self._fail('active high read needs active low')
        p=self.pending; self._read_active_context(READ_HIGH,clock,p['sampled_word']&0xFFFF)
        r={k:p[k] for k in ('operation','write_sequence','generation','tcb','sp','first_ticks','first_epoch','program','sampled_frame','sampled_word')}
        r.update(fields(p))
        r.update(sequence=self.writes+self.reads+1,retired_ticks=clock.last_ticks,retired_epoch=clock.last_epoch,
                 low=p['sampled_word']&0xFFFF,high=p['sampled_word']>>16)
        self.reads+=1; self.history.append(r); self.pending=None
        return r['high']

    def write(self, address, width, value):
        if self.machine.context()['pc'] in (ACTIVE_LOW,ACTIVE_HIGH):
            return self._active_write(address,width,value)
        return self._disabled_write(address,width,value)

    def read(self, address, width):
        if self.active is not None: return self._active_read(address,width)
        return self._disabled_read(address,width)

    def acknowledge_due(self, generation):
        from .source0_timer import Source0TimerIRQ
        self._structure(); clock=self._clock_for_events(); self._event_coherence(clock)
        peer=getattr(self.machine.board,'source0_timer',None)
        if (type(generation) is not int or self.due is None or generation!=self.due['generation']
                or type(peer) is not Source0TimerIRQ or peer.machine is not self.machine):
            self._fail('ACK must name the exact owned due/source0 generation')
        peer._ack_proof(generation,self.due)
        self.acknowledged_generation=generation; self.due=self.counter_event=None
        self._trace('due_retired_by_native_source0_final_poll',generation=generation)

    def validate_state(self):
        try:
            self._attachment()
            if self.machine.device_transaction is not None: self._fail('archive has live bus work')
            self._structure()
            clock=None
            if self.active is not None:
                clock=self._clock_for_events(); self._event_coherence(clock)
            p=self.pending; c=self.machine.context()
            if type(p) is dict and p.get('operation') in ('active-write','active-read'):
                self._code(); clock=self._source(); self._active_packet(p,clock)
                if p['operation']=='active-write':
                    if c['pc'] not in (0x1BD10,0x1BD12,0x1BD14,0x1BD16): self._fail('unretired active low store cannot resume')
                    self._active_context(c['pc'],clock,p['controller'])
                else: self._read_active_context(READ_HIGH,clock,p['sampled_word']&0xFFFF)
                return
            if self.active is None or p is not None:
                self._legacy_validate_state()
            if self.active is not None and c['state']=='Thumb' and c['mode']==0x13:
                if c['pc'] in (ACTIVE_HIGH,READ_HIGH): self._fail('unretired active high callback cannot resume')
                if c['pc']==ACTIVE_HIGH+2:
                    loaded=self.active['loaded']
                    if (not current_depth(self.machine.board.frame_clock,self.completed)
                            or (c['sp'],c['lr'])!=(frame_sp(self.machine.board.frame_clock,SP,self.completed),CALLER_LR) or tuple(self.machine.cpu.reg(i) for i in (0,1,2,3,4,5,6))!=(
                            loaded>>16,loaded,HIGH,0x06006000,CONTROLLER,0x8000,self.active['prior_delta'])):
                        self._fail('post-active-high store result changed')
                if c['pc']==READ_HIGH+2:
                    r=self.history[-1]
                    if (r['operation']!='active-read' or not current_depth(self.machine.board.frame_clock,r)
                            or (c['sp'],c['lr'])!=(frame_sp(self.machine.board.frame_clock,SP,r),CALLER_LR)
                            or self.machine.cpu.reg(0)!=r['low'] or self.machine.cpu.reg(2)!=r['high']):
                        self._fail('post-active-high read result changed')
        except Trap as error: raise ValueError('Invalid OT756 framegrid queued25 counter state') from error

    def summary(self):
        result=self._legacy_summary()
        result.update(active=deepcopy(self.active),due=deepcopy(self.due),counter_event=deepcopy(self.counter_event),acknowledged_generation=self.acknowledged_generation,
            scope='owned source1 disabled/active25 original writes and latched getter; no initial input',
            effects='frame-grid countdown/scalar due only; no IRQ0/guest RAM/task/callback writes',
            timing='explicit inclusive L+1 on existing source1 arm/1024-tick grid; no recovered physical rate',
            irq='due scalar only; Source0TimerIRQ owns line0 and exact final-poll ACK')
        if self.active is not None:
            word=max(0,self.active['due_frame']-self.machine.board.frame_clock.frames-1)
            result['backing']={'low':word&0xFFFF,'high':word>>16}
        return result
