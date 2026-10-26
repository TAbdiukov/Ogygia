"""General FT17 byte lanes in the exact original copied NOR writer.

ARM7 odd LDRH is UNPREDICTABLE. Discarded lanes receive virtual zero;
consumed lanes receive only their actual payload byte. These are scoped
software compatibility choices, not recovered silicon load semantics. Native
merges, flags, commands, status polls and returns still execute normally.
"""
from collections import deque
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-general-ft17-byte-lanes-v7'
GENERAL_FAMILY = 'writer-abi'
GENERAL_HISTORY_KEYS = {'family', 'kind', 'pc', 'next_pc', 'sp', 'lr', 'cpsr',
    'original_target', 'target', 'buffer', 'remaining', 'operand', 'program_mode',
    'register', 'payload', 'result'}
PC, OPCODE, CALLER = 0x3C57A, 0x8800, 0x03B70342
FIRST_PC, FIRST_OPCODE = 0x3C540, 0x8800
PREFIX_PC, PREFIX_OPCODE = 0x3C54A, 0x8BC9
PAYLOAD_PC, PAYLOAD_OPCODE = 0x3C580, 0x8809
FIRST_KIND = 'odd-target-first-payload-byte'
TAIL_KIND = 'count1-tail-discard'
PREFIX_KIND = 'odd-target-prefix-discard'
PAYLOAD_KIND = 'odd-buffer-payload-byte'
UPPER_KIND = 'consumed-upper-byte'
LEGACY_FAMILY = 'legacy-count1-tail'
BULK_FAMILY = 'queued-payload'
INITIAL_FAMILY = 'initial-marker'
NEW_FAMILY = 'new-marker'
OLD_FAMILY = 'old-marker-normal'
SOURCE_RETURNS = {0x03B6DEC3: INITIAL_FAMILY, 0x03B6DEFD: BULK_FAMILY,
                  0x03B6DF55: NEW_FAMILY, 0x03B6DF81: OLD_FAMILY}
MARKER_FAMILIES = (INITIAL_FAMILY, NEW_FAMILY, OLD_FAMILY)
CASES = {PC: (OPCODE, TAIL_KIND, 0), PREFIX_PC: (PREFIX_OPCODE, PREFIX_KIND, 1),
         PAYLOAD_PC: (PAYLOAD_OPCODE, PAYLOAD_KIND, 1),
         FIRST_PC: (FIRST_OPCODE, FIRST_KIND, 0)}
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
META_HISTORY_FIELDS = {'old_index', 'new_index', 'table_offset', 'item_bytes',
                       'nibble_count', 'request_offset', 'outer_return', 'selected_index'}
# Exact original DDCC direct BLs to B70284. The source offset is relative to
# the selected writer's SP. None denotes the backing queued payload/count.
# These are instruction-initialized sources, not fabricated FS results.
RELOCATION_CASES = {
    0x03B6E031: ('ddcc-marker-e031', 0xE2, 1, 0x7F),
    0x03B6E073: ('ddcc-header-e073', 0xDC, 8, None),
    0x03B6E08F: ('ddcc-marker-e08f', 0xE2, 1, 0xFE),
    0x03B6E0F1: ('ddcc-marker-e0f1', 0xC4, 1, 0x7F),
    0x03B6E12D: ('ddcc-payload-e12d', None, None, None),
    0x03B6E17B: ('ddcc-marker-e17b', 0xC4, 1, 0x1F),
    0x03B6E193: ('ddcc-marker-e193', 0xE2, 1, 0x3F),
    0x03B6E1D7: ('ddcc-marker-e1d7', 0xE2, 1, 0x03),
    0x03B6E219: ('ddcc-marker-e219', 0xE2, 1, 0x1F),
    0x03B6E277: ('ddcc-marker-e277', 0xE2, 1, 0x03),
}
RELOCATION_FAMILIES = {case[0]: caller for caller, case in RELOCATION_CASES.items()}
RELOCATION_HISTORY_FIELDS = {'outer_return', 'call_original_buffer', 'call_original_count'}
# Snapshot only consumed ownership words. Local payloads are read separately,
# one consumed byte at a time: E031 must not sample uninitialized E3 padding.
RELOCATION_FRAME_WORDS = (0x0C, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34,
                        0x38, 0x3C, 0x40, 0x4C, 0x50, 0x54, 0x60, 0x64,
                        0x114, 0x120, 0x134, 0x138, 0x13C, 0x148,
                        0x1E0, 0x1E4, 0x204, 0x220)
# EC40 is a different parent/frame, entered only by the original record8
# FCB8 branch. Direct sources are initialized by this exact original body.
EC40_CASES = {
    0x03B6ED0B: ('ec40-marker-ed0b', 0x8E, 1, 0x7F),
    0x03B6ED49: ('ec40-header-ed49', 0x88, 8, None),
    0x03B6ED65: ('ec40-marker-ed65', 0x8E, 1, 0xFE),
    0x03B6EDD5: ('ec40-payload-edd5', None, None, None),
    0x03B6EE21: ('ec40-marker-ee21', 0x8E, 1, 0x3F),
    0x03B6EE5D: ('ec40-zero-ee5d', 0x7C, 4, 0),
    0x03B6EE83: ('ec40-marker-ee83', 0x8E, 1, 0x03),
    0x03B6EE9B: ('ec40-marker-ee9b', 0x8E, 1, 0x1F),
    0x03B6EEF3: ('ec40-marker-eef3', 0x8E, 1, 0x03),
}
EC40_FAMILIES = {case[0]: caller for caller, case in EC40_CASES.items()}
EC40_FRAME_SIZE = 0x1C8
EC40_CODE_SPANS = ((0x03B6EC40, 0xB6EC40, 0x2C8),)
EC40_FRAME_WORDS = (0x0C, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34,
                    0x38, 0x3C, 0x40, 0x4C, 0x50, 0x54, 0x60, 0x64,
                    0xB4, 0xB8, 0xC8, 0xCC, 0xD4, 0xD8, 0xDC, 0xE0,
                    0xE4, 0xEC, 0xF0, 0x164, 0x168, 0x16C, 0x170,
                    0x184, 0x188, 0x18C, 0x1A4, 0x1A8, 0x1AC, 0x1C0, 0x1C4)


RECORD_C_FRAME_SIZE = 0x278
RECORD_C_PARENT_OFFSET = 0x68
RECORD_C_CODE_SPANS = ((0x03B6E288, 0xB6E288, 0x9B8),)
# return: (family, source offset relative writer SP or None, count or None, fixed byte or None, target formula)
RECORD_C_CASES = {
    0x03b6e32d: ('record-c-marker-e32d', 0xe6, 0x1, 0x7f, 'old-marker'),
    0x03b6e37f: ('record-c-header-e37f', 0xe0, 0x8, None, 'old-header'),
    0x03b6e39b: ('record-c-marker-e39b', 0xe6, 0x1, 0xfe, 'old-marker'),
    0x03b6e53b: ('record-c-record-e53b', 0xd8, 0x6, None, 'old-record'),
    0x03b6e66d: ('record-c-marker-e66d', 0xe6, 0x1, 0x7f, 'new-marker'),
    0x03b6e6a7: ('record-c-header-e6a7', 0xe0, 0x8, None, 'new-header'),
    0x03b6e6c3: ('record-c-marker-e6c3', 0xe6, 0x1, 0xfe, 'new-marker'),
    0x03b6e7d9: ('record-c-payload-e7d9', None, None, None, 'payload-head'),
    0x03b6e815: ('record-c-payload-e815', None, None, None, 'payload-short'),
    0x03b6e845: ('record-c-payload-e845', None, None, None, 'payload-cross'),
    0x03b6e883: ('record-c-payload-e883', None, None, None, 'payload-full'),
    0x03b6e8a7: ('record-c-marker-e8a7', 0xe6, 0x1, 0x3f, 'new-marker'),
    0x03b6e8d3: ('record-c-record-e8d3', 0xd0, 0x6, None, 'old-record'),
    0x03b6e907: ('record-c-marker-e907', 0xe6, 0x1, 0x3f, 'old-marker'),
    0x03b6e98d: ('record-c-marker-e98d', 0xe6, 0x1, 0x3, 'indexed-marker'),
    0x03b6e9fd: ('record-c-marker-e9fd', 0xe6, 0x1, 0x1f, 'new-marker'),
    0x03b6ea8d: ('record-c-marker-ea8d', 0xe6, 0x1, 0x3, 'original-marker'),
    0x03b6eabb: ('record-c-marker-eabb', 0xe6, 0x1, 0x1f, 'old-marker'),
    0x03b6eae5: ('record-c-marker-eae5', 0xe6, 0x1, 0x3, 'new-marker'),
    0x03b6eb89: ('record-c-marker-eb89', 0xe6, 0x1, 0x3, 'new-marker'),
    0x03b6ec27: ('record-c-marker-ec27', 0xe6, 0x1, 0x3, 'old-marker'),
}
RECORD_C_FAMILIES = {case[0]: caller for caller, case in RECORD_C_CASES.items()}
RECORD_C_HISTORY_FIELDS = {'outer_return', 'call_original_buffer', 'call_original_count', 'original_target', 'remaining', 'target_base', 'target_offset'}
RECORD_C_REQUEST_FIELDS = {'initial_buffer', 'original_count', 'queue', 'allocation', 'capacity', 'node', 'node_capacity', 'handle', 'operation', 'source_offset'}

# Original duplicate-record scanner: both direct calls write its local03 byte.
# This is a separate bootstrap owner, never a relaxed native100A/queue proof.
BOOTSTRAP_TCB, BOOTSTRAP_BASE, BOOTSTRAP_SIZE = 0x1A3C, 0x26CC, 0x400
BOOTSTRAP_FRAME_SIZE = 0xA8
BOOTSTRAP_CASES = {0x03B7F2AF: 'bootstrap-marker-f2af',
                   0x03B7F31F: 'bootstrap-marker-f31f'}
BOOTSTRAP_FAMILIES = {family: caller for caller, family in BOOTSTRAP_CASES.items()}
BOOTSTRAP_PARENTS = (0x03B70EBD, 0x03B70F05)
BOOTSTRAP_HISTORY_FIELDS = {'outer_return', 'parent_return', 'sector_base',
                            'sector_index', 'record_index'}
BOOTSTRAP_CODE_SPANS = ((0x03B7F17C, 0xB7F17C, 0x1F4),
                        (0x03B70EB0, 0xB70EB0, 0x54),
                        (0x03B6B0FC, 0xB6B0FC, 0x10),
                        (0x15904, 0xFD4E60, 0x2C))


# B7F400 is a different child frame. This first captured origin is the direct
# B70ED0 call; nested scanner calls remain strict until separately proved.
BOOTSTRAP_CHILD_CASES = {0x03B7F459: ('bootstrap-child-mask-f459', 0x74),
                         0x03B7F4C1: ('bootstrap-child-final-f4c1', 0x70)}
BOOTSTRAP_CHILD_FAMILIES = {case[0]: caller for caller, case in BOOTSTRAP_CHILD_CASES.items()}
BOOTSTRAP_CHILD_FRAME_SIZE = 0x118
BOOTSTRAP_CHILD_HISTORY_FIELDS = {'outer_return', 'parent_return', 'record_base',
    'logical_index', 'old_marker', 'record_words', 'table_count', 'completed_operations'}
BOOTSTRAP_CHILD_CODE_SPANS = ((0x03B7F400, 0xB7F400, 0xD4),
                              (0x03B6B10C, 0xB6B10C, 0x10),
                              (0x03B6B14C, 0xB6B14C, 0x10),
                              (0x15930, 0xFD4E8C, 0x20))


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
        from .flash import BASE, BANK_SIZE, NorFlash, UNLOCK_UNITS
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
                or any(type(index) is not int or index not in UNLOCK_UNITS for index in nor.unlocked)):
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

    def _bootstrap_marker_frame(self, address):
        """Only the scanner's native one-byte03 local under the bootstrap TCB."""
        from .frame_clock import BOOTSTRAP_SPANS
        from .flash import BASE
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = cpu.reg(13), self._word(0x2D30)
        if (address != PC or tcb != BOOTSTRAP_TCB or cpu.reg(10) != BOOTSTRAP_BASE
                or self._word(0x660) != BOOTSTRAP_TCB or self._word(0x664) != 0x32
                or self._word(0x668) != 0x40 or not self._ram(tcb, 0x40)
                or self._word(tcb+0x18) != 0 or self._word(tcb+0x1C) != BOOTSTRAP_SIZE
                or sp & 3 or not self._ram(BOOTSTRAP_BASE, BOOTSTRAP_SIZE)
                or not BOOTSTRAP_BASE <= sp < sp+BOOTSTRAP_FRAME_SIZE <= BOOTSTRAP_BASE+BOOTSTRAP_SIZE):
            self._fail('separate native bootstrap TCB/stack/scanner frame ownership')
        for runtime, raw, size in BOOTSTRAP_SPANS + BOOTSTRAP_CODE_SPANS:
            if machine.read(runtime, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'original bootstrap/scanner/caller identity at {runtime:#x}')
        # Native B800F0 records the initial zero bottom-word at TCB+18. The
        # original SP initializer and fixed size cell prove [26CC,2ACC), not
        # [0,400). The reused stack bottom itself is deliberately not read.
        if int.from_bytes(machine.read(0x3260, 4), 'little') != BOOTSTRAP_SIZE:
            self._fail('fixed native bootstrap size changed')
        frame = bytearray(BOOTSTRAP_FRAME_SIZE)
        values = {}
        def value(offset):
            if offset not in values:
                raw = machine.read(sp+offset, 4)
                frame[offset:offset+4] = raw
                values[offset] = int.from_bytes(raw, 'little')
            return values[offset]
        outer, parent = value(0x64), value(0xA4)
        family = BOOTSTRAP_CASES.get(outer)
        inner = {0xC: 0, 0x20: 0, 0x28: 1, 0x2C: 0x3C501,
                 0x34: 0x0316154C, 0x3C: CALLER+5, 0x40: 1,
                 0x44: 0x20000, 0x54: 0x03B702B7}
        if (family is None or parent not in BOOTSTRAP_PARENTS
                or any(value(offset) != expected for offset, expected in inner.items())):
            self._fail('bootstrap scanner direct caller/native writer ancestry changed')
        # P=S+68. The original scanner stores sector base at P+C, keeps the
        # current u16 record index in savedR6, and uses R7=base+8*index.
        sector, sector_index, record_index = value(0x74), value(0x5C), value(0x4C)
        relative = sector+8*record_index
        target, buffer = BASE+relative+6, sp+0x7E
        if (sector % 0x20000 or not 0 <= sector//0x20000 < 54
                or not 0 <= sector_index < 53 or not 0 <= record_index < 0x20000//8
                or value(0x50) != relative or value(0x60) != relative
                or any(value(offset) != target for offset in (0x1C, 0x30))
                or any(value(offset) != buffer for offset in (0x24, 0x38, 0x80))
                or cpu.reg(14) != CALLER+5 or cpu.reg(0) != buffer+1
                or cpu.reg(1) != 0 or cpu.reg(2) != 0 or cpu.reg(3) != 1
                or cpu.reg(4) != 0xFFFF or cpu.reg(5) != target
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail('bootstrap scanner one-byte source/count/record target progress changed')
        # B6B0FC -> copied15904 consumes this exact eight-byte mapping entry
        # and checks XOR(first7)==byte7 before B7F1BC selects its physical block.
        table = self._word(0x03161590)
        if table & 3 or not self._ram(table, 53*8):
            self._fail('bootstrap scanner live sector-table extent changed')
        entry = machine.read(table+8*sector_index, 8)
        checksum = 0
        for byte in entry[:7]:
            checksum ^= byte
        if checksum != entry[7] or sector != entry[6]*0x20000:
            self._fail('bootstrap scanner checked sector mapping differs from its target')
        payload = machine.read(buffer, 1)[0]
        if payload != 3:
            self._fail('bootstrap scanner original local03 marker changed')
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=bytes(frame),
                    payload=payload, kind=TAIL_KIND, family=family, register=0, result=0,
                    outer_return=outer, parent_return=parent, sector_base=sector,
                    sector_index=sector_index, record_index=record_index,
                    table=table, table_entry=entry)

    def _bootstrap_child_frame(self, address):
        """Owned native B7F400 mask/final writes, not a generic bootstrap writer."""
        from .frame_clock import BOOTSTRAP_SPANS
        from .flash import BASE, VOLUME_END
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = cpu.reg(13), self._word(0x2D30)
        if (address != PC or tcb != BOOTSTRAP_TCB or cpu.reg(10) != BOOTSTRAP_BASE
                or self._word(0x660) != BOOTSTRAP_TCB or self._word(0x664) != 0x32
                or self._word(0x668) != 0x40 or not self._ram(tcb, 0x40)
                or self._word(tcb+0x18) != 0 or self._word(tcb+0x1C) != BOOTSTRAP_SIZE
                or sp & 3 or not self._ram(BOOTSTRAP_BASE, BOOTSTRAP_SIZE)
                or not BOOTSTRAP_BASE <= sp < sp+BOOTSTRAP_CHILD_FRAME_SIZE <= BOOTSTRAP_BASE+BOOTSTRAP_SIZE):
            self._fail('separate native bootstrap child frame ownership')
        for runtime, raw, size in BOOTSTRAP_SPANS + BOOTSTRAP_CODE_SPANS + BOOTSTRAP_CHILD_CODE_SPANS:
            if machine.read(runtime, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'original bootstrap child/caller identity at {runtime:#x}')
        frame, values = bytearray(BOOTSTRAP_CHILD_FRAME_SIZE), {}
        def value(offset, size=4):
            key = offset, size
            if key not in values:
                data = machine.read(sp+offset, size)
                frame[offset:offset+size] = data
                values[key] = int.from_bytes(data, 'little')
            return values[key]
        outer, parent = value(0x64), value(0x8C)
        case = BOOTSTRAP_CHILD_CASES.get(outer)
        inner = {0xC: 0, 0x20: 0, 0x28: 1, 0x2C: 0x3C501,
                 0x34: 0x0316154C, 0x3C: CALLER+5, 0x40: 1,
                 0x44: 0x20000, 0x4C: 0x03161590, 0x50: 0x502C,
                 0x54: 0x03B702B7, 0x60: 0x502C}
        if (case is None or parent != 0x03B70ED5
                or any(value(offset) != expected for offset, expected in inner.items())):
            self._fail('bootstrap direct child/native writer ancestry changed')
        family, offset = case
        # U=S+68 is the child's28h frame; Q=S+90 is its caller. Original
        # EC4/EC8/ECC consume Q+7A/+7E/+84, then pass them to B7F400.
        record, old, count = value(0x114), value(0x10E, 1), value(0x10A, 2)
        logical, desired, masked = value(0x68, 1), value(0x70, 1), value(0x74, 1)
        target, buffer = BASE+record+6, sp+offset
        if (record & 7 or not 0 <= record < record+8 <= VOLUME_END-BASE
                or value(0x6C) != record or desired != 3 or old | 1 <= 3
                or masked != old & 0xF3 or value(0x78) != count or value(0x5C) != count
                or value(0x58) != record+6 or not 0 <= logical < 53
                or any(value(k) != target for k in (0x1C, 0x30))
                or any(value(k) != buffer for k in (0x24, 0x38))
                or cpu.reg(14) != CALLER+5 or cpu.reg(0) != buffer+1
                or cpu.reg(1) != 0 or cpu.reg(2) != 0 or cpu.reg(3) != 1
                or cpu.reg(4) != 0xFFFF or cpu.reg(5) != target
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail('bootstrap child original record/mask/count/source arguments changed')
        table = self._word(0x03161590)
        if table & 3 or not self._ram(table, 53*8):
            self._fail('bootstrap child sector-table extent changed')
        entry = machine.read(table+8*logical, 8)
        checksum = 0
        for byte in entry[:7]:
            checksum ^= byte
        if checksum != entry[7] or entry[6] != record//0x20000:
            self._fail('bootstrap child checked physical-sector mapping changed')
        table_count = int.from_bytes(entry[2:4], 'little')
        nor, operations = machine.flash, machine.flash.completed_operations
        # The first mask is bound to the byte actually read from this NOR
        # record, not merely a value satisfying the F3 bit pattern.
        if nor._array(target, 1)[0] != (old if outer == 0x03B7F459 else masked):
            self._fail('bootstrap child original/current NOR marker changed')
        if outer == 0x03B7F4C1:
            previous = self.history[-1] if self.history else None
            required = dict(family='bootstrap-child-mask-f459', sp=sp, tcb=tcb,
                target=target, outer_return=0x03B7F459, parent_return=parent,
                record_base=record, logical_index=logical, old_marker=old, record_words=count)
            if (previous is None or any(previous.get(key) != expected for key, expected in required.items())
                    or operations != previous['completed_operations']+1
                    or table_count != (previous['table_count']+2+(8*count if not old & 1 else 0)) & 0xFFFF):
                self._fail('bootstrap child final03 lacks its completed native mask/counter transaction')
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=bytes(frame),
            payload=masked if outer == 0x03B7F459 else desired,
            kind=TAIL_KIND, family=family, register=0, result=0, outer_return=outer,
            parent_return=parent, record_base=record, logical_index=logical, old_marker=old,
            record_words=count, table_count=table_count, completed_operations=operations,
            table=table, table_entry=entry)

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

    def _bulk_source(self, sp, tcb, frame, initial, count, queue, native_args=None):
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
        if native_args is None:
            native_args = tuple(frame_word(offset) for offset in (0x120, 0x138, 0x1E0, 0x148))
        elif (type(native_args) is not tuple or len(native_args) != 4
                or any(type(value) is not int for value in native_args)):
            self._fail('bulk explicit original request arguments')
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

    def _source_frame(self, address):
        """Four original DDCC source families, with a live queued-request lease."""
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(BULK_FRAME_SIZE)
        for runtime, raw, size in BULK_CODE_SPANS:
            if machine.read(runtime, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'original queued caller/receiver identity at {runtime:#x}')
        # C4 is a separate consumed marker byte only. Never inspect the
        # marker's unused prefix/padding or the queued request's Q+E/F bytes.
        frame = (machine.read(sp, 0xC0)+bytes(8)
                 + machine.read(sp+0xC8, BULK_FRAME_SIZE-0xC8))
        word = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        half = lambda offset: int.from_bytes(frame[offset:offset+2], 'little')
        outer = word(0x64)
        family = SOURCE_RETURNS.get(outer)
        initial, count, queue = word(0x114), word(0x13C), word(0x220)
        old, new = word(0x5C), word(0x60)
        base, item, nibbles = word(0x11C), half(0xD8), half(0xDA)
        offset = word(0x4C)
        if (family is None
                or any(word(k) != value for k, value in BULK_FRAME_WORDS.items() if k != 0x64)
                or word(0x20) != 0 or initial & 3 or queue != initial-0x10
                or not 1 <= count <= 0xFFEF or half(0x21C) != count
                or not 0 <= old < min(nibbles, 0x100) or not 0 < new < min(nibbles, 0x100)
                or old == new or word(0x50) != new or word(0x58) != new//2
                or word(0xC8) != (nibbles+1)//2 or word(0xCC) != old//2
                or word(0x120) != offset or word(0x10C) != offset
                or not 0 <= offset < offset+count <= item
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail(f'queued source/frame/index: S={sp:#x}, return={outer:#x}, '
                       f'B0={initial:#x}, N={count:#x}, Q={queue:#x}, '
                       f'old/new={old:#x}/{new:#x}, item/nibbles={item:#x}/{nibbles:#x}, '
                       f'base/offset={base:#x}/{offset:#x}')
        from .flash import BASE, VOLUME_END
        selected = old if family == OLD_FAMILY else new
        if (base < 4 or BASE+base+(nibbles+1)//2+item*nibbles > VOLUME_END):
            self._fail(f'queued table extent base={base:#x}, item={item:#x}, nibbles={nibbles:#x}')
        if family == BULK_FAMILY:
            original = BASE+base+(nibbles+1)//2+new*item+offset
            original_buffer, call_count = initial, count
            expected_mask = None
        else:
            original, original_buffer, call_count = BASE+base+selected//2, sp+BUFFER_OFFSET, 1
            if family == INITIAL_FAMILY:
                expected_mask = 0xF7 if selected & 1 else 0x7F
            elif family == NEW_FAMILY:
                expected_mask = 0xF1 if selected & 1 else 0x1F
            else:
                expected_mask = 0xF0 if selected & 1 else 0x0F
        buffer, remaining = word(0x24), word(0x28)
        target = cpu.reg(5)
        if (word(0x1C) != original or word(0x30) != original
                or word(0x38) != original_buffer or not 1 <= remaining <= call_count
                or not BASE <= original < original+call_count <= VOLUME_END):
            self._fail(f'original source/target/count tuple family={family}, '
                       f'B/T/N={original_buffer:#x}/{original:#x}/{call_count:#x}, '
                       f'observed B/R/P={buffer:#x}/{remaining:#x}/{target:#x}')
        consumed = call_count-remaining
        if address == PREFIX_PC:
            if (not original & 1 or consumed != 0 or buffer != original_buffer
                    or target != original-1 or word(0xC) != 0xFFFFFFFF
                    or cpu.reg(14) != CALLER+5 or cpu.reg(1) != buffer-0x1F
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF):
                self._fail('original first odd-target prefix registers/progress')
        elif (buffer != original_buffer+consumed or target != original+consumed
                or target & 1 or (consumed & 1) != (original & 1)
                or original & 1 and consumed == 0 or word(0xC) != consumed
                or cpu.reg(14) not in ((CALLER+5,) if consumed == 0 else PAYLOAD_LRS)
                or address == PC and cpu.reg(0) != buffer+1
                or address == PAYLOAD_PC and cpu.reg(1) != buffer):
            self._fail(f'original lane progress family={family}, C={consumed:#x}, '
                       f'B/R/P={buffer:#x}/{remaining:#x}/{target:#x}, LR={cpu.reg(14):#x}')
        source = self._bulk_source(sp, tcb, frame, initial, count, queue)
        payload = machine.read(buffer, 1)[0]
        if expected_mask is not None and payload != expected_mask:
            self._fail(f'marker mask/index tuple family={family}, index={selected:#x}, '
                       f'payload={payload:#x}, expected={expected_mask:#x}')
        # The prefix low lane is erased by ORFF. Otherwise PC/R determine
        # which byte survives the original shifts and count1 ORFF00 mask.
        if address == PREFIX_PC:
            kind, register, result = PREFIX_KIND, 1, 0
            if cpu.reg(0) != payload << 8:
                self._fail('preceding original prefix payload formation changed')
        elif address == PC:
            kind, register = (TAIL_KIND if remaining == 1 else UPPER_KIND), 0
            result = 0 if remaining == 1 else machine.read(buffer+1, 1)[0]
        else:
            kind, register, result = PAYLOAD_KIND, 1, payload
            if (cpu.reg(0) & 0xFFFFFF
                    or remaining > 1 and cpu.reg(0) != machine.read(buffer+1, 1)[0] << 24):
                self._fail('preceding original retained upper payload lane changed')
        # DF81 error selects NEW instead of OLD. With distinct indices, its
        # complete target/mask tuple cannot pass this normal-old contract.
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame, payload=payload,
                    kind=kind, family=family, register=register, result=result,
                    initial_buffer=initial, original_count=count, remaining=remaining,
                    original_target=original, queue=queue, old_index=old, new_index=new,
                    table_offset=base, item_bytes=item, nibble_count=nibbles,
                    request_offset=offset, outer_return=outer, selected_index=selected, **source)

    def _relocation_frame(self, address):
        """Finite original DDCC sources, independent of FS allocator decisions."""
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(BULK_FRAME_SIZE)
        for runtime, raw, size in BULK_CODE_SPANS:
            if machine.read(runtime, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'original queued caller/receiver identity at {runtime:#x}')
        frame = bytearray(BULK_FRAME_SIZE)
        for offset in RELOCATION_FRAME_WORDS:
            frame[offset:offset+4] = machine.read(sp+offset, 4)
        frame[0x21C:0x21E] = machine.read(sp+0x21C, 2)
        frame = bytes(frame)
        word = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        outer = word(0x64)
        case = RELOCATION_CASES.get(outer)
        initial, count, queue = word(0x114), word(0x13C), word(0x220)
        if (case is None
                or any(word(k) != value for k, value in BULK_FRAME_WORDS.items() if k != 0x64)
                or word(0x20) != 0 or initial & 3 or queue != initial-0x10
                or not 1 <= count <= 0xFFEF
                or int.from_bytes(frame[0x21C:0x21E], 'little') != count
                or word(0x4C) != word(0x120)
                or word(0x50) != sp+0xE2 or word(0x60) != sp+0xE2
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail(f'DDCC direct-source frame: S={sp:#x}, return={outer:#x}, '
                       f'B0={initial:#x}, N={count:#x}, Q={queue:#x}, '
                       f'saved source pointer={word(0x60):#x}')
        family, source_offset, fixed_count, fixed_byte = case
        # Check the actual original Thumb BL, in addition to the full caller
        # identity. Delegated mode2/scratch writers have different call frames.
        call = (outer & ~1)-4
        first = int.from_bytes(machine.read(call, 2), 'little')
        second = int.from_bytes(machine.read(call+2, 2), 'little')
        displacement = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if displacement & 0x400000:
            displacement -= 0x800000
        if (first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800
                or call+4+displacement != 0x03B70284):
            self._fail(f'DDCC source return is not its original direct BL at {call:#x}')
        original_buffer = initial if source_offset is None else sp+source_offset
        call_count = count if fixed_count is None else fixed_count
        original, buffer, remaining = word(0x1C), word(0x24), word(0x28)
        target = cpu.reg(5)
        from .flash import BASE, VOLUME_END
        if (word(0x30) != original or word(0x38) != original_buffer
                or not 1 <= remaining <= call_count
                or not BASE <= original < original+call_count <= VOLUME_END
                or not self._ram(original_buffer, call_count)):
            self._fail(f'DDCC original transaction family={family}, '
                       f'B/T/N={original_buffer:#x}/{original:#x}/{call_count:#x}, '
                       f'observed B/R/P={buffer:#x}/{remaining:#x}/{target:#x}')
        consumed = call_count-remaining
        if address == PREFIX_PC:
            if (not original & 1 or consumed != 0 or buffer != original_buffer
                    or target != original-1 or word(0xC) != 0xFFFFFFFF
                    or cpu.reg(14) != CALLER+5 or cpu.reg(1) != buffer-0x1F
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF):
                self._fail('DDCC original first odd-target prefix registers/progress')
        elif (buffer != original_buffer+consumed or target != original+consumed
                or target & 1 or (consumed & 1) != (original & 1)
                or original & 1 and consumed == 0 or word(0xC) != consumed
                or cpu.reg(14) not in ((CALLER+5,) if consumed == 0 else PAYLOAD_LRS)
                or address == PC and cpu.reg(0) != buffer+1
                or address == PAYLOAD_PC and cpu.reg(1) != buffer):
            self._fail(f'DDCC original lane progress family={family}, C={consumed:#x}, '
                       f'B/R/P={buffer:#x}/{remaining:#x}/{target:#x}, LR={cpu.reg(14):#x}')
        source = self._bulk_source(sp, tcb, frame, initial, count, queue)
        payload = machine.read(buffer, 1)[0]
        if fixed_byte is not None and payload != fixed_byte:
            self._fail(f'DDCC initialized source family={family}: '
                       f'saw {payload:#x}, expected {fixed_byte:#x}')
        if address == PREFIX_PC:
            kind, register, result = PREFIX_KIND, 1, 0
            if cpu.reg(0) != payload << 8:
                self._fail('DDCC preceding original prefix payload formation changed')
        elif address == PC:
            kind, register = (TAIL_KIND if remaining == 1 else UPPER_KIND), 0
            result = 0 if remaining == 1 else machine.read(buffer+1, 1)[0]
        else:
            kind, register, result = PAYLOAD_KIND, 1, payload
            if (cpu.reg(0) & 0xFFFFFF
                    or remaining > 1 and cpu.reg(0) != machine.read(buffer+1, 1)[0] << 24):
                self._fail('DDCC preceding original retained upper payload lane changed')
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame, payload=payload,
                    kind=kind, family=family, register=register, result=result,
                    initial_buffer=initial, original_count=count, remaining=remaining,
                    original_target=original, queue=queue, outer_return=outer,
                    call_original_buffer=original_buffer, call_original_count=call_count, **source)

    def _ec40_frame(self, address):
        """Record8 parent: distinct initialized sources and native ancestry."""
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(EC40_FRAME_SIZE)
        for runtime, raw, size in BULK_CODE_SPANS + EC40_CODE_SPANS:
            if machine.read(runtime, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'original EC40 caller/receiver identity at {runtime:#x}')
        # Exclude the source objects at7C..80 and88..90 from the ownership
        # snapshot. In particular initial7F never samples unused byte8F.
        frame = bytearray(EC40_FRAME_SIZE)
        for offset in EC40_FRAME_WORDS:
            frame[offset:offset+4] = machine.read(sp+offset, 4)
        frame[0x162] = machine.read(sp+0x162, 1)[0]
        frame[0x1BC:0x1BE] = machine.read(sp+0x1BC, 2)
        frame = bytes(frame)
        word = lambda offset: int.from_bytes(frame[offset:offset+4], 'little')
        outer = word(0x64)
        case = EC40_CASES.get(outer)
        initial, count, queue = word(0xB4), word(0xE0), word(0x1C0)
        operation = word(0x1AC)
        mode = 8 if operation == 8 else 0
        units = word(0xE4)
        expected_r7 = units if outer == 0x03B6ED0B else sp+0xA0
        inner = {0x20: 0, 0x2C: 0x3C501, 0x34: 0x0316154C,
                 0x3C: 0x03B70347, 0x40: 1, 0x54: 0x03B702B7,
                 0xD4: 0x03B6FDA1, 0x184: 0x03B7F3D7, 0x1A4: 0x03B6F121}
        if (case is None or any(word(k) != value for k, value in inner.items())
                or not 1 <= count <= 0xFFEF or not 1 <= units <= 0xFFFF
                or initial & 3 or queue != initial-0x10
                or word(0x164) != initial or word(0x1C4) != initial
                or word(0x170) != count
                or int.from_bytes(frame[0x1BC:0x1BE], 'little') != count
                or word(0xB8) != sp+0xF8 or frame[0x162] & 0xF != 8
                or word(0xD8) != word(0x168)
                or word(0xDC) != word(0x16C) or word(0xDC) != word(0xCC)
                or any(word(k) != word(0xEC) for k in (0xC8, 0x188, 0x1A8))
                or operation not in (2, 8) or word(0xF0) != mode or word(0x18C) != mode
                or word(0x4C) != sp+0x8E
                or word(0x50) != expected_r7 or word(0x60) != expected_r7
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail(f'EC40 record8 source/frame: S={sp:#x}, return={outer:#x}, '
                       f'B0={initial:#x}, N={count:#x}, Q={queue:#x}, '
                       f'operation={operation:#x}, units={units:#x}')
        family, source_offset, fixed_count, fixed_byte = case
        call = (outer & ~1)-4
        first = int.from_bytes(machine.read(call, 2), 'little')
        second = int.from_bytes(machine.read(call+2, 2), 'little')
        displacement = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if displacement & 0x400000:
            displacement -= 0x800000
        if (first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800
                or call+4+displacement != 0x03B70284
                or outer == 0x03B6EE5D and operation != 8):
            self._fail(f'EC40 original direct call/conditional source at {call:#x}')
        original_buffer = initial if source_offset is None else sp+source_offset
        call_count = count if fixed_count is None else fixed_count
        original, buffer, remaining = word(0x1C), word(0x24), word(0x28)
        target = cpu.reg(5)
        from .flash import BASE, VOLUME_END
        if (word(0x30) != original or word(0x38) != original_buffer
                or not 1 <= remaining <= call_count
                or not BASE <= original < original+call_count <= VOLUME_END
                or not self._ram(original_buffer, call_count)):
            self._fail(f'EC40 original transaction family={family}, '
                       f'B/T/N={original_buffer:#x}/{original:#x}/{call_count:#x}, '
                       f'observed B/R/P={buffer:#x}/{remaining:#x}/{target:#x}')
        consumed = call_count-remaining
        if address == PREFIX_PC:
            if (not original & 1 or consumed != 0 or buffer != original_buffer
                    or target != original-1 or word(0xC) != 0xFFFFFFFF
                    or cpu.reg(14) != CALLER+5 or cpu.reg(1) != buffer-0x1F
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF):
                self._fail('EC40 original first odd-target prefix registers/progress')
        elif (buffer != original_buffer+consumed or target != original+consumed
                or target & 1 or (consumed & 1) != (original & 1)
                or original & 1 and consumed == 0 or word(0xC) != consumed
                or cpu.reg(14) not in ((CALLER+5,) if consumed == 0 else PAYLOAD_LRS)
                or address == PC and cpu.reg(0) != buffer+1
                or address == PAYLOAD_PC and cpu.reg(1) != buffer):
            self._fail(f'EC40 original lane progress family={family}, C={consumed:#x}, '
                       f'B/R/P={buffer:#x}/{remaining:#x}/{target:#x}, LR={cpu.reg(14):#x}')
        source = self._bulk_source(sp, tcb, frame, initial, count, queue,
                                   (word(0xD8), word(0xDC), operation, word(0xEC)))
        payload = machine.read(buffer, 1)[0]
        if fixed_byte is not None and payload != fixed_byte:
            self._fail(f'EC40 initialized source family={family}: '
                       f'saw {payload:#x}, expected {fixed_byte:#x}')
        if address == PREFIX_PC:
            kind, register, result = PREFIX_KIND, 1, 0
            if cpu.reg(0) != payload << 8:
                self._fail('EC40 preceding original prefix payload formation changed')
        elif address == PC:
            kind, register = (TAIL_KIND if remaining == 1 else UPPER_KIND), 0
            result = 0 if remaining == 1 else machine.read(buffer+1, 1)[0]
            if fixed_byte is not None and remaining > 1 and result != fixed_byte:
                self._fail('EC40 original initialized upper source byte changed')
        else:
            kind, register, result = PAYLOAD_KIND, 1, payload
            upper = machine.read(buffer+1, 1)[0] if remaining > 1 else None
            if (cpu.reg(0) & 0xFFFFFF
                    or remaining > 1 and (cpu.reg(0) != upper << 24
                        or fixed_byte is not None and upper != fixed_byte)):
                self._fail('EC40 preceding original retained upper payload lane changed')
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame, payload=payload,
                    kind=kind, family=family, register=register, result=result,
                    initial_buffer=initial, original_count=count, remaining=remaining,
                    original_target=original, queue=queue, outer_return=outer,
                    call_original_buffer=original_buffer, call_original_count=call_count, **source)

    def _record_c_frame(self, address):
        """Native record-C locals or a proved live request slice; no FS result HLE."""
        machine, cpu = self.machine, self.machine.cpu
        sp, tcb = self._task_owner(RECORD_C_FRAME_SIZE)
        for runtime, raw, size in BULK_CODE_SPANS + RECORD_C_CODE_SPANS:
            if machine.read(runtime, size) != machine.firmware.data[raw:raw+size]:
                self._fail(f'original record-C parent/router identity at {runtime:#x}')
        # Only consumed initialized fields enter the prepare/apply lease. In
        # particular the marker's unused high byte and other local records
        # remain unread until their own original calls consume them.
        frame = bytearray(RECORD_C_FRAME_SIZE)
        fields = {}
        def value(offset, size=4):
            key = offset, size
            if key not in fields:
                raw = machine.read(sp+offset, size)
                frame[offset:offset+size] = raw
                fields[key] = int.from_bytes(raw, 'little')
            return fields[key]
        def parent(offset, size=4):
            return value(RECORD_C_PARENT_OFFSET+offset, size)
        inner = {0x20: 0, 0x2C: 0x3C501, 0x34: 0x0316154C,
                 0x3C: 0x03B70347, 0x40: 1, 0x54: 0x03B702B7,
                 0x164: 0x03B6FDC9, 0x214: 0x03B7F3D7,
                 0x234: 0x03B6F121}
        outer = value(0x64)
        case = RECORD_C_CASES.get(outer)
        if (case is None or any(value(k) != v for k, v in inner.items())
                or value(0x1F2, 1) & 0xF != 0xC
                or cpu.reg(6) != 1 or cpu.reg(7) != 0):
            self._fail(f'record-C direct source/native ancestry at {sp:#x}, return={outer:#x}')
        call = (outer & ~1)-4
        first, second = (int.from_bytes(machine.read(call+o, 2), 'little') for o in (0, 2))
        displacement = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if displacement & 0x400000:
            displacement -= 0x800000
        if (first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800
                or call+4+displacement != 0x03B70284):
            self._fail(f'record-C return is not its original direct BL at {call:#x}')
        family, source_at, fixed_count, fixed_byte, target_mode = case
        source_offset, source = 0, {}
        if target_mode in ('old-marker', 'old-header', 'new-marker', 'new-header'):
            old = target_mode.startswith('old-')
            target_base = parent(0x80 if old else 0x84)
            target_offset = parent(0x96 if old else 0x98, 2)
            if target_mode.endswith('-marker'):
                target_offset += 6
        elif target_mode == 'old-record':
            target_base, target_offset = parent(0x80), parent(0x8C)+parent(0x30)
        elif target_mode == 'indexed-marker':
            target_base, target_offset = parent(0x5C), 8*parent(0x74, 2)+6
        elif target_mode == 'original-marker':
            target_base, target_offset = parent(0xE4), parent(0x110, 2)+6
        else:
            initial, count, queue = parent(0xDC), parent(0x108), parent(0x1E8)
            if parent(0x1EC) != initial:
                self._fail('record-C original request/payload arguments differ')
            target_base = parent(0x54)
            if target_mode in ('payload-head', 'payload-short'):
                target_offset = parent(0x38)
                call_count = count if target_mode == 'payload-head' else (parent(0x3C)-target_offset) & 0xFFFF
            elif target_mode in ('payload-cross', 'payload-full'):
                target_offset = 0
                source_offset = parent(0x60)-parent(0x100)
                call_count = ((parent(0xC4)-parent(0x60)) & 0xFFFF
                              if target_mode == 'payload-cross' else parent(0x3C))
            else:
                self._fail('unknown record-C source formula')
            if (not 1 <= count <= 0xFFEF or not 0 <= source_offset
                    or not 1 <= call_count <= count-source_offset):
                self._fail('record-C live request source slice outside its declared extent')
            source = self._bulk_source(sp, tcb, bytes(frame), initial, count, queue,
                       (parent(0x100), parent(0x104), parent(0x1D4), parent(0x114)))
            source.update(initial_buffer=initial, original_count=count, queue=queue,
                          source_offset=source_offset)
        if source_at is not None:
            original_buffer, call_count = sp+source_at, fixed_count
        else:
            original_buffer = initial+source_offset
        from .flash import BASE, VOLUME_END
        original = BASE+target_base+target_offset
        buffer, remaining, target = value(0x24), value(0x28), cpu.reg(5)
        if (not 0 <= target_base <= 0xFFFFFFFF or not 0 <= target_offset <= 0xFFFFFFFF
                or not BASE <= original < original+call_count <= VOLUME_END
                or value(0x1C) != original or value(0x30) != original
                or value(0x38) != original_buffer or not 1 <= remaining <= call_count
                or not self._ram(original_buffer, call_count)):
            self._fail(f'record-C original source/target/count tuple for {family}')
        consumed = call_count-remaining
        if address in (PREFIX_PC, FIRST_PC):
            if (not original & 1 or consumed != 0 or buffer != original_buffer
                    or target != original-1 or value(0xC) != 0xFFFFFFFF
                    or cpu.reg(14) != CALLER+5
                    or address == PREFIX_PC and cpu.reg(1) != buffer-0x1F
                    or address == FIRST_PC and (cpu.reg(0) != buffer or cpu.reg(1) != 0 or not buffer & 1)
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF):
                self._fail('record-C first odd-target byte registers/progress')
        elif (buffer != original_buffer+consumed or target != original+consumed
                or target & 1 or (consumed & 1) != (original & 1)
                or original & 1 and consumed == 0 or value(0xC) != consumed
                or cpu.reg(14) not in ((CALLER+5,) if consumed == 0 else PAYLOAD_LRS)
                or address == PC and cpu.reg(0) != buffer+1
                or address == PAYLOAD_PC and cpu.reg(1) != buffer):
            self._fail('record-C original lane progress changed')
        payload = machine.read(buffer, 1)[0]
        if fixed_byte is not None and payload != fixed_byte:
            self._fail(f'record-C initialized marker changed for {family}')
        if address == FIRST_PC:
            kind, register, result = FIRST_KIND, 0, payload
        elif address == PREFIX_PC:
            kind, register, result = PREFIX_KIND, 1, 0
            if cpu.reg(0) != payload << 8:
                self._fail('record-C preceding original prefix payload formation changed')
        elif address == PC:
            kind, register = (TAIL_KIND if remaining == 1 else UPPER_KIND), 0
            result = 0 if remaining == 1 else machine.read(buffer+1, 1)[0]
        else:
            kind, register, result = PAYLOAD_KIND, 1, payload
            if (cpu.reg(0) & 0xFFFFFF
                    or remaining > 1 and cpu.reg(0) != machine.read(buffer+1, 1)[0] << 24):
                self._fail('record-C preceding original retained upper payload lane changed')
        return dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=bytes(frame),
                    payload=payload, kind=kind, family=family, register=register, result=result,
                    outer_return=outer, call_original_buffer=original_buffer,
                    call_original_count=call_count, original_target=original,
                    remaining=remaining, target_base=target_base, target_offset=target_offset,
                    **source)

    def _legacy_prepare(self, address, width):
        if type(address) not in (int, float) or address not in CASES:
            return None
        machine, cpu = self.machine, self.machine.cpu
        opcode, _, _ = CASES[address]
        if (type(address) is not int or type(width) is not int or width != 2
                or cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33
                or machine.read(address, 2) != opcode.to_bytes(2, 'little')
                or getattr(machine, 'nor_byte_tail', None) is not self):
            self._fail('only the original Thumb/SVC byte-lane PC/opcode is owned')
        operand = cpu.reg(0) if address in (PC, FIRST_PC) else cpu.reg(1)+(0x1E if address == PREFIX_PC else 0)
        if not operand & 1:
            return None  # Ordinary aligned original instructions remain native.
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
        bootstrap = (self._word(0x2D30) == BOOTSTRAP_TCB and cpu.reg(10) == BOOTSTRAP_BASE)
        if bootstrap:
            sp = cpu.reg(13)
            child = (BOOTSTRAP_BASE <= sp < sp+0x68 <= BOOTSTRAP_BASE+BOOTSTRAP_SIZE
                     and self._word(sp+0x64) in BOOTSTRAP_CHILD_CASES)
            context = self._bootstrap_child_frame(address) if child else self._bootstrap_marker_frame(address)
            target = context['target']
        else:
            sp, _ = self._task_owner(FRAME_SIZE)
        if not bootstrap and address == FIRST_PC and self._word(sp+0x64) not in RECORD_C_CASES:
            return None  # Unowned callers retain the shared strict CPU odd-load path.
        if not bootstrap and address == PC and self._word(sp+0x64) == 0x03B6DEC3:
            # Historical exact v1 route, not a generic live-Q proof. New
            # prefix/parity or other source-family paths use full ownership.
            sp, tcb, target, buffer, frame, payload = self._task_frame()
            if (cpu.reg(14) != CALLER+5 or cpu.reg(0) != buffer+1 or cpu.reg(1) != 0
                    or cpu.reg(2) != 0 or cpu.reg(3) != 1 or cpu.reg(4) != 0xFFFF
                    or cpu.reg(6) != 1 or cpu.reg(7) != 0):
                self._fail('exact historical count1 even-target native register path')
            context = dict(sp=sp, tcb=tcb, target=target, buffer=buffer, frame=frame,
                           payload=payload, kind=TAIL_KIND, family=LEGACY_FAMILY, register=0, result=0)
        elif not bootstrap:
            outer = self._word(sp+0x64)
            context = (self._record_c_frame(address) if outer in RECORD_C_CASES else
                       self._ec40_frame(address) if outer in EC40_CASES else
                       self._relocation_frame(address) if outer in RELOCATION_CASES else
                       self._source_frame(address))
            target = context['target']
        from .flash import BASE, VOLUME_END
        geometry = self._word(0x502C)
        if geometry != GEOMETRY or target & 1 or not BASE <= target < target+2 <= VOLUME_END:
            self._fail(f'native software-volume extent: geometry={geometry:#x}, target={target:#x}')
        return dict(cpu=cpu.snapshot(), pc=address, **context,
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

    def _legacy_apply(self, prepared):
        if type(prepared) is not dict or type(prepared.get('pc')) is not int or prepared['pc'] not in CASES:
            self._fail('malformed byte-lane completion packet')
        current = self.prepare(prepared['pc'], 2)
        if not self._same_packet(prepared, current):
            self._fail('CPU/live ownership changed before byte-lane completion')
        cpu = self.machine.cpu
        cpsr = cpu.cpsr
        cpu.set_reg(current['register'], current['result'])
        cpu.branch((current['pc']+2) | 1)
        if cpu.cpsr != cpsr:
            raise AssertionError('OT756 byte-lane completion changed CPSR')
        self.calls += 1
        record = {key: current[key] for key in ('kind', 'family', 'sp', 'tcb', 'target',
                                               'buffer', 'payload', 'result')}
        record.update(pc=current['pc'], next_pc=current['pc']+2, caller=CALLER)
        if current['family'] in BOOTSTRAP_CHILD_FAMILIES:
            record.update((key, current[key]) for key in BOOTSTRAP_CHILD_HISTORY_FIELDS)
        elif current['family'] in BOOTSTRAP_FAMILIES:
            record.update((key, current[key]) for key in BOOTSTRAP_HISTORY_FIELDS)
        elif current['family'] in RECORD_C_FAMILIES:
            case = RECORD_C_CASES[RECORD_C_FAMILIES[current['family']]]
            fields = RECORD_C_HISTORY_FIELDS | (RECORD_C_REQUEST_FIELDS if case[1] is None else set())
            record.update((key, current[key]) for key in fields)
        elif current['family'] != LEGACY_FAMILY:
            fields = (RELOCATION_HISTORY_FIELDS
                      if current['family'] in RELOCATION_FAMILIES or current['family'] in EC40_FAMILIES
                      else META_HISTORY_FIELDS)
            record.update((key, current[key]) for key in BULK_HISTORY_FIELDS | fields)
        self.history.append(record)
        self.machine.trace('nor_byte_tail', 'discarded_load_completed' if current['family'] == LEGACY_FAMILY
                           else 'packed_load_completed', policy=POLICY, **record)

    def _validate_relocation_record(self, record, cases=RELOCATION_CASES, families=RELOCATION_FAMILIES):
        """Typed scalar proof only; never reopen a retired frame or queue."""
        from .flash import BASE, VOLUME_END
        family, kind = record['family'], record['kind']
        outer = families[family]
        _, source_offset, fixed_count, fixed_byte = cases[outer]
        n, remaining = record['original_count'], record['remaining']
        initial, original = record['initial_buffer'], record['original_target']
        call_buffer = initial if source_offset is None else record['sp']+source_offset
        call_count = n if fixed_count is None else fixed_count
        if (initial & 3 or not 1 <= n <= 0xFFEF or record['outer_return'] != outer
                or record['call_original_buffer'] != call_buffer
                or record['call_original_count'] != call_count
                or record['queue'] != initial-0x10 or record['allocation'] != initial-0x18
                or not 0 <= record['allocation'] < record['allocation']+record['capacity'] <= 0x100000000
                or record['capacity'] < 0x18+n or record['node_capacity'] < 0xC
                or self._slot_capacity(record['allocation']) != record['capacity']
                or self._slot_capacity(record['node']) != record['node_capacity']
                or record['operation'] not in (2, 8)
                or any(record[key] & 3 for key in ('allocation', 'node', 'handle'))
                or not all(0x03002324 <= record[key] < 0x0312EEA8 for key in ('allocation', 'node'))
                or not (0 <= record['handle'] < record['handle']+0x24 <= 0x60000
                        or 0x03000000 <= record['handle'] < record['handle']+0x24 <= 0x033CEBB8)
                or not BASE <= original < original+call_count <= VOLUME_END
                or not 1 <= remaining <= call_count
                or fixed_byte is not None and record['payload'] != fixed_byte
                or family == 'ec40-zero-ee5d' and record['operation'] != 8):
            raise ValueError('Invalid OT756 retired DDCC transaction/source/slot scalars')
        overlap = lambda a, b: a[0] < b[1] and b[0] < a[1]
        a = record['allocation'], record['allocation']+record['capacity']
        node = record['node'], record['node']+record['node_capacity']
        h = record['handle'], record['handle']+0x24
        if overlap(a, node) or overlap(a, h) or overlap(node, h):
            raise ValueError('Invalid OT756 retired DDCC owner extents')
        consumed = call_count-remaining
        buffer = record['buffer']
        if kind == PREFIX_KIND:
            valid = (original & 1 and consumed == 0 and buffer == call_buffer
                     and record['target'] == original-1 and record['result'] == 0)
        else:
            valid = (buffer == call_buffer+consumed
                     and record['target'] == original+consumed
                     and (consumed & 1) == (original & 1)
                     and not (original & 1 and consumed == 0))
            if kind == TAIL_KIND:
                valid = valid and remaining == 1 and not buffer & 1 and record['result'] == 0
            elif kind == UPPER_KIND:
                valid = valid and remaining > 1 and not buffer & 1
                if fixed_byte is not None:
                    valid = valid and record['result'] == fixed_byte
            else:
                valid = valid and buffer & 1 and record['result'] == record['payload']
        if not valid:
            raise ValueError('Invalid OT756 retired DDCC byte-lane progress/result')

    def _validate_record_c_record(self, record):
        """Scalar record-C provenance; never reopen retired locals or requests."""
        from .flash import BASE, VOLUME_END
        family, kind = record['family'], record['kind']
        outer = RECORD_C_FAMILIES[family]
        _, source_at, fixed_count, fixed_byte, target_mode = RECORD_C_CASES[outer]
        call_buffer, call_count = record['call_original_buffer'], record['call_original_count']
        original, remaining = record['original_target'], record['remaining']
        target_base, target_offset = record['target_base'], record['target_offset']
        if (record['outer_return'] != outer
                or not 0 <= target_base <= 0xFFFFFFFF or not 0 <= target_offset <= 0xFFFFFFFF
                or original != BASE+target_base+target_offset
                or not 1 <= call_count <= 0xFFEF or not 1 <= remaining <= call_count
                or not BASE <= original < original+call_count <= VOLUME_END
                or fixed_byte is not None and record['payload'] != fixed_byte):
            raise ValueError('Invalid OT756 retired record-C call/target scalars')
        # Preserve the exact width/form of the consumed native offset formula.
        # The live proof derives its operands; the journal retains only their
        # resulting base/offset, never a stale parent-frame or table lease.
        if ((target_mode.endswith('-marker') and target_mode != 'indexed-marker'
                and not 6 <= target_offset <= 0x10005)
                or target_mode.endswith('-header') and not 0 <= target_offset <= 0xFFFF
                or target_mode == 'indexed-marker'
                    and (not 6 <= target_offset <= 8*0xFFFF+6 or (target_offset-6) % 8)
                or target_mode in ('payload-cross', 'payload-full') and target_offset != 0):
            raise ValueError('Invalid OT756 retired record-C target offset formula')
        if source_at is not None:
            if call_buffer != record['sp']+source_at or call_count != fixed_count:
                raise ValueError('Invalid OT756 retired record-C initialized local source')
        else:
            initial, count = record['initial_buffer'], record['original_count']
            source_offset = record['source_offset']
            if (initial & 3 or not 1 <= count <= 0xFFEF
                    or not 0 <= source_offset < count
                    or not 1 <= call_count <= count-source_offset
                    or call_buffer != initial+source_offset
                    or target_mode == 'payload-head' and (source_offset != 0 or call_count != count)
                    or target_mode == 'payload-short' and source_offset != 0
                    or record['queue'] != initial-0x10 or record['allocation'] != initial-0x18
                    or not 0 <= record['allocation'] < record['allocation']+record['capacity'] <= 0x100000000
                    or record['capacity'] < 0x18+count or record['node_capacity'] < 0xC
                    or self._slot_capacity(record['allocation']) != record['capacity']
                    or self._slot_capacity(record['node']) != record['node_capacity']
                    or record['operation'] not in (2, 8)
                    or any(record[key] & 3 for key in ('allocation', 'node', 'handle'))
                    or not all(0x03002324 <= record[key] < 0x0312EEA8 for key in ('allocation', 'node'))
                    or not (0 <= record['handle'] < record['handle']+0x24 <= 0x60000
                            or 0x03000000 <= record['handle'] < record['handle']+0x24 <= 0x033CEBB8)):
                raise ValueError('Invalid OT756 retired record-C request/slice/slot scalars')
            overlap = lambda a, b: a[0] < b[1] and b[0] < a[1]
            allocation = record['allocation'], record['allocation']+record['capacity']
            node = record['node'], record['node']+record['node_capacity']
            handle = record['handle'], record['handle']+0x24
            if overlap(allocation, node) or overlap(allocation, handle) or overlap(node, handle):
                raise ValueError('Invalid OT756 retired record-C request owner extents')
        consumed, buffer = call_count-remaining, record['buffer']
        if kind == FIRST_KIND:
            valid = (original & 1 and consumed == 0 and buffer == call_buffer
                     and buffer & 1 and record['target'] == original-1
                     and record['result'] == record['payload'])
        elif kind == PREFIX_KIND:
            valid = (original & 1 and consumed == 0 and buffer == call_buffer
                     and record['target'] == original-1 and record['result'] == 0)
        else:
            valid = (buffer == call_buffer+consumed
                     and record['target'] == original+consumed
                     and (consumed & 1) == (original & 1)
                     and not (original & 1 and consumed == 0))
            if kind == TAIL_KIND:
                valid = valid and remaining == 1 and not buffer & 1 and record['result'] == 0
            elif kind == UPPER_KIND:
                valid = valid and remaining > 1 and not buffer & 1
                if fixed_byte is not None:
                    valid = valid and record['result'] == fixed_byte
            else:
                valid = valid and buffer & 1 and record['result'] == record['payload']
        if not valid:
            raise ValueError('Invalid OT756 retired record-C byte-lane progress/result')

    def _legacy_validate_state(self):
        keys = {'kind', 'family', 'pc', 'next_pc', 'caller', 'sp', 'tcb', 'target',
                'buffer', 'payload', 'result'}
        from .flash import BASE, VOLUME_END
        if (set(vars(self)) != {'machine', 'firmware', 'calls', 'history'}
                or type(self.calls) is not int or self.calls < 0
                or not isinstance(self.history, deque) or self.history.maxlen != 32
                or len(self.history) != min(self.calls, 32)):
            raise ValueError('Invalid OT756 byte-lane count/history')
        for record in self.history:
            if (type(record) is not dict or type(record.get('kind')) is not str
                    or record['kind'] not in (TAIL_KIND, PREFIX_KIND, PAYLOAD_KIND, UPPER_KIND, FIRST_KIND)
                    or type(record.get('family')) is not str
                    or record['family'] not in (LEGACY_FAMILY, BULK_FAMILY, *MARKER_FAMILIES,
                                                *RELOCATION_FAMILIES, *EC40_FAMILIES, *RECORD_C_FAMILIES,
                                                *BOOTSTRAP_FAMILIES, *BOOTSTRAP_CHILD_FAMILIES)
                    or record['kind'] == FIRST_KIND and record['family'] not in RECORD_C_FAMILIES):
                raise ValueError('Invalid OT756 retired byte-lane family/kind')
            family, kind = record['family'], record['kind']
            legacy = family == LEGACY_FAMILY
            fields = (RELOCATION_HISTORY_FIELDS
                      if family in RELOCATION_FAMILIES or family in EC40_FAMILIES
                      else META_HISTORY_FIELDS)
            child = family in BOOTSTRAP_CHILD_FAMILIES
            bootstrap = family in BOOTSTRAP_FAMILIES or child
            if child:
                expected_keys, size = keys | BOOTSTRAP_CHILD_HISTORY_FIELDS, BOOTSTRAP_CHILD_FRAME_SIZE
            elif bootstrap:
                expected_keys, size = keys | BOOTSTRAP_HISTORY_FIELDS, BOOTSTRAP_FRAME_SIZE
            elif family in RECORD_C_FAMILIES:
                case = RECORD_C_CASES[RECORD_C_FAMILIES[family]]
                expected_keys = keys | RECORD_C_HISTORY_FIELDS
                if case[1] is None:
                    expected_keys |= RECORD_C_REQUEST_FIELDS
                size = RECORD_C_FRAME_SIZE
            else:
                expected_keys = keys if legacy else keys | BULK_HISTORY_FIELDS | fields
                size = FRAME_SIZE if legacy else EC40_FRAME_SIZE if family in EC40_FAMILIES else BULK_FRAME_SIZE
            pc = (FIRST_PC if kind == FIRST_KIND else PREFIX_PC if kind == PREFIX_KIND
                  else PAYLOAD_PC if kind == PAYLOAD_KIND else PC)
            if (set(record) != expected_keys
                    or any(type(value) is not int for key, value in record.items() if key not in ('kind', 'family'))
                    or record['pc'] != pc or record['next_pc'] != pc+2 or record['caller'] != CALLER
                    or not 0 <= record['payload'] <= 0xFF or not 0 <= record['result'] <= 0xFF
                    or record['sp'] & 3
                    or not ((BOOTSTRAP_BASE <= record['sp'] < record['sp']+size <= BOOTSTRAP_BASE+BOOTSTRAP_SIZE
                             and record['tcb'] == BOOTSTRAP_TCB) if bootstrap else
                            STACK_BASE <= record['sp'] < record['sp']+size <= STACK_BASE+STACK_SIZE)
                    or not 0x1A3C <= record['tcb'] < 0x1A3C+0x32*0x40 or (record['tcb']-0x1A3C) % 0x40
                    or record['target'] & 1 or not BASE <= record['target'] < record['target']+2 <= VOLUME_END):
                raise ValueError('Invalid OT756 retired byte-lane record')
            if child:
                outer = BOOTSTRAP_CHILD_FAMILIES[family]
                offset = BOOTSTRAP_CHILD_CASES[outer][1]
                expected = record['old_marker'] & 0xF3 if outer == 0x03B7F459 else 3
                if (kind != TAIL_KIND or record['result'] != 0 or record['payload'] != expected
                        or record['buffer'] != record['sp']+offset or record['outer_return'] != outer
                        or record['parent_return'] != 0x03B70ED5 or record['record_base'] & 7
                        or not 0 <= record['record_base'] < record['record_base']+8 <= VOLUME_END-BASE
                        or not 0 <= record['old_marker'] <= 0xFF or record['old_marker'] | 1 <= 3
                        or not 0 <= record['logical_index'] < 53
                        or not 0 <= record['record_words'] <= 0xFFFF
                        or not 0 <= record['table_count'] <= 0xFFFF
                        or record['completed_operations'] < (1 if outer == 0x03B7F4C1 else 0)
                        or record['target'] != BASE+record['record_base']+6):
                    raise ValueError('Invalid OT756 retired bootstrap child marker scalars')
                continue
            if bootstrap:
                if (kind != TAIL_KIND or record['result'] != 0 or record['payload'] != 3
                        or record['buffer'] != record['sp']+0x7E
                        or record['outer_return'] != BOOTSTRAP_FAMILIES[family]
                        or record['parent_return'] not in BOOTSTRAP_PARENTS
                        or record['sector_base'] % 0x20000
                        or not 0 <= record['sector_base']//0x20000 < 54
                        or not 0 <= record['sector_index'] < 53
                        or not 0 <= record['record_index'] < 0x20000//8
                        or record['target'] != BASE+record['sector_base']+8*record['record_index']+6):
                    raise ValueError('Invalid OT756 retired bootstrap scanner marker scalars')
                continue
            if legacy:
                if (kind != TAIL_KIND or record['result'] != 0 or record['payload'] not in (0x7F, 0xF7)
                        or record['buffer'] != record['sp']+BUFFER_OFFSET):
                    raise ValueError('Invalid OT756 historical count1-tail record')
                continue
            if family in RECORD_C_FAMILIES:
                self._validate_record_c_record(record)
                continue
            if family in RELOCATION_FAMILIES:
                self._validate_relocation_record(record)
                continue
            if family in EC40_FAMILIES:
                self._validate_relocation_record(record, EC40_CASES, EC40_FAMILIES)
                continue
            n, remaining = record['original_count'], record['remaining']
            initial, original = record['initial_buffer'], record['original_target']
            old, new = record['old_index'], record['new_index']
            base, item, nibbles = record['table_offset'], record['item_bytes'], record['nibble_count']
            offset, selected = record['request_offset'], record['selected_index']
            if (initial & 3 or not 1 <= n <= 0xFFEF
                    or not 0 <= old < min(nibbles, 0x100) or not 0 < new < min(nibbles, 0x100)
                    or old == new or not 0 < item <= 0xFFFF or not 0 < nibbles <= 0xFFFF
                    or not 0 <= offset < offset+n <= item
                    or base < 4 or BASE+base+(nibbles+1)//2+item*nibbles > VOLUME_END
                    or SOURCE_RETURNS.get(record['outer_return']) != family
                    or selected != (old if family == OLD_FAMILY else new)
                    or record['queue'] != initial-0x10 or record['allocation'] != initial-0x18
                    or not 0 <= record['allocation'] < record['allocation']+record['capacity'] <= 0x100000000
                    or record['capacity'] < 0x18+n or record['node_capacity'] < 0xC
                    or self._slot_capacity(record['allocation']) != record['capacity']
                    or self._slot_capacity(record['node']) != record['node_capacity']
                    or record['operation'] not in (2, 8)
                    or any(record[key] & 3 for key in ('allocation', 'node', 'handle'))
                    or not all(0x03002324 <= record[key] < 0x0312EEA8 for key in ('allocation', 'node'))
                    or not (0 <= record['handle'] < record['handle']+0x24 <= 0x60000
                            or 0x03000000 <= record['handle'] < record['handle']+0x24 <= 0x033CEBB8)):
                raise ValueError('Invalid OT756 retired queued source/table/slot scalars')
            overlap = lambda a, b: a[0] < b[1] and b[0] < a[1]
            a = record['allocation'], record['allocation']+record['capacity']
            node = record['node'], record['node']+record['node_capacity']
            h = record['handle'], record['handle']+0x24
            if overlap(a, node) or overlap(a, h) or overlap(node, h):
                raise ValueError('Invalid OT756 retired queued owner extents')
            if family == BULK_FAMILY:
                expected_target = BASE+base+(nibbles+1)//2+new*item+offset
                original_buffer, call_count = initial, n
            else:
                expected_target = BASE+base+selected//2
                original_buffer, call_count = record['sp']+BUFFER_OFFSET, 1
                mask = ((0xF7 if selected & 1 else 0x7F) if family == INITIAL_FAMILY else
                        (0xF1 if selected & 1 else 0x1F) if family == NEW_FAMILY else
                        (0xF0 if selected & 1 else 0x0F))
                if record['payload'] != mask:
                    raise ValueError('Invalid OT756 retired marker index/mask')
            if original != expected_target or not BASE <= original < original+call_count <= VOLUME_END:
                raise ValueError('Invalid OT756 retired original target')
            consumed = call_count-remaining
            buffer = record['buffer']
            if not 1 <= remaining <= call_count:
                raise ValueError('Invalid OT756 retired remaining count')
            if kind == PREFIX_KIND:
                valid = (original & 1 and consumed == 0 and buffer == original_buffer
                         and record['target'] == original-1 and record['result'] == 0)
            else:
                valid = (buffer == original_buffer+consumed
                         and record['target'] == original+consumed
                         and (consumed & 1) == (original & 1)
                         and not (original & 1 and consumed == 0))
                if kind == TAIL_KIND:
                    valid = valid and remaining == 1 and not buffer & 1 and record['result'] == 0
                elif kind == UPPER_KIND:
                    valid = valid and remaining > 1 and not buffer & 1
                else:
                    valid = valid and buffer & 1 and record['result'] == record['payload']
            if not valid:
                raise ValueError('Invalid OT756 retired native byte-lane progress/result')

    @staticmethod
    def _ordinary_extent(address, size):
        """Immutable address geometry; usable before saved RAM is mapped."""
        from .machine import LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and type(size) is int and size > 0
                and 0 <= address < address+size <= 0x100000000
                and any(a <= address and address+size <= z for a, z in
                        ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END))))

    @classmethod
    def _source_extent(cls, address, size):
        from .machine import ROM_BASE, ROM_SIZE
        from .flash import BASE, BANK_SIZE
        return (cls._ordinary_extent(address, size)
                or type(address) is int and type(size) is int and size > 0
                   and 0 <= address < address+size <= 0x100000000
                   and any(a <= address and address+size <= z for a, z in
                           ((ROM_BASE, ROM_BASE+ROM_SIZE), (BASE, BASE+BANK_SIZE))))

    def _mapped_span(self, address, size, permissions):
        return any(region.base <= address and address+size <= region.base+region.size
                   and all(p in region.permissions for p in permissions)
                   for region in self.machine.memory.descriptors)

    def _inner_stack(self, sp):
        from .machine import COPY_RANGES
        from .copied_data import COPY_RANGE
        code = [(a, a+n) for a, _, n in COPY_RANGES if (a, _, n) != COPY_RANGE]
        code.append((COPY_BASE, COPY_BASE+COPY_SIZE))
        if (type(sp) is not int or sp & 3 or not self._ordinary_extent(sp, 0x44)
                or not self._mapped_span(sp, 0x44, 'rw')
                or any(sp < z and a < sp+0x44 for a, z in code)):
            self._fail('writer inner frame outside ordinary readable/writable RAM')

    def _source(self, buffer, remaining, byte_at=None):
        from .flash import BASE, BANK_SIZE
        if not self._source_extent(buffer, remaining):
            self._fail('writer current source/count outside bounded RAM, ROM or ARRAY NOR')
        nor_source = BASE <= buffer < buffer+remaining <= BASE+BANK_SIZE
        if not nor_source and not self._mapped_span(buffer, remaining, 'r'):
            self._fail('writer source lacks readable mapping')
        if byte_at is None:
            return None
        # No halfword is read. Discarded padding and earlier consumed bytes are
        # deliberately excluded from the service's memory transactions.
        return (self.machine.flash.read_array_bytes(byte_at, 1)[0] if nor_source
                else self.machine.read(byte_at, 1)[0])

    @classmethod
    def _validate_general_record(cls, record):
        from .flash import BASE, BANK_SIZE
        # A byte-lane result grants no write permission. Let original calls to
        # protected ARRAY addresses reach the flash command/status error path.
        bank_end = BASE + BANK_SIZE
        numbers = GENERAL_HISTORY_KEYS-{'family', 'kind', 'payload'}
        if (type(record) is not dict or set(record) != GENERAL_HISTORY_KEYS
                or record.get('family') != GENERAL_FAMILY
                or type(record.get('family')) is not str or type(record.get('kind')) is not str
                or any(type(record[k]) is not int or not 0 <= record[k] <= 0xFFFFFFFF
                       for k in numbers)):
            raise ValueError('Invalid OT756 general writer journal types/fields')
        r = record
        pc, buffer, remaining = r['pc'], r['buffer'], r['remaining']
        target, original = r['target'], r['original_target']
        if (pc not in CASES or r['next_pc'] != pc+2 or r['register'] != CASES[pc][2]
                or r['program_mode'] in (0, 2) or not r['cpsr'] & 0x20
                or r['cpsr'] & 0x1F not in (0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F)
                or r['sp'] & 3 or not cls._ordinary_extent(r['sp'], 0x44)
                or not 1 <= remaining <= 0xFFFF or not cls._source_extent(buffer, remaining)
                or target & 1 or not BASE <= target < target+2 <= bank_end
                or not BASE <= original < bank_end):
            raise ValueError('Invalid OT756 general writer ABI/extent')
        first = pc in (FIRST_PC, PREFIX_PC)
        consumed = 0 if first else target-original
        if (first and (not original & 1 or target != original-1)
                or not first and (consumed < 0 or consumed & 1 != original & 1
                                  or original & 1 and consumed == 0)
                or buffer < consumed or remaining+consumed > 0xFFFF
                or original+remaining+consumed > bank_end
                or not cls._source_extent(buffer-consumed, remaining+consumed)):
            raise ValueError('Invalid OT756 general writer progress')
        kind = (FIRST_KIND if pc == FIRST_PC else PREFIX_KIND if pc == PREFIX_PC else
                PAYLOAD_KIND if pc == PAYLOAD_PC else TAIL_KIND if remaining == 1 else UPPER_KIND)
        operand = ((buffer-1) & 0xFFFFFFFF if pc == PREFIX_PC else
                   buffer+1 if pc == PC else buffer)
        dead = kind in (PREFIX_KIND, TAIL_KIND)
        if (r['kind'] != kind or r['operand'] != operand or not operand & 1
                or dead and (r['payload'] is not None or r['result'] != 0)
                or not dead and (type(r['payload']) is not int
                    or not 0 <= r['payload'] <= 0xFF or r['result'] != r['payload'])):
            raise ValueError('Invalid OT756 general writer lane/result')

    def validate_state(self):
        """Retired scalars only: never consult current code, mappings or frames."""
        if (set(vars(self)) != {'machine', 'firmware', 'calls', 'history'}
                or type(self.calls) is not int or self.calls < 0
                or type(self.history) is not deque or self.history.maxlen != 32
                or len(self.history) != min(self.calls, 32)
                or any(type(row) is not dict for row in self.history)
                or len({id(row) for row in self.history}) != len(self.history)):
            raise ValueError('Invalid OT756 byte-lane count/history')
        old = []
        for row in self.history:
            if row.get('family') == GENERAL_FAMILY:
                self._validate_general_record(row)
            else:
                old.append(row)
        legacy = type(self).__new__(type(self))
        legacy.machine, legacy.firmware = self.machine, None
        legacy.calls, legacy.history = len(old), deque(old, maxlen=32)
        legacy._legacy_validate_state()

    def prepare(self, address, width):
        if type(address) not in (int, float) or address not in CASES:
            return None
        machine, cpu = self.machine, self.machine.cpu
        if (type(address) is not int or type(width) is not int or width != 2
                or cpu.reg(15) != address or not cpu.cpsr & 0x20
                or cpu.cpsr & 0x1F not in (0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F)
                or getattr(machine, 'nor_byte_tail', None) is not self
                or machine.pending is not None or machine.device_transaction is not None):
            self._fail('known Thumb writer, architectural mode, width or pending owner changed')
        operand = ((cpu.reg(1)+0x1E) & 0xFFFFFFFF if address == PREFIX_PC else
                   cpu.reg(0) if address in (PC, FIRST_PC) else cpu.reg(1))
        if not operand & 1:
            return None  # Aligned halfwords continue in the shared CPU.
        try:
            self.validate_state()
        except ValueError as error:
            self._fail(f'invalid retired-assist journal: {error}')
        nor = self._image_nor()
        if machine.read(address, 2) != CASES[address][0].to_bytes(2, 'little'):
            self._fail('original copied Thumb load opcode changed')
        sp = cpu.reg(13)
        self._inner_stack(sp)
        values = {offset: int.from_bytes(machine.read(sp+offset, 4), 'little')
                  for offset in (0x1C, 0x24, 0x28, 0x40)}
        buffer, remaining, mode = values[0x24], values[0x28], values[0x40]
        kind = (FIRST_KIND if address == FIRST_PC else PREFIX_KIND if address == PREFIX_PC else
                PAYLOAD_KIND if address == PAYLOAD_PC else TAIL_KIND if remaining == 1 else UPPER_KIND)
        dead = kind in (PREFIX_KIND, TAIL_KIND)
        record = dict(family=GENERAL_FAMILY, kind=kind, pc=address, next_pc=address+2,
                      sp=sp, lr=cpu.reg(14), cpsr=cpu.cpsr, original_target=values[0x1C],
                      target=cpu.reg(5), buffer=buffer, remaining=remaining, operand=operand,
                      program_mode=mode, register=CASES[address][2], payload=None, result=0)
        # Validate all scalar geometry before a payload transaction.
        if not dead:
            record['payload'] = record['result'] = 0
        try:
            self._validate_general_record(record)
        except ValueError as error:
            self._fail(str(error))
        if (cpu.reg(6) != mode or address == PREFIX_PC and cpu.reg(1) != (buffer-0x1F) & 0xFFFFFFFF
                or address == PREFIX_PC and cpu.reg(0) & 0xFFFF00FF
                or address == PAYLOAD_PC and cpu.reg(0) & 0xFFFFFF):
            self._fail('native mode or preceding byte-lane arithmetic changed')
        payload = self._source(buffer, remaining, None if dead else
                               buffer+1 if address == PC else buffer)
        record['payload'], record['result'] = payload, 0 if dead else payload
        return dict(cpu=cpu.snapshot(), pc=address, record=record,
                    protection=dict(read_only=nor.read_only, unlocked=tuple(sorted(nor.unlocked)),
                                    completed_operations=nor.completed_operations,
                                    status=nor.status, status_address=nor.status_address))

    def apply(self, prepared):
        if type(prepared) is not dict or type(prepared.get('pc')) is not int or prepared['pc'] not in CASES:
            self._fail('malformed byte-lane completion packet')
        current = self.prepare(prepared['pc'], 2)
        if not self._same_packet(prepared, current):
            self._fail('CPU/live writer arguments, consumed byte, code or NOR ownership changed')
        record = dict(current['record'])
        cpu, cpsr = self.machine.cpu, self.machine.cpu.cpsr
        cpu.set_reg(record['register'], record['result'])
        cpu.branch(record['next_pc'] | 1)
        if cpu.cpsr != cpsr:
            raise AssertionError('OT756 byte-lane completion changed CPSR')
        self.calls += 1
        self.history.append(record)
        self.machine.trace('nor_byte_tail', 'packed_load_completed', policy=POLICY, **record)

    def summary(self):
        return dict(policy=POLICY, calls=self.calls, history=[dict(row) for row in self.history],
                    scope='known common-branch copied FT17 writer byte lanes; ordinary callers and architectural modes',
                    effects='one temporary and Thumb successor only; native merge/program/status/return remain guest instructions',
                    physical_odd_ldrh='UNPREDICTABLE; virtual discarded0 or actual consumed byte only')
