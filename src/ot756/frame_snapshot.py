"""One owned source1 high/low frame-number snapshot.

The native two halfword reads and cache/flag stores are original instructions.
Frame number = the opted-in virtual periodic clock's frame count modulo297000h
is an explicit input policy, not a recovered physical counter or phase. Reads
never advance time. This is not an alias of the independent48-bit free counter.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .source1_geometry import fields, keys as geometry_keys, frame_sp, same_owner, current_depth

POLICY = 'ot756-source1-native-latched-frame-number-297000-v2'
BASE, HIGH, LOW = 0x06006000, 0x06006004, 0x06006000
HIGH_PC, LOW_PC = 0x03B72062, 0x03B72064
CALLER_LR, SP = 0x03B7887B, 0x3C2D8
FLAG, CACHE, MODULUS = 0x03167EA4, 0x03167EA8, 0x297000
FRAME_WORDS = (0x06004000, 0x16ED3, 0x06002800, 0x16E57)
CODE_SPANS = (
    (0x03B72060, 0xB72060, 0x10),
    (0x03B7886C, 0xB7886C, 0x20),
    (0x120C0, 0xFD161C, 0x10),
    (0x16ECC, 0xFD6428, 0x9C),
)


class Source1FrameSnapshot:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.pending = None
        self.calls = 0
        self.history = deque(maxlen=32)

    @staticmethod
    def handles(address):
        return address in (HIGH, LOW)

    def _fail(self, reason):
        raise Trap(f'OT756 owned source1 frame snapshot: {reason}; {self.machine.context()}')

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

    def _code(self):
        image = getattr(self.machine,'firmware',None)
        data,raw = getattr(image,'data',None),getattr(image,'file_data',None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached = self.firmware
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
            self._fail('copied native source1 helper lifetime ended')
        for address,offset,size in CODE_SPANS:
            original=data[offset:offset+size]
            if len(original)!=size or self.machine.read(address,size)!=original:
                self._fail(f'original timestamp caller/leaf/bridge/pool identity at {address:#x}')

    def _source(self):
        from .frame_clock import Source1PeriodicClock
        board = self.machine.board
        clock = getattr(board,'frame_clock',None)
        if (getattr(board,'frame_snapshot',None) is not self or board.machine is not self.machine
                or self.machine.device_transaction is not None
                or type(clock) is not Source1PeriodicClock or clock.machine is not self.machine):
            self._fail('board/source1 clock or foreign bus ownership')
        try:
            clock.validate_state()
        except ValueError as error:
            self._fail(f'invalid active source1 clock: {error}')
        if (type(self.machine.profile.virtual_periodic_clock) is not bool
                or self.machine.profile.virtual_periodic_clock is not True
                or clock.phase not in ('ack-pending','ack-ready') or clock.handler is None
                or not self._ram(FLAG,2)
                or self.machine.read(FLAG,2)!=b'\x02\x00'
                or self.machine.read(0x03166B1E,2)!=b'\x01\x00'):
            self._fail('original source1-origin flag2 timestamp capture is not active')
        return clock

    def _frame(self):
        sp=frame_sp(self.machine.board.frame_clock,SP)
        if not self._ram(sp,16):
            self._fail('source1 helper frame outside ordinary RAM')
        frame=self.machine.read(sp,16)
        words=tuple(int.from_bytes(frame[i:i+4],'little') for i in range(0,16,4))
        if words!=FRAME_WORDS:
            self._fail(f'original source1 timestamp caller frame changed: {words}')
        return frame

    def _context(self, pc, clock):
        c,cpu=self.machine.context(),self.machine.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13
                or c['sp']!=frame_sp(clock,SP) or c['lr']!=CALLER_LR
                or not current_depth(clock)
                or cpu.reg(0)!=BASE or cpu.reg(4)!=FLAG
                or cpu.reg(8)!=0x3C2FC or cpu.reg(10)!=clock.handler['stack_base']
                or self.machine.board.interrupts.depth!=0):
            self._fail('original Thumb/SVC source1 timestamp leaf/register context changed')

    def _packet(self, packet, clock):
        from .frame_clock import PERIOD
        keys={'sequence','generation','tcb','sp','frame','frame_count','frame_number',
              'high','sampled_ticks','sampled_epoch'}
        if (type(packet) is not dict or set(packet)!=geometry_keys(keys,packet)
                or any(not self._integer(packet[k]) for k in keys-{'frame'})
                or packet['sequence']!=self.calls+1 or not same_owner(clock,SP,packet)
                or packet['generation']!=clock.generation or packet['tcb']!=clock.handler['tcb']
                or not 0<packet['generation']<=packet['frame_count']<=clock.frames
                or packet['frame_number']!=packet['frame_count']%MODULUS
                or packet['high']!=packet['frame_number']>>16
                or type(packet['frame']) is not bytes or packet['frame']!=self._frame()
                or not 0<packet['sampled_epoch']<=packet['sampled_ticks']<=clock.last_ticks
                or packet['sampled_epoch']>clock.last_epoch
                or packet['sampled_ticks']<clock.handler['read_ticks']
                or packet['sampled_epoch']<clock.handler['read_epoch']
                or packet['frame_count']!=(packet['sampled_ticks']-clock.arm['ticks'])//PERIOD):
            self._fail('invalid or changed pending high-half snapshot owner')

    def _structure(self):
        from .frame_clock import PERIOD
        if (set(vars(self))!={'machine','firmware','pending','calls','history'}
                or not self._integer(self.calls) or type(self.history) is not deque
                or self.history.maxlen!=32 or len(self.history)!=min(self.calls,32)):
            self._fail('invalid bounded snapshot history structure')
        previous=None
        clock=getattr(getattr(self.machine,'board',None),'frame_clock',None)
        arm=getattr(clock,'arm',None)
        if self.calls and (clock is None or any(not self._integer(getattr(clock,k,None))
                for k in ('generation','frames','last_ticks','last_epoch'))
                or type(arm) is not dict or set(arm)!={'retired_sp','control','gate','ticks','epoch'}
                or any(not self._integer(value) for value in arm.values())
                or not 0<arm['epoch']<=arm['ticks']<=clock.last_ticks
                or arm['epoch']>clock.last_epoch):
            self._fail('retired snapshot history lacks its scalar clock chronology')
        keys={'sequence','generation','tcb','sp','frame_count','frame_number','high','low',
              'sampled_ticks','sampled_epoch','completed_ticks','completed_epoch'}
        for index,r in enumerate(self.history,self.calls-len(self.history)+1):
            if (type(r) is not dict or set(r)!=geometry_keys(keys,r) or any(not self._integer(v) for v in r.values())
                    or r['sequence']!=index or r['sp']!=frame_sp(clock,SP,r)
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or not 0<r['generation']<=r['frame_count']
                    or r['frame_number']!=r['frame_count']%MODULUS
                    or (r['high'],r['low'])!=(r['frame_number']>>16,r['frame_number']&0xFFFF)
                    or not 0<r['sampled_epoch']<=r['completed_epoch']
                    or not 0<r['sampled_ticks']<=r['completed_ticks']
                    or r['sampled_epoch']>r['sampled_ticks'] or r['completed_epoch']>r['completed_ticks']
                    or r['generation']>clock.generation or r['frame_count']>clock.frames
                    or r['completed_ticks']>clock.last_ticks or r['completed_epoch']>clock.last_epoch
                    or r['frame_count']!=(r['sampled_ticks']-arm['ticks'])//PERIOD
                    or r['sampled_epoch']<arm['epoch']
                    or previous is not None and (r['sampled_ticks']<previous['completed_ticks']
                        or r['sampled_epoch']<previous['completed_epoch']
                        or r['generation']<previous['generation'] or r['frame_count']<previous['frame_count'])):
                self._fail('invalid retired scalar frame snapshot record')
            previous=r

    def read(self, address, width):
        if type(address) is not int or type(width) is not int or width!=2 or address not in (HIGH,LOW):
            self._fail(f'only two original halfword snapshot reads are owned: {address!r}/{width!r}')
        self._structure(); self._code()
        clock=self._source()
        if address==HIGH:
            if self.pending is not None:
                self._fail('high-half read repeats an unconsumed native snapshot')
            self._context(HIGH_PC,clock)
            packet=dict(sequence=self.calls+1,generation=clock.generation,tcb=clock.handler['tcb'],
                sp=frame_sp(clock,SP),frame=self._frame(),frame_count=clock.frames,frame_number=clock.frames%MODULUS,
                high=(clock.frames%MODULUS)>>16,sampled_ticks=clock.last_ticks,sampled_epoch=clock.last_epoch,
                **fields(clock.handler))
            self._packet(packet,clock)
            self.pending=packet
            self._trace('high_half_latched',returned=packet['high'],frame_number=packet['frame_number'])
            return packet['high']
        self._context(LOW_PC,clock)
        self._packet(self.pending,clock)
        p=self.pending
        if self.machine.cpu.reg(1)!=p['high']:
            self._fail('original native high-half LDRH result was not retained in r1')
        record={k:p[k] for k in p if k!='frame'}
        record.update(low=p['frame_number']&0xFFFF,completed_ticks=clock.last_ticks,completed_epoch=clock.last_epoch)
        self.calls+=1; self.history.append(record); self.pending=None
        self._trace('low_half_retired',returned=record['low'],frame_number=record['frame_number'])
        return record['low']

    def write(self, address, width, value):
        self._fail(f'frame snapshot writes are unimplemented: {address!r}/{width!r}/{value!r}')

    def validate_state(self):
        try:
            self._structure()
            context=self.machine.context()
            if (self.pending is None and context['pc']==LOW_PC
                    and context['state']=='Thumb' and context['mode']==0x13):
                from .source0_timer import Source0TimerIRQ
                peer=getattr(self.machine.board,'source0_timer',None)
                source0_owned=(type(peer) is Source0TimerIRQ and peer.machine is self.machine
                               and peer.owns_timestamp_low())
                from .log_timestamp import LogFrameTimestamp
                log=getattr(self.machine.board,'log_timestamp',None)
                log_owned=(type(log) is LogFrameTimestamp and log.machine is self.machine
                           and log.owns_timestamp_low())
                from .error_log_timestamp import ErrorLogFrameTimestamp
                error_log=getattr(self.machine.board,'error_log_timestamp',None)
                error_log_owned=(type(error_log) is ErrorLogFrameTimestamp
                                 and error_log.machine is self.machine
                                 and error_log.owns_timestamp_low())
                if not (source0_owned or log_owned or error_log_owned):
                    self._fail('unretired or unowned low read cannot resume a consumed native LDRH')
            if self.pending is not None:
                self._code()
                clock=self._source()
                self._packet(self.pending,clock)
                self._context(LOW_PC,clock)
                if self.machine.cpu.reg(1)!=self.pending['high']:
                    self._fail('pending snapshot cannot resume an unretired high read or a changed high result')
        except Trap as error:
            raise ValueError('Invalid OT756 owned source1 frame snapshot state') from error

    def _trace(self, event, **fields):
        self.machine.trace('source1_frame_snapshot',event,calls=self.calls,**fields)

    def summary(self):
        pending=None if self.pending is None else {k:(v.hex() if type(v) is bytes else deepcopy(v))
                                                  for k,v in self.pending.items()}
        return dict(policy=POLICY,calls=self.calls,pending=pending,history=deepcopy(list(self.history)),
            input='virtual source1 frame_count modulo297000h; phase/rate not recovered hardware',
            coverage='only native source1 flag2 B7886C origin; no generic timestamp, timer-ready or callback effect')
