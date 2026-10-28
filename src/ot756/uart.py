"""OT756-owned decoded UART bytes; native rings and services remain guest code.

The two byte banks and split RX/TX routes are established by original drivers.
FIFO capacity/thresholds and wire scaling are explicit virtual policies. No AT
parser, cable classifier, software-ring write or native return is supplied.
"""
from collections import deque
from hashlib import sha256
from types import ModuleType
from weakref import WeakKeyDictionary
import sys

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace
from .firmware import IMAGE_SHA256
from .rom_library import RomLibrary
from . import a800_serial

POLICY = 'ot756-two-native-uart-byte-fifo-irq-v1'
BASES = (0x0600A000, 0x0600A800)
OWNERS = (('uart0-rx', 'uart0-tx'), ('uart1-rx', 'uart1-tx'))
CONFIG_OFFSETS = (8, 12, 16, 20)
OFFSETS = frozenset((0, 4, *CONFIG_OFFSETS, 24, 28, 32))
PRESCALE = BASES[1]+32
REGISTERS = frozenset(base+o for base in BASES for o in CONFIG_OFFSETS) | {PRESCALE}
WIRE_CAPACITY = 4096
PHASE_SCALE = 420
# Virtual: divisor29h,8N1 completes in32 board ticks. This is not a recovered
# frequency, and neither host polling nor CPU instruction counts advance it.
CHAR_SCALE = 32
FIELDS = frozenset(('machine', 'firmware', 'last_ticks', 'last_epoch', 'ports'))
PORT_FIELDS = frozenset(('armed', 'clock_units', 'tx', 'rx', 'wire', 'output',
    'tx_shift', 'tx_due', 'rx_due', 'timeout_due', 'timed_out', 'errors', 'rx_latch',
    'line', 'divisor', 'tx_enqueued', 'tx_started', 'tx_completed', 'tx_drained',
    'tx_dropped', 'rx_accepted', 'rx_arrived', 'rx_consumed', 'rx_overruns'))
COUNTS = ('clock_units', 'tx_enqueued', 'tx_started', 'tx_completed', 'tx_drained',
          'tx_dropped', 'rx_accepted', 'rx_arrived', 'rx_consumed', 'rx_overruns')
SITES = {pc: (direction, address-a800_serial.BASE, base, source, kind)
         for pc, (direction, address, base, source, kind) in a800_serial.OPERATIONS.items()}
SITES.update({
    0x13EBC: ('read',24,0,None,'irq'), 0x13EEC: ('read',0,0,None,'irq'),
    0x13EEE: ('read',4,0,None,'irq'), 0x13F04: ('write',4,0,6,'irq'),
    0x13F08: ('read',24,0,None,'irq'), 0x13F22: ('read',0,1,None,'irq'),
    0x13F30: ('read',4,2,None,'irq'), 0x13F44: ('write',4,2,3,'irq'),
    0x13F52: ('read',24,1,None,'irq'), 0x13FEE: ('read',28,0,None,'irq'),
    0x13FF6: ('write',28,0,1,'irq'), 0x13FFA: ('read',24,0,None,'irq'),
    0x14016: ('read',24,0,None,'irq'), 0x13DF4: ('write',0,1,0,'buffered_tx'),
    0x13E0A: ('read',24,0,None,'buffered_tx'), 0x1410C: ('write',0,0,1,'irq'),
    0x14114: ('read',24,0,None,'irq'),
    # IrDA/SIR register producers use a literal A810, rather than the bank base.
    0x03B490DC: ('read',20,0,None,'irda-enable',16),
    0x03B490EE: ('write',32,3,2,'irda-enable',32),
    0x03B490F0: ('write',20,0,1,'irda-enable',16),
    0x03B49112: ('read',20,0,None,'irda-close',16),
    0x03B49122: ('write',32,3,2,'irda-close',32),
    0x03B49124: ('write',20,0,1,'irda-close',16),
    # Original flush reads DATA before testing RXFE. Its byte is discarded by
    # the immediately following FLAGS load into the same register.
    0x03B4918E: ('read',0,0,None,'flush_rx'),
    0x03B49190: ('read',24,0,None,'flush_rx')})
CODE = a800_serial.CODE + ((0x13D7C,0x2B4), (0x14040,0x200),
                          (0x03B77D18,0x104), (0x03B71988,0x18), (0x03B6B4D4,0x10),
                          (0x03B49096,0xA6), (0x03B4917A,0x2C), (0x03B491D8,0x2C),
                          (0x40,0x94), (0x1B8,0x6C))
# Native UART0 modem query in B77A50, including both leaf FLAGS consumers.
SITES.update({0x03B49004: ('read',24,0,None,'modem'),
              0x03B4901A: ('read',24,0,None,'modem'),
              0x03B48FC2: ('read',24,2,None,'opened-modem'),
              0x03B48FCE: ('read',24,2,None,'opened-modem')})
CODE += ((0x03B48FB8,0x28),(0x03B48FFC,0x2C),(0x03B77A50,0x4C),
         (0x03B420B0,0xD8),(0x03B42204,0x1C))
# Immutable expected bytes only: every access still compares complete live code.
# Weak host ownership leaves the archived controller grammar unchanged.
_CODE_PROOFS = WeakKeyDictionary()
_IMAGE_PINS = WeakKeyDictionary()
_CODE_METHODS = (CoreMachine.read, AddressSpace.read, AddressSpace.first_mismatch,
                 RomLibrary._original, RomLibrary._image)
_MACHINE_MODULE = __package__+'.machine'


def fresh_port():
    return dict(armed=False, clock_units=0, tx=deque(maxlen=16), rx=deque(maxlen=16),
        wire=deque(maxlen=WIRE_CAPACITY), output=deque(maxlen=WIRE_CAPACITY),
        tx_shift=None, tx_due=None, rx_due=None, timeout_due=None, timed_out=False,
        errors=0, rx_latch=None, line=None, divisor=None,
        **{name:0 for name in COUNTS if name != 'clock_units'})


def clock_multiplier(profile):
    """Explicit virtual source frequency; native divisor/framing stay intact."""
    value = getattr(profile, 'virtual_uart_clock_multiplier', 1)
    if type(value) is not int or not 1 <= value <= 64:
        raise ValueError('Invalid OT756 virtual UART clock multiplier')
    return value


class UartChannels:
    def __init__(self, machine):
        self.machine, self.firmware = machine, None
        self.last_ticks = self.last_epoch = 0
        self.ports = (fresh_port(), fresh_port())

    @staticmethod
    def handles(address):
        return type(address) is int and any(address-base in OFFSETS for base in BASES)

    @staticmethod
    def _integer(value): return type(value) is int and value >= 0

    def _fail(self, reason):
        raise Trap('OT756 native UART: '+reason+'; '+str(self.machine.context()))

    def _image(self):
        image = self.machine.firmware
        if (type(image) is not FirmwareImage or type(image.data) is not bytes
                or image.data is not image.file_data):
            self._fail('supported immutable original image required')
        pin = _IMAGE_PINS.get(self)
        if pin is None:
            # The public archive-excluded tuple is metadata, not authorization.
            # A fresh/restored controller must prove its actual bytes itself.
            if self.firmware is not None:
                self._fail('original image ownership changed')
            if sha256(image.data).hexdigest() != IMAGE_SHA256:self._fail('original image bytes')
            self.firmware = pin = (image, image.data)
            _IMAGE_PINS[self] = pin
        elif (self.firmware is not pin or pin[0] is not image or pin[1] is not image.data):
            self._fail('original image ownership changed')

    def _register(self, index, offset):
        return self.machine.board.configuration.get(BASES[index]+offset, 0)

    def _validate_configuration(self, index):
        values = self.machine.board.configuration; base = BASES[index]
        if type(values) is not dict:
            raise ValueError('Invalid OT756 UART configuration dictionary')
        present = frozenset(offset for offset in CONFIG_OFFSETS if base+offset in values)
        if (present not in (frozenset(),frozenset((20,)),frozenset((20,16)),
                frozenset((20,16,12)),frozenset(CONFIG_OFFSETS))
                or any(type(values[base+o]) is not int or not 0 <= values[base+o] <= 255 for o in present)
                or 20 in present and values[base+20]&1 and present != frozenset(CONFIG_OFFSETS)):
            raise ValueError('Invalid OT756 UART optional configuration prefix')
        if base+32 in values and (index != 1 or type(values[base+32]) is not int
                or values[base+32] != 6 or present != frozenset(CONFIG_OFFSETS)):
            raise ValueError('Invalid OT756 UART IrDA prescale storage')
        if self._register(index,20)&0x84 or self._register(index,8)&0x81:
            raise ValueError('Unsupported OT756 UART loopback/break/stick/low-power mode')

    def _levels(self, index):
        p = self.ports[index]; control = self._register(index,20)
        threshold = 8 if p['line'] is not None and p['line']&0x10 else 1
        state = 2 if control&0x10 and len(p['rx']) >= threshold else 0
        if control&0x20 and len(p['tx']) <= (8 if threshold == 8 else 0): state |= 4
        if control&0x40 and p['rx'] and p['timed_out']: state |= 8
        return state

    def _activate(self, index):
        p = self.ports[index]
        if p['armed']: return
        irq = self.machine.board.interrupts; first = 24+2*index
        if any(irq.owners.get(first+n) is not None or irq.causes&(1<<(first+n)) for n in range(2)):
            self._fail('unowned UART cannot adopt a foreign IRQ cause/owner')
        self._admission_clock()
        for n in range(2): irq.register_source(first+n,OWNERS[index][n])
        p['armed'] = True

    def _admission_clock(self):
        m = self.machine
        if (getattr(m.board,'uart',None) is not self or m.board.machine is not m
                or m.pending is not None or m.device_transaction is not None):
            # An architectural STRB is separately proved by _preflight; its
            # exact lease may be active when the first configuration arms us.
            lease = m.device_transaction
            if (getattr(m.board,'uart',None) is not self or m.board.machine is not m
                    or m.pending is not None or type(lease) is not tuple or len(lease) != 3
                    or lease[0] is not m.board or type(lease[1]) is not int
                    or type(lease[2]) is not int or lease[2] != lease[1]+1
                    or not self.handles(lease[1])):
                self._fail('foreign wire admission or architectural transaction')
        ticks,epoch = m.board.timers.elapsed_ticks,m.board.timers.epochs
        if (not self._integer(ticks) or not self._integer(epoch) or epoch > ticks
                or self.last_ticks > ticks or self.last_epoch > epoch):
            self._fail('UART admission clock origin')
        if (self.last_ticks,self.last_epoch) != (ticks,epoch):
            if any(p['armed'] for p in self.ports):
                self._fail('active UART has an unobserved board epoch')
            # No wire/phase exists before activation. Adopt only the actual
            # current origin, so a first byte cannot consume earlier time.
            self.last_ticks,self.last_epoch = ticks,epoch

    def _legacy_framing(self, index):
        p = self.ports[index]
        if p['line'] is None:
            if not all(BASES[index]+o in self.machine.board.configuration for o in CONFIG_OFFSETS):
                self._fail('native divisor/line configuration is incomplete')
            return self._register(index,8), self._register(index,12)*256+self._register(index,16)
        return p['line'],p['divisor']

    def _sync(self, index):
        p = self.ports[index]
        if not p['armed']: return
        state = self._levels(index); irq = self.machine.board.interrupts
        irq.set_source(24+2*index,bool(state&10),owner=OWNERS[index][0])
        irq.set_source(25+2*index,bool(state&4),owner=OWNERS[index][1])

    def _framing(self, index):
        p = self.ports[index]
        if p['line'] is None or p['divisor'] is None:
            self._fail('transfer before native divisor/line configuration')
        bits = 1+5+((p['line']>>5)&3)+int(bool(p['line']&2))+1+int(bool(p['line']&8))
        return CHAR_SCALE*(p['divisor']+1)*bits

    def _irq_frames(self, lib, sp, frame, depth):
        """Original first-level task save and nested inline ARM saves differ."""
        m=self.machine;wrapper_sp=sp+frame
        if (not 1<=depth<=255 or sp&3 or not 0x3BEFC<=sp<wrapper_sp<=0x3C2F8
                or depth==1 and wrapper_sp!=0x3C2F8
                or depth>1 and wrapper_sp+(depth-1)*0x34>0x3C2F8):
            self._fail('native IRQ workspace/depth geometry')
        lib._ram(sp,frame,'UART native handler frame')
        lib._ram(0x660,12,'UART native TCB pool')
        lib._ram(0x3C3F8,4,'UART saved first-level ARM frame pointer')
        tcb=m.u32(0x2D30)
        if ((m.u32(0x660),m.u32(0x664),m.u32(0x668))!=(0x1A3C,0x32,0x40)
                or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40):
            self._fail('native interrupted TCB pool ownership')
        lib._ram(tcb,0x40,'UART interrupted TCB')
        base,size=m.u32(tcb+0x18),m.u32(tcb+0x1C)
        if base==0:
            # Original bootstrap +18 stores zero, not its execution-stack base.
            if tcb!=0x1A3C or size!=0x400:
                self._fail('unproved bootstrap interrupted stack')
            for address,count in ((0x03B69FD8,0x28),(0x03B800F0,0x68),(0x3260,4)):
                lib._original(address,count)
            if m.u32(0x3260)!=0x400:self._fail('bootstrap stack-size lifetime')
            base=0x26CC
        else:
            if size<0x34 or base&3 or size&3:
                self._fail('native interrupted stack allocation')
            lib._ram(base,size,'UART interrupted task stack')
            if m.u32(base+size-0xC)!=0x03B80EF3:
                self._fail('native interrupted stack lifetime')
        lib._ram(base,size,'UART interrupted stack backing')
        root=m.u32(0x3C3F8)
        if (root&3 or not base<=root<root+0x34<=base+size
                or base<tcb+0x40 and tcb<base+size):
            self._fail('native first-level ARM frame outside owned task stack')
        addresses=(root,) if depth==1 else (root,wrapper_sp)
        for address in addresses:
            lib._ram(address,0x34,'UART original ARM return frame')
            saved=m.read(address,0x34)
            cpsr=int.from_bytes(saved[:4],'little');pc=int.from_bytes(saved[0x30:],'little')
            width=2 if cpsr&0x20 else 4
            if (cpsr&31 not in (0x10,0x13,0x1F)
                    or address!=root and cpsr&31!=0x13 or pc%width
                    or not any(r.base<=pc<pc+width<=r.base+r.size and 'x' in r.permissions
                               for r in m.memory.descriptors)):
                self._fail('original UART ARM return mode/PC')

    def _code(self, lib):
        """After both image guards, batch only canonical original-code proofs."""
        m = self.machine; memory = getattr(m, 'memory', None)
        image = getattr(m, 'firmware', None); data = getattr(image, 'data', None)
        layout = sys.modules.get(_MACHINE_MODULE)
        if (type(self) is UartChannels and type(layout) is ModuleType
                and type(m) is getattr(layout, 'OT756Machine', None)
                and type(lib) is RomLibrary and lib.machine is m
                and m.rom_library is lib and lib.nor is m.flash
                and type(memory) is AddressSpace and memory.cpu is m.cpu
                and memory.uc is m.uc
                and type(image) is FirmwareImage and type(data) is bytes
                and data is image.file_data
                and getattr(m.read, '__func__', None) is _CODE_METHODS[0]
                and getattr(memory.read, '__func__', None) is _CODE_METHODS[1]
                and getattr(memory.first_mismatch, '__func__', None) is _CODE_METHODS[2]
                and getattr(lib._original, '__func__', None) is _CODE_METHODS[3]
                and getattr(lib._image, '__func__', None) is _CODE_METHODS[4]):
            copies = layout.COPY_RANGES
            rom = (layout.ROM_BASE, layout.ROM_OFFSET, layout.ROM_SIZE)
            entry = _CODE_PROOFS.get(self)
            if (entry is None or entry[0] is not data or entry[1] is not layout
                    or entry[2] is not CODE or entry[3] is not copies or entry[4] != rom):
                proofs = None
                if (type(CODE) is tuple and 0 < len(CODE) <= 1024
                        and all(type(row) is tuple and len(row) == 2
                            and all(type(v) is int for v in row)
                            and 0 <= row[0] < row[0]+row[1] <= 1 << 32 for row in CODE)
                        and type(copies) is tuple
                        and all(type(row) is tuple and len(row) == 3
                            and all(type(v) is int for v in row)
                            and row[0] >= 0 and row[1] >= 0 and row[2] > 0 for row in copies)
                        and all(type(v) is int and v >= 0 for v in rom)):
                    rows = []
                    for address, size in CODE:
                        if rom[0] <= address and address+size <= rom[0]+rom[2]:
                            offset = address-rom[0]+rom[1]
                        elif 0x02EC0000 <= address < address+size <= 0x03000000:
                            # This distinct owner requires idle-NOR/ARRAY checks.
                            break
                        else:
                            match = next(((a, b) for a, b, n in copies
                                if a <= address and address+size <= a+n), None)
                            if match is None:
                                break
                            offset = match[1]+address-match[0]
                        expected = data[offset:offset+size]
                        if len(expected) != size:
                            break
                        rows.append((address, expected))
                    else:
                        proofs = tuple(rows)
                if proofs is None:
                    _CODE_PROOFS.pop(self, None)
                    entry = None
                else:
                    entry = (data, layout, CODE, copies, rom, proofs)
                    _CODE_PROOFS[self] = entry
            if entry is not None:
                changed = memory.first_mismatch(entry[5])
                if changed is not None:
                    lib._fail(f'original code identity at {changed:#x}')
                return
        # Preserve callback behavior and exact first-failure order for custom
        # readers/libraries, mutable images and unsupported translation grammar.
        for address, size in CODE:
            lib._original(address, size)

    def _start(self, index, at=None):
        p = self.ports[index]
        if not self._enabled(index): return
        now = p['clock_units'] if at is None else at
        if not p['tx'] and not p['wire']: return
        duration = self._framing(index)
        if p['tx_shift'] is None and p['tx']:
            p['tx_shift'] = p['tx'].popleft(); p['tx_due'] = now+duration
            p['tx_started'] += 1
        if p['wire'] and p['rx_due'] is None: p['rx_due'] = now+duration

    def _enabled(self, index):
        from . import uart_host
        return bool(self._register(index,20)&1 or
                    uart_host.enabled(self.machine,index)
                    and self.ports[index]['line'] is not None
                    and uart_host.native_open(self.machine,index))

    def validate_state(self):
        from .board import Board
        from .interrupts import InterruptController
        if (type(self.machine.board) is not Board or self.machine.board.machine is not self.machine
                or getattr(self.machine.board,'uart',None) is not self
                or type(self.machine.board.interrupts) is not InterruptController):
            raise ValueError('Foreign OT756 UART controller/Board/IRQ owner')
        if (set(vars(self)) != FIELDS or not self._integer(self.last_ticks)
                or not self._integer(self.last_epoch) or self.last_epoch > self.last_ticks
                or type(self.ports) is not tuple or len(self.ports) != 2 or self.ports[0] is self.ports[1]):
            raise ValueError('Invalid OT756 UART controller shape/clock')
        multiplier = clock_multiplier(self.machine.profile)
        irq = self.machine.board.interrupts; containers = []
        for index,p in enumerate(self.ports):
            self._validate_configuration(index)
            if (type(p) is not dict or set(p) != PORT_FIELDS or type(p['armed']) is not bool
                    or type(p['timed_out']) is not bool or any(not self._integer(p[k]) for k in COUNTS)
                    or p['clock_units'] > self.last_ticks*PHASE_SCALE*multiplier
                    or type(p['errors']) is not int or not 0 <= p['errors'] <= 15):
                raise ValueError('Invalid OT756 UART port shape/scalars')
            for key,limit in (('tx',16),('rx',16),('wire',WIRE_CAPACITY),('output',WIRE_CAPACITY)):
                q = p[key]
                if (type(q) is not deque or q.maxlen != limit or len(q) > limit
                        or any(type(v) is not int or not 0 <= v <= 255 for v in q)):
                    raise ValueError('Invalid OT756 UART bounded byte queue')
                containers.append(q)
            for key,limit in (('tx_shift',255),('rx_latch',255),('line',255),('divisor',65535)):
                if p[key] is not None and (type(p[key]) is not int or not 0 <= p[key] <= limit):
                    raise ValueError('Invalid OT756 UART optional byte/framing')
            for key in ('tx_due','rx_due','timeout_due'):
                if p[key] is not None and (type(p[key]) is not int or p[key] <= p['clock_units']):
                    raise ValueError('Invalid OT756 UART pending wire phase')
            if ((p['tx_due'] is None) != (p['tx_shift'] is None)
                    or (p['rx_due'] is None) != (not p['wire'])
                    or p['tx'] and p['tx_shift'] is None
                    or p['rx'] and not p['timed_out'] and p['timeout_due'] is None
                    or (p['line'] is None) != (p['divisor'] is None)
                    or p['line'] is None and any(p[k] for k in ('tx','rx','wire'))
                    or p['line'] is not None and p['line']&0x81
                    or len(p['tx']) > (16 if p['line'] is not None and p['line']&16 else 1)
                    or len(p['rx']) > (16 if p['line'] is not None and p['line']&16 else 1)
                    or (p['rx_latch'] is None) != (p['rx_consumed'] == 0)
                    or p['timed_out'] and (not p['rx'] or p['timeout_due'] is not None)
                    or p['timeout_due'] is not None and not p['rx']
                    or p['tx_enqueued'] != p['tx_started']+len(p['tx'])
                    or p['tx_started'] != p['tx_completed']+int(p['tx_shift'] is not None)
                    or p['tx_completed'] != p['tx_drained']+p['tx_dropped']+len(p['output'])
                    or p['rx_accepted'] != p['rx_arrived']+len(p['wire'])
                    or p['rx_arrived'] != p['rx_consumed']+p['rx_overruns']+len(p['rx'])):
                raise ValueError('Invalid OT756 UART byte/phase accounting')
            if p['line'] is not None:
                duration=self._framing(index)
                if (any(p[k] is not None and p[k] > p['clock_units']+duration for k in ('tx_due','rx_due'))
                        or p['timeout_due'] is not None and p['timeout_due'] > p['clock_units']+CHAR_SCALE*(p['divisor']+1)*32):
                    raise ValueError('Invalid OT756 UART remaining wire phase')
            first = 24+2*index; state = self._levels(index)
            expected = (bool(state&10),bool(state&4)) if p['armed'] else (False,False)
            for n in range(2):
                if (irq.owners.get(first+n) != (OWNERS[index][n] if p['armed'] else None)
                        or bool(irq.causes&(1<<(first+n))) != expected[n]):
                    raise ValueError('Invalid OT756 UART IRQ owner/level join')
            if not p['armed'] and (any(p[k] for k in COUNTS) or any(p[k] for k in ('tx','rx','wire','output'))
                    or any(p[k] is not None for k in ('tx_shift','tx_due','rx_due','timeout_due','line','divisor','rx_latch'))
                    or p['errors'] or p['timed_out']):
                raise ValueError('Dormant OT756 UART owns live wire state')
        if len(set(map(id,containers))) != len(containers):
            raise ValueError('Aliased OT756 UART byte queues')

    def _preflight(self, address, width, direction, value=None):
        self._image()
        if type(address) is not int or type(width) is not int or width != 1 or not self.handles(address):
            self._fail('only known byte-wide native registers')
        index = 0 if address < BASES[1] else 1; offset = address-BASES[index]
        m = self.machine; cpu = m.cpu; op = SITES.get(cpu.reg(15))
        if (getattr(m.board,'uart',None) is not self or m.remapped is not True
                or m.pending is not None or cpu.cpsr&0x3F != 0x33 or op is None
                or op[:2] != (direction,offset)
                or cpu.reg(op[2]) != BASES[index]+(op[5] if len(op)>5 else 0)
                or op[4].startswith('irda-') and index != 1):
            self._fail('original native driver, actual bank/width or live board owner')
        lease = m.device_transaction
        if lease is not None and (direction != 'write' or type(lease) is not tuple or len(lease) != 3
                or lease[0] is not m.board or (lease[1],lease[2]) != (address,address+1)
                or type(lease[1]) is not int or type(lease[2]) is not int):
            self._fail('foreign architectural bus transaction')
        if direction == 'write' and (type(value) is not int or not 0 <= value <= 255
                or value != cpu.reg(op[3])&255): self._fail('original stored low byte')
        try:self.validate_state()
        except ValueError as error:self._fail(str(error))
        if any(p['armed'] for p in self.ports) and (self.last_ticks,self.last_epoch) != (m.board.timers.elapsed_ticks,m.board.timers.epochs):
            self._fail('architectural access at an unobserved board epoch')
        lib = m.rom_library; lib._image()
        self._code(lib)
        state = 0x031645E8+index*0x10DC
        lib._ram(state,0x10DC,'UART original driver state')
        if m.u32(state) != BASES[index]:self._fail('native channel-to-bank publication')
        sp=cpu.reg(13)
        lib._ram(0x2D30,6,'UART native current task/IRQ depth')
        depth=m.read(0x2D35,1)[0]
        if op[4] == 'irq':
            frame=0x40 if cpu.reg(15) >= 0x14058 else 0x30
            if not self.ports[index]['armed']:self._fail('native IRQ before UART activation')
            self._irq_frames(lib,sp,frame,depth)
            if m.u32(sp+frame-4) != 0x214:
                self._fail('original UART dispatcher return')
            if frame == 0x40:
                if (m.u32(sp+0x20) != index or cpu.reg(7) != state
                        or m.u32(sp+0x34) != (0x03B71991 if index == 0 else 0x03B7199D)):
                    self._fail('native TX IRQ saved channel/state/wrapper')
            elif (m.u32(sp+0x10) != index or cpu.reg(5) != state
                    or m.u32(sp+0x24) != (0x14049 if index == 0 else 0x14055)):
                self._fail('native RX IRQ wrapper/captured channel/state')
        elif op[4]=='buffered_tx' and depth:
            # Native deferred callbacks can call this same producer on the
            # dispatcher stack. Its own saved channel/frame remain consumed
            # inputs; an unrelated task's ordinary stack is never substituted.
            if sp&3 or not 0x3BEFC <= sp < sp+0x30 <= 0x3C2F8:
                self._fail('buffered transmitter outside bounded IRQ workspace')
            lib._ram(sp,0x30,'UART deferred TX frame')
            if m.u32(sp+0x18)!=index or cpu.reg(4)!=state:
                self._fail('native deferred transmitter saved channel/state')
        elif op[4]=='empty' and depth:
            from .timers import Timers
            # Original bank0 A expiry calls B716B0 from its IRQ21 handler.
            # The helper saves8B over the handler's24B workspace; the ARM
            # return frame still belongs to the interrupted task/IRQ level.
            self._irq_frames(lib,sp,0x20,depth)
            lib._ram(0x03163D80,9,'UART native bank0 slot/selection')
            irq=m.board.interrupts;timer=m.board.timers
            if (type(timer) is not Timers or timer._machine is not m
                    or not self.ports[index]['armed'] or cpu.reg(14)!=0x03B42119
                    or m.u32(sp)!=0x03163D88 or m.u32(sp+4)!=0x03B42119
                    or m.u32(sp+0x1C)!=0x214
                    or (cpu.reg(0),cpu.reg(4),cpu.reg(6),cpu.reg(7))
                        !=(state,0x03163D80,0x06009000,0x03163D88)
                    or not cpu.reg(5)&2 or m.read(0x03163D88,1)[0]!=index
                    or m.read(0x03163D82+4*index,1)!=b'\0'
                    or m.u32(0x3C35C)!=0x03B420B1
                    or irq.owners.get(21)!='bank0-comparator'
                    or not irq.causes&(1<<21) or not timer.bank_status&2):
                self._fail('original bank0 IRQ21 empty-helper frame/slot/cause')
            try:timer.validate_live()
            except ValueError as error:self._fail(str(error))
        else:
            tcb = m.u32(0x2D30)
            if not 0x1A3C <= tcb < 0x26BC or (tcb-0x1A3C)%0x40: self._fail('ordinary native TCB')
            lib._ram(tcb,0x40,'UART native TCB')
            base,size = m.u32(tcb+0x18),m.u32(tcb+0x1C)
            lib._ram(base,size,'UART actual task stack')
            frame={'open':0x40,'opened':0x40,'config':0x38,'tx':0x18,
                   'close':0x18,'busy':4,'empty':8,'buffered_tx':0x30,
                   'irda-enable':0x28,'irda-close':0x10,'flush_rx':8,
                   'modem':0x18,'opened-modem':0x48}[op[4]]
            if (depth or sp&3 or not base+4 <= sp < sp+frame <= base+size
                    or m.u32(base+size-0xC) != 0x03B80EF3): self._fail('native task allocation/stack lifetime')
            if op[4] in ('open','opened') and (m.u32(sp+0x20) != index
                    or (cpu.reg(4),cpu.reg(5),cpu.reg(6)) != (state,index,index)):
                self._fail('original channel-open initialized frame')
            if op[4]=='irda-enable' and (m.u32(sp+4)!=1 or cpu.reg(4)!=1):
                self._fail('original channel1 IrDA enabled handle/frame')
            if op[4]=='irda-close' and cpu.reg(5)!=1:
                self._fail('original channel1 IrDA close handle')
            if op[4].startswith('irda-') and not all(BASES[1]+o in m.board.configuration for o in CONFIG_OFFSETS):
                self._fail('IrDA programming before complete native UART configuration')
            if op[4]=='buffered_tx' and (m.u32(sp+0x18)!=index or cpu.reg(4)!=state):
                self._fail('original buffered transmitter saved channel/state')
            if op[4]=='flush_rx' and (cpu.reg(1)!=index*0x10DC or cpu.reg(2)!=0x031645E8):
                self._fail('original receive-flush channel stride/state table')
            if op[4]=='modem':
                expected = 0x03B77A73 if cpu.reg(15)==0x03B49004 else 0x03B77A7F
                if index!=0 or cpu.reg(4)!=0 or cpu.reg(14)!=expected:
                    self._fail('original UART0 modem query channel/caller')
                from .native_sdk_memory import caller
                caller(lib,m.u32(sp+0x14),0x03B77A50)
            if op[4]=='opened-modem' and (index!=0 or cpu.reg(14)!=0x03B71B07
                    or m.u32(sp+4)!=0x03B71B07 or m.u32(sp)!=state
                    or m.u32(sp+0x28)!=0 or (cpu.reg(5),cpu.reg(6))!=(0,0)):
                self._fail('original UART0 open parent/helper modem frame')
        return index,offset

    def read(self, address, width):
        index,offset = self._preflight(address,width,'read');p = self.ports[index]
        if offset == 24:
            return ((0x10 if not p['rx'] else 0) | (0x20 if len(p['tx']) >= (16 if p['line'] is not None and p['line']&16 else 1) else 0)
                    | (8 if p['tx'] or p['tx_shift'] is not None else 0)
                    | (0x40 if len(p['rx']) == (16 if p['line'] is not None and p['line']&16 else 1) else 0))
        if offset == 0:
            if not p['rx']:
                if SITES[self.machine.cpu.reg(15)][4]=='flush_rx':
                    # Virtual bus sample only at the proved discard-first
                    # loop. Original B49190 overwrites R3 before any use; no
                    # FIFO byte, receive accounting or IRQ is manufactured.
                    return 0 if p['rx_latch'] is None else p['rx_latch']
                self._fail('empty RX data read')
            value = p['rx'].popleft();p['rx_latch'] = value;p['rx_consumed'] += 1
            p['timed_out'] = False
            p['timeout_due'] = (p['clock_units']+CHAR_SCALE*(p['divisor']+1)*32 if p['rx'] else None)
            self._sync(index);return value
        if offset == 4:return p['errors']
        if offset == 28:return self._levels(index)
        if offset == 32:self._fail('IrDA prescale readback is not proved')
        return self._register(index,offset)

    def write(self, address, width, value):
        index,offset = self._preflight(address,width,'write',value);p = self.ports[index]
        if offset == 24:self._fail('FLAGS is read-only')
        if offset == 0:
            line,divisor = self._legacy_framing(index)
            capacity = 16 if line&16 else 1
            if len(p['tx']) >= capacity:self._fail('full TX FIFO write')
            if not self._enabled(index):self._fail('TX while UART disabled')
            self._activate(index)
            # Old disconnected archives have no hardware latch. Only this
            # genuine first DATA store adopts their complete native framing.
            p['line'],p['divisor'] = line,divisor
            p['tx'].append(value&((1<<(5+((p['line']>>5)&3)))-1));p['tx_enqueued'] += 1
            self._start(index)
        elif offset == 4:
            if value:self._fail('unsupported receive error clear value')
            p['errors'] = 0
        elif offset == 28:
            if value:self._fail('unsupported modem acknowledgement value')
            # No virtual modem transitions are supplied; RX/TX are level sources.
        else:
            if offset == 20 and value&0x84 or offset == 8 and value&0x81:
                self._fail('unsupported loopback/break/stick/low-power mode')
            if offset == 32 and (index != 1 or value != 6):
                self._fail('native IrDA prescale requires stored byte6')
            if offset == 20:
                old = self._register(index,20)
                kind=SITES[self.machine.cpu.reg(15)][4]
                expected = ((old&0xF9)+(2 if kind=='irda-enable' else 0) if kind.startswith('irda-')
                            else old|0x79 if self.machine.cpu.reg(15) == 0x03B71AFE else old&0xFE)
                if value != expected:self._fail('original CONTROL read/modify/write')
                if value&1 and not all(BASES[index]+o in self.machine.board.configuration for o in CONFIG_OFFSETS):
                    self._fail('enable before complete native byte configuration')
            if offset in (8,12,16):
                before = {16:(20,),12:(20,16),8:(20,16,12)}[offset]
                if not all(BASES[index]+o in self.machine.board.configuration for o in before):
                    self._fail('native byte configuration prefix')
            divisor = (value<<8|self._register(index,16)) if offset == 12 else self._register(index,12)<<8|self._register(index,16)
            if offset == 8 and (any(p[k] for k in ('tx','rx','wire')) or p['tx_shift'] is not None):
                if (value,divisor) != (p['line'],p['divisor']):self._fail('framing changes buffered traffic')
            self._activate(index)
            self.machine.board.configuration[address] = value
            if offset == 8:p['line'],p['divisor'] = value,divisor
            if offset == 20 and value&1:self._start(index)
        self._sync(index)

    def receive(self, index, data):
        if type(index) is not int or index not in (0,1) or not isinstance(data,(bytes,bytearray)):
            raise ValueError('OT756 UART receive requires a port index and bytes')
        self._image();self.validate_state();p = self.ports[index]
        if not self._enabled(index):return 0
        if self.machine.pending is not None or self.machine.device_transaction is not None:
            self._fail('host receive during architectural work')
        framing = self._legacy_framing(index)
        self._admission_clock()
        count = min(len(data),WIRE_CAPACITY-len(p['wire']))
        if count:
            self._activate(index);p['line'],p['divisor'] = framing
            p['wire'].extend(data[:count]);p['rx_accepted'] += count;self._start(index);self._sync(index)
        return count

    def drain_tx(self, index, count):
        if type(index) is not int or index not in (0,1) or type(count) is not int or count < 0:
            raise ValueError('OT756 UART transmit drain requires a bounded byte count')
        self.validate_state();p = self.ports[index];count = min(count,len(p['output']))
        value = bytes(p['output'].popleft() for _ in range(count));p['tx_drained'] += count
        return value

    def advance(self, ticks, epoch):
        from .uart_host import enabled as forced
        if (not self._integer(ticks) or not self._integer(epoch) or ticks < self.last_ticks
                or epoch < self.last_epoch or (ticks == self.last_ticks) != (epoch == self.last_epoch)):
            self._fail('actual positive board clock required')
        if (ticks,epoch) != (self.machine.board.timers.elapsed_ticks,self.machine.board.timers.epochs):
            self._fail('wire observer must use the actual board epoch')
        delta = ticks-self.last_ticks
        if not delta:return
        # Queues are bounded and there is no historical journal: full scalar,
        # phase and owner checks are also the atomic epoch preflight.
        try:self.validate_state()
        except ValueError as error:self._fail(str(error))
        mask = self.machine.board.requested_clock_mask
        if type(mask) is not int or not 0 <= mask <= 0xFFFF:self._fail('invalid requested clock bitmap')
        for index,p in enumerate(self.ports):
            if not p['armed'] or not self._enabled(index) or not (
                    mask&(1<<(2+index)) or forced(self.machine,index)):continue
            end = p['clock_units']+delta*PHASE_SCALE*clock_multiplier(self.machine.profile)
            while True:
                due = [p[k] for k in ('tx_due','rx_due','timeout_due') if p[k] is not None]
                if not due or min(due) > end:break
                now = min(due);p['clock_units'] = now
                if p['tx_due'] == now:
                    if len(p['output']) == WIRE_CAPACITY:p['output'].popleft();p['tx_dropped'] += 1
                    p['output'].append(p['tx_shift']);p['tx_shift'] = p['tx_due'] = None;p['tx_completed'] += 1
                if p['rx_due'] == now:
                    value = p['wire'].popleft();p['rx_due'] = None;p['rx_arrived'] += 1
                    capacity = 16 if p['line']&16 else 1
                    if len(p['rx']) == capacity:p['rx_overruns'] += 1;p['errors'] |= 4
                    else:p['rx'].append(value&((1<<(5+((p['line']>>5)&3)))-1))
                    p['timed_out'] = False;p['timeout_due'] = now+CHAR_SCALE*(p['divisor']+1)*32
                if p['timeout_due'] == now:p['timeout_due'] = None;p['timed_out'] = bool(p['rx'])
                self._start(index,now)
            p['clock_units'] = end;self._sync(index)
        self.last_ticks,self.last_epoch = ticks,epoch

    def summary(self):
        result = dict(policy=POLICY,last_ticks=self.last_ticks,last_epoch=self.last_epoch,
            ports=[dict(index=i,base=BASES[i],armed=p['armed'],tx_queued=len(p['tx']),
                rx_queued=len(p['rx']),wire_queued=len(p['wire']),tx_output=len(p['output']),
                tx_completed=p['tx_completed'],rx_consumed=p['rx_consumed'],rx_overruns=p['rx_overruns'],
                interrupt_state=self._levels(i)) for i,p in enumerate(self.ports)],
            native_at='Original firmware Wired AT service; no host command parser',
            timing='virtual divisor/frame-scaled board ticks')
        multiplier = clock_multiplier(self.machine.profile)
        if multiplier != 1:
            result['clock_multiplier'] = multiplier
        return result
