"""One discarded odd-LDRH result in the original one-byte NOR writer.

ARM7 odd LDRH is UNPREDICTABLE. Virtual zero here supplies no padding bytes:
the original count1 merge overwrites every result bit and all derived flags
before a branch consumes them. The remaining writer and NOR protocol execute
normally; this is neither a function return nor a flash completion.
"""
from collections import deque
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-count1-nor-tail-discarded-ldrh-zero-v1'
PC, OPCODE, CALLER = 0x3C57A, 0x8800, 0x03B70342
COPY_BASE, COPY_RAW, COPY_SIZE = 0x3C418, 0x7FF844, 0x54C
ALLOC_HEADER, ALLOC_SIZE = COPY_BASE-0x10, COPY_SIZE+0x10
STACK_BASE, STACK_SIZE, ENTRY, PROFILE = 0x0314DB38, 0x3E8, 0x03B6EFBD, 0x03B8496C
FRAME_SIZE, FRAME_READ_SIZE, BUFFER_OFFSET = 0xC8, 0x68, 0xC4
GEOMETRY = 0x03B84E30
POINTERS = ((0x033C12E8, COPY_BASE | 1), (0x033C12E4, (COPY_BASE+0x4A) | 1),
            (0x033C12EC, (COPY_BASE+0xE8) | 1), (0x033C12F0, (COPY_BASE+0x4E8) | 1))
CASE_FRAME_WORDS = {0x20: 0, 0x28: 1, 0x2C: 0x3C501, 0x34: 0x0316154C,
                    0x3C: 0x03B70347, 0x40: 1, 0x54: 0x03B702B7, 0x64: 0x03B6DEC3}
# All extents are explicit; the upper mapping is used only for these spans.
CODE_SPANS = ((0x03B6DDCC, 0xB6DDCC, 0x4BC),
              (0x03B70284, 0xB70284, 0x40), (0x03B70304, 0xB70304, 0x5C),
              (0x03B6AD94, 0xB6AD94, 8),
              (0x03B479B2, 0xB479B2, 0xF4), (0x03B47C50, 0xB47C50, 0x88),
              (0x03B6AA14, 0xB6AA14, 0x350),
              (GEOMETRY, 0xB84E30, 0x1C), (PROFILE, 0xB8496C, 0x10),
              (0x03B486C8, 0xB486C8, 4))


class NorByteTail:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Host identity cache, omitted by StateGraph.
        self.calls = 0
        self.history = deque(maxlen=32)

    def _fail(self, reason):
        raise Trap(f'OT756 discarded NOR-tail load: {reason}; {self.machine.context()}')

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
            self._fail(f'ownership word outside ordinary RAM at {address:#x}')
        return int.from_bytes(self.machine.read(address, 4), 'little')

    def _image_nor(self):
        from .flash import BASE, BANK_SIZE, NorFlash
        from .flash_execute import FlashExecute
        machine = self.machine
        image, nor = getattr(machine, 'firmware', None), getattr(machine, 'flash', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = (type(image) is FirmwareImage and type(data) is bytes
                     and type(raw) is bytes and data is raw)
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 6
                or any(current is not old for current, old in
                       zip((image, data, raw, immutable, nor, getattr(nor, '_baseline', None)), cached))):
            self._fail('image/raw/NOR backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes
                        and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256
                    or type(nor) is not NorFlash or type(nor._baseline) is not bytes
                    or nor._baseline != raw[:BANK_SIZE] or nor.firmware_sha256 != IMAGE_SHA256):
                self._fail('unsupported actual image/NOR identity')
            self.firmware = (image, data, raw, immutable, nor, nor._baseline)
        if (type(nor) is not NorFlash or nor.mode != 'array' or nor.phase is not None
                or nor.phase_address is not None or nor.pending is not None
                or type(nor.firmware_sha256) is not str or nor.firmware_sha256 != IMAGE_SHA256
                or machine.device_transaction is not None or type(nor.read_only) is not bool
                or type(nor.status) is not int or not 0 <= nor.status <= 0xFF
                or nor.status_address is not None and (type(nor.status_address) is not int
                    or nor.status_address & 1 or not BASE <= nor.status_address < BASE+BANK_SIZE)
                or type(nor.completed_operations) is not int or nor.completed_operations < 0
                or type(nor.unlocked) is not set
                or any(type(index) is not int or not 0 <= index < 54 for index in nor.unlocked)):
            self._fail('requires owned idle ARRAY NOR, unchanged protection and no foreign bus lease')
        view = getattr(machine, 'flash_execute', None)
        if (type(view) is not FlashExecute or view.machine is not machine
                or view._mapped_flash is not nor or view._canonical is not nor._baseline):
            self._fail('physical MMIO/execute-view NOR owner changed')
        if machine.remapped is not True:
            self._fail('native selected-code copy lifetime is not active')
        try:
            view.assert_clean()
        except ValueError as error:
            self._fail(f'protected NOR still owns unfinished bus work: {error}')
        for address, offset, size in CODE_SPANS:
            if self.machine.read(address, size) != data[offset:offset+size]:
                self._fail(f'original caller/allocator/profile identity at {address:#x}')
        # Protected original header selects four functions and the whole copied
        # blob. The header size includes16bytes absent from the0x54C blob.
        if machine.read(0x02FFF800, 0x44) != data[0x7FF800:0x7FF844]:
            self._fail('selected FT17 algorithm header/pointer identity')
        if machine.read(COPY_BASE, COPY_SIZE) != data[COPY_RAW:COPY_RAW+COPY_SIZE]:
            self._fail(f'live selected algorithm copy differs at {COPY_BASE:#x}+{COPY_SIZE:#x}')
        observed = {address: self._word(address) for address, _ in POINTERS}
        header = [self._word(ALLOC_HEADER+offset) for offset in (0, 4, 8, 12)]
        if (any(observed[address] != pointer for address, pointer in POINTERS)
                or self._word(0x3C404) != ALLOC_HEADER
                or header != [0x80000000 | ALLOC_SIZE, 0, COPY_BASE+COPY_SIZE, ALLOC_HEADER]
                or self._word(COPY_BASE+COPY_SIZE+4) != ALLOC_HEADER):
            self._fail(f'selected pointers/cache allocation changed: pointers={observed}, header={header}')
        return nor

    def _task_frame(self):
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = cpu.reg(13), self._word(0x2D30)
        if (self._word(0x660) != 0x1A3C or self._word(0x664) != 0x32 or self._word(0x668) != 0x40
                or not 0x1A3C <= tcb < 0x1A3C+0x32*0x40 or (tcb-0x1A3C) % 0x40
                or not self._ram(tcb, 0x40) or sp & 3
                or self._word(tcb+0x18) != STACK_BASE or self._word(tcb+0x1C) != STACK_SIZE
                or self._word(STACK_BASE) != ENTRY or cpu.reg(10) != STACK_BASE
                or not STACK_BASE <= sp < sp+FRAME_SIZE <= STACK_BASE+STACK_SIZE
                or not self._ram(sp, FRAME_SIZE)
                or sp < COPY_BASE+COPY_SIZE and COPY_BASE < sp+FRAME_SIZE):
            self._fail('current native100A TCB/profile/stack/full frame ownership')
        # Snapshot only actual call frames. The separately bounded four-byte
        # local slot has one consumed payload byte; its padding is never read.
        frame = machine.read(sp, FRAME_READ_SIZE)
        words = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        buffer, target = sp+BUFFER_OFFSET, cpu.reg(5)
        if (any(words(offset) != value for offset, value in CASE_FRAME_WORDS.items())
                or words(0x1C) != target or words(0x30) != target
                or words(0x24) != buffer or words(0x38) != buffer
                or buffer & 3 or not self._ram(buffer, 4)):
            self._fail('native one-byte nibble writer argument/return/local-slot frame')
        payload = machine.read(buffer, 1)[0]
        if payload not in (0x7F, 0xF7):
            self._fail(f'only original nibble-tail masks7F/F7 are owned, saw {payload:#x}')
        return sp, tcb, target, buffer, frame, payload

    def prepare(self, address, width):
        if address != PC:
            return None
        machine, cpu = self.machine, self.machine.cpu
        if (type(address) is not int or type(width) is not int or width != 2
                or cpu.reg(15) != PC or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(14) != CALLER+5 or machine.read(PC, 2) != OPCODE.to_bytes(2, 'little')
                or getattr(machine, 'nor_byte_tail', None) is not self):
            self._fail('only the original Thumb/SVC discarded-load PC/opcode/caller is owned')
        try:
            self.validate_state()
        except ValueError as error:
            self._fail(f'invalid retired-assist journal: {error}')
        nor = self._image_nor()
        from .interrupts import InterruptController, SOURCE_MASK
        from .timers import Timers
        irq, timer = machine.board.interrupts, machine.board.timers
        if (type(irq) is not InterruptController or type(timer) is not Timers
                or type(irq.depth) is not int or irq.depth != 0
                or type(irq.initialization_control) is not int or irq.initialization_control != 0
                or type(irq.fiq_selection) is not int or irq.fiq_selection != 0
                or any(type(value) is not int or not 0 <= value <= SOURCE_MASK
                       for value in (irq.mask, irq.causes))):
            self._fail('native controller/gate ownership changed')
        try:
            timer.validate_state()
        except ValueError as error:
            self._fail(f'existing counter ownership changed: {error}')
        sp, tcb, target, buffer, frame, payload = self._task_frame()
        from .flash import BASE, VOLUME_END
        geometry = self._word(0x502C)
        if geometry != GEOMETRY or target & 1 or not BASE <= target < target+2 <= VOLUME_END:
            self._fail(f'native software-volume extent: geometry={geometry:#x}, target={target:#x}')
        if (cpu.reg(0) != buffer+1 or cpu.reg(1) != 0 or cpu.reg(2) != 0 or cpu.reg(3) != 1
                or cpu.reg(4) != 0xFFFF or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail('exact first count1 even-target/odd-local-load native register path')
        return dict(cpu=cpu.snapshot(), frame=frame, sp=sp, tcb=tcb, target=target,
                    buffer=buffer, payload=payload,
                    protection=dict(read_only=nor.read_only, unlocked=tuple(sorted(nor.unlocked)),
                                    completed_operations=nor.completed_operations,
                                    status=nor.status, status_address=nor.status_address))

    @classmethod
    def _same_packet(cls, left, right):
        if type(left) is not type(right):
            return False
        if type(right) is dict:
            return (all(type(key) is str for key in left) and left.keys() == right.keys()
                    and all(cls._same_packet(left[key], value) for key, value in right.items()))
        if type(right) in (list, tuple):
            return len(left) == len(right) and all(cls._same_packet(a, b) for a, b in zip(left, right))
        return left == right

    def apply(self, prepared):
        current = self.prepare(PC, 2)
        if not self._same_packet(prepared, current):
            self._fail('CPU/live ownership changed before discarded-load completion')
        cpu = self.machine.cpu
        cpsr = cpu.cpsr
        cpu.set_reg(0, 0)
        cpu.branch((PC+2) | 1)
        if cpu.cpsr != cpsr:
            raise AssertionError('OT756 discarded-load completion changed CPSR')
        self.calls += 1
        record = {key: current[key] for key in ('sp', 'tcb', 'target', 'buffer', 'payload')}
        record.update(pc=PC, next_pc=PC+2, caller=CALLER, result=0)
        self.history.append(record)
        self.machine.trace('nor_byte_tail', 'discarded_load_completed', policy=POLICY, **record)

    def validate_state(self):
        keys = {'pc', 'next_pc', 'caller', 'sp', 'tcb', 'target', 'buffer', 'payload', 'result'}
        from .flash import BASE, VOLUME_END
        if (set(vars(self)) != {'machine', 'firmware', 'calls', 'history'}
                or type(self.calls) is not int or self.calls < 0
                or not isinstance(self.history, deque) or self.history.maxlen != 32
                or len(self.history) != min(self.calls, 32)):
            raise ValueError('Invalid OT756 discarded-load count/history')
        for record in self.history:
            if (type(record) is not dict or set(record) != keys
                    or any(type(value) is not int for value in record.values())
                    or record['pc'] != PC or record['next_pc'] != PC+2 or record['caller'] != CALLER
                    or record['result'] != 0 or record['payload'] not in (0x7F, 0xF7)
                    or record['sp'] & 3 or record['buffer'] != record['sp']+BUFFER_OFFSET
                    or not STACK_BASE <= record['sp'] < record['sp']+FRAME_SIZE <= STACK_BASE+STACK_SIZE
                    or not 0x1A3C <= record['tcb'] < 0x1A3C+0x32*0x40 or (record['tcb']-0x1A3C) % 0x40
                    or record['target'] & 1 or not BASE <= record['target'] < record['target']+2 <= VOLUME_END):
                raise ValueError('Invalid OT756 retired discarded-load record')

    def summary(self):
        return dict(policy=POLICY, calls=self.calls, history=[dict(record) for record in self.history],
                    scope='virtual0 for one discarded count1 NOR-tail LDRH result; original load does not execute',
                    effects='r0 and Thumb successor only; native merge/program/status/return remain guest instructions',
                    physical_odd_ldrh='UNPREDICTABLE; no recovered silicon value')
