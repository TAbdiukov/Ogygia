"""Owned source0 timer-only IRQ and coherent virtual frame inputs.

No callback, RAM write, packet, task dispatch or physical frequency is supplied.
IRQ0 belongs to one accepted queued25 due generation. Other source0 status bits,
nested IRQs and nonquiet mailbox work remain diagnostic. Intended ot756 module.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-owned-queued25-source0-status-frame-packet-v1'
SOURCE, OWNER, STATUS = 0, 'queued-timer-expiry', 0x0600400C
FIRST, POLL, HANDLER_SP, DISPATCH = 0x16BD8, 0x16BEE, 0x3C2E8, 0x3C2FC
SHADOW, BUSY, SAVED30 = 0x03166B1C, 0x03166ADC, 0x03166AEA
BASE, HIGH, LOW, H30, H38, H40 = 0x06006000, 0x06006004, 0x06006000, 0x06006030, 0x06006038, 0x06006040
HIGH_PC, LOW_PC, MODULUS = 0x03B72062, 0x03B72064, 0x297000
FLAG, CACHE, POWER_FLAG = 0x03167EA4, 0x03167EA8, 0x03163DCE
BODY_SP, HEADER_SP, HEADER_OUTPUT = 0x3C2C8, 0x3C2A0, 0x3C2A8
STAMP_ORIGINS = {'power': (0x03B78523, 0x3C2D8), 'body': (0x03B7885F, 0x3C2C0)}
CODE_SPANS = ((0, 0xC00000, 0x4F4), (0x16BD4, 0xFD6130, 0x260),
    (0x155C0, 0xFD4B1C, 0x94), (0x11FC0, 0xFD151C, 0x20),
    (0x11E04, 0xFD1360, 0x10), (0x12030, 0xFD158C, 0x30),
    (0x03B42752, 0xB42752, 0x1A), (0x03B42814, 0xB42814, 4),
    (0x03B78514, 0xB78514, 0x20), (0x03B78850, 0xB78850, 0x1C),
    (0x03B72060, 0xB72060, 0x10), (0x03B72488, 0xB72488, 0x64),
    (0x03B72308, 0xB72308, 0x40), (0x03BB9184, 0xBB9184, 0x9C))


class Source0TimerIRQ:
    def __init__(self, machine):
        self.machine = machine; self.firmware = None
        self.last_ticks = self.last_epoch = self.generation = self.serviced = 0
        self.phase = 'idle'; self.event = self.handler = self.inputs = self.ack = None
        self.receipt = None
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

    def _code(self):
        image = self.machine.firmware; data = getattr(image, 'data', None); raw = getattr(image, 'file_data', None)
        if type(image) is not FirmwareImage or type(data) is not bytes or data is not raw:
            self._fail('immutable canonical image/raw owner required')
        if self.firmware is None:
            if sha256(raw).hexdigest() != IMAGE_SHA256: self._fail('unsupported actual image bytes')
            self.firmware = (image, data)
        elif self.firmware != (image, data) or self.firmware[0] is not image or self.firmware[1] is not data:
            self._fail('image/raw backing owner changed')
        if self.machine.remapped is not True: self._fail('copied handler lifetime ended')
        for address, offset, size in CODE_SPANS:
            if self.machine.read(address, size) != data[offset:offset+size]:
                self._fail(f'original dispatcher/helper/literal identity at {address:#x}')

    def _hardware(self, *, armed=True):
        from .frame_clock import Source1PeriodicClock
        from .interrupts import InterruptController, SOURCE_MASK
        from .queued_timer import QueuedTimerCounter
        b = self.machine.board; irq = b.interrupts; clock = b.frame_clock; q = b.queued_timer
        if (getattr(b, 'source0_timer', None) is not self or b.machine is not self.machine
                or self.machine.device_transaction is not None
                or type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or type(q) is not QueuedTimerCounter or q.machine is not self.machine
                or type(irq) is not InterruptController or type(irq.owners) is not dict
                or irq.owners.get(SOURCE) != OWNER or irq.owners.get(1) != 'periodic-frame-clock'
                or type(irq.configuration) is not list or len(irq.configuration) != 28
                or any(type(v) is not int or not 0 <= v <= SOURCE_MASK for v in (irq.mask, irq.causes))):
            self._fail('source0 installation or device ownership')
        try: clock.validate_state()
        except ValueError as error: self._fail(f'invalid independent frame clock: {error}')
        try: q.validate_state()
        except ValueError as error: self._fail(f'invalid queued25 program provenance: {error}')
        if armed and (clock.arm is None or self.machine.profile.virtual_periodic_clock is not True
                or type(irq.configuration[0]) is not int or irq.configuration[0] != 0xB
                or irq.initialization_control != 0 or type(irq.initialization_control) is not int
                or irq.fiq_selection != 0 or type(irq.fiq_selection) is not int
                or self._word(0x3C308) != 0x16BD5):
            self._fail('opted-in arm grid required')
        return clock, q

    def _event(self, event=None, generation=None, ticks=None, epoch=None):
        q = self.machine.board.queued_timer
        e = self.event if event is None else event
        g = self.generation if generation is None else generation
        ticks = self.last_ticks if ticks is None else ticks
        epoch = self.last_epoch if epoch is None else epoch
        keys = {'generation', 'due_frame', 'due_ticks', 'observed_ticks', 'observed_epoch'}
        a = getattr(q, 'active', None)
        if (type(e) is not dict or set(e) != keys or any(not self._int(v) for v in e.values())
                or not e['generation'] == g > 0 or q.due != e
                or type(a) is not dict or a.get('generation') != e['generation']
                or a.get('due_frame') != e['due_frame'] or a.get('due_ticks') != e['due_ticks']
                or not e['due_ticks'] <= e['observed_ticks'] <= ticks
                or not 0 < e['observed_epoch'] <= epoch): self._fail('one exact queued25 due generation required')

    def _capture(self, clock):
        tcb = self._word(0x2D30); interrupted = self._word(DISPATCH+0xFC)
        kind, base, size = clock._stack(tcb, interrupted)
        return dict(tcb=tcb, stack_kind=kind, stack_base=base, stack_size=size,
            interrupted_sp=interrupted, interrupted_frame=self._read(interrupted, 0x34),
            frame=self._read(HANDLER_SP, 16), first_ticks=self.last_ticks,
            first_epoch=self.last_epoch, frame_count=clock.frames, frame_number=clock.frames % MODULUS,
            power_before=self._read(POWER_FLAG, 1)[0], flag_before=self._half(FLAG))

    def _handler(self, clock, owner=None):
        h = self.handler if owner is None else owner
        keys = {'tcb', 'stack_kind', 'stack_base', 'stack_size', 'interrupted_sp', 'interrupted_frame',
                'frame', 'first_ticks', 'first_epoch', 'frame_count', 'frame_number', 'power_before', 'flag_before'}
        if (type(h) is not dict or set(h) != keys or any(not self._int(h[k]) for k in keys-{
                'stack_kind', 'interrupted_frame', 'frame'}) or type(h['stack_kind']) is not str
                or type(h['frame']) is not bytes or len(h['frame']) != 16
                or int.from_bytes(h['frame'][12:16], 'little') != 0x214
                or self._read(HANDLER_SP, 16) != h['frame'] or type(h['interrupted_frame']) is not bytes
                or len(h['interrupted_frame']) != 0x34 or int.from_bytes(h['interrupted_frame'][:4], 'little') & 31 != 0x13
                or self._word(0x2D30) != h['tcb'] or self._word(DISPATCH+0xFC) != h['interrupted_sp']
                or self._read(0x2D35, 1) != b'\1' or self._read(h['interrupted_sp'], 0x34) != h['interrupted_frame']
                or (h['stack_kind'], h['stack_base'], h['stack_size']) != clock._stack(h['tcb'], h['interrupted_sp'])
                or not self.event['observed_ticks'] <= h['first_ticks'] <= self.last_ticks
                or not self.event['observed_epoch'] <= h['first_epoch'] <= self.last_epoch
                or h['frame_count'] != (h['first_ticks']-clock.arm['ticks'])//1024
                or h['frame_number'] != h['frame_count'] % MODULUS or h['power_before'] > 255
                or h['flag_before'] > 0xFFFF): self._fail('captured source0 IRQ/task/frame ownership changed')
        b = self.machine.board
        if (clock.handler is not None or b.frame_snapshot.pending is not None
                or b.deadline_timer.pending is not None or b.queued_timer.pending is not None
                or b.free_counter_alarm.handler is not None):
            self._fail('overlapping IRQ or partial counter/snapshot lease is unsupported')

    def _context(self, pc, sp, lr=None, owner=None):
        c = self.machine.context(); cpu = self.machine.cpu
        h = self.handler if owner is None else owner
        if (c['pc'] != pc or c['state'] != 'Thumb' or c['mode'] != 0x13 or c['sp'] != sp
                or lr is not None and c['lr'] != lr or cpu.reg(8) != DISPATCH
                or cpu.reg(10) != h['stack_base']
                or type(self.machine.board.interrupts.depth) is not int or self.machine.board.interrupts.depth != 0):
            self._fail('exact native Thumb/SVC source0 context changed')

    def _body(self):
        if (self._word(BODY_SP+4) != 0 or self._word(BODY_SP+0xC) != 0x06004000
                or self._word(BODY_SP+0x10) != SHADOW or self._word(BODY_SP+0x1C) != 0x16BEF
                or self._half(SHADOW) != 8 or self._read(0x03166AEC, 1) != b'\0'
                or self._read(0x03167ACF, 1) != b'\0'): self._fail('quiet native timer-only body is not owned')

    def _power_required(self):
        h = self.handler; p = h['power_before']
        return bool(p & 15 and p >> 4 != 1 and h['flag_before'] != 1)

    def _words(self):
        f = self.handler['frame_number']
        return f//1326, (f%13)|(((f//13)&1)<<4)|(((f//13)&7)<<8), f%51

    def _stamp_frame(self, origin):
        lr, sp = STAMP_ORIGINS[origin]
        if origin == 'power':
            if (not self._power_required() or self.inputs['first30'] or self.inputs['power_done']
                    or self._word(sp+4) != 0x03B4276B or self._word(sp+0xC) != 0x16BE3
                    or self._read(POWER_FLAG, 1)[0] != self.handler['power_before'] >> 4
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
        self._body(); d = self._word(0x03166E78)
        if (self._word(0x03166E6C), self._word(0x03166E70)) != (0x03166E88, 0x03167AC6):
            self._fail('native header ring bounds changed')
        if (d & 1 or not 0x03166E88 <= d < d+14 <= 0x03167AC6
                or self._word(HEADER_SP) != d or self._word(HEADER_SP+4) != 0x155D1
                or tuple(self._word(HEADER_OUTPUT+o) for o in (0xC, 0x10, 0x14, 0x18, 0x1C)) != (0,0,0,0,0x16C6B)
                or self._word(CACHE) != self.handler['frame_number']): self._fail('native header output/caller/cache/ring owner changed')
        # Only initialized PUSH words; exclude output and dead +10/+11 bytes.
        return self._read(HEADER_SP, 8)+self._read(HEADER_OUTPUT+0xC, 0x14)

    def _poll(self):
        self._context(POLL, HANDLER_SP, 0x16DC9)
        if (self.machine.cpu.reg(4), self.machine.cpu.reg(5)) != (0x06004000, SHADOW): self._fail('native poll bases')
        if (not self.inputs['last30'] or self.inputs['stamp'] is not None or self._read(BUSY, 1) != b'\0'
                or self._half(SHADOW) != 8): self._fail('poll precedes original timer body completion')

    def _ack_proof(self, generation, event):
        self._structure(); self._code(); clock, _ = self._hardware(); self._event(); self._handler(clock); self._poll()
        if type(generation) is not int or generation != self.generation or event != self.event or self.phase != 'ack-ready':
            self._fail('final native poll does not own this queued25 acknowledgement')

    def _accepted(self, value, register):
        c = self.machine.context()
        self.receipt = dict(generation=self.generation, pc=c['pc'], sp=c['sp'], lr=c['lr'],
            register=register, value=value, ticks=self.last_ticks, epoch=self.last_epoch)
        return value

    def observe_epoch(self):
        self._structure()
        q = self.machine.board.queued_timer
        clock, q = self._hardware(armed=self.phase != 'idle' or q.due is not None)
        if (clock.last_ticks, clock.last_epoch) == (self.last_ticks, self.last_epoch): return
        if (clock.last_ticks <= self.last_ticks or clock.last_epoch <= self.last_epoch
                or self.phase != 'idle' and clock.last_epoch != self.last_epoch+1):
            self._fail('positive active epochs must be consumed once; idle may catch up without effects')
        trace_event = None
        if self.phase == 'idle' and q.due is not None:
            event = deepcopy(q.due)
            self._event(event, event.get('generation') if type(event) is dict else None, clock.last_ticks, clock.last_epoch)
            if event['generation'] <= self.generation: self._fail('already consumed queued due generation')
            self.event = event; self.generation = event['generation']; self.phase = 'due'
            self.machine.board.interrupts.set_source(SOURCE, True, owner=OWNER)
            trace_event = 'owned_queued_generation_due'
        elif self.phase != 'idle':
            self._event()
            if self.handler is not None: self._handler(clock)
            if self.phase == 'ack-pending':
                self.machine.board.interrupts.set_source(SOURCE, False, owner=OWNER)
                self.phase = 'ack-ready'; self.ack = None
                trace_event = 'positive_epoch_acknowledgement_ready'
        self.last_ticks, self.last_epoch = clock.last_ticks, clock.last_epoch
        if trace_event is not None: self._trace(trace_event)

    def read(self, address, width):
        if type(address) is not int or type(width) is not int or width != 2: self._fail('only original halfword inputs')
        self._structure(); self._code(); clock, q = self._hardware(); self._event()
        cpu = self.machine.cpu; pc = cpu.reg(15)
        if address == STATUS and pc == FIRST:
            if self.phase != 'due' or self.handler is not None or clock.handler is not None: self._fail('firststatus needs one idle owned due generation')
            owner = self._capture(clock); self._handler(clock, owner); self._context(FIRST, HANDLER_SP, 0x214, owner)
            if cpu.reg(4) != 0x06004000: self._fail('firststatus base')
            self.handler = owner
            self.inputs = dict(power_done=False, first30=False, body_done=False, header=0, header_frame=None, last30=False, stamp=None)
            self.ack = dict(ticks=self.last_ticks, epoch=self.last_epoch); self.phase = 'ack-pending'
            self._trace('native_first_status_accepted', returned=8)
            return self._accepted(8, 0)
        self._handler(clock)
        if address == STATUS:
            self._poll()
            if self.phase == 'ack-pending': return self._accepted(8, 0)
            self._ack_proof(self.generation, self.event)
            record = dict(generation=self.generation, tcb=self.handler['tcb'], frame_count=self.handler['frame_count'],
                frame_number=self.handler['frame_number'], first_ticks=self.handler['first_ticks'], first_epoch=self.handler['first_epoch'],
                retired_ticks=self.last_ticks, retired_epoch=self.last_epoch, status_first=8, status_final=0x8000)
            q.acknowledge_due(self.generation)  # All fallible proof precedes the atomic peer handoff.
            self.history.append(record); self.serviced += 1
            self.phase = 'idle'; self.event = self.handler = self.inputs = self.ack = None
            self._trace('native_final_poll_retired', returned=0x8000)
            return self._accepted(0x8000, 0)
        if address in (HIGH, LOW):
            if address == LOW:
                self._stamp(); origin = self.inputs['stamp']['origin']
                self.inputs[origin+'_done'] = True; self.inputs['stamp'] = None
                self._trace('native_timestamp_pair_retired', origin=origin)
                return self._accepted(self.handler['frame_number'] & 0xFFFF, 0)
            if self.inputs['stamp'] is not None: self._fail('repeated timestamp high')
            origin = next((k for k,(lr,sp) in STAMP_ORIGINS.items() if (cpu.reg(14),cpu.reg(13)) == (lr,sp)), None)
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
                    or cpu.reg(0) != HEADER_OUTPUT): self._fail('header read sequence/cache/nativeoutput')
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
            self._context(pc, BODY_SP, 0x16DC9); self._body()
            if (self.inputs['header'] != 3 or self.inputs['last30'] or cpu.reg(0) != 0x06006020
                    or self._half(SAVED30) != h30): self._fail('final timing read/nativefirstsample')
            self.inputs['last30'] = True; return self._accepted(h30, 0)
        self._fail('unproved source0 input context')

    def write(self, address, width, value):
        self._fail('source0 inputs have no verified write protocol')

    def _structure(self):
        if (set(vars(self)) != {'machine','firmware','last_ticks','last_epoch','generation','serviced','phase','event','handler','inputs','ack','history','receipt'}
                or any(not self._int(getattr(self,k)) for k in ('last_ticks','last_epoch','generation','serviced'))
                or self.serviced > self.generation or self.phase != 'idle' and self.serviced >= self.generation
                or self.last_epoch > self.last_ticks or (self.last_epoch == 0) != (self.last_ticks == 0)
                or type(self.phase) is not str or self.phase not in ('idle','due','ack-pending','ack-ready')
                or type(self.history) is not deque or self.history.maxlen != 32 or len(self.history) != min(self.serviced,32)
                or (self.event is None) != (self.phase == 'idle')
                or (self.handler is not None) != (self.phase in ('ack-pending','ack-ready'))
                or (self.inputs is not None) != (self.handler is not None)
                or (self.ack is not None) != (self.phase == 'ack-pending')): self._fail('invalid source0 typed phase structure')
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
        if cause != (self.phase in ('due','ack-pending')): self._fail('owned cause0 differs from status phase')
        if self.ack is not None and (type(self.ack) is not dict or set(self.ack) != {'ticks','epoch'}
                or any(not self._int(v) for v in self.ack.values())
                or self.handler is None or self.ack['ticks'] != self.handler.get('first_ticks')
                or self.ack['epoch'] != self.handler.get('first_epoch')
                or self.ack['ticks'] != self.last_ticks or self.ack['epoch'] != self.last_epoch):
            self._fail('invalid delayed ACK packet')
        if self.phase == 'ack-ready' and (not self._int(self.handler.get('first_ticks'))
                or not self._int(self.handler.get('first_epoch'))
                or self.handler['first_ticks'] >= self.last_ticks
                or self.handler['first_epoch'] >= self.last_epoch): self._fail('ACK-ready lacks a positive epoch')
        if self.receipt is not None:
            r = self.receipt
            sites = {FIRST:0,POLL:0,HIGH_PC:1,LOW_PC:0,0x16C48:0,0x16DE2:0,
                     0x03B7248C:3,0x03B7248E:1,0x03B72494:2}
            if (type(r) is not dict or set(r) != {'generation','pc','sp','lr','register','value','ticks','epoch'}
                    or any(not self._int(v) for v in r.values()) or not 0 < r['generation'] <= self.generation
                    or r['pc'] not in sites or r['register'] != sites[r['pc']] or r['value'] > 0xFFFF
                    or not 0 < r['epoch'] <= self.last_epoch or not r['epoch'] <= r['ticks'] <= self.last_ticks):
                self._fail('invalid typed last-read receipt')
            fixed = {FIRST:(HANDLER_SP,0x214),POLL:(HANDLER_SP,0x16DC9),
                0x16C48:(BODY_SP,0x16BEF),0x16DE2:(BODY_SP,0x16DC9),
                0x03B7248C:(HEADER_SP,0x155D1),0x03B7248E:(HEADER_SP,0x155D1),0x03B72494:(HEADER_SP,0x155D1)}
            expected = fixed.get(r['pc'])
            if (expected is not None and (r['sp'],r['lr']) != expected
                    or expected is None and (r['lr'],r['sp']) not in STAMP_ORIGINS.values()):
                self._fail('read receipt has a foreign native frame/caller')
        prior = None
        keys = {'generation','tcb','frame_count','frame_number','first_ticks','first_epoch','retired_ticks','retired_epoch','status_first','status_final'}
        for r in self.history:
            clock = self.machine.board.frame_clock; arm = clock.arm
            if (type(r) is not dict or set(r) != keys or any(not self._int(v) for v in r.values())
                    or not 0 < r['generation'] <= self.generation or not 0x1A3C <= r['tcb'] < 0x26BC or (r['tcb']-0x1A3C)%0x40
                    or r['frame_number'] != r['frame_count'] % MODULUS or (r['status_first'],r['status_final']) != (8,0x8000)
                    or not 0 < r['first_ticks'] < r['retired_ticks'] <= self.last_ticks
                    or not 0 < r['first_epoch'] < r['retired_epoch'] <= self.last_epoch
                    or type(arm) is not dict or type(arm.get('ticks')) is not int
                    or r['frame_count'] != (r['first_ticks']-arm['ticks'])//1024
                    or type(clock.frames) is not int
                    or r['frame_count'] > clock.frames
                    or prior is not None and (r['generation'] <= prior['generation'] or r['first_ticks'] < prior['retired_ticks']
                        or r['first_epoch'] < prior['retired_epoch'])):
                self._fail('invalid retired scalar service history')
            prior = r
        if self.phase == 'idle' and self.generation != (self.history[-1]['generation'] if self.history else 0):
            self._fail('idle source0 generation lacks retired proof')

    def validate_state(self):
        try:
            self._structure(); clock, _ = self._hardware(armed=self.phase != 'idle' or self.serviced > 0)
            if (self.last_ticks > clock.last_ticks or self.last_epoch > clock.last_epoch
                    or self.phase != 'idle' and (self.last_ticks,self.last_epoch) != (clock.last_ticks,clock.last_epoch)
                    or self.phase == 'idle' and self.machine.board.queued_timer.due is not None):
                self._fail('unobserved active source0 clock epoch or queued due event')
            c = self.machine.context()
            if self.receipt is not None and self.receipt['generation'] == self.generation:
                r = self.receipt
                if c['state'] == 'Thumb' and c['mode'] == 0x13 and c['pc'] == r['pc']:
                    self._fail('unretired host input callback cannot resume its original LDRH')
                if c['state'] == 'Thumb' and c['mode'] == 0x13 and c['pc'] == r['pc']+2 and (
                        c['sp'] != r['sp'] or c['lr'] != r['lr'] or self.machine.cpu.reg(r['register']) != r['value']):
                    self._fail('immediately-post-LDRH result or CPU context changed')
            if self.phase != 'idle': self._code(); self._event()
            if self.handler is not None:
                self._handler(clock)
                if c['pc'] == FIRST: self._fail('unretired host FIRST read')
                if c['pc'] == FIRST+2 and (self.machine.cpu.reg(0) != 8 or c['sp'] != HANDLER_SP): self._fail('native FIRST result')
                if self.inputs['stamp'] is not None: self._stamp()
                if self.inputs['header'] in (1,2):
                    if self._header_frame() != self.inputs['header_frame']: self._fail('pending header frame changed')
                    allowed = (0x03B7248E,) if self.inputs['header'] == 1 else (0x03B72490,0x03B72492,0x03B72494)
                    if c['pc'] not in allowed: self._fail('unretired header read cannot resume')
                    h30,h38,_ = self._words(); cpu = self.machine.cpu
                    self._context(c['pc'], HEADER_SP, 0x155D1)
                    if cpu.reg(0) != HEADER_OUTPUT or cpu.reg(3) != h30:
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
        return dict(policy=POLICY,source=SOURCE,phase=self.phase,generation=self.generation,serviced=self.serviced,
            last_ticks=self.last_ticks,last_epoch=self.last_epoch,event=deepcopy(self.event),handler=packet(self.handler),
            inputs=inputs,ack=deepcopy(self.ack),history=deepcopy(list(self.history)),
            receipt=deepcopy(self.receipt),
            virtual='due-only status8 then positive-epoch8000; one coherent framepacket; physical phase/rate UNKNOWN',
            effects='no RAM writes, callback, message packet, scheduler action or time advance')

    def _trace(self, event, **fields):
        self.machine.trace('source0_timer', event, phase=self.phase, generation=self.generation,
            ticks=self.last_ticks, epoch=self.last_epoch, **fields)
