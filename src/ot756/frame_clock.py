"""Opt-in native source1 status with an explicit virtual clock.

The legacy grid keeps1024 raw counter ticks per frame. An explicit corrected
profile joins32768 counter counts to650/3 native frames with exact integer
boundaries. Setup-pair arming, coalescing and delayed ACK remain virtual policy.
No timer counter aperture, native RAM write, handler call or scheduler assist.
The diagnostic requires profile.virtual_periodic_clock=True; defaultFalse only
consumes epochs and cannot arm, assert a cause or supply status.

Integration: Board.frame_clock; register SOURCE/OWNER with its controller,
then call observe_epoch after each positive Timers epoch. Constructor/reset has
no hooks and needs no Board while Board is being constructed. Firmware cache is
host-only and must be None after hydration, like the other model-owned services.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256
import sys
from types import ModuleType
from weakref import WeakKeyDictionary

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.memory import AddressSpace, MemoryRegion
from .firmware import IMAGE_SHA256
from .scalar_checks import nonnegative_integer_fields
from .time_grid import corrected, frames_since, ticks_for_frame

POLICY = 'ot756-source1-fixed1024-native-pair-periodic-delayed-ack-v2'
COUNTER_POLICY = 'ot756-source1-counter32768-rational-native-pair-periodic-delayed-ack-v1'
STATUS, SOURCE, OWNER, PERIOD = 0x06004010, 1, 'periodic-frame-clock', 1024


def policy_for(profile):
    return COUNTER_POLICY if corrected(profile) else POLICY


FIRST, POLL = 0x16E3A, 0x16E5A
POLL_LOOP = (POLL, POLL+2, POLL+4)
HANDLER_SP, DISPATCH_RETURN, DISPATCH_R8 = 0x3C2E8, 0x214, 0x3C2FC
IRQ_WORKSPACE_LOW = 0x3BEFC
NESTED_HANDLER_FIELDS = frozenset(('irq_depth','irq_frame'))
BOOTSTRAP_TCB, BOOTSTRAP_BASE, BOOTSTRAP_SIZE = 0x1A3C, 0x26CC, 0x400
CODE_SPANS = (
    (0, 0xC00000, 0x4F4),                    # Original native vector/dispatcher.
    (0x16E34, 0xFD6390, 0x38),               # Source1 body and both literals.
    (0x16ECC, 0xFD6428, 0x9C),               # Periodic helper and literal pools.
    (0x12060, 0xFD15BC, 0x100),              # Its original mixed-state bridges.
    (0x03B4276C, 0xB4276C, 0x24),
    (0x03B38DDA, 0xB38DDA, 2),
    (0x03B76A1C, 0xB76A1C, 0x8C),         # Exact native setup/installation.
    (0x03B48D98, 0xB48D98, 0xC),
    (0x03B80E30, 0xB80E30, 0x94),         # IRQ-active admission defers dispatch.
)
BOOTSTRAP_SPANS = (
    (0x03B69FD8, 0xB69FD8, 0x28),         # ARM SP init and its actual literals.
    (0x03B800F0, 0xB800F0, 0x68),         # Original bootstrap TCB constructor.
    (0x3260, 0xFEFFB4, 4),                 # Only the consumed fixed size cell.
)
SWITCH_SPANS = (
    (0x03B80F0C, 0xB80F0C, 0x24),         # Current TCB publication and its literal.
    (0x03B69FC0, 0xB69FC0, 0x18),         # Thumb bridge/ARM context save and SP swap.
)


# Immutable validation grammar; no cached guest data or saved instance fields.
_STRUCTURE_FIELDS = frozenset(('machine','firmware','last_ticks','last_epoch','phase','arm','next_due',
    'generation','frames','coalesced','serviced','handler','ack','history'))
_ARM_FIELDS = frozenset(('retired_sp','control','gate','ticks','epoch'))
_ACK_FIELDS = frozenset(('generation','started_ticks','started_epoch','due_ticks'))
_HANDLER_FIELDS = frozenset(('generation','sp','frame','tcb','stack_kind','stack_base','stack_size',
    'interrupted_sp','interrupted_frame','read_ticks','read_epoch'))
_HANDLER_INTEGERS = tuple(sorted(_HANDLER_FIELDS-{'frame','interrupted_frame','stack_kind'}))
_HISTORY_FIELDS = frozenset(('generation','tcb','stack_kind','stack_base','stack_size','interrupted_sp','sp',
    'first_ticks','first_epoch','retired_ticks','retired_epoch','status_first','status_final'))
_HISTORY_INTEGERS = tuple(sorted(_HISTORY_FIELDS-{'stack_kind'}))
# Host-only immutable expectations, never a successful live-code comparison.
# Weak ownership leaves the saved instance grammar and firmware tuple intact.
_CODE_PROOFS = WeakKeyDictionary()
_MACHINE_MODULE = __package__+'.machine'
_RAM_REGION_ACCESS = (MemoryRegion.__getattribute__,
    *(vars(MemoryRegion).get(key) for key in ('base','size','permissions')))


class Source1PeriodicClock:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.last_ticks = self.last_epoch = 0
        self.phase = 'unarmed'
        self.arm = self.next_due = None
        self.generation = self.frames = self.coalesced = self.serviced = 0
        self.handler = self.ack = None
        self.history = deque(maxlen=32)

    @staticmethod
    def handles(address):
        return address == STATUS

    def _fail(self, reason):
        raise Trap(f'OT756 source1 virtual clock: {reason}; {self.machine.context()}')

    def _enabled(self):
        value=getattr(self.machine.profile,'virtual_periodic_clock',False)
        if type(value) is not bool:
            self._fail('virtual_periodic_clock requires an explicit boolean')
        return value

    @staticmethod
    def _integer(value):
        return type(value) is int and value >= 0

    def _ram(self, address, size):
        # Read the current module values, never a cached mapping permission.
        # Avoid repeating relative-import machinery on each live scalar word.
        layout=sys.modules.get(_MACHINE_MODULE)
        if type(layout) is ModuleType:
            copies,low_end,main_end=layout.COPY_RANGES,layout.LOW_RAM_END,layout.MAIN_RAM_END
        else:
            from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
            copies,low_end,main_end=COPY_RANGES,LOW_RAM_END,MAIN_RAM_END
        if type(address) is not int or type(size) is not int or size<=0:return False
        end=address+size
        if not (0<=address and end<=low_end or 0x03000000<=address and end<=main_end):return False
        regions=self.machine.memory.descriptors
        shape=vars(MemoryRegion)
        fallback=(type(regions) is not list
            or MemoryRegion.__getattribute__ is not _RAM_REGION_ACCESS[0]
            or shape.get('base') is not _RAM_REGION_ACCESS[1]
            or shape.get('size') is not _RAM_REGION_ACCESS[2]
            or shape.get('permissions') is not _RAM_REGION_ACCESS[3])
        if not fallback:
            for region in regions:
                if type(region) is not MemoryRegion:
                    fallback=True;break
                base,extent,permissions=region.base,region.size,region.permissions
                if type(base) is not int or type(extent) is not int or type(permissions) is not str:
                    fallback=True;break
                if base<=address and end<=base+extent and 'r' in permissions and 'w' in permissions:break
            else:return False
        if fallback:
            # Custom accessors retain the original lazy callback/exception path.
            return (any(r.base<=address and end<=r.base+r.size and 'r' in r.permissions
                        and 'w' in r.permissions for r in regions)
                    and not any(address<start+count and start<end for start,_,count in copies))
        for start,_,count in copies:
            if address<start+count and start<end:return False
        return True

    def _word(self, address):
        if not self._ram(address,4): self._fail('ordinary RAM ownership word extent')
        return int.from_bytes(self.machine.read(address,4),'little')

    def _code(self, *, bootstrap=False, switch=False):
        image = getattr(self.machine,'firmware',None)
        data,raw = getattr(image,'data',None),getattr(image,'file_data',None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cache = getattr(self,'firmware',None)
        if cache is not None and (type(cache) is not tuple or len(cache)!=4
                or image is not cache[0] or data is not cache[1] or raw is not cache[2]
                or immutable is not cache[3]):
            self._fail('image/raw backing owner changed')
        if cache is None or not immutable:
            if (type(data) not in (bytes,bytearray) or type(raw) not in (bytes,bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest()!=IMAGE_SHA256 or data is not raw and data!=raw
                    or not immutable and getattr(image,'sha256',None)!=IMAGE_SHA256):
                self._fail('unsupported actual image identity')
            self.firmware=(image,data,raw,immutable)
        if self.machine.remapped is not True: self._fail('native copy lifetime ended')
        spans=CODE_SPANS+(BOOTSTRAP_SPANS if bootstrap else ())+(SWITCH_SPANS if switch else ())
        from phoneemu.machine import CoreMachine
        from phoneemu.memory import AddressSpace
        memory=getattr(self.machine,'memory',None)
        if (immutable and type(self) is Source1PeriodicClock and type(memory) is AddressSpace
                and getattr(self.machine.read,'__func__',None) is CoreMachine.read
                and getattr(memory.read,'__func__',None) is AddressSpace.read
                and getattr(memory.first_mismatch,'__func__',None) is AddressSpace.first_mismatch):
            entry=_CODE_PROOFS.get(self)
            if entry is None or entry[0] is not data:
                entry=(data,{})
                _CODE_PROOFS[self]=entry
            proofs=entry[1].get(spans)
            if proofs is None:
                proofs=tuple((address,data[offset:offset+size]) for address,offset,size in spans)
                entry[1][spans]=proofs
            # Unexpected span grammar retains the exact original failure order.
            if all(len(expected)==size for (_,expected),(_,_,size) in zip(proofs,spans)):
                changed=memory.first_mismatch(proofs)
                if changed is not None:
                    self._fail(f'original vector/handler/helper/literal identity at {changed:#x}')
                return
        for address,offset,size in spans:
            original=data[offset:offset+size]
            if len(original)!=size or self.machine.read(address,size)!=original:
                self._fail(f'original vector/handler/helper/literal identity at {address:#x}')

    def _hardware(self, *, armed):
        from .interrupts import InterruptController,SOURCE_MASK
        from .timers import Timers
        b=self.machine.board; irq=b.interrupts
        if (getattr(b,'frame_clock',None) is not self or b.machine is not self.machine
                or type(b.timers) is not Timers or type(irq) is not InterruptController
                or self.machine.device_transaction is not None
                or type(irq.owners) is not dict or irq.owners.get(SOURCE)!=OWNER
                or type(irq.depth) is not int or not 0<=irq.depth<=0xFFFF
                or any(type(v) is not int or not 0<=v<=SOURCE_MASK for v in (irq.mask,irq.causes))
                or type(irq.configuration) is not list or len(irq.configuration)!=28):
            self._fail('board/counter/source1/foreign bus ownership')
        if armed and (type(irq.configuration[SOURCE]) is not int or irq.configuration[SOURCE]!=0x13
                or type(irq.initialization_control) is not int or irq.initialization_control!=0
                or type(irq.fiq_selection) is not int or irq.fiq_selection!=0
                or self._word(0x3C30C)!=0x16E35):
            self._fail('original source1 installation/controller configuration changed')

    def _setup(self, *, capture=False):
        from .interrupt_setup import InterruptSetup,CONTROL,GATE
        if not capture and self.arm is None:
            self._fail('status read precedes the native-pair positive-epoch arm event')
        s=getattr(self.machine.board,'interrupt_setup',None)
        if type(s) is not InterruptSetup or s.machine is not self.machine or type(s.step) is not int or not 0<=s.step<=2:
            self._fail('native setup-pair ownership changed')
        if s.step!=2:
            if capture: return None
            self._fail('armed clock lost original setup pair')
        if (s.owner is not None or not self._ram(s.retired_sp,8) or s.retired_sp&3
                or type(s.configuration) is not dict or set(s.configuration)!={CONTROL,GATE}
                or any(type(a) is not int or type(v) is not int for a,v in s.configuration.items())
                or s.configuration[CONTROL]!=0x60
                or type(s.mailbox_phase) is not str or s.mailbox_phase not in ('idle','read','done')
                or s.configuration[GATE]!=(0 if s.mailbox_phase=='done' else 1)):
            self._fail('completed setup-pair scalar proof changed')
        if capture:
            # The first observed epoch may follow a valid mailbox RMW when a
            # large CPU slice executes both. Arm from the original pair, not
            # from its later shared stored value or the slice boundary.
            try:
                s.validate_state()
            except ValueError as error:
                self._fail(f'invalid completed setup/mailbox witness: {error}')
            return dict(retired_sp=s.retired_sp,control=0x60,gate=1)
        if s.retired_sp!=self.arm['retired_sp']:
            self._fail('armed setup-pair witness changed')

    def _clock(self):
        c=self.machine.board.timers
        if (not self._integer(c.elapsed_ticks) or not self._integer(c.epochs)
                or c.elapsed_ticks!=self.last_ticks or c.epochs!=self.last_epoch
                or type(c.counter) is not int or c.counter!=c.elapsed_ticks&c.COUNTER_MASK):
            self._fail('existing time epoch was not consumed coherently')

    def _stack(self,tcb,sp):
        if (self._word(0x660)!=0x1A3C or self._word(0x664)!=0x32 or self._word(0x668)!=0x40
                or type(tcb) is not int or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40
                or not self._ram(tcb,0x40) or type(sp) is not int or sp&3):
            self._fail('native TCB pool/interrupted frame ownership')
        base,size=self._word(tcb+0x18),self._word(tcb+0x1C)
        if base==0:
            # Native B800F0 stores the initial bottom-stack WORD zero in +18.
            # It does not give the bootstrap a [0,400) execution stack.
            if tcb!=BOOTSTRAP_TCB or size!=BOOTSTRAP_SIZE:
                self._fail('unproved base-zero bootstrap TCB')
            self._code(bootstrap=True)
            # This fixed copied layout cell is intentionally not ordinary RAM.
            # Its exact independent-copy identity was checked immediately above.
            if int.from_bytes(self.machine.read(0x3260,4),'little')!=BOOTSTRAP_SIZE:
                self._fail('native bootstrap size/global lifetime changed')
            base,kind=BOOTSTRAP_BASE,'bootstrap'
        else:
            kind='task'
        if (base&3 or size&3 or not self._ram(base,size)
                or base<tcb+0x40 and tcb<base+size):
            self._fail('original interrupted stack extent changed')
        if not base<=sp<sp+0x34<=base+size:
            return self._switch_stack(tcb,sp,base,size)
        return kind,base,size

    def _switch_stack(self,tcb,sp,new_base,new_size):
        """The native scheduler publishes its new TCB before changing SP.

        IRQs are allowed while byte2D34 inhibits task dispatch. Reconstruct
        the previous task solely from the unchanged native exception frame;
        owner.tcb remains the actual current/published TCB. No pool search or
        retained guest-data cache is used, including during active hydration.
        """
        if (not self._ram(sp,0x34) or self._word(0x3C3F8)!=sp
                or self._word(0x2D30)!=tcb or not self._ram(0x2D34,2)
                or not all(self.machine.read(0x2D34,2))):
            self._fail('unproved interrupted native task-switch frame')
        self._code(switch=True)
        frame=self.machine.read(sp,0x34)
        word=lambda offset:int.from_bytes(frame[offset:offset+4],'little')
        cpsr,pc,r0,r1,r2=word(0),word(0x30),word(4),word(8),word(12)
        thumb=cpsr&0xBF==0x33
        arm=cpsr&0xBF==0x13
        before_load=thumb and pc in range(0x03B80F14,0x03B80F20,2)
        before_call=thumb and pc in (0x03B80F20,0x03B80F22)
        bridge=thumb and pc in (0x03B69FC0,0x03B69FC2)
        saving=arm and pc in (0x03B69FC4,0x03B69FC8,0x03B69FCC)
        if before_load:
            old=r1
            expected_r2=(0x2D30 if pc==0x03B80F14 else
                old if pc==0x03B80F1C else old+0x14 if pc==0x03B80F1E else 0)
            valid=r0==tcb and r2==expected_r2
        elif before_call:
            old=r2-0x14
            valid=r0==(tcb if pc==0x03B80F20 else r2)
        elif bridge or saving:
            old=r0-0x14
            valid=(word(0x2C)==0x03B80F27
                and r2==(r0 if pc==0x03B69FC0 else 0x03B69FC4))
        else:
            self._fail('interrupted PC is outside the original pre-SP-switch instructions')
        if (not valid or type(old) is not int or old==tcb
                or not 0x1A3C<=old<0x26BC or (old-0x1A3C)%0x40
                or not self._ram(old,0x40)):
            self._fail('original task-switch register/TCB provenance changed')
        next_sp=self._word(tcb+0x14)
        if (next_sp&3 or not new_base<=next_sp<next_sp+40<=new_base+new_size
                or not self._ram(next_sp,40)
                or not before_load and r1!=next_sp):
            self._fail('original incoming task context changed')
        # A distinct old record must own the whole interrupted frame. Reusing
        # the normal path also retains the independently proved bootstrap case.
        kind,base,size=self._stack(old,sp)
        if base<new_base+new_size and new_base<base+size:
            self._fail('native old/new task stacks overlap')
        pushed=40 if saving and pc in (0x03B69FC8,0x03B69FCC) else 0
        caller=sp+0x34+pushed
        if not caller+8<=base+size or not self._ram(caller,8):
            self._fail('original scheduler caller frame extent changed')
        saved_r7,saved_lr=self._word(caller),self._word(caller+4)
        if saved_r7!=word(0x20) or (before_load or before_call) and saved_lr!=word(0x2C):
            self._fail('original scheduler PUSH frame changed')
        if pushed:
            offsets=((0,0x14),(4,0x18),(8,0x1C),(12,0x20),(16,0x24),(32,0x28),(36,0x2C))
            if any(self._word(sp+0x34+a)!=word(b) for a,b in offsets):
                self._fail('original ARM task context PUSH changed')
            if pc==0x03B69FCC and self._word(old+0x14)!=sp+0x34:
                self._fail('original outgoing saved-SP publication changed')
        return kind,base,size

    def _frame_sp(self,canonical_sp,owner=None):
        """Pure offsets from a caller-validated active or retired IRQ owner."""
        h=self.handler if owner is None else owner
        if (type(h) is not dict or type(canonical_sp) is not int
                or not HANDLER_SP-0x48<=canonical_sp<=HANDLER_SP+0x10
                or type(h.get('sp')) is not int):
            self._fail('invalid source1 native IRQ geometry owner')
        sp=h['sp']
        if 'irq_depth' not in h:
            if sp!=HANDLER_SP:self._fail('legacy source1 frame is not canonical')
        else:
            depth=h['irq_depth']
            if (type(depth) is not int or not 2<=depth<=255 or sp&3
                    or not IRQ_WORKSPACE_LOW<=sp-0x48
                    or not sp+0x10+(depth-1)*0x34<=DISPATCH_R8-4):
                self._fail('nested source1 frame exceeds native IRQ workspace')
        return sp+canonical_sp-HANDLER_SP

    def _irq_frame(self,owner):
        if 'irq_depth' not in owner:return
        frame=owner.get('irq_frame');sp=self._frame_sp(HANDLER_SP,owner)
        if type(frame) is not bytes or len(frame)!=0x34:
            self._fail('nested source1 ARM frame shape')
        cpsr=int.from_bytes(frame[:4],'little');pc=int.from_bytes(frame[0x30:0x34],'little')
        size=2 if cpsr&0x20 else 4
        if (cpsr&31!=0x13 or pc&(size-1)
                or int.from_bytes(owner['frame'][:4],'little')!=0x2D35
                or int.from_bytes(owner['frame'][4:8],'little')!=owner['irq_depth']-1
                or not any(r.base<=pc and pc+size<=r.base+r.size and 'x' in r.permissions
                           for r in self.machine.memory.descriptors)
                or not self._ram(sp+0x10,0x34) or self.machine.read(sp+0x10,0x34)!=frame):
            self._fail('nested source1 ARM return frame or prior depth changed')

    def _handler(self,owner):
        nested=type(owner) is dict and bool(set(owner)&NESTED_HANDLER_FIELDS)
        keys=_HANDLER_FIELDS|NESTED_HANDLER_FIELDS if nested else _HANDLER_FIELDS
        sp=self._frame_sp(HANDLER_SP,owner)
        if (type(owner) is not dict or set(owner)!=keys
                or any(type(owner[k]) is not int or owner[k]<0 for k in _HANDLER_INTEGERS)
                or type(owner['stack_kind']) is not str or owner['stack_kind'] not in ('task','bootstrap')
                or owner['generation']!=self.generation
                or type(owner['frame']) is not bytes or len(owner['frame'])!=16
                or int.from_bytes(owner['frame'][12:16],'little')!=DISPATCH_RETURN
                or type(owner['interrupted_frame']) is not bytes or len(owner['interrupted_frame'])!=0x34
                or int.from_bytes(owner['interrupted_frame'][:4],'little')&31!=0x13
                or (owner['stack_kind'],owner['stack_base'],owner['stack_size'])!=self._stack(owner['tcb'],owner['interrupted_sp'])
                or not self._ram(sp,16) or self.machine.read(sp,16)!=owner['frame']
                or self._word(0x3C3F8)!=owner['interrupted_sp']
                or not self._ram(0x2D35,1)
                or self.machine.read(0x2D35,1)[0]<owner.get('irq_depth',1)
                or self._word(0x2D30)!=owner['tcb']
                or self.machine.read(owner['interrupted_sp'],0x34)!=owner['interrupted_frame']
                or not ticks_for_frame(self,1,self.arm['ticks'])<=owner['read_ticks']<=self.last_ticks
                or not self.arm['epoch']<=owner['read_epoch']<=self.last_epoch
                or owner['read_epoch']>owner['read_ticks']):
            self._fail('captured native source1 handler/interrupted frame changed')
        self._irq_frame(owner)

    def _capture(self):
        tcb,interrupted=self._word(0x2D30),self._word(0x3C3F8)
        kind,base,size=self._stack(tcb,interrupted)
        if not self._ram(0x2D35,1):self._fail('native IRQ depth byte extent')
        sp=self.machine.cpu.reg(13);depth=self.machine.read(0x2D35,1)[0]
        extra={} if depth==1 else dict(irq_depth=depth)
        geometry=dict(sp=sp,**extra)
        self._frame_sp(HANDLER_SP,geometry)
        if not self._ram(sp,0x44 if extra else 16):
            self._fail('source1 PUSH/immediate ARM frame outside ordinary RAM')
        if extra:extra['irq_frame']=self.machine.read(sp+0x10,0x34)
        result=dict(generation=self.generation,sp=sp,frame=self.machine.read(sp,16),
                    tcb=tcb,stack_kind=kind,stack_base=base,stack_size=size,interrupted_sp=interrupted,
                    interrupted_frame=self.machine.read(interrupted,0x34),read_ticks=self.last_ticks,read_epoch=self.last_epoch,**extra)
        self._handler(result)
        return result

    def _context(self,owner,*,first=False):
        c,cpu=self.machine.context(),self.machine.cpu
        if (c['state']!='Thumb' or c['mode']!=0x13 or c['pc']!=(FIRST if first else POLL)
                or c['sp']!=self._frame_sp(HANDLER_SP,owner)
                or c['lr']!=(DISPATCH_RETURN if first else 0x16E5B)
                or cpu.reg(4)!=0x06004000 or cpu.reg(8)!=DISPATCH_R8
                or self.machine.board.interrupts.depth!=0
                or not self._ram(0x2D35,1) or self.machine.read(0x2D35,1)!=bytes((owner.get('irq_depth',1),))
                or not first and (cpu.reg(5)!=0x03166B1E or self._word(0x2D30)!=owner['tcb']
                    or self.machine.read(0x03166B1E,2)!=b'\x01\x00')):
            self._fail('original native source1 first-read/poll context')

    def read(self,address,width):
        if type(address) is not int or address!=STATUS or type(width) is not int or width!=2:
            self._fail('only original source1 halfword status is owned')
        if not self._enabled():
            self._fail('experimental source1 status unavailable while virtual_periodic_clock is disabled')
        self._structure(); self._hardware(armed=True); self._code(); self._setup(); self._clock()
        if self.machine.context()['pc']==FIRST:
            if self.phase!='due': self._fail('first status needs one owned due generation')
            owner=self._capture(); self._context(owner,first=True)
            self.handler=owner
            self.ack=dict(generation=self.generation,started_ticks=self.last_ticks,
                          started_epoch=self.last_epoch,due_ticks=self.last_ticks+1)
            self.phase='ack-pending'
            self._trace('native_status_started',returned=1)
            return 1
        if self.handler is None: self._fail('unowned source1 poll')
        self._handler(self.handler); self._context(self.handler)
        if self.phase=='ack-pending': return 1
        if self.phase!='ack-ready': self._fail('stale source1 poll phase')
        h=self.handler
        record={k:h[k] for k in ('generation','tcb','stack_kind','stack_base','stack_size','interrupted_sp','sp')}
        if 'irq_depth' in h:record['irq_depth']=h['irq_depth']
        record.update(first_ticks=h['read_ticks'],first_epoch=h['read_epoch'],
                      retired_ticks=self.last_ticks,retired_epoch=self.last_epoch,status_first=1,status_final=0x8000)
        self.serviced+=1; self.history.append(record)
        self.handler=None; self.phase='armed'
        self._trace('native_status_retired',returned=0x8000)
        return 0x8000

    def poll_yield_boundary(self,address,width):
        """Whole LDRH/LSLS/BPL cycles, without a fabricated instruction/time."""
        m=self.machine;run=getattr(m,'_frame_poll_run',None)
        if (run is None or type(address) is not int or address not in POLL_LOOP
                or type(width) is not int or width!=2 or self.phase!='ack-pending'):
            return False
        if (type(run) is not tuple or len(run)!=2
                or any(type(v) is not int or v<0 for v in run) or run[0]<=0
                or type(m.instruction_entries) is not int
                or not run[1]<=m.instruction_entries<=run[1]+run[0]):
            self._fail('invalid run-local native budget witness')
        remaining=run[0]-(m.instruction_entries-run[1])
        if remaining<3 or remaining%3:return False
        cpu=m.cpu;q=m.board.interrupts;phase=(address-POLL)//2
        # Busy STATUS is1. LDRH preserves flags; LSLS16 makes10000 with
        # N/Z/C all zero. V and all other CPSR/register bits are unchanged.
        if (m.pending is not None or m.device_transaction is not None or m.halted is not None
                or cpu.reg(15)!=address or cpu.reg(0)!=(1 if phase==1 else 0x10000)
                or cpu.cpsr&0xE0000000 or cpu.cpsr&0x3F!=0x33
                or self.handler is None or cpu.reg(13)!=self._frame_sp(HANDLER_SP) or cpu.reg(14)!=0x16E5B
                or cpu.reg(4)!=0x06004000 or cpu.reg(5)!=0x03166B1E
                or cpu.reg(8)!=DISPATCH_R8 or type(q.depth) is not int or q.depth!=0
                or type(q.fiq_selection) is not int or q.fiq_selection!=0
                or q.pending_irq or q.eligible_irq(cpu.cpsr)
                or m.last_instruction!=((POLL+4,POLL,POLL+2)[phase],2)):
            return False
        if not self._poll_peers_quiescent():return False
        # Full existing dynamic/code/mapping/source proof, never a trust cache.
        self._structure();self._hardware(armed=True);self._code();self._setup();self._clock()
        if self.handler is None:self._fail('busy yield lost the active native handler')
        self._handler(self.handler)
        if (self.machine.read(0x2D35,1)!=bytes((self.handler.get('irq_depth',1),))
                or self.machine.read(0x03166B1E,2)!=b'\x01\x00'):
            return False
        return True

    def _poll_peers_quiescent(self):
        """Pure eligibility shared by original Source0/Source1 busy loops."""
        m=self.machine
        # Pending indexed replies/events have actual instruction-retirement
        # fences. Preserve their complete native opportunity rather than
        # inventing progress or delaying an unrelated notification.
        if getattr(m.profile,'virtual_external_port',False):
            from .external_link import ExternalLink
            link=getattr(m.board,'external_link',None)
            if (type(link) is not ExternalLink or link.machine is not m
                    or type(link.pending) is not list or link.pending):return False
        # No omitted cycle may satisfy a previously unmet SIM entry fence.
        # Retired receipts/history stay intact; only the current actual-entry
        # watermark follows the smaller amount of genuinely executed work.
        from .card_channel_transport import (CardChannelTransport,FIELDS,CARD_FIELDS,
                                             POLL_ACCESSORS,POLL_ENTRY_METHODS,POLL_TRANSPORT_CLASS)
        from .card_channel_config import CardChannelConfig
        from phoneemu.sim_card import SimCard
        card=getattr(m.board,'card_channel_transport',None)
        shape=vars(CardChannelTransport)
        if (type(card) is not CardChannelTransport
                or CardChannelTransport.__getattribute__ is not POLL_ACCESSORS[0]
                or len(shape)!=len(POLL_TRANSPORT_CLASS)
                or any(shape.get(name) is not original for name,original in POLL_TRANSPORT_CLASS)
                or set(vars(card))!=FIELDS
                or card.machine is not m or type(card.bank) is not CardChannelConfig
                or type(card.card) is not SimCard
                or SimCard.__getattribute__ is not POLL_ACCESSORS[1]
                or CARD_FIELDS.intersection(vars(SimCard))
                or set(vars(card.card))!=CARD_FIELDS
                or type(card.card.rx) is not deque
                or card.bank is not getattr(m.board,'card_channel_config',None)
                or card.reset_phase not in ('off','active')
                or card.pending is not None or card.event is not None
                or card.tx or card.tx_started):
            return False
        # A partial APDU header/data is CPU-transmitted input, not scheduled
        # work. Only a pending TX completion can call SimCard.transmit; that
        # producer and every current event above must remain absent.
        if card.card.rx:
            receipt=card.receipt
            if (type(receipt) is not dict or type(receipt.get('entry')) is not int
                    or type(m.instruction_entries) is not int
                    or m.instruction_entries<=receipt['entry']):
                return False
            for name,original in POLL_ENTRY_METHODS:
                method=getattr(card,name,None)
                if (getattr(method,'__self__',None) is not card
                        or getattr(method,'__func__',None) is not original):return False
            # Original advance can pop RX only at the next existing epoch.
            # Its sole instruction-age condition is already true now, so the
            # omitted pure status cycles cannot enable or postpone that byte.
        try:card.validate_live()
        except (Trap,ValueError):return False
        return True

    def observe_epoch(self):
        """Consume one existing positive epoch; no synthetic time or guest calls."""
        self._structure(); self._hardware(armed=self.arm is not None)
        c=self.machine.board.timers; ticks,epoch=c.elapsed_ticks,c.epochs
        if (not self._integer(ticks) or not self._integer(epoch) or ticks<self.last_ticks or epoch<self.last_epoch
                or type(c.counter) is not int or c.counter!=ticks&c.COUNTER_MASK):
            self._fail('existing counter moved backwards or changed backing')
        if (ticks,epoch)==(self.last_ticks,self.last_epoch): return
        if ticks<=self.last_ticks or epoch!=self.last_epoch+1:
            self._fail('each positive existing epoch must be observed exactly once')
        if not self._enabled():
            self.last_ticks,self.last_epoch=ticks,epoch
            return
        if self.arm is None:
            witness=self._setup(capture=True)
            if witness is not None:
                self._hardware(armed=True); self._code()
                witness.update(ticks=ticks,epoch=epoch)
                self.arm=witness; self.next_due=ticks_for_frame(self,1,ticks); self.phase='armed'
                self.last_ticks,self.last_epoch=ticks,epoch
                self._trace('armed_from_native_pair',armed_ticks=ticks,
                            period_raw_ticks='49152/325' if corrected(self.machine.profile) else PERIOD)
            self.last_ticks,self.last_epoch=ticks,epoch
            return
        self._code(); self._setup()
        if self.handler is not None: self._handler(self.handler)
        crossed=frames_since(self,ticks,self.arm['ticks'])-self.frames
        self.last_ticks,self.last_epoch=ticks,epoch
        if crossed:
            self.frames+=crossed; self.next_due=ticks_for_frame(self,self.frames+1,self.arm['ticks'])
            if self.phase=='armed':
                self.generation+=1; self.phase='due'
                self.coalesced=self.frames-self.generation
                self.machine.board.interrupts.set_source(SOURCE,True,owner=OWNER)
                self._trace('frame_cause_due',crossed_frames=crossed)
            self.coalesced=self.frames-self.generation
        if self.phase=='ack-pending':
            # This branch runs only on a later positive epoch, even if no raw
            # period boundary has been crossed during original housekeeping.
            self.machine.board.interrupts.set_source(SOURCE,False,owner=OWNER)
            self.ack=None; self.phase='ack-ready'
            self._trace('virtual_acknowledgement_completed')

    def write(self,address,width,value):
        self._fail(f'source1 status writes unimplemented at {address!r} width={width!r} value={value!r}')

    def _structure(self):
        fields=_STRUCTURE_FIELDS
        causes=self.machine.board.interrupts.causes
        if (set(vars(self))!=fields or not self._enabled() and self.phase!='unarmed'
                or type(causes) is not int or not 0<=causes<(1<<28)
                or any(not self._integer(getattr(self,k)) for k in
                ('last_ticks','last_epoch','generation','frames','coalesced','serviced'))
                or self.last_epoch>self.last_ticks or (self.last_epoch==0)!=(self.last_ticks==0)
                or type(self.phase) is not str or self.phase not in ('unarmed','armed','due','ack-pending','ack-ready')
                or (self.arm is None)!=(self.phase=='unarmed')
                or (self.handler is not None)!=(self.phase in ('ack-pending','ack-ready'))
                or (self.ack is not None)!=(self.phase=='ack-pending')
                or self.generation-self.serviced!=(1 if self.phase in ('due','ack-pending','ack-ready') else 0)
                or self.coalesced!=self.frames-self.generation or self.generation>self.frames
                or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=min(self.serviced,32)
                or bool(causes&(1<<SOURCE))!=(self.phase in ('due','ack-pending'))):
            self._fail('invalid periodic phase/count/owned cause structure')
        if self.arm is None:
            if self.next_due is not None or any((self.frames,self.generation,self.coalesced,self.serviced)):
                self._fail('unarmed clock carries a deadline or delivery')
        else:
            a=self.arm
            if (type(a) is not dict or set(a)!=_ARM_FIELDS
                    or any(type(v) is not int or v<0 for v in a.values()) or a['control']!=0x60 or a['gate']!=1
                    or not self._ram(a['retired_sp'],8) or a['retired_sp']&3
                    or not 0<a['epoch']<=a['ticks']<=self.last_ticks or a['epoch']>self.last_epoch
                    or self.frames!=frames_since(self,self.last_ticks,a['ticks'])
                    or type(self.next_due) is not int or self.next_due!=ticks_for_frame(self,self.frames+1,a['ticks'])
                    or self.next_due<=self.last_ticks):
                self._fail('invalid arm witness/absolute deadline')
        if self.ack is not None:
            a=self.ack
            if (type(a) is not dict or set(a)!=_ACK_FIELDS
                    or any(type(v) is not int or v<0 for v in a.values()) or a['generation']!=self.generation
                    or a['started_ticks']!=self.last_ticks or a['started_epoch']!=self.last_epoch
                    or a['due_ticks']!=self.last_ticks+1 or type(self.handler) is not dict
                    or a['started_ticks']!=self.handler.get('read_ticks') or a['started_epoch']!=self.handler.get('read_epoch')):
                self._fail('invalid positive-epoch acknowledgement owner')
        if self.phase=='ack-ready' and (type(self.handler) is not dict
                or type(self.handler.get('read_ticks')) is not int or type(self.handler.get('read_epoch')) is not int
                or self.handler['read_ticks']>=self.last_ticks or self.handler['read_epoch']>=self.last_epoch):
            self._fail('ack-ready state lacks a positive epoch after read')
        if (type(self) is Source1PeriodicClock
                and Source1PeriodicClock.__getattribute__ is object.__getattribute__ and self.history):
            # Synchronous fresh row/map validation only. Native decline retains
            # the exact original loop, diagnostic ordering and custom methods.
            from .clock_history import accepts
            if accepts(self):return
        previous=None
        keys=_HISTORY_FIELDS
        # This synchronous scalar scan performs no guest calls/reads or writes.
        # Reuse only positive mapping proofs for exact frozen descriptors, and
        # only until this call returns. Custom descriptor objects retain every
        # original _ram call; the next validation always starts with no memo.
        checked_extents=None
        if self.history:
            descriptors=self.machine.memory.descriptors
            checked_extents=(set() if type(descriptors) is list
                and all(type(region) is MemoryRegion and type(region.base) is int
                    and type(region.size) is int and type(region.permissions) is str
                    for region in descriptors) else None)
        for index,r in enumerate(self.history,self.serviced-len(self.history)+1):
            row_keys=keys|{'irq_depth'} if type(r) is dict and 'irq_depth' in r else keys
            if (type(r) is not dict or set(r)!=row_keys or type(r['stack_kind']) is not str
                    or r['stack_kind'] not in ('task','bootstrap')
                    or not nonnegative_integer_fields(r,_HISTORY_INTEGERS)
                    or r['generation']!=index or r['sp']!=self._frame_sp(HANDLER_SP,r)
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or ((checked_extents is None or (r['stack_base'],r['stack_size']) not in checked_extents)
                        and not self._ram(r['stack_base'],r['stack_size']))
                    or not r['stack_base']<=r['interrupted_sp']<r['interrupted_sp']+0x34<=r['stack_base']+r['stack_size']
                    # tcb is the published current task; a proved switch can
                    # still interrupt the independently owned bootstrap stack.
                    or r['stack_kind']=='bootstrap' and (r['stack_base'],r['stack_size'])!=(BOOTSTRAP_BASE,BOOTSTRAP_SIZE)
                    or not ticks_for_frame(self,1,self.arm['ticks'])<=r['first_ticks']<r['retired_ticks']<=self.last_ticks
                    or not self.arm['epoch']<=r['first_epoch']<r['retired_epoch']<=self.last_epoch
                    or r['first_epoch']>r['first_ticks'] or r['retired_epoch']>r['retired_ticks']
                    or (r['status_first'],r['status_final'])!=(1,0x8000)
                    or previous is not None and (r['first_ticks']<previous['retired_ticks'] or r['first_epoch']<previous['retired_epoch'])):
                self._fail('invalid retired scalar generation/history')
            if checked_extents is not None: checked_extents.add((r['stack_base'],r['stack_size']))
            previous=r

    def validate_state(self):
        try:
            self._structure(); self._hardware(armed=self.arm is not None); self._clock()
            if self.arm is not None: self._code(); self._setup()
            if self.handler is not None:
                self._handler(self.handler)
                c=self.machine.context()
                if c['pc']==FIRST:
                    self._fail('unretired host status read cannot resume the first native LDRH')
                # A known immediately-post-LDRH boundary has a precise result;
                # arbitrary nested native work still has no current PC/SP rule.
                if c['pc']==FIRST+2 and (c['state']!='Thumb' or c['mode']!=0x13
                        or c['sp']!=self._frame_sp(HANDLER_SP) or c['lr']!=DISPATCH_RETURN
                        or self.machine.cpu.reg(1)!=1 or self.machine.cpu.reg(4)!=0x06004000
                        or self.machine.cpu.reg(8)!=DISPATCH_R8
                        or self.machine.read(0x2D35,1)!=bytes((self.handler.get('irq_depth',1),))):
                    self._fail('saved immediately-post-LDRH CPU context/result changed')
        except Trap as error:
            raise ValueError('Invalid OT756 source1 virtual clock state') from error

    def _trace(self,event,**fields):
        self.machine.trace('source1_clock',event,phase=self.phase,generation=self.generation,
                           enabled=self._enabled(),frames=self.frames,coalesced=self.coalesced,
                           ticks=self.last_ticks,epoch=self.last_epoch,**fields)

    def summary(self):
        handler=None if self.handler is None else {k:(v.hex() if type(v) is bytes else deepcopy(v))
                                                    for k,v in self.handler.items()}
        return dict(policy=policy_for(self.machine.profile),source=SOURCE,enabled=self._enabled(),
                    period_raw_ticks='49152/325' if corrected(self.machine.profile) else PERIOD,phase=self.phase,
                    last_ticks=self.last_ticks,last_epoch=self.last_epoch,arm=deepcopy(self.arm),next_due=self.next_due,
                    generation=self.generation,frames=self.frames,coalesced=self.coalesced,serviced=self.serviced,
                    handler=handler,ack=deepcopy(self.ack),history=deepcopy(list(self.history)),
                    timing=('relative counter32768/native650-over3 grid; no physical CPU frequency'
                            if corrected(self.machine.profile) else
                            'virtual1024rawticks/period; no physical frequency or arming recovered'),
                    acknowledgement='virtual firststatus1 then positive-epoch poll8000; no timer aperture/ready/host task writes')


# Original pure methods/grammar, captured before optional first-use imports.
# Custom methods or descriptor access retain their original Python execution.
_HISTORY_NATIVE_METHODS = (Source1PeriodicClock._ram,Source1PeriodicClock._frame_sp,
                           nonnegative_integer_fields,ticks_for_frame,corrected)
_HISTORY_NATIVE_GRAMMAR = (_HISTORY_FIELDS,_HISTORY_INTEGERS)
_HISTORY_NATIVE_REGION_ACCESS = (MemoryRegion.__getattribute__,
                                *(vars(MemoryRegion).get(k) for k in ('base','size','permissions')))
_HISTORY_NATIVE_MEMORY_ACCESS = (AddressSpace.__getattribute__,vars(AddressSpace).get('descriptors'))
