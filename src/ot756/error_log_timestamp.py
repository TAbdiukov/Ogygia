"""Native no-payload public logger clock input; original instructions own logging.

The existing opt-in frame count is virtual policy, not a recovered clock rate.
Native instructions retain primary/ring stores, marker, gates and returns.
"""
from .time_grid import frames_since, ticks_for_frame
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
# Additive public-driver records. Old finite-v1 packets/records remain exact.
PROFILE,PROFILE_SIZE,PROFILE_HEADER,TASK_RECORDS=0x03B848CC,0x2A0,0x03B84B7C,0x033C9AF8
DRIVER_FRAME_SIZE=0x48
DRIVER_WORDS=(0,4,8,0xC,0x10,0x1C,0x20,0x24,0x3C,0x44)
DRIVER_SCALARS=SCALARS|{'profile_index','entry','tag','event','sampled_entries'}
DRIVER_HISTORY=HISTORY|{'profile_index','entry','tag','event','sampled_entries','completed_entries'}
# Mode0 is a ring-only public call, with no preceding primary publication.
# Its explicit packet marker keeps old mode80 receipt grammar unchanged.
MODE0_SCALARS=DRIVER_SCALARS|{'public_mode'}
MODE0_HISTORY=DRIVER_HISTORY|{'public_mode'}
SIMPLE_VENEER=0x03EA607C
# Original Source1 housekeeping reaches this same public ABI on its IRQ stack.
# It is a separate live/retired grammar, never a task-stack guard exception.
IRQ_SOURCE_SP, IRQ_SP, IRQ_FRAME_SIZE = 0x3C2E8, 0x3C290, 0x68
IRQ_SCALARS=DRIVER_SCALARS|{'source1_sp','source1_depth'}
IRQ_HISTORY=DRIVER_HISTORY|{'source1_sp','source1_depth'}
IRQ_CODE_SPANS=((0x16E34,0x38),(0x16ECC,0x20),(0x120D0,0x10),
                (0x03B476B4,0x1A),(0x03B4778C,8))


class ErrorLogFrameTimestamp:
    def __init__(self,machine):
        self.machine,self.pending,self.calls = machine,None,0
        self.history = deque(maxlen=4)

    @staticmethod
    def handles(address):
        return type(address) is int and address in (HIGH,LOW)

    def owns_site(self):
        c=self.machine.context()
        if c['pc'] not in (HIGH_PC,LOW_PC) or c['lr'] not in (SINGLE_LR,RING_LR):return False
        if self.pending is not None or c['sp'] in (SP,IRQ_SP) or c['lr']==SINGLE_LR:return True
        # Preserve the original finite task1002 archive/input owner. Other
        # initialized public clients use the additive ring-only ABI below.
        if not self._finite_mode0_site(c['sp']) and self._mode0_site(c['sp']):return True
        # Mode80's second pair follows this owner's actual primary receipt.
        r=self.history[-1] if self.history else None
        return type(r) is dict and r.get('kind')=='single' and r.get('sp')==c['sp']

    def _finite_mode0_site(self,sp):
        from .log_timestamp import SP as LOG_SP,CALLER_RETURNS
        if sp!=LOG_SP:return False
        try:return (self._word(sp+8)<0x8000 and self._word(sp+0x3C)==0x03B7EB2F
                    and self._word(sp+0x44)in CALLER_RETURNS)
        except (Trap,ValueError):return False

    def _mode0_site(self,sp):
        try:
            return type(sp)is int and not sp&3 and self._word(sp+8)<0x8000
        except (Trap,ValueError):return False

    def _fail(self,reason):
        raise Trap(f'OT756 native public-log timestamp: {reason}; {self.machine.context()}')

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

    def _hardware(self,*,source1=False):
        from .frame_clock import Source1PeriodicClock
        m=self.machine;library=self._library();clock=getattr(m.board,'frame_clock',None)
        if (m.device_transaction is not None or m.remapped is not True
                or type(clock) is not Source1PeriodicClock or clock.machine is not m
                or m.profile.virtual_periodic_clock is not True):
            self._fail('foreign bus, remap or opt-in clock ownership')
        library._image()
        for address,size in CODE_SPANS:library._original(address,size)
        clock.validate_state()
        if source1:
            if clock.arm is None or clock.phase not in ('ack-pending','ack-ready') or clock.handler is None:
                self._fail('IRQ timestamp requires its active owned Source1 handler')
        elif clock.arm is None or clock.phase not in ('armed','due') or clock.handler is not None:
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

    def _extent(self,address,size):
        from .machine import COPY_RANGES
        self._library()._ram(address,size,'public logger initialized extent')
        if (not any(r.base<=address and address+size<=r.base+r.size and 'r' in r.permissions
                    and 'w' in r.permissions for r in self.machine.memory.descriptors)
                or any(address<a+n and a<address+size for a,_,n in COPY_RANGES)):
            self._fail('public logger extent aliases copied code or lacks ordinary RW backing')

    def _profiles(self):
        # The ROM catalog binds selector/base/size/priority, NOT an entry point.
        # Live ownership also joins the native task record to the current TCB.
        library=self._library();library._image()
        return self.machine.firmware.data[PROFILE-0x03000000:PROFILE-0x03000000+PROFILE_SIZE]

    def _profile(self,index):
        if type(index) is not int or not 0<=index<42:self._fail('original task profile index')
        table=self._profiles();row=table[index*16:index*16+16]
        if len(table)!=PROFILE_SIZE:self._fail('original task profile catalog extent')
        return tuple(int.from_bytes(row[i:i+4],'little') for i in range(0,16,4))

    def _entry(self,entry,live=False):
        from .machine import COPY_RANGES
        if type(entry) is not int or not 0<entry<=0xFFFFFFFF:self._fail('native entry pointer')
        pc=entry&~1;size=2 if entry&1 else 4
        if pc%size:self._fail('native entry alignment')
        if not (0x03800000<=pc<pc+size<=0x04000000
                or 0x02EC0000<=pc<pc+size<=0x03000000
                or any(a<=pc<pc+size<=a+n for a,_,n in COPY_RANGES)):
            self._fail('declared native entry lacks original executable backing')
        if live:self._library()._original(pc,size)

    def _caller(self,returned):
        if type(returned) is not int or not returned&1:self._fail('public logger Thumb BL return')
        pc=(returned&~1)-4
        if not 0x03800000<=pc<pc+4<=0x04000000:
            self._fail('public logger caller requires original upper ROM backing')
        code=self._library()._original(pc,4)
        a,b=int.from_bytes(code[:2],'little'),int.from_bytes(code[2:],'little')
        delta=((a&0x7FF)<<12)|((b&0x7FF)<<1)
        if a&0x400:delta-=1<<23
        if a&0xF800!=0xF000 or b&0xF800!=0xF800 or pc+4+delta!=0x03B7EB14:
            self._fail('nearest caller must execute its original BL to public logger')

    def _public_caller(self,returned,*,live=False):
        if type(returned)is not int or not returned&1:self._fail('public logger Thumb BL return')
        pc=(returned&~1)-4
        if not 0x03800000<=pc<pc+4<=0x04000000:self._fail('original public caller backing')
        code=(self._library()._original(pc,4)if live else
              self.machine.firmware.data[pc-0x03000000:pc-0x03000000+4])
        a,b=int.from_bytes(code[:2],'little'),int.from_bytes(code[2:],'little')
        delta=((a&0x7FF)<<12)|((b&0x7FF)<<1)
        if a&0x400:delta-=1<<23
        target=pc+4+delta
        if a&0xF800!=0xF000 or b&0xF800!=0xF800 or target not in (
                0x03B7EB14,0x03B5CD70,0x03B5CC04,SIMPLE_VENEER):
            self._fail('original BL to known no-payload public logger API')
        if target==SIMPLE_VENEER:
            image=self.machine.firmware.data
            veneer=(self._library()._original(SIMPLE_VENEER,16)if live else
                    image[SIMPLE_VENEER-0x03000000:SIMPLE_VENEER-0x03000000+16])
            if veneer!=bytes.fromhex('7847c04600c09fe51cff2fe171cdb503'):
                self._fail('original simple-log Thumb/ARM veneer')
        return 'packed'if target==0x03B7EB14 else 'simple'

    def _mode0_frame(self,sp):
        words={offset:self._word(sp+offset)for offset in (0,4,8,0xC,0x10,0x1C,0x20,0x24,0x3C)}
        if (words[0]!=1 or words[4]>0xFF or not 0<=words[8]<0x8000
                or words[0xC]!=0 or words[0x10]!=0 or words[0x1C]!=words[4]
                or words[0x20]!=words[8]or words[0x24]!=0x03B5CC0F):
            self._fail('initialized mode0 no-payload logger arguments/ancestry')
        packed=words[0x3C]==0x03B7EB2F
        if packed:words[0x44]=self._word(sp+0x44)
        returned=words[0x44]if packed else words[0x3C]
        if self._public_caller(returned,live=True)!=('packed'if packed else 'simple'):
            self._fail('public mode0 wrapper/frame layout mismatch')
        frame=bytearray(DRIVER_FRAME_SIZE if packed else 0x40)
        for offset,value in words.items():frame[offset:offset+4]=value.to_bytes(4,'little')
        return bytes(frame),dict(event=words[4],tag=words[8],outer_return=returned,public_mode=0)

    def _mode0_context(self,pc):
        m=self.machine;c=m.context()
        if (c['pc']!=pc or c['state']!='Thumb'or c['mode']!=0x13 or c['lr']!=RING_LR
                or any(m.cpu.reg(r)!=v for r,v in ((0,BASE),(4,0),(5,INDEX),(6,0),(7,RING)))
                or m.board.interrupts.depth!=1 or self._read(0x2D35,1)!=b'\0'):
            self._fail('original gated Thumb/SVC mode0 logger context')
        owner=self._driver_task(c['sp']);frame,args=self._mode0_frame(c['sp']);owner.update(args)
        return owner,frame

    def _timestamp_peers(self):
        m=self.machine;b=m.board
        from .frame_snapshot import Source1FrameSnapshot
        from .log_timestamp import LogFrameTimestamp
        from .source0_timer import Source0TimerIRQ
        if (type(b.frame_snapshot) is not Source1FrameSnapshot or b.frame_snapshot.machine is not m
                or b.frame_snapshot.pending is not None
                or type(b.log_timestamp) is not LogFrameTimestamp or b.log_timestamp.machine is not m
                or b.log_timestamp.pending is not None
                or type(b.source0_timer) is not Source0TimerIRQ or b.source0_timer.machine is not m
                or b.source0_timer.phase not in ('idle','due') or b.source0_timer.handler is not None):
            self._fail('another snapshot or native IRQ service owns this clock context')
        b.source0_timer._structure()  # Pure scalar/peer checks; never service or ACK.

    def _driver_hardware(self):
        clock=self._hardware();self._timestamp_peers()
        library=self._library()
        library._original(PROFILE,PROFILE_SIZE);library._original(PROFILE_HEADER,24)
        return clock

    def _irq_hardware(self):
        clock=self._hardware(source1=True);self._timestamp_peers()
        library=self._library()
        for address,size in IRQ_CODE_SPANS+((PROFILE,PROFILE_SIZE),(PROFILE_HEADER,24)):
            library._original(address,size)
        return clock

    def _task_attachment(self,index):
        # This single initialized attachment word is native mutable task DATA
        # inside the scatter range, not executable code or an opaque row read.
        # PROFILE_HEADER pins the exact catalog/24-byte metadata-table bases.
        if type(index) is not int or not 0<=index<42:self._fail('native task attachment index')
        address=TASK_RECORDS+24*index+8
        self._library()._ram(address,4,'native task attachment word')
        if not any(r.base<=address and address+4<=r.base+r.size
                   and 'r' in r.permissions and 'w' in r.permissions
                   for r in self.machine.memory.descriptors):
            self._fail('native task attachment ordinary RW backing')
        return int.from_bytes(self.machine.read(address,4),'little')

    def _task_owner_attachment(self,index,tcb,base,size,entry):
        attachment=self._task_attachment(index)
        if attachment==tcb:return
        # The original storage worker remains absent from this auxiliary
        # table even in an accepted Home archive. Its normal constructor
        # independently binds selector100A, native entry and stack profile.
        # Zero is absence of metadata, never a replacement TCB publication.
        if (attachment!=0 or self._profile(index)!=(0x100A,0x3E8,0x0314DB38,0x2E)
                or (base,size,entry)!=(0x0314DB38,0x3E8,0x03B6EFBD)
                or self._word(base+size-12)!=0x03B80EF3):
            self._fail('native task record attachment or original storage-worker ownership')
        library=self._library()
        for address,length in ((0x03B485A2,0xA),(0x03B486B0,4),(0x03B486C8,4),
                               (0x03B7C490,0x12),(0x03B80EF0,0x14)):
            library._original(address,length)

    def _driver_task(self,sp):
        m=self.machine
        if (type(sp) is not int or sp&3
                or (self._word(0x660),self._word(0x664),self._word(0x668))!=(0x1A3C,50,0x40)):
            self._fail('aligned driver stack and initialized native TCB pool')
        tcb=self._word(0x2D30)
        if not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40:self._fail('current native TCB')
        self._extent(tcb,0x40)
        base,size=self._word(tcb+0x18),self._word(tcb+0x1C)
        table=self._profiles()
        matches=[i for i in range(42) if (int.from_bytes(table[i*16+4:i*16+8],'little'),
                  int.from_bytes(table[i*16+8:i*16+12],'little'))==(size,base)]
        if len(matches)!=1:self._fail('declared task must match one exact immutable profile')
        index=matches[0]
        if m.cpu.reg(10)!=base or not base+4<=sp<sp+DRIVER_FRAME_SIZE<=base+size:
            self._fail('current R10/stack bounds')
        self._extent(base,size)
        if base<tcb+0x40 and tcb<base+size:self._fail('task stack aliases its TCB')
        entry=self._word(base);self._entry(entry,live=True)
        self._task_owner_attachment(index,tcb,base,size,entry)
        return dict(tcb=tcb,sp=sp,profile_index=index,entry=entry)

    def _driver_frame(self,sp):
        frame=bytearray(DRIVER_FRAME_SIZE)
        words={}
        # Saved R4/R5 and other opaque PUSH words are not logger inputs.
        for offset in DRIVER_WORDS:
            actual=self._read(sp+offset,4)
            frame[offset:offset+4]=actual
            words[offset]=int.from_bytes(actual,'little')
        if (words[0]!=1 or words[4]>0xFF or not 0x8000<=words[8]<=0xFFFF
                or words[0xC]!=0 or words[0x10]!=0
                or words[0x1C]!=words[4] or words[0x20]!=words[8]
                or words[0x24]!=0x03B5CC0F or words[0x3C]!=0x03B7EB2F):
            self._fail('initialized public no-payload logger arguments/ancestry')
        self._caller(words[0x44])
        return bytes(frame),dict(event=words[4],tag=words[8],outer_return=words[0x44])

    def _driver_context(self,pc,kind):
        m=self.machine;c=m.context();cpu=m.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13
                or c['lr']!=(SINGLE_LR if kind=='single' else RING_LR)
                or any(cpu.reg(r)!=v for r,v in ((0,BASE),(4,0),(5,0 if kind=='single' else INDEX),
                    (6,0),(7,SINGLE if kind=='single' else RING)))
                or m.board.interrupts.depth!=1 or self._read(0x2D35,1)!=b'\0'):
            self._fail('original gated Thumb/SVC public logger counter context')
        owner=self._driver_task(c['sp'])
        frame,args=self._driver_frame(c['sp']);owner.update(args)
        return owner,frame

    def _irq_owner(self,clock):
        m=self.machine;h=clock.handler
        if (type(h) is not dict or h.get('irq_depth',1)!=1 or h['sp']!=IRQ_SOURCE_SP
                or h['stack_kind']!='task' or h['generation']!=clock.generation
                or self._read(0x2D34,2)!=b'\0\1'
                or self._read(0x5020,2)!=b'\0\0'
                or (self._word(0x660),self._word(0x664),self._word(0x668))!=(0x1A3C,50,0x40)):
            self._fail('original root Source1 zero-counter logger owner changed')
        tcb=self._word(0x2D30)
        if tcb!=h['tcb'] or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40:
            self._fail('Source1 interrupted current TCB')
        base,size=self._word(tcb+0x18),self._word(tcb+0x1C)
        table=self._profiles()
        matches=[i for i in range(42) if (int.from_bytes(table[i*16+4:i*16+8],'little'),
                  int.from_bytes(table[i*16+8:i*16+12],'little'))==(size,base)]
        if (len(matches)!=1 or (base,size)!=(h['stack_base'],h['stack_size'])
                or m.cpu.reg(10)!=base
                or not base+4<=h['interrupted_sp']<h['interrupted_sp']+0x34<=base+size):
            self._fail('Source1 task profile/attachment/R10/interrupted frame geometry')
        self._extent(tcb,0x40);self._extent(base,size);self._extent(IRQ_SP,IRQ_FRAME_SIZE)
        if base<tcb+0x40 and tcb<base+size:self._fail('interrupted task stack aliases its TCB')
        entry=self._word(base);self._entry(entry,live=True)
        self._task_owner_attachment(matches[0],tcb,base,size,entry)
        return dict(tcb=tcb,sp=IRQ_SP,profile_index=matches[0],entry=entry,
                    source1_sp=h['sp'],source1_depth=1)

    def _irq_context(self,pc,kind,clock):
        m=self.machine;c=m.context();cpu=m.cpu
        if (c['pc']!=pc or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=IRQ_SP
                or c['lr']!=(SINGLE_LR if kind=='single' else RING_LR)
                or any(cpu.reg(r)!=v for r,v in ((0,BASE),(4,0),(5,0 if kind=='single' else INDEX),
                    (6,0),(7,SINGLE if kind=='single' else RING)))
                or m.board.interrupts.depth!=1):
            self._fail('original IRQ-gated public logger leaf context changed')
        owner=self._irq_owner(clock)
        frame,args=self._driver_frame(IRQ_SP)
        if args!={'event':0x10,'tag':0xAC20,'outer_return':0x03B476CD}:
            self._fail('original Source1 zero-counter public logger arguments')
        parent=clock.handler['frame'];saved_r7=int.from_bytes(parent[8:12],'little')
        frame=bytearray(frame+bytes(IRQ_FRAME_SIZE-DRIVER_FRAME_SIZE))
        for offset,expected in ((0x40,saved_r7),(0x48,saved_r7),(0x4C,0x16ED7),
                                (0x50,saved_r7),(0x54,0x16E57)):
            value=self._read(IRQ_SP+offset,4)
            if int.from_bytes(value,'little')!=expected:self._fail('Source1 helper PUSH/BL ancestry changed')
            frame[offset:offset+4]=value
        if self._read(IRQ_SP+0x58,16)!=parent:self._fail('Source1 parent PUSH frame changed')
        frame[0x58:0x68]=parent
        owner.update(args)
        return owner,bytes(frame)

    def _driver_record(self,kind,owner):
        if kind=='single':record,index,count=SINGLE,0,0
        else:
            index,count=self._read(INDEX,1)[0],self._read(COUNT,1)[0]
            if index>=SLOTS or count>SLOTS:self._fail('native log ring geometry')
            record=RING+index*STRIDE
            previous=self.history[-1] if self.history else None
            if owner.get('public_mode')!=0 and (previous is None or previous['kind']!='single'
                    or any(previous[k]!=owner[k] for k in ('outer_return','tcb','sp'))
                    or any(k in owner and previous.get(k)!=owner[k] for k in
                           ('profile_index','entry','source1_sp','source1_depth'))
                    or previous.get('tag',TAG)!=owner['tag'] or previous.get('event',EVENT)!=owner['event']
                    or self._word(SINGLE+4)!=previous['frame_number']
                    or self._read(SINGLE+0xA,3)!=owner['tag'].to_bytes(2,'little')+bytes((owner['event'],))
                    or self._word(MARKER)!=MARKER_VALUE):
                self._fail('native primary timestamp/tag/event/marker publication before ring')
        if self._read(record+0xA,3)!=owner['tag'].to_bytes(2,'little')+bytes((owner['event'],)):
            self._fail('native initialized selected log record')
        return record,index,count

    def _driver_sample(self,p,clock,pc=LOW_PC,*,source1=False,mode0=False):
        keys=IRQ_SCALARS if source1 else MODE0_SCALARS if mode0 else DRIVER_SCALARS
        if (type(p) is not dict or set(p)!=keys|{'kind','frame'}
                or any(type(p[k]) is not int or p[k]<0 for k in keys)
                or p['kind'] not in ('single','ring') or p['sequence']!=self.calls+1):
            self._fail('typed public logger pending packet')
        if mode0 and (p['kind']!='ring'or p['public_mode']!=0):self._fail('mode0 ring-only pending grammar')
        owner,frame=(self._irq_context(pc,p['kind'],clock) if source1 else
                     self._mode0_context(pc)if mode0 else self._driver_context(pc,p['kind']))
        if (any(p[k]!=v for k,v in owner.items()) or type(p['frame']) is not bytes or p['frame']!=frame
                or (p['record'],p['index'],p['count'])!=self._driver_record(p['kind'],owner)
                or not 0<p['generation']<=clock.generation
                or source1 and p['generation']!=clock.handler['generation']
                or not p['generation']<=p['frame_count']<=clock.frames
                or p['frame_number']!=p['frame_count']%MODULUS or p['high']!=p['frame_number']>>16
                or not clock.arm['ticks']<=p['sampled_ticks']<=clock.last_ticks
                or not clock.arm['epoch']<=p['sampled_epoch']<=clock.last_epoch
                or p['sampled_epoch']>p['sampled_ticks']
                or p['frame_count']!=frames_since(clock,p['sampled_ticks'],clock.arm['ticks'])
                or p['sampled_entries']>self.machine.instruction_entries):
            self._fail('public logger live owner/latch/clock chronology changed')

    def _driver_scalar(self,r,*,source1=False,mode0=False):
        _,size,base,_=self._profile(r['profile_index'])
        self._entry(r['entry'])
        geometry=(r['sp']==IRQ_SP and r['source1_sp']==IRQ_SOURCE_SP and r['source1_depth']==1
                  and r['outer_return']==0x03B476CD and r['event']==0x10 and r['tag']==0xAC20
                  if source1 else not r['sp']&3 and base+4<=r['sp']<r['sp']+DRIVER_FRAME_SIZE<=base+size)
        tag_ok=(0<=r['tag']<0x8000 and r['public_mode']==0 and r['kind']=='ring'
                if mode0 else 0x8000<=r['tag']<=0xFFFF)
        if (not geometry or not tag_ok or r['event']>0xFF
                or not r['outer_return']&1 or not 0<r['sampled_entries']<=r['completed_entries']
                or r['completed_entries']>self.machine.instruction_entries):
            self._fail('retired public logger scalar task/argument/entry bounds')
        if mode0:
            self._public_caller(r['outer_return'])
            return
        # Verify the immutable original BL encoding, never an expired stack.
        image=self.machine.firmware.data;pc=(r['outer_return']&~1)-4
        if not 0x03800000<=pc<pc+4<=0x04000000:self._fail('retired original public logger caller backing')
        code=image[pc-0x03000000:pc-0x03000000+4]
        a,b=int.from_bytes(code[:2],'little'),int.from_bytes(code[2:],'little')
        delta=((a&0x7FF)<<12)|((b&0x7FF)<<1)
        if a&0x400:delta-=1<<23
        if a&0xF800!=0xF000 or b&0xF800!=0xF800 or pc+4+delta!=0x03B7EB14:
            self._fail('retired original public logger caller encoding')


    def _sample(self,p,clock,pc=LOW_PC):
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
                or p['frame_count']!=frames_since(clock,p['sampled_ticks'],clock.arm['ticks'])):
            self._fail('typed pending pair/live ownership or sampled clock chronology')

    def _structure(self):
        if (set(vars(self))!={'machine','pending','calls','history'} or type(self.calls) is not int
                or self.calls<0 or type(self.history) is not deque
                or self.history.maxlen!=4 or len(self.history)!=min(self.calls,4)):
            self._fail('bounded counter pair journal')
        clock=getattr(self.machine.board,'frame_clock',None);arm=getattr(clock,'arm',None)
        if self.calls and (type(arm) is not dict or set(arm)!={'retired_sp','control','gate','ticks','epoch'}
                or any(not self._integer(v) for v in arm.values())
                or any(not self._integer(getattr(clock,k,None)) for k in ('frames','generation','last_ticks','last_epoch'))):
            self._fail('retired pairs lack typed scalar clock provenance')
        previous=None
        for sequence,r in enumerate(self.history,self.calls-len(self.history)+1):
            if type(r) is not dict or set(r) not in (HISTORY,DRIVER_HISTORY,IRQ_HISTORY,MODE0_HISTORY):
                self._fail('exact legacy, task-driver, mode0 or Source1-IRQ retired grammar')
            irq=set(r)==IRQ_HISTORY;mode0=set(r)==MODE0_HISTORY
            driver=set(r) in (DRIVER_HISTORY,IRQ_HISTORY,MODE0_HISTORY)
            keys=IRQ_HISTORY if irq else MODE0_HISTORY if mode0 else DRIVER_HISTORY if driver else HISTORY
            if (r.get('kind') not in ('single','ring')
                    or any((type(r[k]) is not int or r[k]<0) if driver else not self._integer(r[k]) for k in keys-{'kind'})
                    or r['sequence']!=sequence or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40):
                self._fail('typed retired scalar pair journal')
            kind=r['kind']
            if driver:self._driver_scalar(r,source1=irq,mode0=mode0)
            elif (not 1<=sequence<=4 or kind!=('single' if sequence%2 else 'ring')
                    or r['outer_return']!=OUTERS[(sequence-1)//2] or r['sp']!=SP):
                self._fail('legacy finite pair provenance')
            if ((kind=='single' and (r['record'],r['index'],r['count'])!=(SINGLE,0,0))
                    or (kind=='ring' and (r['index']>=SLOTS or r['count']>SLOTS
                        or r['record']!=RING+r['index']*STRIDE))
                    or not 0<r['generation']<=clock.generation
                    or not r['generation']<=r['frame_count']<=clock.frames
                    or r['frame_number']!=r['frame_count']%MODULUS
                    or (r['high'],r['low'])!=(r['frame_number']>>16,r['frame_number']&0xFFFF)
                    or not arm['ticks']<=r['sampled_ticks']<=r['completed_ticks']<=clock.last_ticks
                    or not arm['epoch']<=r['sampled_epoch']<=r['completed_epoch']<=clock.last_epoch
                    or r['sampled_epoch']>r['sampled_ticks'] or r['completed_epoch']>r['completed_ticks']
                    or r['frame_count']!=frames_since(clock,r['sampled_ticks'],arm['ticks'])
                    or previous is not None and (r['sampled_ticks']<previous['completed_ticks']
                        or r['sampled_epoch']<previous['completed_epoch'] or r['generation']<previous['generation'])):
                self._fail('typed retired scalar pair chronology/record')
            if previous is not None:
                if mode0 and previous['kind']=='single':
                    self._fail('mode0 cannot interrupt a native primary/ring pair')
                if kind=='ring' and not mode0 and (previous['kind']!='single'
                        or any(previous[k]!=r[k] for k in ('tcb','sp','outer_return'))
                        or previous.get('tag',TAG)!=r.get('tag',TAG)
                        or previous.get('event',EVENT)!=r.get('event',EVENT)
                        or (set(previous)==IRQ_HISTORY)!=irq
                        or driver and set(previous) in (DRIVER_HISTORY,IRQ_HISTORY,MODE0_HISTORY)
                            and any(previous[k]!=r[k] for k in ('profile_index','entry'))
                        or irq and any(previous.get(k)!=r[k] for k in ('source1_sp','source1_depth'))):
                    self._fail('retired native primary/ring pair provenance')
                if kind=='single' and previous['kind']!='ring':
                    self._fail('native mode80 primary pair repeated before its ring')
            previous=r

    def read(self,address,width):
        if not self.handles(address) or type(width) is not int or width!=2:self._fail('only original halfword counter input')
        self._structure()
        if address==LOW:
            p=self.pending
            if type(p) is not dict:self._fail('LOW lacks its owned HIGH latch')
            irq=set(p)==IRQ_SCALARS|{'kind','frame'}
            mode0=set(p)==MODE0_SCALARS|{'kind','frame'}
            driver=irq or mode0 or set(p)==DRIVER_SCALARS|{'kind','frame'}
            clock=self._irq_hardware() if irq else self._driver_hardware() if driver else self._hardware()
            if driver:self._driver_sample(p,clock,source1=irq,mode0=mode0)
            else:self._sample(p,clock)
            if self.machine.cpu.reg(1)!=p['high']:self._fail('original HIGH result changed')
            r={k:v for k,v in p.items() if k!='frame'}
            r.update(low=p['frame_number']&0xFFFF,completed_ticks=clock.last_ticks,completed_epoch=clock.last_epoch)
            if driver:r['completed_entries']=self.machine.instruction_entries
            self.calls+=1;self.history.append(r);self.pending=None
            return r['low']
        if self.pending is not None:self._fail('HIGH repeats an unconsumed sample')
        c=self.machine.context();irq=c['sp']==IRQ_SP
        clock=self._irq_hardware() if irq else self._hardware()
        # Keep initial v1 receipts unchanged; later calls require the full ABI.
        legacy=(not irq and not self._mode0_site(c['sp']) and self.calls<4 and c['sp']==SP and self._word(SP+0x44) in OUTERS
            and not any(set(r)!=HISTORY for r in self.history))
        if legacy:
            kind,outer=('single' if self.calls%2==0 else 'ring'),OUTERS[self.calls//2]
            tcb=self._context(HIGH_PC,kind,outer)
            record,index,count=self._record(kind,outer,tcb)
            p=dict(sequence=self.calls+1,generation=clock.generation,outer_return=outer,tcb=tcb,sp=SP,
                kind=kind,record=record,index=index,count=count,frame=self._frame(outer),frame_count=clock.frames,
                frame_number=clock.frames%MODULUS,high=(clock.frames%MODULUS)>>16,
                sampled_ticks=clock.last_ticks,sampled_epoch=clock.last_epoch)
            self._sample(p,clock,HIGH_PC)
        else:
            clock=self._irq_hardware() if irq else self._driver_hardware()
            if c['lr'] not in (SINGLE_LR,RING_LR):self._fail('original logger counter return')
            kind='single' if c['lr']==SINGLE_LR else 'ring'
            mode0=not irq and kind=='ring'and self._mode0_site(c['sp'])
            if self.history and ((self.history[-1]['kind']=='single')==(kind=='single')
                    and not(mode0 and self.history[-1]['kind']=='ring')):
                self._fail('native primary/ring pair order')
            if mode0 and self.history and self.history[-1]['kind']=='single':
                self._fail('mode0 cannot interrupt a native primary/ring pair')
            owner,frame=(self._irq_context(HIGH_PC,kind,clock) if irq else
                         self._mode0_context(HIGH_PC)if mode0 else self._driver_context(HIGH_PC,kind))
            record,index,count=self._driver_record(kind,owner)
            p=dict(sequence=self.calls+1,generation=clock.generation,**owner,
                kind=kind,record=record,index=index,count=count,frame=frame,frame_count=clock.frames,
                frame_number=clock.frames%MODULUS,high=(clock.frames%MODULUS)>>16,
                sampled_ticks=clock.last_ticks,sampled_epoch=clock.last_epoch,
                sampled_entries=self.machine.instruction_entries)
            self._driver_sample(p,clock,HIGH_PC,source1=irq,mode0=mode0)
        self.pending=p
        return p['high']

    def write(self,address,width,value):self._fail('counter writes are unimplemented')

    def owns_timestamp_low(self):
        try:
            self._structure();p=self.pending
            irq=type(p) is dict and set(p)==IRQ_SCALARS|{'kind','frame'}
            mode0=type(p)is dict and set(p)==MODE0_SCALARS|{'kind','frame'}
            driver=irq or mode0 or type(p) is dict and set(p)==DRIVER_SCALARS|{'kind','frame'}
            clock=self._irq_hardware() if irq else self._driver_hardware() if driver else self._hardware()
            if driver:self._driver_sample(p,clock,source1=irq,mode0=mode0)
            else:self._sample(p,clock)
            return self.machine.cpu.reg(1)==p['high']
        except (Trap,ValueError):return False

    def owns_post_low(self):
        """Immediate retired LDRH receipt; no expired frame/record is read."""
        try:
            self._structure();c=self.machine.context()
            r=self.history[-1] if self.history else None
            if (r is None or self.pending is not None or c['pc']!=POST_LOW
                    or c['state']!='Thumb' or c['mode']!=0x13 or c['sp']!=r['sp']
                    or c['lr']!=(SINGLE_LR if r['kind']=='single' else RING_LR)):
                return False
            irq=set(r)==IRQ_HISTORY;driver=set(r) in (DRIVER_HISTORY,IRQ_HISTORY,MODE0_HISTORY)
            if driver:
                if irq:
                    clock=self._irq_hardware();owner=self._irq_owner(clock)
                    if (r['generation']!=clock.handler['generation']
                            or any(r[k]!=owner[k] for k in ('tcb','sp','profile_index','entry','source1_sp','source1_depth'))):
                        return False
                else:self._driver_hardware()
                _,_,base,_=self._profile(r['profile_index'])
                if not r['completed_entries']<=self.machine.instruction_entries<=r['completed_entries']+1:return False
            else:
                self._hardware();base=STACK_BASE
            return (self._word(0x2D30)==r['tcb'] and self.machine.cpu.reg(10)==base
                    and self.machine.cpu.reg(0)==r['low'] and self.machine.cpu.reg(1)==r['high'])
        except (Trap,ValueError):return False

    def validate_state(self):
        try:
            self._structure();c=self.machine.context()
            last=self.history[-1] if self.history else None
            owned=(c['state']=='Thumb' and c['mode']==0x13 and c['lr'] in (SINGLE_LR,RING_LR)
                and (c['sp'] in (SP,IRQ_SP) or type(last) is dict and last['sp']==c['sp']))
            # The same initialized task stack may later execute its original
            # finite mode0 caller. Match dispatch ancestry, not a retired SP;
            # the separate typed legacy owner still validates that live pair.
            if (self.pending is None and owned and c['lr']==RING_LR and c['pc']in(LOW_PC,POST_LOW)
                    and self._finite_mode0_site(c['sp'])):owned=False
            if self.pending is not None and not self.owns_timestamp_low():self._fail('pending archive must resume actual post-HIGH LOW')
            if self.pending is None and owned and c['pc']==LOW_PC:self._fail('unretired host LOW cannot be replayed')
            if self.pending is None and owned and c['pc']==POST_LOW:
                if not self.owns_post_low():self._fail('post-LOW scalar receipt/CPU mismatch')
        except (Trap,ValueError) as error:raise ValueError('Invalid OT756 native public log timestamp') from error

    def summary(self):
        p=None if self.pending is None else {k:v.hex() if type(v) is bytes else deepcopy(v) for k,v in self.pending.items()}
        return dict(policy=POLICY,calls=self.calls,pending=p,history=deepcopy(list(self.history)),
            input='Existing opt-in frame clock modulo297000h; physical phase/rate UNKNOWN',
            coverage='Original no-payload mode0 ring and mode80 paired public logger on initialized tasks, plus proved root Source1 zero-counter call; legacy records retained; native stores/returns unchanged')
