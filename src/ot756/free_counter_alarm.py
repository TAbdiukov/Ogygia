"""Owned comparator on the existing counter, with a virtual delayed ACK.

Packing, native contexts and source7 routing are binary facts. Staging/commit,
25-bit compare wrap and status1 -> delayed status8000 are investigation policy;
the physical comparator enable/acknowledgement protocol remains UNKNOWN.
"""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-owned-25bit-staged-counter-source7-delayed-ack-v1'
CONTROL = 0x0600D018
PARTS = (0x0600D00C, 0x0600D010, 0x0600D014)
STATUS, SOURCE, OWNER = 0x06004028, 7, 'free-counter-alarm'
LOG_MASK, RAW_MASK = (1 << 25)-1, (1 << 40)-1
PROGRAM_SITES = (0x03B5E38E, 0x03B5E392, 0x03B5E398, 0x03B5E39E, 0x03B5E3A2)
READ_SITES = (0x03B5E488, 0x03B5E48A, 0x03B5E48E)
PROGRAM_RETURN = 0x03B5E433
CODE_SPANS = (
    (0x03B5E378, 0xB5E378, 0x1C4),
    (0x03B5E5E8, 0xB5E5E8, 0x1C),
    (0x03B5E720, 0xB5E720, 4),
    (0x03C00970, 0xC00970, 0xB0),
    (0x03B76A1C, 0xB76A1C, 0x8C),
    (0x16F84, 0xFD64E0, 0x30),
    (0x12060, 0xFD15BC, 0x10),
    (0x12160, 0xFD16BC, 0x10),
    (0, 0xC00000, 0x4F4),
)


class FreeCounterAlarm:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Excluded host cache; re-established after load.
        # Board constructs us alongside its zero-reset Timers, then registers
        # source7. It is not yet assigned to machine.board during construction.
        self.last_ticks = self.last_epoch = 0
        self.generation = 0
        self.committed = self.staging = self.handler = self.ack = None
        self.phase = 'idle'

    @staticmethod
    def handles(address):
        return address in (CONTROL, STATUS, *PARTS)

    def _fail(self, reason):
        raise Trap(f'OT756 free-counter alarm: {reason}; {self.machine.context()}')

    @staticmethod
    def _integer(value):
        return type(value) is int and value >= 0

    @staticmethod
    def packing(target):
        return [(target << 15) & 0xFFFF, (target >> 1) & 0xFFFF, (target >> 17) & 0xFF]

    def _ram(self, address, size):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and type(size) is int and size > 0
                and 0 <= address < address+size <= 0x100000000
                and any(start <= address and address+size <= end for start, end in
                        ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= address and address+size <= region.base+region.size
                        and 'r' in region.permissions and 'w' in region.permissions
                        for region in self.machine.memory.descriptors)
                and not any(address < start+count and start < address+size
                            for start, _, count in COPY_RANGES))

    def _word(self, address):
        if not self._ram(address, 4):
            self._fail('ownership word outside ordinary writable RAM')
        return int.from_bytes(self.machine.read(address, 4), 'little')

    def _code(self):
        image = getattr(self.machine, 'firmware', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = (type(image) is FirmwareImage and type(data) is bytes
                     and type(raw) is bytes and data is raw)
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2]
                or immutable is not cached[3]):
            self._fail('image/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes
                        and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256):
                self._fail('unsupported actual image identity')
            self.firmware = (image, data, raw, immutable)
        if self.machine.remapped is not True:
            self._fail('copied native programmer/handler lifetime ended')
        for address, offset, size in CODE_SPANS:
            original = data[offset:offset+size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original programmer/handler/bridge/pool identity at {address:#x}')

    def _hardware(self, *, address=None, width=None, write=False):
        from .interrupts import InterruptController
        from .timers import Timers
        board, transaction = self.machine.board, self.machine.device_transaction
        own_write = (write and type(address) is int and type(width) is int and width == 2
                     and type(transaction) is tuple and len(transaction) == 3
                     and transaction[0] is board
                     and type(transaction[1]) is int and transaction[1] == address
                     and type(transaction[2]) is int and transaction[2] == address+2)
        irq = board.interrupts
        if (getattr(board, 'free_counter_alarm', None) is not self or board.machine is not self.machine
                or type(board.timers) is not Timers or type(irq) is not InterruptController
                or transaction is not None and not own_write
                or type(irq.owners) is not dict or irq.owners.get(SOURCE) != OWNER
                or type(irq.initialization_control) is not int or irq.initialization_control != 0
                or type(irq.fiq_selection) is not int or irq.fiq_selection != 0
                or type(irq.depth) is not int or not 0 <= irq.depth <= 0xFFFF
                or type(irq.mask) is not int or not 0 <= irq.mask < 1 << 28
                or type(irq.causes) is not int or not 0 <= irq.causes < 1 << 28
                or type(irq.configuration) is not list or len(irq.configuration) != 28
                or type(irq.configuration[SOURCE]) is not int
                or irq.configuration[SOURCE] != 0x12
                or self._word(0x3C324) != 0x16F85):
            self._fail('board/counter/source7/native installation or foreign bus ownership')

    def _clock(self):
        clock = self.machine.board.timers
        if (not self._integer(self.last_ticks) or not self._integer(self.last_epoch)
                or not self._integer(clock.elapsed_ticks) or not self._integer(clock.epochs)
                or type(clock.counter) is not int or not 0 <= clock.counter <= clock.COUNTER_MASK
                or clock.elapsed_ticks != self.last_ticks or clock.epochs != self.last_epoch
                or clock.counter != self.last_ticks & clock.COUNTER_MASK):
            self._fail('existing counter epoch was not consumed coherently')

    def _stack(self, tcb, sp, size):
        if (self._word(0x660) != 0x1A3C or self._word(0x664) != 0x32
                or self._word(0x668) != 0x40 or type(tcb) is not int
                or not 0x1A3C <= tcb < 0x1A3C+0x32*0x40 or (tcb-0x1A3C) % 0x40
                or not self._ram(tcb, 0x40) or type(sp) is not int or sp & 3):
            self._fail('native TCB pool/frame alignment ownership')
        base, count = self._word(tcb+0x18), self._word(tcb+0x1C)
        if (not self._ram(base, count) or base & 3 or count & 3
                or not base <= sp < sp+size <= base+count
                or base < tcb+0x40 and tcb < base+count):
            self._fail('native TCB stack extent/frame ownership')
        return base, count

    def _program_owner(self, owner):
        keys = {'sp', 'frame', 'tcb', 'stack_base', 'stack_size', 'saved_gate', 'interval'}
        if (type(owner) is not dict or set(owner) != keys
                or any(not self._integer(owner[key]) for key in keys-{'frame'})
                or type(owner['frame']) is not bytes or len(owner['frame']) != 16
                or int.from_bytes(owner['frame'][12:16], 'little') != PROGRAM_RETURN
                or not 0 < owner['saved_gate'] <= 0xFFFF
                or not 0 < owner['interval'] <= LOG_MASK):
            self._fail('invalid captured native programmer lease')
        if ((owner['stack_base'], owner['stack_size']) != self._stack(owner['tcb'], owner['sp'], 16)
                or self.machine.read(owner['sp'], 16) != owner['frame']):
            self._fail('captured native programmer frame/stack changed')

    def _capture_program(self):
        c = self.machine.context()
        tcb = self._word(0x2D30)
        base, count = self._stack(tcb, c['sp'], 16)
        owner = dict(sp=c['sp'], frame=self.machine.read(c['sp'], 16), tcb=tcb,
                     stack_base=base, stack_size=count, saved_gate=self.machine.cpu.reg(4),
                     interval=self.machine.cpu.reg(5))
        self._program_owner(owner)
        return owner

    def _program_context(self, owner):
        c, cpu, irq = self.machine.context(), self.machine.cpu, self.machine.board.interrupts
        if (c['state'] != 'Thumb' or c['mode'] != 0x13 or c['lr'] != 0x03B5E389
                or c['sp'] != owner['sp'] or self._word(0x2D30) != owner['tcb']
                or cpu.reg(10) != owner['stack_base'] or cpu.reg(1) != 0x0600D000
                or cpu.reg(2) != 1 or cpu.reg(4) != owner['saved_gate']
                or cpu.reg(5) != owner['interval'] or irq.depth != owner['saved_gate']):
            self._fail('original Thumb/SVC programmer register/frame/gate context')

    def _handler_owner(self, owner):
        keys = {'sp', 'frame', 'generation', 'tcb', 'stack_base', 'stack_size',
                'interrupted_sp', 'interrupted_frame'}
        if (type(owner) is not dict or set(owner) != keys
                or any(not self._integer(owner[key]) for key in keys-{'frame', 'interrupted_frame'})
                or owner['generation'] != self.generation
                or owner['sp'] != 0x3C2E8 or not self._ram(owner['sp'], 16)
                or type(owner['frame']) is not bytes or len(owner['frame']) != 16
                or int.from_bytes(owner['frame'][12:16], 'little') != 0x214
                or type(owner['interrupted_frame']) is not bytes or len(owner['interrupted_frame']) != 0x34
                or int.from_bytes(owner['interrupted_frame'][:4], 'little') & 31 != 0x13
                or (owner['stack_base'], owner['stack_size']) != self._stack(owner['tcb'], owner['interrupted_sp'], 0x34)
                or self._word(0x3C3F8) != owner['interrupted_sp']
                or self.machine.read(owner['sp'], 16) != owner['frame']
                or self.machine.read(owner['interrupted_sp'], 0x34) != owner['interrupted_frame']):
            self._fail('captured native source7 handler frame/generation changed')

    def _capture_handler(self):
        c = self.machine.context()
        tcb = self._word(0x2D30)
        interrupted = self._word(0x3C3F8)
        base, count = self._stack(tcb, interrupted, 0x34)
        result = dict(sp=c['sp'], frame=self.machine.read(c['sp'], 16), generation=self.generation,
                      tcb=tcb, stack_base=base, stack_size=count, interrupted_sp=interrupted,
                      interrupted_frame=self.machine.read(interrupted, 0x34))
        self._handler_owner(result)
        return result

    def _handler_context(self, owner, *, first):
        c, cpu = self.machine.context(), self.machine.cpu
        if (c['state'] != 'Thumb' or c['mode'] != 0x13 or c['sp'] != owner['sp']
                or c['pc'] != (0x16F88 if first else 0x16FA4)
                or self._word(0x2D30) != owner['tcb'] or cpu.reg(5) != 0x06004020
                or cpu.reg(8) != 0x3C2FC or self.machine.board.interrupts.depth != 0
                or not self._ram(0x2D35, 1) or self.machine.read(0x2D35, 1) != b'\x01'
                or not first and cpu.reg(4) != 0x03166ADC):
            self._fail('original native source7 first-read/poll context')

    def _trace(self, event, **fields):
        self.machine.trace('free_counter_alarm', event, phase=self.phase,
                           generation=self.generation, **fields)

    def write(self, address, width, value):
        if (type(address) is not int or type(width) is not int or width != 2
                or type(value) is not int or not 0 <= value <= 0xFFFF):
            self._fail(f'unsupported store {address!r} width={width!r} value={value!r}')
        self._hardware(address=address, width=width, write=True)
        self._code()
        self._structure()
        self._clock()
        pc = self.machine.context()['pc']
        if self.staging is None:
            if (address != CONTROL or value != 1 or pc != PROGRAM_SITES[0]
                    or self.phase not in ('idle', 'armed', 'retired')
                    or self.machine.board.interrupts.causes & (1 << SOURCE)):
                self._fail('unowned/reentrant/due comparator staging command')
            owner = self._capture_program()
            self._program_context(owner)
            full = self.machine.cpu.reg(0)
            target = full & LOG_MASK
            distance = ((target << 15)-(self.machine.board.timers.counter & RAW_MASK)) & RAW_MASK
            # The original sample can precede this store by several epochs.
            # Its packed target, not an assumed same-epoch sample, is decisive.
            if not 0 < distance <= owner['interval'] << 15:
                self._fail('equal/past/ambiguous target needs separate native evidence')
            self.staging = dict(owner=owner, target=target, full_target=full, parts=[],
                                started_ticks=self.last_ticks, started_epoch=self.last_epoch,
                                deadline=self.last_ticks+distance)
            self._trace('staging_started', target=target, interval=owner['interval'], deadline=self.staging['deadline'])
            return
        s = self.staging
        self._program_owner(s['owner'])
        self._program_context(s['owner'])
        step = len(s['parts'])
        full = s['full_target']
        if step < 3:
            source = ((full << 15) & 0xFFFFFFFF, ((full << 15) & 0xFFFFFFFF) >> 16,
                      ((full << 7) & 0xFFFFFFFF) >> 24)[step]
            register = (3, 3, 0)[step]
            if (address != PARTS[step] or pc != PROGRAM_SITES[step+1]
                    or value != self.packing(s['target'])[step]
                    or self.machine.cpu.reg(register) != source):
                self._fail('ordered original compare-half value/source register changed')
            s['parts'].append(value)
            return
        if (address != CONTROL or pc != PROGRAM_SITES[4] or value != 0
                or self.machine.cpu.reg(0) != 0 or self.phase not in ('idle', 'armed', 'retired')
                or self.machine.board.interrupts.causes & (1 << SOURCE)
                or s['deadline'] <= self.last_ticks):
            self._fail('incomplete/expired/conflicting commit does not acknowledge an old cause')
        self.generation += 1
        self.committed = dict(generation=self.generation, target=s['target'], parts=list(s['parts']),
                              programmed_ticks=self.last_ticks, deadline=s['deadline'])
        self.staging = None
        self.phase = 'armed'
        self._trace('committed', target=self.committed['target'], deadline=self.committed['deadline'])

    def read(self, address, width):
        if type(address) is not int or type(width) is not int or width != 2:
            self._fail(f'unsupported read {address!r} width={width!r}')
        self._hardware()
        self._code()
        self._structure()
        self._clock()
        if self.staging is not None:
            self._program_owner(self.staging['owner'])
        if self.handler is not None:
            self._handler_owner(self.handler)
        c = self.machine.context()
        if address in PARTS:
            if (c['pc'] != READ_SITES[PARTS.index(address)] or c['state'] != 'Thumb'
                    or c['mode'] != 0x13 or c['lr'] != 0x03B5E4B7
                    or self.machine.cpu.reg(0) != 0x0600D000 or self.committed is None
                    or self.machine.cpu.reg(5) != 0 or self.machine.cpu.reg(6) != 0x6026):
                self._fail('only the original completed-comparison readback leaf is owned')
            self._stack(self._word(0x2D30), c['sp'], 16)
            return self.committed['parts'][PARTS.index(address)]
        if address != STATUS:
            self._fail('control readback or neighboring comparator aperture is UNKNOWN')
        if c['pc'] == 0x16F88:
            if (self.phase != 'due' or self.staging is not None or self.handler is not None
                    or not self.machine.board.interrupts.causes & (1 << SOURCE)):
                self._fail('first native status read needs one owned due generation')
            owner = self._capture_handler()
            self._handler_context(owner, first=True)
            self.handler = owner
            self.ack = dict(generation=self.generation, started_ticks=self.last_ticks,
                            started_epoch=self.last_epoch, due_ticks=self.last_ticks+1)
            self.phase = 'ack-pending'
            self._trace('native_status_started', returned=1, sp=owner['sp'])
            return 1
        if self.handler is None:
            self._fail('unowned native status poll')
        self._handler_owner(self.handler)
        self._handler_context(self.handler, first=False)
        if self.phase == 'ack-pending':
            return 1
        if self.phase != 'ack-ready':
            self._fail('stale native status poll')
        self.handler = None
        self.phase = 'retired'
        self._trace('native_status_retired', returned=0x8000)
        return 0x8000

    def observe_epoch(self):
        """Consume exactly one existing Timers epoch; never create clock ticks."""
        clock, irq = self.machine.board.timers, self.machine.board.interrupts
        ticks, epoch = clock.elapsed_ticks, clock.epochs
        self._structure()
        if (not self._integer(ticks) or not self._integer(epoch)
                or ticks < self.last_ticks or epoch < self.last_epoch
                or type(clock.counter) is not int or not 0 <= clock.counter <= clock.COUNTER_MASK
                or clock.counter != ticks & clock.COUNTER_MASK):
            self._fail('existing counter moved backwards or changed ownership')
        if ticks == self.last_ticks and epoch == self.last_epoch:
            return
        if ticks <= self.last_ticks or epoch != self.last_epoch+1:
            self._fail('each positive existing counter epoch must be observed once')
        if self.generation or self.staging is not None:
            self._hardware()
            self._code()
            if self.staging is not None:
                self._program_owner(self.staging['owner'])
            if self.handler is not None:
                self._handler_owner(self.handler)
        self.last_ticks, self.last_epoch = ticks, epoch
        if self.phase == 'armed' and self.committed['deadline'] <= ticks:
            irq.set_source(SOURCE, True, owner=OWNER)
            self.phase = 'due'
            self._trace('comparator_expired', counter=clock.counter)
        elif self.phase == 'ack-pending' and epoch > self.ack['started_epoch'] and ticks >= self.ack['due_ticks']:
            irq.set_source(SOURCE, False, owner=OWNER)
            self.ack = None
            self.phase = 'ack-ready'
            self._trace('virtual_acknowledgement_completed', counter=clock.counter)

    def _structure(self):
        if (set(vars(self)) != {'machine', 'firmware', 'last_ticks', 'last_epoch', 'generation',
                              'committed', 'staging', 'handler', 'ack', 'phase'}
                or not self._integer(self.last_ticks) or not self._integer(self.last_epoch)
                or self.last_epoch > self.last_ticks
                or (self.last_epoch == 0) != (self.last_ticks == 0)
                or not self._integer(self.generation)
                or self.phase not in ('idle', 'armed', 'due', 'ack-pending', 'ack-ready', 'retired')
                or (self.committed is None) != (self.phase == 'idle')
                or (self.generation == 0) != (self.committed is None)
                or (self.handler is not None) != (self.phase in ('ack-pending', 'ack-ready'))
                or (self.ack is not None) != (self.phase == 'ack-pending')
                or self.machine.board.interrupts.owners.get(SOURCE) != OWNER
                or bool(self.machine.board.interrupts.causes & (1 << SOURCE)) !=
                   (self.phase in ('due', 'ack-pending'))):
            self._fail('invalid phase/generation/owned-cause structure')
        if self.committed is not None:
            c = self.committed
            if (type(c) is not dict or set(c) != {'generation', 'target', 'parts', 'programmed_ticks', 'deadline'}
                    or any(not self._integer(c[key]) for key in ('generation', 'target', 'programmed_ticks', 'deadline'))
                    or c['generation'] != self.generation or not self.generation or c['target'] > LOG_MASK
                    or type(c['parts']) is not list or any(type(v) is not int for v in c['parts'])
                    or c['parts'] != self.packing(c['target'])
                    or not c['programmed_ticks'] < c['deadline'] <= c['programmed_ticks']+RAW_MASK
                    or c['programmed_ticks'] > self.last_ticks or c['deadline'] & RAW_MASK != c['target'] << 15
                    or self.phase == 'armed' and c['deadline'] <= self.last_ticks
                    or self.phase != 'armed' and c['deadline'] > self.last_ticks):
                self._fail('invalid committed compare generation/deadline')
        if self.staging is not None:
            s = self.staging
            if (type(s) is not dict or set(s) != {'owner', 'target', 'full_target', 'parts', 'started_ticks', 'started_epoch', 'deadline'}
                    or self.phase in ('ack-pending', 'ack-ready')
                    or any(not self._integer(s[key]) for key in ('target', 'full_target', 'started_ticks', 'started_epoch', 'deadline'))
                    or s['target'] > LOG_MASK or s['full_target'] > 0xFFFFFFFF
                    or s['target'] != s['full_target'] & LOG_MASK
                    or s['started_ticks'] > self.last_ticks or s['started_epoch'] > self.last_epoch
                    or type(s['parts']) is not list or len(s['parts']) > 3
                    or any(type(v) is not int for v in s['parts'])
                    or s['parts'] != self.packing(s['target'])[:len(s['parts'])]
                    or not s['started_ticks'] < s['deadline']
                    or s['deadline'] & RAW_MASK != s['target'] << 15
                    or type(s['owner']) is not dict or type(s['owner'].get('interval')) is not int
                    or not s['deadline'] <= s['started_ticks']+(s['owner']['interval'] << 15)):
                self._fail('invalid staged compare transaction')
        if self.ack is not None:
            a = self.ack
            if (type(a) is not dict or set(a) != {'generation', 'started_ticks', 'started_epoch', 'due_ticks'}
                    or any(not self._integer(value) for value in a.values())
                    or a['generation'] != self.generation or a['started_ticks'] != self.last_ticks
                    or a['started_epoch'] != self.last_epoch or a['due_ticks'] != self.last_ticks+1):
                self._fail('invalid delayed acknowledgement epoch')

    def validate_state(self):
        try:
            self._structure()
            self._clock()
            if self.generation or self.staging is not None:
                self._hardware()
                self._code()
            if self.staging is not None:
                self._program_owner(self.staging['owner'])
            if self.handler is not None:
                self._handler_owner(self.handler)
        except Trap as error:
            raise ValueError('Invalid OT756 free-counter alarm state') from error

    def summary(self):
        def owner(value):
            if value is None:
                return None
            return {key: item.hex() if type(item) is bytes else deepcopy(item) for key, item in value.items()}
        staging = None if self.staging is None else dict(deepcopy(self.staging), owner=owner(self.staging['owner']))
        return dict(policy=POLICY, source=SOURCE, phase=self.phase, generation=self.generation,
                    last_ticks=self.last_ticks, last_epoch=self.last_epoch,
                    committed=deepcopy(self.committed), staging=staging, handler=owner(self.handler), ack=deepcopy(self.ack),
                    timing='existing raw counter epochs; no physical frequency inferred',
                    acknowledgement='virtual first status1 then next-positive-epoch status8000; physical ACK UNKNOWN')
