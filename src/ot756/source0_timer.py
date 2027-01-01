"""Owned source0 timer/mailbox-ready IRQ and coherent virtual frame inputs.

This IRQ controller supplies no callback, RAM write, task dispatch or physical frequency.
IRQ0 owns one selected queued25/status8, deadline18/status4, TXready/status1 or RX/status2 generation. Other bits,
nested native IRQ frames retain their own return context. Unowned mailbox work remains diagnostic. The optional typed
mailbox retains its own native TX/RX proof; callbacks remain original firmware.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .time_grid import frames_since, ticks_for_frame

POLICY = 'ot756-general-mailbox-source0-status-frame-v10'
KINDS = ('queued25', 'deadline18', 'mailbox-tx', 'mailbox-rx')
# Explicit virtual arbitration: oldest due tick, then complete native body order.
# Unselected peers retain their event and cause; this is not a physical priority.
ARBITRATION_ORDER = ('mailbox-rx', 'deadline18', 'mailbox-tx', 'queued25')
STATUS_WORDS = {'queued25':8, 'deadline18':4, 'mailbox-tx':1, 'mailbox-rx':2}
SOURCE, OWNER, STATUS = 0, 'queued-timer-expiry', 0x0600400C
FIRST, POLL, HANDLER_SP, DISPATCH = 0x16BD8, 0x16BEE, 0x3C2E8, 0x3C2FC
POLL_LOOP = (POLL,POLL+2,POLL+4)
SHADOW, BUSY, SAVED30 = 0x03166B1C, 0x03166ADC, 0x03166AEA
BASE, HIGH, LOW, H30, H38, H40 = 0x06006000, 0x06006004, 0x06006000, 0x06006030, 0x06006038, 0x06006040
HIGH_PC, LOW_PC, MODULUS = 0x03B72062, 0x03B72064, 0x297000
FLAG, CACHE, POWER_FLAG = 0x03167EA4, 0x03167EA8, 0x03163DCE
# Keep power_before's old diagnostic byte and old active-owner grammar exact.
# B42752 instead loads literal B42810=03163DF4, then consumes byte +0Eh.
NATIVE_POWER_FLAG = 0x03163E02
BODY_SP, HEADER_SP, HEADER_OUTPUT = 0x3C2C8, 0x3C2A0, 0x3C2A8
STAMP_ORIGINS = {'power': (0x03B78523, 0x3C2D8), 'body': (0x03B7885F, 0x3C2C0)}
CODE_SPANS = ((0, 0xC00000, 0x4F4), (0x16BD4, 0xFD6130, 0x260),
    (0x17540,0xFD6A9C,0x118),(0x11FF0,0xFD154C,0x10),(0x155C0, 0xFD4B1C, 0x94), (0x11FC0, 0xFD151C, 0x20),
    (0x11E04, 0xFD1360, 0x10), (0x12030, 0xFD158C, 0x30),
    (0x03B42752, 0xB42752, 0x1A), (0x03B42810, 0xB42810, 8),
    (0x03B78514, 0xB78514, 0x20), (0x03B78850, 0xB78850, 0x1C),
    (0x03B72060, 0xB72060, 0x10), (0x03B72488, 0xB72488, 0x64),
    (0x03B72308, 0xB72308, 0x40), (0x03BB9184, 0xBB9184, 0x9C))
HANDLER_FIELDS = frozenset(('tcb','stack_kind','stack_base','stack_size','interrupted_sp','interrupted_frame',
    'frame','first_ticks','first_epoch','frame_count','frame_number','power_before','flag_before'))
NATIVE_HANDLER_FIELDS = HANDLER_FIELDS | {'power_native_before'}
HISTORY_FIELDS = frozenset(('kind','deadline_generation','generation','tcb','frame_count','frame_number',
    'first_ticks','first_epoch','retired_ticks','retired_epoch','status_first','status_final'))
GEOMETRY_FIELDS = frozenset(('handler_sp','irq_depth'))
# Conservative virtual IRQ workspace bounded by original reset SVC/IRQ tops.
# Every additional native entry pushes34h before the nested-dispatch branch.
IRQ_WORKSPACE_LOW = 0x3BEFC
READY_CODE_SPANS = ((0x12020,0xFD157C,0x10),)


def handler_fields(owner):
    """Absent native byte is the explicit retained v9 active-owner grammar."""
    return NATIVE_HANDLER_FIELDS if type(owner) is dict and 'power_native_before' in owner else HANDLER_FIELDS


class Source0TimerIRQ:
    def __init__(self, machine):
        self.machine = machine; self.firmware = None
        self.last_ticks = self.last_epoch = self.generation = self.serviced = 0
        self.queued_acknowledged_generation = 0
        self.phase = 'idle'; self.event = self.handler = self.inputs = self.ack = None
        self.receipt = None
        self.kind = self.counter_program = None
        self.counter_generation = self.counter_serviced = self.counter_acknowledged_generation = 0
        self.mailbox_generation = self.mailbox_serviced = self.mailbox_acknowledged_generation = 0
        self.rx_generation = self.rx_serviced = self.rx_acknowledged_generation = 0
        self.history = deque(maxlen=32)

    def _fail(self, reason):
        raise Trap(f'OT756 owned source0 timer IRQ: {reason}; {self.machine.context()}')

    @staticmethod
    def _int(value):
        return type(value) is int and value >= 0

    @staticmethod
    def handles(address):
        return address in (STATUS, H30, H38, H40)

    def owns_site(self, address):
        # Deterministic dispatch only, never a failed-guard fallback.
        return self.handles(address) or address in (HIGH, LOW) and self.machine.cpu.reg(14) in {
            p[0] for p in STAMP_ORIGINS.values()}

    def _read(self, address, size):
        if not self.machine.board.frame_clock._ram(address, size): self._fail('ordinary RAM extent')
        return self.machine.read(address, size)

    def _word(self, address):
        return int.from_bytes(self._read(address, 4), 'little')

    def _half(self, address):
        return int.from_bytes(self._read(address, 2), 'little')

    def _code(self, *, kind=None):
        kind = self.kind if kind is None else kind
        image = self.machine.firmware; data = getattr(image, 'data', None); raw = getattr(image, 'file_data', None)
        if type(image) is not FirmwareImage or type(data) is not bytes or data is not raw:
            self._fail('immutable canonical image/raw owner required')
        if self.firmware is None:
            if sha256(raw).hexdigest() != IMAGE_SHA256: self._fail('unsupported actual image bytes')
            self.firmware = (image, data)
        elif self.firmware != (image, data) or self.firmware[0] is not image or self.firmware[1] is not data:
            self._fail('image/raw backing owner changed')
        if self.machine.remapped is not True: self._fail('copied handler lifetime ended')
        for address, offset, size in CODE_SPANS+(READY_CODE_SPANS if kind=='mailbox-tx' else ()):
            if self.machine.read(address, size) != data[offset:offset+size]:
                self._fail(f'original dispatcher/helper/literal identity at {address:#x}')

    def _hardware(self, *, armed=True):
        from .frame_clock import Source1PeriodicClock
        from .interrupts import InterruptController, SOURCE_MASK
        from .queued_timer import QueuedTimerCounter
        from .deadline_timer import DeadlineTimerCounter18
        b = self.machine.board; irq = b.interrupts; clock = b.frame_clock; q = b.queued_timer
        if (getattr(b, 'source0_timer', None) is not self or b.machine is not self.machine
                or self.machine.device_transaction is not None
                or type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or type(q) is not QueuedTimerCounter or q.machine is not self.machine
                or type(b.deadline_timer) is not DeadlineTimerCounter18 or b.deadline_timer.machine is not self.machine
                or type(irq) is not InterruptController or type(irq.owners) is not dict
                or irq.owners.get(SOURCE) != OWNER or irq.owners.get(1) != 'periodic-frame-clock'
                or type(irq.configuration) is not list or len(irq.configuration) != 28
                or any(type(v) is not int or not 0 <= v <= SOURCE_MASK for v in (irq.mask, irq.causes))):
            self._fail('source0 installation or device ownership')
        try: clock.validate_state()
        except ValueError as error: self._fail(f'invalid independent frame clock: {error}')
        try: q.validate_state()
        except ValueError as error: self._fail(f'invalid queued25 program provenance: {error}')
        try: b.deadline_timer.validate_state()
        except ValueError as error: self._fail(f'invalid deadline18 program provenance: {error}')
        if armed and (clock.arm is None or self.machine.profile.virtual_periodic_clock is not True
                or type(irq.configuration[0]) is not int or irq.configuration[0] != 0xB
                or irq.initialization_control != 0 or type(irq.initialization_control) is not int
                or irq.fiq_selection != 0 or type(irq.fiq_selection) is not int
                or self._word(0x3C308) != 0x16BD5):
            self._fail('opted-in arm grid required')
        return clock, q

    def _mailbox(self):
        # Attachment/scalars only: never enter a full mailbox validator here.
        from .dsp_mailbox import DspMailbox
        peer=getattr(self.machine.board,'dsp_mailbox',None)
        if (type(peer) is not DspMailbox or peer.machine is not self.machine
                or self.machine.board.machine is not self.machine
                or any(not self._int(getattr(peer,k,None)) for k in ('ready_generation','ready_serviced'))
                or not 0<=peer.ready_serviced<=peer.ready_generation
                or any(not self._int(getattr(peer,k,None)) for k in ('rx_generation','rx_serviced'))
                or not 0<=peer.rx_serviced<=peer.rx_generation<=2):
            self._fail('foreign or invalid independent mailbox-ready owner')
        return peer

    def _kind_generation(self,kind):
        if kind not in KINDS:self._fail('unowned source0 event kind')
        return {'queued25':self.generation,'deadline18':self.counter_generation,
                'mailbox-tx':self.mailbox_generation,'mailbox-rx':self.rx_generation}[kind]

    def _kind_serviced(self,kind):
        if kind not in KINDS:self._fail('unowned source0 service kind')
        return {'queued25':self.serviced,'deadline18':self.counter_serviced,
                'mailbox-tx':self.mailbox_serviced,'mailbox-rx':self.rx_serviced}[kind]

    def _status_word(self):
        if self.kind not in KINDS:self._fail('no selected source0 status')
        return STATUS_WORDS[self.kind]

    def _selected_generation(self):
        return self._kind_generation(self.kind)

    def _due_events(self):
        b=self.machine.board
        return (('queued25',b.queued_timer.due),('deadline18',b.deadline_timer.due),
                ('mailbox-tx',self._mailbox().ready_event),('mailbox-rx',self._mailbox().rx_event))

    def _any_due(self):
        return any(event is not None for _,event in self._due_events())

    def _other_due(self):
        return any(event is not None for kind,event in self._due_events() if kind!=self.kind)

    def _event(self,event=None,generation=None,ticks=None,epoch=None,kind=None,program=None):
        b=self.machine.board
        k=self.kind if kind is None else kind
        e=self.event if event is None else event
        g=self._selected_generation() if generation is None else generation
        ticks=self.last_ticks if ticks is None else ticks
        epoch=self.last_epoch if epoch is None else epoch
        if k in ('mailbox-tx','mailbox-rx'):
            peer=self._mailbox();rx=k=='mailbox-rx'
            peer_generation=peer.rx_generation if rx else peer.ready_generation
            peer_event=peer.rx_event if rx else peer.ready_event
            keys={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
            if (type(e) is not dict or set(e)!=keys or any(not self._int(v) for v in e.values())
                    or not e['generation']==g==peer_generation>0
                    or peer_event!=e or not e['due_ticks']<=e['observed_ticks']<=ticks
                    or not 0<e['observed_epoch']<=epoch
                    or (peer._rx_event_proof(e) if rx else peer._ready_event_proof(e)) is not True):
                self._fail('selected mailbox event lacks independent retained trigger provenance')
            return
        peer=b.deadline_timer if k=='deadline18' else b.queued_timer
        a=(self.counter_program if program is None else program) if k=='deadline18' else peer.counter_event
        keys={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
        if (k not in ('queued25','deadline18') or type(e) is not dict or set(e)!=keys
                or any(not self._int(v) for v in e.values()) or not e['generation']==g>0
                or peer.due!=e or type(a) is not dict or a.get('generation')!=g
                or a.get('due_frame')!=e['due_frame'] or a.get('due_ticks')!=e['due_ticks']
                or not e['due_ticks']<=e['observed_ticks']<=ticks
                or not 0<e['observed_epoch']<=epoch
                or k=='deadline18' and a!=peer.counter_event):
            self._fail('selected timer requires its exact retained due/program generation')

    def _frame_sp(self, canonical_sp, owner=None):
        """Pure geometry for a caller-validated active or retired scalar owner."""
        h = self.handler if owner is None else owner
        if type(h) is not dict or type(canonical_sp) is not int or not HANDLER_SP-0x48 <= canonical_sp <= HANDLER_SP:
            self._fail('invalid native IRQ frame geometry owner')
        present = GEOMETRY_FIELDS.intersection(h)
        if not present:
            return canonical_sp
        if present != GEOMETRY_FIELDS:
            self._fail('partial nested IRQ frame geometry')
        sp, depth = h['handler_sp'], h['irq_depth']
        if (type(sp) is not int or type(depth) is not int or not 2 <= depth <= 255
                or sp & 3 or not IRQ_WORKSPACE_LOW <= sp-0x48
                or not sp+0x10+(depth-1)*0x34 <= DISPATCH-4):
            self._fail('nested IRQ frame exceeds native workspace')
        return sp + canonical_sp-HANDLER_SP

    def _irq_frame(self, h):
        if not GEOMETRY_FIELDS.intersection(h):
            return
        sp = self._frame_sp(HANDLER_SP, h); frame = h.get('irq_frame')
        if type(frame) is not bytes or len(frame) != 0x34:
            self._fail('nested ARM return frame shape')
        cpsr = int.from_bytes(frame[:4], 'little')
        pc = int.from_bytes(frame[0x30:0x34], 'little')
        size = 2 if cpsr & 0x20 else 4
        if (cpsr & 31 != 0x13 or pc & (size-1)
                or int.from_bytes(h['frame'][:4], 'little') != 0x2D35
                or int.from_bytes(h['frame'][4:8], 'little') != h['irq_depth']-1
                or not any(r.base <= pc and pc+size <= r.base+r.size and 'x' in r.permissions
                           for r in self.machine.memory.descriptors)
                or self._read(sp+0x10,0x34) != frame):
            self._fail('nested ARM return frame or native depth provenance changed')

    def _capture(self, clock):
        tcb = self._word(0x2D30); interrupted = self._word(DISPATCH+0xFC)
        kind, base, size = clock._stack(tcb, interrupted)
        sp = self.machine.cpu.reg(13); depth = self._read(0x2D35,1)[0]
        extra = {} if depth == 1 else dict(handler_sp=sp,irq_depth=depth)
        # Validate scalar bounds before reading a nested frame.
        self._frame_sp(HANDLER_SP, extra)
        if extra: extra['irq_frame'] = self._read(sp+0x10,0x34)
        return dict(tcb=tcb, stack_kind=kind, stack_base=base, stack_size=size,
            interrupted_sp=interrupted, interrupted_frame=self._read(interrupted, 0x34),
            frame=self._read(sp if extra else HANDLER_SP, 16), first_ticks=self.last_ticks,
            first_epoch=self.last_epoch, frame_count=clock.frames, frame_number=clock.frames % MODULUS,
            power_before=self._read(POWER_FLAG, 1)[0], flag_before=self._half(FLAG),
            power_native_before=self._read(NATIVE_POWER_FLAG, 1)[0],**extra)

    def _suspended_by_source1(self, clock, owner):
        """Prove a descendant owner without admitting any Source0 bus service."""
        child = clock.handler
        if child is None:
            return False
        clock._handler(child)
        depth = self._read(0x2D35, 1)[0]
        if (owner is not self.handler or depth <= owner.get('irq_depth', 1)
                or child.get('irq_depth', 1) <= owner.get('irq_depth', 1)
                or any(child[k] != owner[k] for k in
                    ('tcb', 'stack_kind', 'stack_base', 'stack_size',
                     'interrupted_sp', 'interrupted_frame'))
                or child['sp'] + 0x44 > self._frame_sp(HANDLER_SP, owner)):
            self._fail('source1 is not an independently owned descendant of source0')
        return True

    def _handler(self, clock, owner=None, *, deadline_write=False, event=None, kind=None,
                 suspended=False):
        h = self.handler if owner is None else owner
        event = self.event if event is None else event
        kind = self.kind if kind is None else kind
        keys = handler_fields(h)
        if type(h) is dict and GEOMETRY_FIELDS.intersection(h): keys = keys | GEOMETRY_FIELDS | {'irq_frame'}
        sp = self._frame_sp(HANDLER_SP,h)
        if (type(h) is not dict or set(h) != keys or any(not self._int(h[k]) for k in keys-{
                'stack_kind', 'interrupted_frame', 'frame','irq_frame'}) or type(h['stack_kind']) is not str
                or type(h['frame']) is not bytes or len(h['frame']) != 16
                or int.from_bytes(h['frame'][12:16], 'little') != 0x214
                or self._read(sp, 16) != h['frame'] or type(h['interrupted_frame']) is not bytes
                or len(h['interrupted_frame']) != 0x34 or int.from_bytes(h['interrupted_frame'][:4], 'little') & 31 != 0x13
                or self._word(0x2D30) != h['tcb'] or self._word(DISPATCH+0xFC) != h['interrupted_sp']
                or self._read(0x2D35, 1)[0] < h.get('irq_depth',1) or self._read(h['interrupted_sp'], 0x34) != h['interrupted_frame']
                or (h['stack_kind'], h['stack_base'], h['stack_size']) != clock._stack(h['tcb'], h['interrupted_sp'])
                or not event['observed_ticks'] <= h['first_ticks'] <= self.last_ticks
                or not event['observed_epoch'] <= h['first_epoch'] <= self.last_epoch
                or h['frame_count'] != frames_since(clock,h['first_ticks'],clock.arm['ticks'])
                or h['frame_number'] != h['frame_count'] % MODULUS or h['power_before'] > 255
                or h['flag_before'] > 0xFFFF
                or 'power_native_before' in h and h['power_native_before'] > 255): self._fail('captured source0 IRQ/task/frame ownership changed')
        self._irq_frame(h)
        b = self.machine.board
        child = suspended and clock.handler is not None and self._suspended_by_source1(clock, h)
        snapshot = queued = deadline = False
        if child:
            from .source1_geometry import same_owner
            from .deadline_timer import SP as DEADLINE_SP
            from .queued_timer import SP as QUEUED_SP
            def owned(peer, canonical_sp):
                p = peer.pending
                return (type(p) is dict and p.get('generation') == clock.generation
                        and p.get('tcb') == clock.handler['tcb']
                        and same_owner(clock, canonical_sp, p))
            # _hardware already fully validates both counter packets, including
            # their exact current native instruction/frame/register/lease.
            deadline = (b.deadline_timer.pending is not None
                        and b.deadline_timer.pending.get('origin') == 'source1'
                        and owned(b.deadline_timer, DEADLINE_SP))
            queued = b.queued_timer.pending is not None and owned(b.queued_timer, QUEUED_SP)
            if b.frame_snapshot.pending is not None:
                from .frame_snapshot import Source1FrameSnapshot, SP as SNAPSHOT_SP
                peer = b.frame_snapshot
                if type(peer) is not Source1FrameSnapshot or peer.machine is not self.machine:
                    self._fail('foreign descendant frame snapshot owner')
                try:
                    peer.validate_state()
                except ValueError as error:
                    self._fail(f'invalid descendant frame snapshot: {error}')
                snapshot = owned(peer, SNAPSHOT_SP)
        if (clock.handler is not None and not child
                or b.frame_snapshot.pending is not None and not snapshot
                or b.deadline_timer.pending is not None and not (deadline or kind=='deadline18'
                    and self.machine.cpu.reg(15)==0x17630 and type(b.deadline_timer.pending) is dict
                    and b.deadline_timer.pending.get('origin')=='source0'
                    and b.deadline_timer.pending.get('sp')==self._frame_sp(0x3C2B0,h))
                or b.queued_timer.pending is not None and not queued
                or b.free_counter_alarm.handler is not None):
            self._fail('overlapping IRQ or partial counter/snapshot lease is unsupported')

    def _context(self, pc, sp, lr=None, owner=None):
        c = self.machine.context(); cpu = self.machine.cpu
        h = self.handler if owner is None else owner
        if (c['pc'] != pc or c['state'] != 'Thumb' or c['mode'] != 0x13 or c['sp'] != self._frame_sp(sp,h)
                or lr is not None and c['lr'] != lr or cpu.reg(8) != DISPATCH
                or self._read(0x2D35, 1)[0] != h.get('irq_depth',1)
                or type(self.machine.board.interrupts.depth) is not int or self.machine.board.interrupts.depth != 0):
            self._fail('exact native Thumb/SVC source0 context changed')

    def _body(self):
        # Application/deferred-work bytes are ordinary firmware state. They
        # do not authorize the timer inputs or any separate DSP bus service.
        sp = self._frame_sp(BODY_SP)
        if (self._word(sp+4) not in ((0,1) if self.kind == 'deadline18' else (0,)) or self._word(sp+0xC) != 0x06004000
                or self._word(sp+0x10) != SHADOW or self._word(sp+0x1C) != 0x16BEF
                or self._half(SHADOW) != self._status_word()):
            self._fail('native timer body frame or selected status changed')

    def _power_required(self):
        h = self.handler
        if 'power_native_before' in h:
            # Original LSLS24/LSRS28 tests the HIGH nibble, then LSRS4
            # stores it. Zero and one bypass the optional timestamp call.
            return bool(h['power_native_before'] >> 4 >= 2 and h['flag_before'] != 1)
        p = h['power_before']
        return bool(p & 15 and p >> 4 != 1 and h['flag_before'] != 1)

    def _words(self):
        f = self.handler['frame_number']
        return f//1326, (f%13)|(((f//13)&1)<<4)|(((f//13)&7)<<8), f%51

    def _stamp_frame(self, origin):
        lr, sp = STAMP_ORIGINS[origin]
        sp = self._frame_sp(sp)
        if origin == 'power':
            native = 'power_native_before' in self.handler
            address = NATIVE_POWER_FLAG if native else POWER_FLAG
            before = self.handler['power_native_before'] if native else self.handler['power_before']
            if (not self._power_required() or self.inputs['first30'] or self.inputs['power_done']
                    or self._word(sp+4) != 0x03B4276B or self._word(sp+0xC) != 0x16BE3
                    or self._read(address, 1)[0] != before >> 4
                    or self._half(FLAG) == 1): self._fail('conditional native pre-body timestamp origin changed')
            return self._read(sp, 16)
        self._body()
        if (not self.inputs['first30'] or self.inputs['body_done'] or self.inputs['header']
                or self._word(sp) != 0 or self._word(sp+4) != 0x16C51 or self._half(FLAG) == 2):
            self._fail('native body timestamp origin changed')
        return self._read(sp, 8)

    def _stamp(self):
        p = self.inputs['stamp']
        if (type(p) is not dict or set(p) != {'origin', 'frame', 'flag', 'high'}
                or type(p['origin']) is not str or p['origin'] not in STAMP_ORIGINS
                or type(p['frame']) is not bytes or p['frame'] != self._stamp_frame(p['origin'])
                or type(p['flag']) is not int or p['flag'] != self._half(FLAG)
                or type(p['high']) is not int or p['high'] != self.handler['frame_number'] >> 16):
            self._fail('latched source0 timestamp changed')
        lr, sp = STAMP_ORIGINS[p['origin']]; self._context(LOW_PC, sp, lr)
        if self.machine.cpu.reg(0) != BASE or self.machine.cpu.reg(1) != p['high']:
            self._fail('native high word was not retained in r1')

    def owns_timestamp_low(self):
        try:
            self._structure(); self._code(); clock, _ = self._hardware(); self._event(); self._handler(clock); self._stamp()
            return True
        except (Trap, ValueError, KeyError, TypeError): return False

    def _header_frame(self):
        sp = self._frame_sp(HEADER_SP); output = self._frame_sp(HEADER_OUTPUT)
        self._body(); d = self._word(0x03166E78)
        if (self._word(0x03166E6C), self._word(0x03166E70)) != (0x03166E88, 0x03167AC6):
            self._fail('native header ring bounds changed')
        if (d & 1 or not 0x03166E88 <= d < d+14 <= 0x03167AC6
                or self._word(sp) != d or self._word(sp+4) != 0x155D1
                or tuple(self._word(output+o) for o in (0xC, 0x10, 0x14, 0x18, 0x1C)) != (0,0,0,0,0x16C6B)
                or self._word(CACHE) != self.handler['frame_number']): self._fail('native header output/caller/cache/ring owner changed')
        # Only initialized PUSH words; exclude output and dead +10/+11 bytes.
        return self._read(sp, 8)+self._read(output+0xC, 0x14)

    def _tail_context(self,pc,sp):
        if self.machine.cpu.reg(14)==0x16DC9:
            self._context(pc,sp,0x16DC9);return
        from .dsp_mailbox import DspMailbox
        mailbox=getattr(self.machine.board,'dsp_mailbox',None)
        if type(mailbox) is not DspMailbox or mailbox.machine is not self.machine:
            self._fail('native mailbox tail/deferred owner changed')
        proof=(mailbox.owns_source0_tail(pc,self._frame_sp(sp),poll_cycle=True)
            if pc in (POLL+2,POLL+4) else mailbox.owns_source0_tail(pc,self._frame_sp(sp)))
        if proof is not True:self._fail('native mailbox tail/deferred owner changed')

    def _poll(self,pc=POLL):
        self._tail_context(pc, HANDLER_SP)
        if (self.machine.cpu.reg(4), self.machine.cpu.reg(5)) != (0x06004000, SHADOW): self._fail('native poll bases')
        if (not self.inputs['last30'] or self.inputs['stamp'] is not None or self._read(BUSY, 1) != b'\0'
                or self._half(SHADOW) != self._status_word()): self._fail('poll precedes original timer body completion')

    def poll_yield_boundary(self,address,width):
        """Yield only complete original timer-status busy-loop cycles.

        The previous real LDRH must already own the unchanged scalar receipt.
        No status read, return, ACK or completed instruction is manufactured.
        TX-ready tails retain their typed demand, packet and native-body proof.
        RX-ready and nested geometries retain their original native allowance.
        """
        m=self.machine;run=getattr(m,'_frame_poll_run',None)
        if (run is None or type(address) is not int or address not in POLL_LOOP
                or type(width) is not int or width!=2 or self.phase!='ack-pending'
                or self.kind not in ('queued25','deadline18','mailbox-tx')
                or type(self.handler) is not dict or GEOMETRY_FIELDS.intersection(self.handler)):return False
        if (type(run) is not tuple or len(run)!=2
                or any(type(v) is not int or v<0 for v in run) or run[0]<=0
                or type(m.instruction_entries) is not int
                or not run[1]<=m.instruction_entries<=run[1]+run[0]):
            self._fail('invalid run-local native budget witness')
        remaining=run[0]-(m.instruction_entries-run[1])
        if remaining<3 or remaining%3:return False
        cpu=m.cpu;irq=m.board.interrupts;phase=(address-POLL)//2;status=self._status_word()
        if (m.pending is not None or m.device_transaction is not None or m.halted is not None
                or self.handler is None or cpu.reg(15)!=address
                or cpu.reg(0)!=(status if phase==1 else status<<16)
                or cpu.cpsr&0xE0000000 or cpu.cpsr&0x3F!=0x33
                or cpu.reg(13)!=self._frame_sp(HANDLER_SP)
                or cpu.reg(4)!=0x06004000 or cpu.reg(5)!=SHADOW or cpu.reg(8)!=DISPATCH
                or type(irq.depth) is not int or irq.depth!=0
                or type(irq.fiq_selection) is not int or irq.fiq_selection!=0
                or irq.pending_irq or irq.eligible_irq(cpu.cpsr)
                or m.last_instruction!=((POLL+4,POLL,POLL+2)[phase],2)):
            return False
        expected=dict(kind=self.kind,generation=self._selected_generation(),pc=POLL,
            sp=cpu.reg(13),lr=cpu.reg(14),register=0,value=status,ticks=self.last_ticks,epoch=self.last_epoch)
        if self.receipt!=expected:return False
        from .frame_clock import Source1PeriodicClock
        clock=m.board.frame_clock
        if (type(clock) is not Source1PeriodicClock or clock.machine is not m
                or not clock._poll_peers_quiescent()):return False
        self._structure();self._code();clock,_=self._hardware();self._event();self._handler(clock);self._poll(address)
        return True

    def _ack_proof(self,generation,event):
        self._structure(); self._code(); clock,_=self._hardware(); self._event(); self._handler(clock); self._poll()
        if (self.kind!='queued25' or type(generation) is not int or generation!=self.generation
                or event!=self.event or self.phase!='ack-ready'):
            self._fail('final native poll does not own queued25 acknowledgement')

    def _deadline_reprogram_proof(self):
        # Pure recursion boundary: the counter validates its own live write
        # packet. Do not call deadline.validate_state from this peer proof.
        self._structure(); self._code(); board=self.machine.board;clock=board.frame_clock
        pc=self.machine.cpu.reg(15);lease=self.machine.device_transaction
        writes={0x17612:0x0600604C,0x1762E:0x06006014,0x17630:0x06006018}
        if lease is not None:
            address=writes.get(pc)
            if (address is None or type(lease) is not tuple or len(lease)!=3
                    or lease[0] is not board or type(lease[1]) is not int or type(lease[2]) is not int
                    or (lease[1],lease[2])!=(address,address+2)):
                self._fail('collector accepts only its exact current Board write lease')
        # DeadlineTimerCounter18 validates its complete current hardware/lease
        # before entering this peer. Recheck pure clock ownership, timeline,
        # code/setup and retained frames without a no-lease validator here.
        from .frame_clock import Source1PeriodicClock
        if (type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or board.machine is not self.machine or board.source0_timer is not self):
            self._fail('collector peer has a foreign Board/clock owner')
        clock._structure();clock._clock();clock._code();clock._setup()
        self._event(); self._handler(clock,deadline_write=True); self._body()
        if (self.kind!='deadline18' or self.phase not in ('ack-pending','ack-ready')
                or self.machine.cpu.reg(15) not in (0x17604,0x17612,0x1762E,0x17630)
                or self.machine.cpu.reg(13)!=self._frame_sp(0x3C2B0) or self.machine.cpu.reg(14) not in (0x16D0B,0x1761F)
                or not self.inputs['header']==3 or self.inputs['last30']
                or self.inputs['stamp'] is not None or self._word(self._frame_sp(BODY_SP)+4)!=1):
            self._fail('deadline reprogram requires original owned17540 collector')
        self._context(self.machine.cpu.reg(15),0x3C2B0,self.machine.cpu.reg(14))
        # Prove retirement before a callback can re-arm this software node.
        self._deadline_collected()
        return deepcopy(self.counter_program)

    def _deadline_collected(self):
        p=self.counter_program
        if (type(p) is not dict or type(p.get('index')) is not int
                or not 0<=p['index']<44 or p.get('node')!=0x03167C60+12*p['index']):
            self._fail('only ordinary native deadline-list slots are supported')
        node=self._read(p['node'],3); control=self._read(0x03167EA0,2)
        if (node[0]!=0 or node[1]!=0xFF or node[2]!=1
                or self._word(p['node']+4)!=0 or self._word(p['node']+8)!=0
                or control[0]==p['index'] or control[1]>44
                or (control[0]==0xFF)!=(control[1]==0)):
            self._fail('native17540 must retire the selected expired node before collector commit')

    def _deadline_collection_receipt(self):
        # The native callback engine may immediately re-arm the same software
        # node. Its old expiration is witnessed by the real counter pair that
        # the guarded17540 collector committed before those callbacks ran.
        from .deadline_timer import DeadlineTimerCounter18
        peer=self.machine.board.deadline_timer;h=self.handler;p=self.counter_program
        if type(peer) is not DeadlineTimerCounter18 or peer.machine is not self.machine:
            self._fail('foreign deadline collector receipt owner')
        peer._structure()
        for record in reversed(peer.history):
            if (record['sequence']>p['generation'] and record['sp']==self._frame_sp(0x3C2B0,h)
                    and all(record.get(k)==h.get(k) for k in GEOMETRY_FIELDS)
                    and record['gate']==0 and record['tcb']==h['tcb']
                    and p['source1_generation']<=record['generation']
                    and h['first_ticks']<=record['first_ticks']<=record['retired_ticks']<=self.last_ticks
                    and h['first_epoch']<=record['first_epoch']<=record['retired_epoch']<=self.last_epoch):
                return
        self._fail('final deadline ACK lacks the native collector counter receipt')

    def _ack_deadline_proof(self,generation,event):
        self._structure(); self._code(); clock,_=self._hardware(); self._event(); self._handler(clock); self._poll()
        if (self.kind!='deadline18' or type(generation) is not int
                or generation!=self.counter_generation or event!=self.event or self.phase!='ack-ready'):
            self._fail('final native poll does not own deadline18 acknowledgement')
        self._deadline_collection_receipt()

    def _ack_mailbox_proof(self,generation,event):
        # Mailbox acknowledgement re-enters only this pure Source0 proof.
        # Its published proof is scalar-only and never calls Source0 again.
        self._structure(); self._code(); clock,_=self._hardware(); self._event(); self._handler(clock); self._poll()
        if (self.kind!='mailbox-tx' or type(generation) is not int
                or generation!=self.mailbox_generation or event!=self.event or self.phase!='ack-ready'
                or self._mailbox()._ready_published_proof(generation) is not True):
            self._fail('final native poll does not own the mailbox-ready drain acknowledgement')
        return True

    def _rx_control_ack_proof(self,generation,event):
        # Pure lease-safe boundary: the transport proved its Board write lease
        # and hardware. An ACK may discard unread words; application-copy
        # progress and the caller of the ACK are not register permissions.
        self._structure();self._code();clock=self.machine.board.frame_clock
        self._event();self._handler(clock)
        if (self.kind!='mailbox-rx' or type(generation) is not int or generation!=self.rx_generation
                or event!=self.event or self.phase not in ('ack-pending','ack-ready')):
            self._fail('RX CONTROL ACK lacks its selected active receive generation')
        return self._other_due()

    def _set_rx_cause_after_ack(self,other_due):
        # All fallible proof is before DspMailbox's ACK effects. RX readiness
        # is this actual peripheral ACK, not the timers' artificial epoch wait.
        self.phase='ack-ready';self.ack=None
        self.machine.board.interrupts.set_source(SOURCE,other_due,owner=OWNER)

    def _ack_rx_proof(self,generation,event):
        self._structure();self._code();clock,_=self._hardware()
        self._event();self._handler(clock);self._poll()
        if (self.kind!='mailbox-rx' or type(generation) is not int or generation!=self.rx_generation
                or event!=self.event or self.phase!='ack-ready'
                or self._mailbox()._rx_copied_proof(generation) is not True):
            self._fail('final native poll precedes the owned RX CONTROL ACK/body')
        return True

    def _accepted(self, value, register):
        c = self.machine.context()
        self.receipt = dict(kind=self.kind, generation=self._selected_generation(), pc=c['pc'], sp=c['sp'], lr=c['lr'],
            register=register, value=value, ticks=self.last_ticks, epoch=self.last_epoch)
        return value

    def _contender_plan(self, clock, ticks, epoch):
        """Pure selection of already due peripheral events, with no publication."""
        candidates=[]
        for kind,source_event in self._due_events():
            if source_event is None:continue
            program=deepcopy(self.machine.board.deadline_timer.counter_event) if kind=='deadline18' else None
            generation=source_event.get('generation') if type(source_event) is dict else None
            self._event(source_event,generation,ticks,epoch,kind,program)
            if generation<=self._kind_generation(kind):
                self._fail('already consumed selected timer generation')
            candidates.append((kind,deepcopy(source_event),program,generation))
        if not candidates:self._fail('no retained due source0 contender')
        return min(candidates,key=lambda row:(row[1]['due_ticks'],ARBITRATION_ORDER.index(row[0])))

    def _commit_contender(self, plan):
        """Publish only the already validated choice; no cause, clock or ACK."""
        kind,event,program,generation=plan
        self.event=event;self.kind=kind;self.counter_program=program
        if kind=='deadline18':self.counter_generation=generation
        elif kind=='queued25':self.generation=generation
        elif kind=='mailbox-tx':self.mailbox_generation=generation
        else:self.rx_generation=generation
        self.phase='due'

    def _handoff_plan(self, clock):
        """A real final ACK can expose another held cause in the same CPU slice."""
        r=self.receipt
        if (self.phase!='idle' or self.kind is not None
                or not self.machine.board.interrupts.causes&1
                or (self.last_ticks,self.last_epoch)!=(clock.last_ticks,clock.last_epoch)
                or type(r) is not dict or r.get('kind') not in KINDS
                or (r.get('pc'),r.get('register'),r.get('value'))!=(POLL,0,0x8000)
                or (r.get('ticks'),r.get('epoch'))!=(self.last_ticks,self.last_epoch)):
            self._fail('same-epoch source0 handoff lacks its completed ACK and held cause')
        acknowledged={'queued25':self.queued_acknowledged_generation,
            'deadline18':self.counter_acknowledged_generation,
            'mailbox-tx':self.mailbox_acknowledged_generation,'mailbox-rx':self.rx_acknowledged_generation}
        retired=next((row for row in reversed(self.history)
            if type(row) is dict and row.get('kind')==r['kind'] and row.get('generation')==r.get('generation')),None)
        if (r.get('generation')!=acknowledged[r['kind']] or retired is None or retired is not self.history[-1]
                or (retired.get('retired_ticks'),retired.get('retired_epoch'))!=(r['ticks'],r['epoch'])
                or retired.get('status_final')!=0x8000):
            self._fail('same-epoch source0 handoff lacks its retained native retirement')
        return self._contender_plan(clock,self.last_ticks,self.last_epoch)

    def observe_epoch(self):
        self._structure(); b=self.machine.board
        clock,q=self._hardware(armed=self.phase!='idle' or self._any_due())
        if (clock.last_ticks,clock.last_epoch)==(self.last_ticks,self.last_epoch): return
        if (clock.last_ticks<=self.last_ticks or clock.last_epoch<=self.last_epoch
                or self.phase!='idle' and clock.last_epoch!=self.last_epoch+1):
            self._fail('positive active epochs must be consumed once')
        trace_event=None
        if self.phase=='idle' and self._any_due():
            plan=self._contender_plan(clock,clock.last_ticks,clock.last_epoch)
            self._commit_contender(plan);b.interrupts.set_source(SOURCE,True,owner=OWNER)
            trace_event='owned_'+plan[0]+'_generation_due'
        elif self.phase!='idle':
            self._event()
            if self.handler is not None: self._handler(clock, suspended=True)
            if self.phase=='ack-pending':
                self.phase='ack-ready';self.ack=None
                trace_event='positive_epoch_acknowledgement_ready'
            # An unrelated newly due peer remains pending under the source0
            # mask and is delivered in a later IRQ. Never acknowledge it here.
            if self.phase=='ack-ready':
                rx_pending=self.kind=='mailbox-rx' and self._mailbox().rx_phase!='acknowledged'
                b.interrupts.set_source(SOURCE,rx_pending or self._other_due(),owner=OWNER)
        self.last_ticks,self.last_epoch=clock.last_ticks,clock.last_epoch
        if trace_event is not None:self._trace(trace_event)

    def read(self, address, width):
        if type(address) is not int or type(width) is not int or width != 2: self._fail('only original halfword inputs')
        self._structure(); self._code(); clock, q = self._hardware()
        cpu = self.machine.cpu; pc = cpu.reg(15)
        late=(address==STATUS and pc==FIRST and self.phase=='idle')
        plan=self._handoff_plan(clock) if late else None
        if not late:self._event()
        if address == STATUS and pc == FIRST:
            kind,event=(plan[0],plan[1]) if late else (self.kind,self.event)
            if late and kind=='mailbox-tx':self._code(kind=kind)
            if (not late and self.phase!='due' or self.handler is not None or clock.handler is not None):
                self._fail('firststatus needs one idle owned selected generation')
            owner = self._capture(clock)
            self._handler(clock, owner, event=event, kind=kind); self._context(FIRST, HANDLER_SP, 0x214, owner)
            if cpu.reg(4) != 0x06004000: self._fail('firststatus base')
            if kind=='mailbox-tx' and self._mailbox()._ready_first_proof() is not True:
                self._fail('first mailbox status lacks its retained transport demand')
            if kind=='mailbox-rx' and self._mailbox()._rx_first_proof() is not True:
                self._fail('first RX status lacks an outstanding native A8 request')
            if late:
                if self._handoff_plan(clock)!=plan:self._fail('retained contender changed during native FIRST proof')
                self._commit_contender(plan)
            self.handler = owner
            self.inputs = dict(power_done=False, first30=False, body_done=False, header=0, header_frame=None, last30=False, stamp=None)
            self.ack = dict(ticks=self.last_ticks, epoch=self.last_epoch); self.phase = 'ack-pending'
            self._trace('native_first_status_accepted', returned=self._status_word())
            return self._accepted(self._status_word(), 0)
        self._handler(clock)
        if address == STATUS:
            self._poll()
            if self.phase == 'ack-pending': return self._accepted(self._status_word(), 0)
            kind=self.kind; generation=self._selected_generation()
            if kind == 'deadline18': self._ack_deadline_proof(generation,self.event)
            elif kind == 'queued25': self._ack_proof(generation,self.event)
            elif kind=='mailbox-tx':self._ack_mailbox_proof(generation,self.event)
            else:self._ack_rx_proof(generation,self.event)
            record = dict(kind=kind,generation=generation,deadline_generation=generation if kind=='deadline18' else 0,
                tcb=self.handler['tcb'], frame_count=self.handler['frame_count'],
                frame_number=self.handler['frame_number'], first_ticks=self.handler['first_ticks'], first_epoch=self.handler['first_epoch'],
                retired_ticks=self.last_ticks, retired_epoch=self.last_epoch,status_first=self._status_word(),status_final=0x8000)
            if GEOMETRY_FIELDS.issubset(self.handler):
                record.update({k:self.handler[k] for k in GEOMETRY_FIELDS})
            if kind == 'deadline18':
                self.machine.board.deadline_timer.acknowledge_due(generation)
                self.counter_serviced += 1
                self.counter_acknowledged_generation = generation
            elif kind == 'queued25':
                q.acknowledge_due(generation)
                self.serviced += 1
                self.queued_acknowledged_generation = generation
            elif kind=='mailbox-tx':
                self._mailbox().acknowledge_ready(generation)
                self.mailbox_serviced+=1
                self.mailbox_acknowledged_generation=generation
            else:
                self._mailbox().acknowledge_rx(generation)
                self.rx_serviced+=1
                self.rx_acknowledged_generation=generation
            # Save the receipt BEFORE retiring the selected kind. It retains
            # scalars only; the old collector/task frame is no longer owned.
            result=self._accepted(0x8000,0)
            self.history.append(record)
            self.phase='idle'; self.kind=self.counter_program=None
            self.event=self.handler=self.inputs=self.ack=None
            self.machine.board.interrupts.set_source(SOURCE,self._any_due(),owner=OWNER)
            self._trace('native_final_poll_retired',returned=0x8000,kind=kind)
            return result
        if address in (HIGH, LOW):
            if address == LOW:
                self._stamp(); origin = self.inputs['stamp']['origin']
                self.inputs[origin+'_done'] = True; self.inputs['stamp'] = None
                self._trace('native_timestamp_pair_retired', origin=origin)
                return self._accepted(self.handler['frame_number'] & 0xFFFF, 0)
            if self.inputs['stamp'] is not None: self._fail('repeated timestamp high')
            origin = next((k for k,(lr,sp) in STAMP_ORIGINS.items() if (cpu.reg(14),cpu.reg(13)) == (lr,self._frame_sp(sp))), None)
            if origin is None: self._fail('unknown source0 timestamp origin')
            self._context(HIGH_PC, STAMP_ORIGINS[origin][1], STAMP_ORIGINS[origin][0])
            if cpu.reg(0) != BASE: self._fail('timestamp base')
            frame = self._stamp_frame(origin); high = self.handler['frame_number'] >> 16
            self.inputs['stamp'] = dict(origin=origin, frame=frame, flag=self._half(FLAG), high=high)
            return self._accepted(high, 1)
        h30,h38,h40 = self._words()
        if address == H30 and pc == 0x16C48:
            self._context(pc, BODY_SP, 0x16BEF); self._body()
            if (self.inputs['first30'] or self._power_required() and not self.inputs['power_done']
                    or tuple(cpu.reg(i) for i in (0,1,4,5,6,7)) != (0x06006020,BUSY,0,0,0,0)):
                self._fail('first native body timing read order/registers')
            self.inputs['first30'] = True; return self._accepted(h30, 0)
        if pc in (0x03B7248C,0x03B7248E,0x03B72494):
            index = (0x03B7248C,0x03B7248E,0x03B72494).index(pc)
            self._context(pc, HEADER_SP, 0x155D1)
            if (address != (H30,H38,H40)[index] or self.inputs['header'] != index or self.inputs['stamp'] is not None
                    or not self.inputs['first30'] or not self.inputs['body_done'] and self._half(FLAG) != 2
                    or cpu.reg(0) != self._frame_sp(HEADER_OUTPUT)): self._fail('header read sequence/cache/nativeoutput')
            frame = self._header_frame()
            if index == 0:
                if cpu.reg(1) != 0x06006020 or cpu.reg(4) != self._word(0x03166E78): self._fail('header first source registers')
                self.inputs['header_frame'] = frame
                self.inputs['body_done'] = True  # Includes the native flag2 cached skip.
            elif self.inputs['header_frame'] != frame: self._fail('header frame changed between fields')
            if index == 1 and (cpu.reg(1),cpu.reg(3)) != (0x06006020,h30): self._fail('header second source registers')
            if index == 2 and (cpu.reg(1),cpu.reg(2),cpu.reg(3)) != (h38,H40,h30): self._fail('header third source registers')
            self.inputs['header'] += 1
            if index == 2:
                self.inputs['header_frame'] = None
                self._trace('native_header_input_fields_retired')
            return self._accepted((h30,h38,h40)[index], (3,1,2)[index])
        if address == H30 and pc == 0x16DE2:
            self._tail_context(pc, BODY_SP); self._body()
            if (self.inputs['header'] != 3 or self.inputs['last30'] or cpu.reg(0) != 0x06006020
                    or self._half(SAVED30) != h30): self._fail('final timing read/nativefirstsample')
            self.inputs['last30'] = True; return self._accepted(h30, 0)
        self._fail('unproved source0 input context')

    def write(self, address, width, value):
        self._fail('source0 inputs have no verified write protocol')

    def _structure(self):
        if (set(vars(self)) != {'machine','firmware','last_ticks','last_epoch','generation','serviced','queued_acknowledged_generation','phase','event','handler','inputs','ack','history','receipt','kind','counter_program','counter_generation','counter_serviced','counter_acknowledged_generation','mailbox_generation','mailbox_serviced','mailbox_acknowledged_generation','rx_generation','rx_serviced','rx_acknowledged_generation'}
                or any(not self._int(getattr(self,k)) for k in ('last_ticks','last_epoch','generation','serviced','queued_acknowledged_generation','counter_generation','counter_serviced','counter_acknowledged_generation','mailbox_generation','mailbox_serviced','mailbox_acknowledged_generation','rx_generation','rx_serviced','rx_acknowledged_generation'))
                or not self.serviced<=self.queued_acknowledged_generation<=self.generation
                or (self.queued_acknowledged_generation==0)!=(self.serviced==0)
                or (self.queued_acknowledged_generation<self.generation)!=(self.kind=='queued25')
                or self.counter_serviced>self.counter_generation
                or self.counter_acknowledged_generation>self.counter_generation
                or (self.counter_acknowledged_generation==0)!=(self.counter_serviced==0)
                or not 0<=self.mailbox_serviced<=self.mailbox_generation
                or self.mailbox_acknowledged_generation>self.mailbox_generation
                or (self.mailbox_acknowledged_generation==0)!=(self.mailbox_serviced==0)
                or not 0<=self.rx_serviced<=self.rx_generation<=2
                or self.rx_acknowledged_generation>self.rx_generation
                or (self.rx_acknowledged_generation==0)!=(self.rx_serviced==0)
                or self.kind not in (None,*KINDS)
                or (self.kind is None)!=(self.phase=='idle')
                or (self.counter_program is not None)!=(self.kind=='deadline18')
                or self.phase!='idle' and self._kind_serviced(self.kind)>=self._selected_generation()
                or self.last_epoch > self.last_ticks or (self.last_epoch == 0) != (self.last_ticks == 0)
                or type(self.phase) is not str or self.phase not in ('idle','due','ack-pending','ack-ready')
                or type(self.history) is not deque or self.history.maxlen != 32 or len(self.history) != min(self.serviced+self.counter_serviced+self.mailbox_serviced+self.rx_serviced,32)
                or (self.event is None) != (self.phase == 'idle')
                or (self.handler is not None) != (self.phase in ('ack-pending','ack-ready'))
                or (self.inputs is not None) != (self.handler is not None)
                or (self.ack is not None) != (self.phase == 'ack-pending')): self._fail('invalid source0 typed phase structure')
        # TX-ready services and the two known RX generations are sequential. Their
        # completed count is the stable last ACK; selected generation2 may be
        # active while generation1 remains the last completed transaction.
        mailbox=self._mailbox()
        if (self.mailbox_generation>mailbox.ready_generation or self.mailbox_serviced!=mailbox.ready_serviced
                or self.mailbox_acknowledged_generation!=self.mailbox_serviced):
            self._fail('independent mailbox service/ACK scalars disagree')
        if (self.rx_generation>mailbox.rx_generation or self.rx_serviced!=mailbox.rx_serviced
                or self.rx_acknowledged_generation!=self.rx_serviced):
            self._fail('independent RX service/ACK scalars disagree')
        if self.handler is not None and type(self.handler) is not dict: self._fail('invalid handler packet type')
        if self.inputs is not None:
            p = self.inputs
            if (type(p) is not dict or set(p) != {'power_done','first30','body_done','header','header_frame','last30','stamp'}
                    or any(type(p[k]) is not bool for k in ('power_done','first30','body_done','last30'))
                    or type(p['header']) is not int or not 0 <= p['header'] <= 3
                    or (p['header_frame'] is not None) != (p['header'] in (1,2))
                    or p['header_frame'] is not None and (type(p['header_frame']) is not bytes or len(p['header_frame']) != 28)
                    or p['header'] and (not p['first30'] or not p['body_done'])
                    or p['body_done'] and not p['first30']
                    or p['last30'] and p['header'] != 3): self._fail('invalid native input progress packet')
        cause = bool(self.machine.board.interrupts.causes & 1)
        selected_pending=(self.phase in ('due','ack-pending') if self.kind!='mailbox-rx'
                          else self.phase!='idle' and mailbox.rx_phase!='acknowledged')
        if (selected_pending and not cause
                or not selected_pending and cause and not (self._other_due() if self.kind else self._any_due())):
            self._fail('owned cause0 differs from selected status or retained peer cause')
        if self.ack is not None and (type(self.ack) is not dict or set(self.ack) != {'ticks','epoch'}
                or any(not self._int(v) for v in self.ack.values())
                or self.handler is None or self.ack['ticks'] != self.handler.get('first_ticks')
                or self.ack['epoch'] != self.handler.get('first_epoch')
                or self.ack['ticks'] != self.last_ticks or self.ack['epoch'] != self.last_epoch):
            self._fail('invalid delayed ACK packet')
        if self.phase == 'ack-ready' and (not self._int(self.handler.get('first_ticks'))
                or not self._int(self.handler.get('first_epoch'))
                or (self.handler['first_ticks']>self.last_ticks if self.kind=='mailbox-rx' and mailbox.rx_phase=='acknowledged' else self.handler['first_ticks']>=self.last_ticks)
                or (self.handler['first_epoch']>self.last_epoch if self.kind=='mailbox-rx' and mailbox.rx_phase=='acknowledged' else self.handler['first_epoch']>=self.last_epoch)): self._fail('ACK-ready lacks an elapsed epoch or native RX acknowledgement')
        if self.receipt is not None:
            r = self.receipt
            sites = {FIRST:0,POLL:0,HIGH_PC:1,LOW_PC:0,0x16C48:0,0x16DE2:0,
                     0x03B7248C:3,0x03B7248E:1,0x03B72494:2}
            if (type(r) is not dict or set(r) != {'kind','generation','pc','sp','lr','register','value','ticks','epoch'}
                    or r.get('kind') not in KINDS
                    or any(not self._int(v) for k,v in r.items() if k!='kind')
                    or not 0<r['generation']<=self._kind_generation(r['kind'])
                    or r['pc'] not in sites or r['register'] != sites[r['pc']] or r['value'] > 0xFFFF or r['lr'] > 0xFFFFFFFF
                    or not 0 < r['epoch'] <= self.last_epoch or not r['epoch'] <= r['ticks'] <= self.last_ticks):
                self._fail('invalid typed last-read receipt')
            fixed = {FIRST:(HANDLER_SP,0x214),POLL:(HANDLER_SP,0x16DC9),
                0x16C48:(BODY_SP,0x16BEF),0x16DE2:(BODY_SP,0x16DC9),
                0x03B7248C:(HEADER_SP,0x155D1),0x03B7248E:(HEADER_SP,0x155D1),0x03B72494:(HEADER_SP,0x155D1)}
            frame_owner = self.handler if (self.handler is not None and r['kind']==self.kind and r['generation']==self._selected_generation()) else next(
                (row for row in reversed(self.history) if type(row) is dict and row.get('kind')==r['kind'] and row.get('generation')==r['generation']),None)
            if frame_owner is None:self._fail('read receipt lacks its retained IRQ geometry owner')
            expected = fixed.get(r['pc'])
            if r['pc'] in (POLL,0x16DE2):
                # Native callbacks leave an opaque LR; neither input uses it.
                expected=(HANDLER_SP if r['pc']==POLL else BODY_SP,r['lr'])
            if expected is not None: expected=(self._frame_sp(expected[0],frame_owner),expected[1])
            if (expected is not None and (r['sp'],r['lr']) != expected
                    or expected is None and (r['lr'],r['sp']) not in ((lr,self._frame_sp(sp,frame_owner)) for lr,sp in STAMP_ORIGINS.values())):
                self._fail('read receipt has a foreign native frame/caller')
        from .irq_history import source0_accepts
        scanned = source0_accepts(self)
        prior = None; by_kind={r['kind']:r['generation'] for r in self.history} if scanned else {}
        keys = HISTORY_FIELDS
        for r in (() if scanned else self.history):
            clock = self.machine.board.frame_clock; arm = clock.arm
            expected_keys = keys | GEOMETRY_FIELDS if type(r) is dict and GEOMETRY_FIELDS.intersection(r) else keys
            if (type(r) is not dict or set(r)!=expected_keys or r.get('kind') not in KINDS
                    or any(not self._int(v) for k,v in r.items() if k!='kind')
                    or not 0<r['generation']<=self._kind_generation(r['kind'])
                    or r['deadline_generation']!=(r['generation'] if r['kind']=='deadline18' else 0) or not 0x1A3C <= r['tcb'] < 0x26BC or (r['tcb']-0x1A3C)%0x40
                    or r['frame_number'] != r['frame_count'] % MODULUS or (r['status_first'],r['status_final']) != (STATUS_WORDS[r['kind']],0x8000)
                    or not 0 < r['first_ticks'] <= r['retired_ticks'] <= self.last_ticks
                    or not 0 < r['first_epoch'] <= r['retired_epoch'] <= self.last_epoch
                    or r['kind']!='mailbox-rx' and (r['first_ticks']==r['retired_ticks'] or r['first_epoch']==r['retired_epoch'])
                    or type(arm) is not dict or type(arm.get('ticks')) is not int
                    or r['frame_count'] != frames_since(clock,r['first_ticks'],arm['ticks'])
                    or type(clock.frames) is not int
                    or r['frame_count'] > clock.frames
                    or prior is not None and (r['generation']<=by_kind.get(r['kind'],0) or r['first_ticks']<prior['retired_ticks']
                        or r['first_epoch'] < prior['retired_epoch'])):
                self._fail('invalid retired scalar service history')
            self._frame_sp(HANDLER_SP,r)
            prior=r;by_kind[r['kind']]=r['generation']
        if self.serviced+self.counter_serviced+self.mailbox_serviced+self.rx_serviced<=32:
            for kind,count in (('queued25',self.serviced),('deadline18',self.counter_serviced),('mailbox-tx',self.mailbox_serviced),('mailbox-rx',self.rx_serviced)):
                if sum(r['kind']==kind for r in self.history)!=count:self._fail('retired per-counter service accounting')
        if 'queued25' in by_kind and self.queued_acknowledged_generation!=by_kind['queued25']:
            self._fail('last retired queued25 ACK scalar disagrees with retained history')
        if 'deadline18' in by_kind and self.counter_acknowledged_generation!=by_kind['deadline18']:
            self._fail('last retired deadline ACK scalar disagrees with retained history')
        if 'mailbox-tx' in by_kind and self.mailbox_acknowledged_generation!=by_kind['mailbox-tx']:
            self._fail('last retired mailbox ACK scalar disagrees with retained history')
        if 'mailbox-rx' in by_kind and self.rx_acknowledged_generation!=by_kind['mailbox-rx']:
            self._fail('last retired RX ACK scalar disagrees with retained history')
        for kind,generation,count in (('queued25',self.generation,self.serviced),('deadline18',self.counter_generation,self.counter_serviced),('mailbox-tx',self.mailbox_generation,self.mailbox_serviced),('mailbox-rx',self.rx_generation,self.rx_serviced)):
            if self.kind!=kind and (generation>0 and count==0 or kind in by_kind and generation!=by_kind[kind]):
                self._fail('retained counter generation lacks completed scalar service')
        if self.phase!='idle' and self.kind=='deadline18':
            p=self.counter_program
            fields={'generation','loaded','absolute_fn','native_frame','decrement','kind','origin','commit_frame','commit_ticks','commit_epoch','due_frame','due_ticks','arm_ticks','arm_epoch','node','index','tcb','sp','source1_generation'}
            if type(p) is dict and p.get('origin')=='source1':
                expected_fields=fields|({'irq_depth'} if 'irq_depth' in p else set())
            else:
                expected_fields = fields | GEOMETRY_FIELDS if type(p) is dict and GEOMETRY_FIELDS.intersection(p) else fields
            if (type(p) is not dict or set(p)!=expected_fields or p.get('origin') not in ('source0','source1')
                    or any(not self._int(v) for k,v in p.items() if k!='origin')
                    or p['generation']!=self.counter_generation or not 0<=p['loaded']<=0x3FFFF
                    or p['kind'] not in (0,1) or p['decrement'] not in (0,1) or p['origin']=='source0' and p['decrement']!=1
                    or not 0<=p['absolute_fn']<MODULUS or not 0<=p['native_frame']<MODULUS
                    or (p['absolute_fn']-p['native_frame'])%MODULUS!=p['loaded']+p['decrement']
                    or p['node']!=0x03167C60+12*p['index'] or not 0<=p['index']<44
                    or p['due_frame']%MODULUS!=p['absolute_fn'] or not 0<=p['due_frame']-p['commit_frame']<=0x3FFFF
                    or p['due_ticks']!=ticks_for_frame(self.machine.board.frame_clock,p['due_frame'],p['arm_ticks'])):
                self._fail('typed immutable selected deadline program')
            if p['origin']=='source1':
                from .source1_geometry import frame_sp
                if p['sp']!=frame_sp(self.machine.board.frame_clock,0x3C2C8,p):
                    self._fail('selected deadline source1 provenance')
            elif GEOMETRY_FIELDS.intersection(p):
                if p['origin']!='source0' or p['sp']!=self._frame_sp(0x3C2B0,p):self._fail('selected deadline nested provenance')

        if self.receipt is not None and self.receipt['pc'] in (POLL,0x16DE2):
            from .dsp_mailbox import DspMailbox
            mailbox=getattr(self.machine.board,'dsp_mailbox',None);r=self.receipt
            if self.kind==r['kind'] and self._selected_generation()==r['generation'] and self.handler is not None:
                service=dict(kind=self.kind,generation=self._selected_generation(),**{k:self.handler.get(k) for k in ('tcb','frame_count','frame_number')})
            else:
                service=next((record for record in reversed(self.history)
                    if record['kind']==r['kind'] and record['generation']==r['generation']),None)
            if (type(mailbox) is not DspMailbox or mailbox.machine is not self.machine
                    or mailbox.owns_source0_tail_receipt(r,service) is not True):self._fail('mailbox tail receipt lacks scalar publication/service proof')

    def _retired_busy_poll(self,clock):
        """Prove an owned native busy cycle returned to its original LDRH.

        A real LDRH/LSLS16/BPL cycle returns to POLL with R0 shifted and the
        prior scalar busy receipt intact. That differs from a host read which
        stopped inside the LDRH callback. No new read, ACK or saved marker is
        supplied by this proof. Opaque callback LR values retain the existing
        typed mailbox tail proof in _poll; no callback address is enumerated.
        """
        m=self.machine;cpu=m.cpu;r=self.receipt
        if (self.phase not in ('ack-pending','ack-ready')
                or self.kind not in ('queued25','deadline18','mailbox-tx') or type(r) is not dict
                or type(self.handler) is not dict
                or self.kind=='mailbox-tx' and GEOMETRY_FIELDS.intersection(self.handler)
                or (r['kind'],r['generation'],r['pc'],r['register'],r['value'])
                    !=(self.kind,self._selected_generation(),POLL,0,self._status_word())
                or r['sp']!=self._frame_sp(HANDLER_SP)
                or m.pending is not None or m.device_transaction is not None or m.halted is not None
                or cpu.reg(15)!=POLL or cpu.reg(0)!=self._status_word()<<16
                or cpu.cpsr&0xE0000000 or cpu.cpsr&0x3F!=0x33
                or cpu.reg(13)!=r['sp'] or cpu.reg(14)!=r['lr']
                or type(m.last_instruction) is not tuple or m.last_instruction!=(POLL+4,2)
                or type(m.instruction_entries) is not int or m.instruction_entries<3
                or type(m.recent_instructions) is not deque or len(m.recent_instructions)<3):
            return False
        recent=list(m.recent_instructions)[-3:]
        if any(type(row) is not dict or row!=dict(address=pc,width=2,state='Thumb')
               for row,pc in zip(recent,POLL_LOOP)):
            return False
        self._code();self._event();self._handler(clock);self._poll()
        return True

    def validate_state(self):
        try:
            self._structure(); clock, _ = self._hardware(armed=self.phase != 'idle' or self.serviced+self.counter_serviced+self.mailbox_serviced+self.rx_serviced > 0)
            if (self.last_ticks > clock.last_ticks or self.last_epoch > clock.last_epoch
                    or self.phase != 'idle' and (self.last_ticks,self.last_epoch) != (clock.last_ticks,clock.last_epoch)):
                self._fail('unobserved active source0 clock epoch or queued due event')
            if self.phase == 'idle' and self._any_due():
                # A real final POLL may retire one owner while a previously
                # latched peer still holds cause0 in the same CPU quantum.
                # Validate that exact boundary without selecting or observing.
                self._handoff_plan(clock)
            c = self.machine.context()
            if self.receipt is not None and self.receipt['generation'] == self._kind_generation(self.receipt['kind']):
                r = self.receipt
                if (c['state'] == 'Thumb' and c['mode'] == 0x13 and c['pc'] == r['pc']
                        and not (r['pc']==POLL and self._retired_busy_poll(clock))):
                    self._fail('unretired host input callback cannot resume its original LDRH')
                if c['state'] == 'Thumb' and c['mode'] == 0x13 and c['pc'] == r['pc']+2 and (
                        c['sp'] != r['sp'] or c['lr'] != r['lr'] or self.machine.cpu.reg(r['register']) != r['value']):
                    self._fail('immediately-post-LDRH result or CPU context changed')
            if self.phase != 'idle': self._code(); self._event()
            if self.handler is not None:
                self._handler(clock, suspended=True)
                if c['pc'] == FIRST: self._fail('unretired host FIRST read')
                if c['pc'] == FIRST+2 and (self.machine.cpu.reg(0) != self._status_word() or c['sp'] != self._frame_sp(HANDLER_SP)): self._fail('native FIRST result')
                if self.inputs['stamp'] is not None: self._stamp()
                if self.inputs['header'] in (1,2):
                    if self._header_frame() != self.inputs['header_frame']: self._fail('pending header frame changed')
                    allowed = (0x03B7248E,) if self.inputs['header'] == 1 else (0x03B72490,0x03B72492,0x03B72494)
                    if c['pc'] not in allowed: self._fail('unretired header read cannot resume')
                    h30,h38,_ = self._words(); cpu = self.machine.cpu
                    self._context(c['pc'], HEADER_SP, 0x155D1)
                    if cpu.reg(0) != self._frame_sp(HEADER_OUTPUT) or cpu.reg(3) != h30:
                        self._fail('pending native header pointer/first result changed')
                    if self.inputs['header'] == 1 and cpu.reg(1) != 0x06006020:
                        self._fail('pending header second-read base changed')
                    if self.inputs['header'] == 2 and (cpu.reg(1) != h38
                            or c['pc'] == 0x03B72492 and cpu.reg(2) != 0x06006020
                            or c['pc'] == 0x03B72494 and cpu.reg(2) != H40):
                        self._fail('pending header third-read register progression changed')
                if (c['pc'] == LOW_PC and c['lr'] in {p[0] for p in STAMP_ORIGINS.values()}
                        and self.inputs['stamp'] is None): self._fail('unretired host source0 LOW callback')
            elif c['pc'] == POLL and c['state'] == 'Thumb' and c['mode'] == 0x13:
                self._fail('unretired host final POLL cannot be repeated')
        except Trap as error: raise ValueError('Invalid OT756 owned source0 timer IRQ state') from error

    def summary(self):
        def packet(p):
            return None if p is None else {k:(v.hex() if type(v) is bytes else deepcopy(v)) for k,v in p.items()}
        inputs = packet(self.inputs)
        if inputs is not None: inputs['stamp'] = packet(self.inputs['stamp'])
        return dict(policy=POLICY,source=SOURCE,phase=self.phase,kind=self.kind,generation=self.generation,serviced=self.serviced,
            queued_acknowledged_generation=self.queued_acknowledged_generation,
            counter_generation=self.counter_generation,counter_serviced=self.counter_serviced,counter_acknowledged_generation=self.counter_acknowledged_generation,counter_program=deepcopy(self.counter_program),
            mailbox_generation=self.mailbox_generation,mailbox_serviced=self.mailbox_serviced,
            mailbox_acknowledged_generation=self.mailbox_acknowledged_generation,
            rx_generation=self.rx_generation,rx_serviced=self.rx_serviced,rx_acknowledged_generation=self.rx_acknowledged_generation,
            last_ticks=self.last_ticks,last_epoch=self.last_epoch,event=deepcopy(self.event),handler=packet(self.handler),
            inputs=inputs,ack=deepcopy(self.ack),history=deepcopy(list(self.history)),
            receipt=deepcopy(self.receipt),
            virtual='selected status1/4/8 then positive-epoch8000; RXstatus2 then8000 only after native CONTROL ACK/body; physical phase/rate UNKNOWN',
            effects='no RAM writes, callback, message packet, scheduler action or time advance')

    def _trace(self, event, **fields):
        self.machine.trace('source0_timer', event, phase=self.phase, generation=self.generation,
            ticks=self.last_ticks, epoch=self.last_epoch, counter_generation=self.counter_generation,
            counter_acknowledged_generation=self.counter_acknowledged_generation,
            mailbox_generation=self.mailbox_generation,
            mailbox_acknowledged_generation=self.mailbox_acknowledged_generation,
            rx_generation=self.rx_generation,rx_acknowledged_generation=self.rx_acknowledged_generation, **fields)
