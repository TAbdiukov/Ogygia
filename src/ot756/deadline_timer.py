"""Native source1 empty-list disabled18 pair.

Actual037 stops before the original low STRH0. This component records only the
ordered low0/high8000 stores. No initial read value, active countdown, cause,
time advancement, callback, guest RAM write or scheduler effect is supplied.
Owned by ot756.deadline_timer and Board.deadline_timer. The queued25 domain
has separate ownership and is deliberately not used by this class.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-source1-native-disabled-deadline18-pair-v1'
LOW, HIGH = 0x06006014, 0x06006018
WRITE_LOW, WRITE_HIGH = 0x176BE, 0x176C0
SP, CALLER_LR, SAVED_LR = 0x3C2C8, 0x1765F, 0x16EE3
FRAME_SIZE, CAPTURE_SIZE = 0x18, 0x20
CONTROL, PENDING, RECORD_BASE = 0x03167E9C, 0x03167EAC, 0x03167C60
CODE_SPANS = (
    (0x17658, 0xFD6BB4, 0x8C),       # Native updater and all consumed literals.
    (0x11724, 0xFD0C80, 0x20),       # Separate acquire/release native bridges.
    (0x03C00960, 0xC00960, 0x10),    # Original gate leaves and literal words.
    (0x03C009F8, 0xC009F8, 8),
)


class DeadlineTimerCounter18:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.pending = self.completed = None
        self.writes = 0
        self.history = deque(maxlen=32)

    @staticmethod
    def handles(address):
        return address in (LOW,HIGH)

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
            if lease is not None: self._fail('archive cannot own a foreign bus lease')
            try:
                clock.validate_state()
            except ValueError as error:
                self._fail(f'invalid source1 clock: {error}')
        else:
            if lease is not None and (type(lease) is not tuple or len(lease)!=3
                    or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                    or (lease[1],lease[2])!=(write_address,write_address+2)):
                self._fail('only the exact native Board halfword write lease is owned')
            # Preserve the Core STRH tuple. Clock._hardware rejects every live
            # tuple; duplicate its typed ownership proof with only the already
            # validated Board store exception. Never clear the common lease.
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
            self._fail('native source1 handler is not active')
        clock._handler(clock.handler)
        if not self._ram(0x03166B1E,2) or self.machine.read(0x03166B1E,2)!=b'\x01\x00':
            self._fail('native first-status shadow is not1')
        return clock

    def _frame(self):
        if not self._ram(SP,CAPTURE_SIZE):
            self._fail('source1 six-word updater and parent helper frame extent')
        frame=self.machine.read(SP,CAPTURE_SIZE)
        words=tuple(int.from_bytes(frame[i:i+4],'little') for i in range(0,CAPTURE_SIZE,4))
        if tuple(words[i] for i in (1,2,4,5,6,7))!=(
                0x06004000,0x03166B1E,0x06002800,SAVED_LR,0x06002800,0x16E57):
            self._fail('original six-word updater/helper saved returns or bases changed')
        # Saved r3 and r6 (words0/3) are opaque native PUSH values. Full bytes
        # are captured only while this pair remains active; no constants guessed.
        return frame

    def _controller(self):
        if not self._ram(CONTROL+4,2) or not self._ram(PENDING,2):
            self._fail('native consumed head/count/pending extent')
        head,count=self.machine.read(CONTROL+4,2)
        flag_ac,flag_ad=self.machine.read(PENDING,2)
        result=dict(head=head,count=count,flag_ac=flag_ac,flag_ad=flag_ad)
        if result!=dict(head=0xFF,count=0,flag_ac=0,flag_ad=0):
            self._fail('only native empty headFF/count0 after pending clears is owned')
        # EA4 mode and EA8 timestamp/cache are not consumed by this branch.
        # HeadFF produces an out-of-array r4; no record address is dereferenced.
        return result

    def _context(self, pc, clock):
        c,cpu=self.machine.context(),self.machine.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13
                or c['sp']!=SP or c['lr']!=CALLER_LR
                or cpu.reg(8)!=0x3C2FC or cpu.reg(10)!=clock.handler['stack_base']
                or type(self.machine.board.interrupts.depth) is not int
                or self.machine.board.interrupts.depth!=1
                or tuple(cpu.reg(i) for i in range(8))!=(
                    0,0x8000,PENDING,1,RECORD_BASE+12*0xFF,1,0,0x06006000)):
            self._fail('actual source1 empty-branch registers/frame/gate1 changed')

    def _packet(self, packet, clock):
        from .frame_clock import PERIOD
        keys={'sequence','generation','tcb','sp','frame','controller','first_ticks','first_epoch'}
        if (type(packet) is not dict or set(packet)!=keys
                or any(not self._integer(packet[k]) for k in keys-{'frame','controller'})
                or packet['sequence']!=self.writes+1 or packet['generation']!=clock.generation
                or packet['tcb']!=clock.handler['tcb'] or packet['sp']!=SP
                or type(packet['frame']) is not bytes or packet['frame']!=self._frame()
                or type(packet['controller']) is not dict
                or any(type(k) is not str or not self._integer(v) for k,v in packet['controller'].items())
                or packet['controller']!=self._controller()
                or not clock.handler['read_ticks']<=packet['first_ticks']<=clock.last_ticks
                or not clock.handler['read_epoch']<=packet['first_epoch']<=clock.last_epoch
                or not 0<packet['first_epoch']<=packet['first_ticks']
                or packet['generation']>(packet['first_ticks']-clock.arm['ticks'])//PERIOD
                or self.history and (packet['first_ticks']<self.history[-1]['retired_ticks']
                    or packet['first_epoch']<self.history[-1]['retired_epoch'])):
            self._fail('invalid or changed staged native disabled18 pair')

    def _structure(self):
        from .frame_clock import Source1PeriodicClock,PERIOD
        if (set(vars(self))!={'machine','firmware','pending','completed','writes','history'}
                or not self._integer(self.writes) or type(self.history) is not deque
                or self.history.maxlen!=32 or len(self.history)!=min(self.writes,32)
                or (self.completed is None)!=(self.writes==0)):
            self._fail('invalid bounded disabled18 structure')
        clock=getattr(self.machine.board,'frame_clock',None)
        if self.writes and (type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or any(not self._integer(getattr(clock,k,None)) for k in ('generation','last_ticks','last_epoch'))
                or type(clock.arm) is not dict or set(clock.arm)!={'retired_sp','control','gate','ticks','epoch'}
                or any(not self._integer(v) for v in clock.arm.values())):
            self._fail('retired disabled18 history lacks scalar source1 chronology')
        keys={'sequence','generation','tcb','sp','first_ticks','first_epoch','retired_ticks','retired_epoch','low','high','gate'}
        previous=None
        for sequence,record in enumerate(self.history,self.writes-len(self.history)+1):
            if (type(record) is not dict or set(record)!=keys or any(not self._integer(v) for v in record.values())
                    or record['sequence']!=sequence or not 0<record['generation']<=clock.generation
                    or record['sp']!=SP or (record['low'],record['high'],record['gate'])!=(0,0x8000,1)
                    or not 0x1A3C<=record['tcb']<0x26BC or (record['tcb']-0x1A3C)%0x40
                    or not clock.arm['ticks']<=record['first_ticks']<=record['retired_ticks']<=clock.last_ticks
                    or not clock.arm['epoch']<=record['first_epoch']<=record['retired_epoch']<=clock.last_epoch
                    or not 0<record['first_epoch']<=record['first_ticks']
                    or record['generation']>(record['first_ticks']-clock.arm['ticks'])//PERIOD
                    or record['retired_epoch']>record['retired_ticks']
                    or previous is not None and (record['first_ticks']<previous['retired_ticks']
                        or record['first_epoch']<previous['retired_epoch']
                        or record['generation']<previous['generation'])):
                self._fail('invalid retired scalar disabled18 record')
            previous=record
        if self.writes and (type(self.completed) is not dict or self.completed!=self.history[-1]
                or any(type(k) is not str or not self._integer(v) for k,v in self.completed.items())):
            self._fail('completed disabled18 backing and latest scalar journal disagree')

    def write(self, address, width, value):
        if (type(address) is not int or address not in (LOW,HIGH) or type(width) is not int or width!=2
                or type(value) is not int or value!=(0 if address==LOW else 0x8000)):
            self._fail('only native halfword disabled words0/8000 are owned')
        self._structure(); self._code()
        clock=self._source(write_address=address)
        self._context(WRITE_LOW if address==LOW else WRITE_HIGH,clock)
        if address==LOW:
            if self.pending is not None: self._fail('low store repeats an unretired pair')
            packet=dict(sequence=self.writes+1,generation=clock.generation,tcb=clock.handler['tcb'],sp=SP,
                frame=self._frame(),controller=self._controller(),first_ticks=clock.last_ticks,first_epoch=clock.last_epoch)
            self._packet(packet,clock)
            self.pending=packet
            self._trace('native_disabled_low_staged',value=0)
            return
        self._packet(self.pending,clock)
        record={k:self.pending[k] for k in ('sequence','generation','tcb','sp','first_ticks','first_epoch')}
        record.update(retired_ticks=clock.last_ticks,retired_epoch=clock.last_epoch,low=0,high=0x8000,gate=1)
        self.writes+=1; self.history.append(record); self.completed=deepcopy(record)
        self.pending=None             # Native release/POP may now reuse frames.
        self._trace('native_disabled_pair_committed',value=0x8000)

    def read(self, address, width):
        self._fail(f'deadline18 read input not observed: {address!r}/{width!r}')

    def validate_state(self):
        try:
            self._attachment()
            if self.machine.device_transaction is not None:
                self._fail('an archive cannot retain any live bus lease')
            self._structure()
            c=self.machine.context()
            if self.pending is not None:
                self._code(); clock=self._source(); self._packet(self.pending,clock)
                # Only actual retired low STRH atC0 can resume this half pair.
                # A direct host write while CPU remains atBE is unretired.
                self._context(WRITE_HIGH,clock)
            elif self.writes and c['state']=='Thumb' and c['mode']==0x13:
                if c['pc']==WRITE_HIGH:
                    self._fail('unretired host high callback cannot repeat an accepted store')
                if c['pc']==WRITE_HIGH+2 and ((c['sp'],c['lr'])!=(SP,CALLER_LR)
                        or tuple(self.machine.cpu.reg(i) for i in range(8))!=(
                            0,0x8000,PENDING,1,RECORD_BASE+12*0xFF,1,0,0x06006000)
                        or type(self.machine.board.interrupts.depth) is not int
                        or self.machine.board.interrupts.depth!=1):
                    self._fail('immediately-post-high native CPU/gate result changed')
        except Trap as error:
            raise ValueError('Invalid OT756 native disabled18 state') from error

    def _trace(self, event, **fields):
        self.machine.trace('deadline18_disabled_pair',event,writes=self.writes,**fields)

    def summary(self):
        pending=None if self.pending is None else {k:(v.hex() if type(v) is bytes else deepcopy(v))
                                                  for k,v in self.pending.items()}
        return dict(policy=POLICY,writes=self.writes,pending=pending,completed=deepcopy(self.completed),
            history=deepcopy(list(self.history)),backing=None if self.completed is None else {'low':0,'high':0x8000},
            coverage='original source1 headFF/count0 updater stores only; no reset/read/active-counter semantics',
            effects='no time advance, source cause, callback, guest RAM store or scheduler change')
