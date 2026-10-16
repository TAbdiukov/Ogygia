"""Owned byte-lane policies in the exact original copied NOR writer.

ARM7 odd LDRH is UNPREDICTABLE. Two discarded lanes receive virtual zero;
one queued-payload lane receives only its consumed byte. These are scoped
software compatibility choices, not recovered silicon load semantics. Native
merges, flags, commands, status polls and returns still execute normally.
"""
from collections import deque
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-owned-nor-byte-lanes-and-markers-v3'
PC, OPCODE, CALLER = 0x3C57A, 0x8800, 0x03B70342
PREFIX_PC, PREFIX_OPCODE = 0x3C54A, 0x8BC9
PAYLOAD_PC, PAYLOAD_OPCODE = 0x3C580, 0x8809
TAIL_KIND = 'count1-tail-discard'
PREFIX_KIND = 'odd-target-prefix-discard'
PAYLOAD_KIND = 'odd-buffer-payload-byte'
NEW_MARKER_KIND = 'count1-new-index-marker-discard'
OLD_MARKER_KIND = 'count1-old-index-marker-discard'
MARKER_RETURNS = {0x03B6DF55: NEW_MARKER_KIND, 0x03B6DF81: OLD_MARKER_KIND}
MARKER_KINDS = (NEW_MARKER_KIND, OLD_MARKER_KIND)
CASES = {PC: (OPCODE, TAIL_KIND, 0), PREFIX_PC: (PREFIX_OPCODE, PREFIX_KIND, 1),
         PAYLOAD_PC: (PAYLOAD_OPCODE, PAYLOAD_KIND, 1)}
COPY_BASE, COPY_RAW, COPY_SIZE = 0x3C418, 0x7FF844, 0x54C
ALLOC_HEADER, ALLOC_SIZE = COPY_BASE-0x10, COPY_SIZE+0x10
STACK_BASE, STACK_SIZE, ENTRY, PROFILE = 0x0314DB38, 0x3E8, 0x03B6EFBD, 0x03B8496C
FRAME_SIZE, FRAME_READ_SIZE, BUFFER_OFFSET = 0xC8, 0x68, 0xC4
BULK_FRAME_SIZE = 0x224
BULK_FRAME_WORDS = {0x2C: 0x3C501, 0x34: 0x0316154C, 0x3C: 0x03B70347,
                    0x40: 1, 0x54: 0x03B702B7, 0x64: 0x03B6DEFD,
                    0x134: 0x03B6FD79, 0x1E4: 0x03B7F3D7, 0x204: 0x03B6F121}
PAYLOAD_LRS = (0x3C7E9, 0x3C89B)
QUEUE_POINTER = 0x03161594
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
BULK_CODE_SPANS = ((0x03B6FCB8, 0xB6FCB8, 0x128),
                   (0x03B7F38C, 0xB7F38C, 0xBC),
                   (0x03B6EFBC, 0xB6EFBC, 0x21C),
                   (0x14C6C, 0xFD41C8, 0xC0),
                   (0x03B6B494, 0xB6B494, 0x10),
                   (0x03B71CD8, 0xB71CD8, 0x23C))
BULK_HISTORY_FIELDS = {'initial_buffer', 'original_count', 'remaining', 'original_target',
                       'queue', 'allocation', 'capacity', 'node', 'node_capacity',
                       'handle', 'operation'}
MARKER_HISTORY_FIELDS = {'marker_index', 'old_index', 'new_index', 'table_offset',
                         'item_bytes', 'nibble_count', 'request_offset', 'outer_return'}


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

    def _slot_capacity(self, pointer):
        """Immutable slot geometry only; never inspect a retired guest lease."""
        data = getattr(getattr(self.machine, 'firmware', None), 'data', None)
        if type(data) not in (bytes, bytearray) or len(data) < 0xB83F3C:
            return None
        profile = data[0xB83F1C:0xB83F3C]
        classes = profile[2]
        pool = int.from_bytes(profile[0x14:0x18], 'little')
        end = pool+int.from_bytes(profile[0x18:0x1C], 'little')
        capacities = int.from_bytes(profile[8:12], 'little')-0x03000000
        quantities = int.from_bytes(profile[12:16], 'little')-0x03000000
        if (classes != 28 or pool != 0x03002324 or end != 0x0312EEA8
                or not 0 <= capacities < capacities+4*classes <= len(data)
                or not 0 <= quantities < quantities+classes <= len(data)):
            return None
        cursor, selected = pool+classes*0x14, None
        for index in range(classes):
            capacity = int.from_bytes(data[capacities+4*index:capacities+4*index+4], 'little')
            quantity = data[quantities+index]
            if capacity <= 0 or capacity & 3 or not quantity:
                return None
            first, last = cursor+4, cursor+quantity*(capacity+4)
            if first <= pointer < last and (pointer-first) % (capacity+4) == 0:
                selected = capacity
            cursor = last
        return selected if cursor+4 == end else None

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

    def _task_owner(self, size):
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = cpu.reg(13), self._word(0x2D30)
        if (self._word(0x660) != 0x1A3C or self._word(0x664) != 0x32 or self._word(0x668) != 0x40
                or not 0x1A3C <= tcb < 0x1A3C+0x32*0x40 or (tcb-0x1A3C) % 0x40
                or not self._ram(tcb, 0x40) or sp & 3
                or self._word(tcb+0x18) != STACK_BASE or self._word(tcb+0x1C) != STACK_SIZE
                or self._word(STACK_BASE) != ENTRY or cpu.reg(10) != STACK_BASE
                or not STACK_BASE <= sp < sp+size <= STACK_BASE+STACK_SIZE
                or not self._ram(sp, size)
                or sp < COPY_BASE+COPY_SIZE and COPY_BASE < sp+size):
            self._fail('current native100A TCB/profile/stack/full frame ownership')
        return sp, tcb

    def _task_frame(self):
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(FRAME_SIZE)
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

    def _bulk_source(self, sp, tcb, frame, initial, count, queue):
        """Prove the still-linked request and native pool slots; no payload read."""
        machine = self.machine
        from .rom_library import RomLibrary
        library = getattr(machine, 'rom_library', None)
        if (type(library) is not RomLibrary or library.machine is not machine
                or library.nor is not machine.flash):
            self._fail('bulk native allocator helper ownership')
        allocation, handle = initial-0x18, self._word(QUEUE_POINTER)
        if (initial & 3 or queue != initial-0x10 or not self._ram(handle, 0x24)
                or handle & 3 or not self._ram(allocation, 0x18+count)):
            self._fail(f'bulk source extent: B={initial:#x}, Q={queue:#x}, '
                       f'A={allocation:#x}, count={count:#x}, H={handle:#x}')
        owner = machine.read(handle, 0x24)
        word = lambda offset: int.from_bytes(owner[offset:offset+4], 'little')
        half = lambda offset: int.from_bytes(owner[offset:offset+2], 'little')
        node = word(0x10)
        if (half(0x1E) != handle & 0xFFFF or half(0x20) != ~handle & 0xFFFF
                or not 1 <= half(0x1C) <= 0xFF or node & 3 or not self._ram(node, 0xC)):
            self._fail(f'bulk queue handle/head: H={handle:#x}, N={node:#x}, '
                       f'signatures={[half(0x1E), half(0x20)]}, outstanding={half(0x1C)}')
        node_data = machine.read(node, 0xC)
        body_length = int.from_bytes(machine.read(allocation+4, 2), 'little')
        # Q+0xE/0xF are outside the consumed header. In particular, Q+0xF
        # is the discarded prefix operand and must not be sampled by this assist.
        header = machine.read(queue, 0xE)
        operation = header[0xC]
        # These request fields are forwarded unchanged by the original main,
        # router and FCB8 caller into DDCC's consumed arguments.
        frame_word = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        request_args = (int.from_bytes(header[4:8], 'little'),
                        int.from_bytes(header[8:10], 'little'), operation, header[0xD])
        native_args = tuple(frame_word(offset) for offset in (0x120, 0x138, 0x1E0, 0x148))
        if (int.from_bytes(node_data[4:8], 'little') != allocation
                or body_length != 0x10+count or operation not in (2, 8)
                or request_args != native_args):
            self._fail(f'bulk live head/request: N={node:#x}, '
                       f'N.block={int.from_bytes(node_data[4:8], "little"):#x}, '
                       f'A={allocation:#x}, length={body_length:#x}, operation={operation:#x}, '
                       f'Qargs={request_args}, frameargs={native_args}')
        try:
            capacity = library._table_allocation(allocation, 0x18+count, handle, sp)
            node_capacity = library._table_allocation(node, 0xC, handle, sp)
        except Trap as error:
            self._fail(f'bulk live allocations A={allocation:#x}, N={node:#x}, '
                       f'count={count:#x}: {error}')
        overlap = lambda a, b: a[0] < b[1] and b[0] < a[1]
        from .machine import COPY_RANGES
        exclusions = [(STACK_BASE, STACK_BASE+STACK_SIZE), (tcb, tcb+0x40),
                      (handle, handle+0x24), (0x03161590, 0x031615B4),
                      (0x03169D98, 0x03169E10), (COPY_BASE, COPY_BASE+COPY_SIZE)]
        exclusions += [(start, start+size) for start, _, size in COPY_RANGES]
        slots = ((allocation-4, allocation+capacity+4), (node-4, node+node_capacity+4))
        if (overlap((allocation, allocation+capacity), (node, node+node_capacity))
                or any(overlap(slot, other) for slot in slots for other in exclusions)):
            self._fail('bulk allocation metadata/payload overlaps live frame/owner/code')
        # These bytes are metadata only; retired journal entries never retain
        # or revalidate this live lease after the native consumer frees it.
        ownership = dict(handle=owner, node=node_data, queue=header,
                         body_length=body_length,
                         allocation_header=machine.read(allocation-4, 4),
                         allocation_trailer=machine.read(allocation+capacity, 4),
                         node_header=machine.read(node-4, 4),
                         node_trailer=machine.read(node+node_capacity, 4))
        return dict(allocation=allocation, capacity=capacity, node=node,
                    node_capacity=node_capacity, handle=handle, operation=operation,
                    ownership=ownership)

    def _bulk_frame(self, kind):
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(BULK_FRAME_SIZE)
        data = machine.firmware.data
        for address, raw, size in BULK_CODE_SPANS:
            if machine.read(address, size) != data[raw:raw+size]:
                self._fail(f'bulk original caller/receiver identity at {address:#x}')
        frame = machine.read(sp, BULK_FRAME_SIZE)
        word = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        initial, count, queue = word(0x114), word(0x13C), word(0x220)
        buffer, remaining, original_target = word(0x24), word(0x28), word(0x1C)
        length = int.from_bytes(frame[0x21C:0x21E], 'little')
        if (any(word(offset) != value for offset, value in BULK_FRAME_WORDS.items())
                or word(0x38) != initial or word(0x30) != original_target
                or not original_target & 1 or initial & 3
                or not 2 <= count <= 0xFFEE or count & 1 or length != count
                or queue != initial-0x10 or not 1 <= remaining <= count
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail(f'bulk ancestor/frame: S={sp:#x}, B0={initial:#x}, B={buffer:#x}, '
                       f'N={count:#x}, R={remaining:#x}, T={original_target:#x}, Q={queue:#x}, '
                       f'returns={[word(k) for k in (0x64,0x134,0x1E4,0x204)]}')
        target, consumed = cpu.reg(5), count-remaining
        if kind == PREFIX_KIND:
            if (consumed != 0 or buffer != initial or target != original_target-1
                    or cpu.reg(14) != CALLER+5 or cpu.reg(1) != buffer-0x1F
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF):
                self._fail('bulk first odd-target prefix registers/progress')
        elif (not consumed or not consumed & 1 or not remaining & 1
              or buffer != initial+consumed or target != original_target+consumed
              or cpu.reg(1) != buffer or cpu.reg(14) not in PAYLOAD_LRS):
            self._fail(f'bulk consumed-byte progress: consumed={consumed:#x}, '
                       f'B={buffer:#x}, T={target:#x}, LR={cpu.reg(14):#x}')
        source = self._bulk_source(sp, tcb, frame, initial, count, queue)
        payload = machine.read(buffer, 1)[0]
        if kind == PREFIX_KIND:
            if cpu.reg(0) != payload << 8:
                self._fail('bulk aligned first payload byte/temporary changed')
        elif (cpu.reg(0) & 0xFFFFFF
              or remaining > 1 and cpu.reg(0) != machine.read(buffer+1, 1)[0] << 24):
            self._fail('bulk original preceding aligned-load payload lane changed')
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame, payload=payload,
                    initial_buffer=initial, original_count=count, remaining=remaining,
                    original_target=original_target, queue=queue, **source)

    def _marker_frame(self, kind):
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(BULK_FRAME_SIZE)
        for address, raw, size in BULK_CODE_SPANS:
            if machine.read(address, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'marker original caller/receiver identity at {address:#x}')
        # The extent belongs to the complete native call chain. Its two local
        # words at C0..C7 are not ownership fields: C4 alone is the marker,
        # while the odd LDRH at C5 would sample unused padding. Never read it.
        frame = (machine.read(sp, 0xC0)+bytes(8)
                 + machine.read(sp+0xC8, BULK_FRAME_SIZE-0xC8))
        word = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        half = lambda offset: int.from_bytes(frame[offset:offset+2], 'little')
        initial, count, queue = word(0x114), word(0x13C), word(0x220)
        target, buffer = cpu.reg(5), sp+BUFFER_OFFSET
        old, new = word(0x5C), word(0x60)
        base, item_bytes, nibbles, offset = word(0x11C), half(0xD8), half(0xDA), word(0x4C)
        outer = word(0x64)
        if (any(word(k) != value for k, value in BULK_FRAME_WORDS.items() if k != 0x64)
                or MARKER_RETURNS.get(outer) != kind
                or word(0x20) != 0 or word(0x28) != 1
                or word(0x1C) != target or word(0x30) != target
                or word(0x24) != buffer or word(0x38) != buffer
                or not 2 <= count <= 0xFFEE or count & 1 or half(0x21C) != count
                or initial & 3 or queue != initial-0x10
                or not 0 <= old < min(nibbles, 0x100) or not 0 < new < min(nibbles, 0x100)
                or old == new or word(0x50) != new or word(0x58) != new//2
                or word(0xC8) != (nibbles+1)//2 or word(0xCC) != old//2
                or word(0x120) != offset or word(0x10C) != offset
                or not 0 <= offset < offset+count <= item_bytes):
            self._fail(f'marker frame/index/header: S={sp:#x}, return={outer:#x}, '
                       f'old/new={old:#x}/{new:#x}, base={base:#x}, '
                       f'item/nibbles={item_bytes:#x}/{nibbles:#x}, offset/N={offset:#x}/{count:#x}, '
                       f'B0={initial:#x}, Q={queue:#x}')
        from .flash import BASE, VOLUME_END
        index = new if kind == NEW_MARKER_KIND else old
        expected = (0x1F if index % 2 == 0 else 0xF1) if kind == NEW_MARKER_KIND else (
            0x0F if index % 2 == 0 else 0xF0)
        if (base < 4 or BASE+base+(nibbles+1)//2+item_bytes*nibbles > VOLUME_END
                or target != BASE+base+index//2 or target & 1
                or cpu.reg(0) != buffer+1 or cpu.reg(1) != 0
                or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF
                or cpu.reg(6) != 1 or cpu.reg(7) != 0 or cpu.reg(14) != CALLER+5):
            self._fail(f'marker even-target/register contract: return={outer:#x}, '
                       f'index={index:#x}, T={target:#x}, expectedT={BASE+base+index//2:#x}')
        source = self._bulk_source(sp, tcb, frame, initial, count, queue)
        payload = machine.read(buffer, 1)[0]
        if payload != expected:
            self._fail(f'marker mask/index tuple: return={outer:#x}, index={index:#x}, '
                       f'payload={payload:#x}, expected={expected:#x}')
        # DF81's error branch uses the NEW index instead. Distinct indices
        # either select different target bytes or opposite-parity masks within
        # one byte, so this exact OLD tuple cannot admit that error branch.
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame, payload=payload,
                    initial_buffer=initial, original_count=count, remaining=1,
                    original_target=target, queue=queue, marker_index=index,
                    old_index=old, new_index=new, table_offset=base, item_bytes=item_bytes,
                    nibble_count=nibbles, request_offset=offset, outer_return=outer, **source)

    def prepare(self, address, width):
        if type(address) not in (int, float) or address not in CASES:
            return None
        machine, cpu = self.machine, self.machine.cpu
        opcode, kind, register = CASES[address]
        if (type(address) is not int or type(width) is not int or width != 2
                or cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33
                or machine.read(address, 2) != opcode.to_bytes(2, 'little')
                or getattr(machine, 'nor_byte_tail', None) is not self):
            self._fail('only the original Thumb/SVC byte-lane PC/opcode is owned')
        operand = cpu.reg(0) if kind == TAIL_KIND else cpu.reg(1)+(0x1E if kind == PREFIX_KIND else 0)
        # The same instructions also perform ordinary aligned loads. In
        # particular, 57A is aligned during the admitted bulk write, and 580
        # is aligned in the original count1-tail route. Leave those native.
        if not operand & 1:
            return None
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
        if kind == TAIL_KIND:
            # Only the two separately proved later callers select marker
            # contracts. The original DEC3/count1 path retains its old guard.
            sp, _ = self._task_owner(FRAME_SIZE)
            kind = MARKER_RETURNS.get(self._word(sp+0x64), kind)
        if kind in MARKER_KINDS:
            context = self._marker_frame(kind)
            target = context['target']
        elif kind == TAIL_KIND:
            sp, tcb, target, buffer, frame, payload = self._task_frame()
            if (cpu.reg(14) != CALLER+5 or cpu.reg(0) != buffer+1 or cpu.reg(1) != 0
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF
                    or cpu.reg(6) != 1 or cpu.reg(7) != 0):
                self._fail('exact first count1 even-target/odd-local-load native register path')
            context = dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame, payload=payload)
        else:
            context = self._bulk_frame(kind)
            target = context['target']
        from .flash import BASE, VOLUME_END
        geometry = self._word(0x502C)
        if geometry != GEOMETRY or target & 1 or not BASE <= target < target+2 <= VOLUME_END:
            self._fail(f'native software-volume extent: geometry={geometry:#x}, target={target:#x}')
        if kind in (PREFIX_KIND, PAYLOAD_KIND):
            start, count = context['original_target'], context['original_count']
            if not BASE <= start < start+count <= VOLUME_END:
                self._fail(f'bulk original request outside native volume T={start:#x}+{count:#x}')
        return dict(cpu=cpu.snapshot(), kind=kind, pc=address, register=register,
                    result=context['payload'] if kind == PAYLOAD_KIND else 0, **context,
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
        if type(prepared) is not dict or type(prepared.get('pc')) is not int or prepared['pc'] not in CASES:
            self._fail('malformed byte-lane completion packet')
        current = self.prepare(prepared['pc'], 2)
        if not self._same_packet(prepared, current):
            self._fail('CPU/live ownership changed before discarded-load completion')
        cpu = self.machine.cpu
        cpsr = cpu.cpsr
        cpu.set_reg(current['register'], current['result'])
        cpu.branch((current['pc']+2) | 1)
        if cpu.cpsr != cpsr:
            raise AssertionError('OT756 discarded-load completion changed CPSR')
        self.calls += 1
        record = {key: current[key] for key in ('sp', 'tcb', 'target', 'buffer', 'payload')}
        record.update(kind=current['kind'], pc=current['pc'], next_pc=current['pc']+2,
                      caller=CALLER, result=current['result'])
        if current['kind'] != TAIL_KIND:
            record.update((key, current[key]) for key in BULK_HISTORY_FIELDS)
        if current['kind'] in MARKER_KINDS:
            record.update((key, current[key]) for key in MARKER_HISTORY_FIELDS)
        self.history.append(record)
        self.machine.trace('nor_byte_tail', 'discarded_load_completed' if current['kind'] == TAIL_KIND
                           else 'packed_load_completed', policy=POLICY, **record)

    def validate_state(self):
        keys = {'kind', 'pc', 'next_pc', 'caller', 'sp', 'tcb', 'target', 'buffer', 'payload', 'result'}
        from .flash import BASE, VOLUME_END
        if (set(vars(self)) != {'machine', 'firmware', 'calls', 'history'}
                or type(self.calls) is not int or self.calls < 0
                or not isinstance(self.history, deque) or self.history.maxlen != 32
                or len(self.history) != min(self.calls, 32)):
            raise ValueError('Invalid OT756 discarded-load count/history')
        for record in self.history:
            if type(record) is not dict or type(record.get('kind')) is not str or record['kind'] not in (
                    TAIL_KIND, PREFIX_KIND, PAYLOAD_KIND, *MARKER_KINDS):
                raise ValueError('Invalid OT756 retired byte-lane operation kind')
            tail = record['kind'] == TAIL_KIND
            marker = record['kind'] in MARKER_KINDS
            expected_keys = keys if tail else keys | BULK_HISTORY_FIELDS
            if marker:
                expected_keys |= MARKER_HISTORY_FIELDS
            size = FRAME_SIZE if tail else BULK_FRAME_SIZE
            if (set(record) != expected_keys
                    or any(type(value) is not int for key, value in record.items() if key != 'kind')
                    or not (marker and record['pc'] == PC or record['pc'] in CASES
                            and CASES[record['pc']][1] == record['kind'])
                    or record['next_pc'] != record['pc']+2 or record['caller'] != CALLER
                    or not 0 <= record['payload'] <= 0xFF or record['sp'] & 3
                    or not STACK_BASE <= record['sp'] < record['sp']+size <= STACK_BASE+STACK_SIZE
                    or not 0x1A3C <= record['tcb'] < 0x1A3C+0x32*0x40 or (record['tcb']-0x1A3C) % 0x40
                    or record['target'] & 1 or not BASE <= record['target'] < record['target']+2 <= VOLUME_END):
                raise ValueError('Invalid OT756 retired discarded-load record')
            if tail:
                if (record['result'] != 0 or record['payload'] not in (0x7F, 0xF7)
                        or record['buffer'] != record['sp']+BUFFER_OFFSET):
                    raise ValueError('Invalid OT756 retired count1-tail record')
                continue
            n, remaining = record['original_count'], record['remaining']
            initial, original = record['initial_buffer'], record['original_target']
            consumed = n-remaining
            if (initial & 3 or not 2 <= n <= 0xFFEE or n & 1
                    or not marker and (not original & 1 or not BASE <= original < original+n <= VOLUME_END)
                    or record['queue'] != initial-0x10 or record['allocation'] != initial-0x18
                    or not 0 <= record['allocation'] < record['allocation']+record['capacity'] <= 0x100000000
                    or record['capacity'] < 0x18+n or record['node_capacity'] < 0xC
                    or self._slot_capacity(record['allocation']) != record['capacity']
                    or self._slot_capacity(record['node']) != record['node_capacity']
                    or not 1 <= remaining <= n or record['operation'] not in (2, 8)
                    or any(record[key] & 3 for key in ('allocation', 'node', 'handle'))
                    or not all(0x03002324 <= record[key] < 0x0312EEA8 for key in ('allocation', 'node'))
                    or not (0 <= record['handle'] < record['handle']+0x24 <= 0x60000
                            or 0x03000000 <= record['handle'] < record['handle']+0x24 <= 0x033CEBB8)):
                raise ValueError('Invalid OT756 retired bulk ownership scalars')
            overlap = lambda a, b: a[0] < b[1] and b[0] < a[1]
            a = record['allocation'], record['allocation']+record['capacity']
            node = record['node'], record['node']+record['node_capacity']
            h = record['handle'], record['handle']+0x24
            if overlap(a, node) or overlap(a, h) or overlap(node, h):
                raise ValueError('Invalid OT756 retired bulk owner extents')
            if marker:
                old, new = record['old_index'], record['new_index']
                base, item, nibbles = record['table_offset'], record['item_bytes'], record['nibble_count']
                index = new if record['kind'] == NEW_MARKER_KIND else old
                mask = (0x1F if index % 2 == 0 else 0xF1) if record['kind'] == NEW_MARKER_KIND else (
                    0x0F if index % 2 == 0 else 0xF0)
                if (record['buffer'] != record['sp']+BUFFER_OFFSET or remaining != 1
                        or original != record['target'] or record['result'] != 0
                        or not 0 <= old < min(nibbles, 0x100) or not 0 < new < min(nibbles, 0x100)
                        or old == new or record['marker_index'] != index
                        or not 0 < item <= 0xFFFF or not 0 < nibbles <= 0xFFFF
                        or not 0 <= record['request_offset'] < record['request_offset']+n <= item
                        or base < 4 or BASE+base+(nibbles+1)//2+item*nibbles > VOLUME_END
                        or record['target'] != BASE+base+index//2 or record['payload'] != mask
                        or MARKER_RETURNS.get(record['outer_return']) != record['kind']):
                    raise ValueError('Invalid OT756 retired marker index/target/mask tuple')
                continue
            if record['kind'] == PREFIX_KIND:
                valid = (consumed == 0 and record['buffer'] == initial
                         and record['target'] == original-1 and record['result'] == 0)
            else:
                valid = (consumed > 0 and consumed & 1 and remaining & 1
                         and record['buffer'] == initial+consumed
                         and record['target'] == original+consumed and record['result'] == record['payload'])
            if not valid:
                raise ValueError('Invalid OT756 retired bulk progress/result')

    def summary(self):
        return dict(policy=POLICY, calls=self.calls, history=[dict(record) for record in self.history],
                    scope='owned NOR byte lanes plus two even-target index markers; virtual0 or consumed byte only',
                    effects='one temporary and Thumb successor only; native merge/program/status/return remain guest instructions',
                    physical_odd_ldrh='UNPREDICTABLE; no recovered silicon value')
