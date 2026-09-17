"""Opt-in, image-specific synthetic factory data; original resource code runs.

These bytes are provisional board defaults, not recovered calibration. Unknown
fields trap before the native getter can expose their placeholder storage.
"""
from hashlib import sha256
import struct
from types import MappingProxyType

from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from .resources import FLASH_BASE, inspect_directory

EXPECTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
EXPECTED_SIZE = 0x600000
SYNTHETIC_BASE, SYNTHETIC_SIZE = 0x04000000, 0x1000
ERASED_TAIL_BASE, ERASED_RECORD = 0x03FFE000, 0x03FFE014
TAIL_LINK = 0x03BEFF30
COMPILED_ROOT = 0x03C00A14
REDIRECT_PC, GETTER_PC, LENGTH_PC = 0x03C21454, 0x03C215BC, 0x03C21620
HANDLE_TABLE = 0x0308432C
COMPILED_METADATA = {0x10: (0x03F0BFB8, 17), 0x11: (0x03F0BFE8, 112),
                     0x12: (0x03F0C14C, 13)}
CLOCK_ROW_STRIDE, CLOCK_ROW_COUNT, CLOCK_CLIENT_COUNT = 22, 1, 1
CLOCK_APPLY_PC, CLOCK_CHOOSER_PC = 0x03C02604, 0x03C02548
CLOCK_CLIENT_PCS = (0x03C02482, 0x03C024AA, 0x03C024D2, 0x03C024FA)
CLOCK_STATIC_SELECTOR_PCS = (0x03C01B64, 0x03C01B86)
CLOCK_FIELD_GLOBALS = {0: 0x0307EB58, 2: 0x0307EB54, 3: 0x0307EB5C}

# 100F/1010 are provisional peripheral configuration halfwords. The 120x
# zero masks skip optional controller updates; 120B=0 remains explicitly
# provisional. 1301/1302 clear optional capabilities; 1303[2]=FF skips an
# optional callback and [3]=0 selects the observed alternative configuration.
# 131F=0 selects its explicit native branch; 1417=0 is the bounded selector.
ALLOWED_FIELDS = MappingProxyType({
    tag: MappingProxyType(fields) for tag, fields in {
        0x10: {0x0F: b'\0\0', 0x10: b'\0\0'},
        0x11: {},
        0x12: {index: bytes(2 if index in (4, 5, 12) else 1) for index in range(13)},
        0x13: {1: b'\0', 2: b'\0', 3: b'\0\0\xff\0', 0x1F: b'\0'},
        0x17: {}, 0x1A: {}, 0x14: {0x17: b'\0'},
        # Baseline-only clock data: one 22-byte row plus two explicit trailing
        # alignment bytes keeps the following 1901 u32 word-aligned. Zero
        # selectors retain the calibrated baseline through native 02604's
        # existing unchanged-state path. No clock frequency is inferred.
        0x19: {0: bytes(CLOCK_ROW_STRIDE + 2), 1: bytes(4),
               2: bytes(CLOCK_CLIENT_COUNT), 3: bytes(4)},
    }.items()
})


class FactoryResourceFallback:
    """Install a read-only data extension for one known erased resource tail."""
    def __init__(self, machine):
        self.machine = machine
        self.raw = machine.firmware.data
        self.active = False
        self.redirects = self.reads = self.length_reads = 0
        self.clock_applications = self.clock_client_lookups = self.clock_choices = 0
        self.read_ids = {}
        self._hooks = []
        if (len(self.raw) != EXPECTED_SIZE or
                machine.firmware.sha256 != EXPECTED_SHA256 or
                sha256(self.raw).hexdigest() != EXPECTED_SHA256):
            raise Trap('OT715 factory resource fallback requires the exact supported firmware SHA-256 and size')
        directory = inspect_directory(self.raw)
        tags = {entry['tag'] for entry in directory['entries']}
        if (directory['reason'] != 'erased linked record' or
                directory['stop_address'] != ERASED_RECORD or
                not directory['entries'] or directory['entries'][-1]['address'] != TAIL_LINK or
                tags.intersection(ALLOWED_FIELDS)):
            raise Trap('OT715 factory resource fallback requires the known missing tags and directory link')
        self._runtime_guards = [(ERASED_TAIL_BASE, b'\xff' * 0x2000),
                                (TAIL_LINK, self._original(TAIL_LINK, 8)),
                                (REDIRECT_PC, self._original(REDIRECT_PC, 6)),
                                (GETTER_PC, self._original(GETTER_PC, 0x64)),
                                (LENGTH_PC, self._original(LENGTH_PC, 0x6A))]
        self._clock_code_guards = [
            (CLOCK_APPLY_PC, self._original(CLOCK_APPLY_PC, 0x180)),
            (CLOCK_CLIENT_PCS[0], self._original(CLOCK_CLIENT_PCS[0], 0xC6)),
            (CLOCK_CHOOSER_PC, self._original(CLOCK_CHOOSER_PC, 0xBC)),
            *((pc, self._original(pc, 6)) for pc in CLOCK_STATIC_SELECTOR_PCS),
            (0x03C01BE8, self._original(0x03C01BE8, 4)),
        ]
        self._runtime_guards.extend(self._clock_code_guards)
        if self._original(ERASED_TAIL_BASE, 0x2000) != b'\xff' * 0x2000:
            raise Trap('OT715 factory resource fallback requires an erased original tail and header')
        if struct.unpack_from('<I', self._original(TAIL_LINK, 8))[0] != ERASED_RECORD:
            raise Trap('OT715 factory resource fallback has an unsupported tail link')
        self._indices = {}
        self._metadata_guards = {}
        for tag, (address, count) in COMPILED_METADATA.items():
            record = self._original(address, 10 + 2 * (count + 1))
            if struct.unpack_from('<HHH', record, 4) != (tag, 0x1002, count):
                raise Trap(f'OT715 factory resource fallback metadata layout differs for tag {tag:#x}')
            indices = struct.unpack_from('<' + str(count + 1) + 'H', record, 10)
            if indices[0] != 4 or any(a > b for a, b in zip(indices, indices[1:])):
                raise Trap('OT715 factory resource fallback indices are not bounded ordered offsets')
            self._indices[tag] = indices
            self._metadata_guards[tag] = (address, record)
            self._runtime_guards.append((address, record))
        compiled = inspect_directory(self.raw, COMPILED_ROOT)
        if compiled['reason'] != 'terminated':
            raise Trap('OT715 factory resource fallback requires the terminated compiled metadata chain')
        for entry in compiled['entries']:
            address = entry['address']
            self._runtime_guards.append((address, self._original(address, 8)))
        self._validate_runtime()
        blob, self.records = self._build_records()
        self._owned = {record['node'] + 4: record for record in self.records}
        machine.memory.map(MemoryRegion(SYNTHETIC_BASE, SYNTHETIC_SIZE,
                                       'OT715 provisional factory resources (HLE)', 'r'))
        machine.write(SYNTHETIC_BASE, blob)
        clock_record = next(record for record in self.records if record['tag'] == 0x19)
        clock_indices = struct.unpack('<5H', machine.read(clock_record['index_table'], 10))
        self.clock_fields = MappingProxyType({index: (clock_record['node'] + 4 + clock_indices[index],
                                                    len(value))
                                             for index, value in ALLOWED_FIELDS[0x19].items()})
        if self.clock_fields[0][0] % 2 or self.clock_fields[1][0] % 4:
            raise Trap('OT715 synthetic clock row/scalar alignment differs from its native access width')
        self._hooks = [machine._code_hook(self._redirect, REDIRECT_PC),
                       machine._code_hook(self._getter, GETTER_PC),
                       machine._code_hook(self._length, LENGTH_PC),
                       machine._code_hook(self._clock_apply, CLOCK_APPLY_PC),
                       machine._code_hook(self._clock_choose, CLOCK_CHOOSER_PC),
                       *(machine._code_hook(self._clock_client, pc) for pc in CLOCK_CLIENT_PCS),
                       *(machine._code_hook(self._clock_static_selector, pc)
                         for pc in CLOCK_STATIC_SELECTOR_PCS)]
        self.active = True
        machine.trace('hle', 'factory_resources_enabled', **self.snapshot())
        machine.trace('bootstrap', 'factory_resource_fallback_enabled',
                      synthetic_base=SYNTHETIC_BASE, firmware_sha256=EXPECTED_SHA256,
                      confidence='PROVISIONAL synthetic board defaults; unknown fields trap')

    def _original(self, address, length):
        offset = address - FLASH_BASE
        if not 0 <= offset < offset + length <= len(self.raw):
            raise Trap('OT715 factory resource fallback source extent is outside the original image')
        return self.raw[offset:offset + length]

    def _validate_runtime(self):
        for address, expected in self._runtime_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 factory resource fallback runtime guard failed at {address:#010x}; '
                           'tail, link, native code or metadata differs')

    def _build_records(self):
        parts, records, cursor = [], [], SYNTHETIC_BASE
        for tag, fields in ALLOWED_FIELDS.items():
            metadata = COMPILED_METADATA.get(tag)
            if metadata:
                index_address, count = metadata
                indices = self._indices[tag]
                payload = bytearray(indices[-1] + 4)
                struct.pack_into('<HH', payload, 4, tag, 0x1001)
                table = index_address + 10
            else:
                count = max(fields, default=-1) + 1
                indices = [6 + 2 * (count + 1)]
                for index in range(count):
                    indices.append(indices[-1] + len(fields.get(index, b'')))
                payload = bytearray(4 + indices[-1])
                struct.pack_into('<HHH', payload, 4, tag, 0x1000, count)
                struct.pack_into('<' + str(count + 1) + 'H', payload, 10, *indices)
                table = cursor + 10
            for index, value in fields.items():
                if index >= count or len(value) != indices[index + 1] - indices[index]:
                    raise Trap(f'OT715 factory resource fallback data size differs for {tag:#x}/{index:#x}')
                payload[4 + indices[index]:4 + indices[index + 1]] = value
            payload.extend(bytes((-len(payload)) % 4))
            records.append(dict(tag=tag, node=cursor, count=count, size=len(payload),
                                index_table=table, kind=0x1001 if metadata else 0x1000))
            cursor += len(payload)
            parts.append(payload)
        if cursor > SYNTHETIC_BASE + SYNTHETIC_SIZE:
            raise Trap('OT715 factory resource fallback exceeds its bounded synthetic region')
        for index, payload in enumerate(parts):
            following = records[index + 1]['node'] if index + 1 < len(parts) else COMPILED_ROOT
            struct.pack_into('<I', payload, 0, following)
        return b''.join(parts), tuple(records)

    def _context_guard(self, expected_pc):
        cpu = self.machine.cpu
        if cpu.reg(15) != expected_pc or not cpu.cpsr & 0x20:
            raise Trap('OT715 factory resource fallback requires its exact native Thumb call site')

    def _redirect(self, uc, address, size, data):
        cpu = self.machine.cpu
        if cpu.reg(2) != ERASED_RECORD or cpu.reg(6) not in ALLOWED_FIELDS:
            return
        self._context_guard(REDIRECT_PC)
        if cpu.reg(1) != TAIL_LINK or cpu.reg(0) != TAIL_LINK + 4:
            raise Trap('OT715 factory resource fallback directory traversal context differs')
        self._validate_runtime()
        cpu.set_reg(2, SYNTHETIC_BASE)
        self.redirects += 1
        self.machine.trace('hle', 'factory_resource_redirect', requested_tag=cpu.reg(6),
                           source=ERASED_RECORD, target=SYNTHETIC_BASE,
                           **self.machine.context())

    def _check_field(self, expected_pc, *, length):
        cpu = self.machine.cpu
        handle, identifier = cpu.reg(0), cpu.reg(1)
        if handle >= 50:
            return
        descriptor = self.machine.read(HANDLE_TABLE + 16 * handle, 16)
        tag = struct.unpack_from('<H', descriptor)[0]
        base, table = struct.unpack_from('<II', descriptor, 4)
        owns = lambda pointer: SYNTHETIC_BASE <= pointer < SYNTHETIC_BASE + SYNTHETIC_SIZE
        if not owns(base) and not owns(table):
            return
        self._context_guard(expected_pc)
        record = self._owned.get(base)
        if (record is None or record['tag'] != tag or record['index_table'] != table or
                descriptor[12] == 0 or descriptor[13] != 0):
            raise Trap('OT715 factory resource fallback native descriptor differs from its synthetic record')
        if tag in self._metadata_guards:
            metadata_address, expected = self._metadata_guards[tag]
            if self.machine.read(metadata_address, len(expected)) != expected:
                raise Trap(f'OT715 factory resource fallback runtime metadata changed for tag {tag:#x}; '
                           'original lookup stopped')
        index = identifier & 255
        if identifier != (tag << 8) | index or index not in ALLOWED_FIELDS[tag]:
            self.machine.trace('hle', 'factory_resource_unknown_field', tag=tag,
                               identifier=identifier, handle=handle, **self.machine.context())
            raise Trap(f'OT715 factory resource fallback has no typed value for resource {identifier:#06x} '
                       f'(tag {tag:#x}); original lookup stopped')
        if length:
            self.length_reads += 1
        else:
            self.reads += 1
            key = f'{identifier:#06x}'
            self.read_ids[key] = self.read_ids.get(key, 0) + 1
        self.machine.trace('hle', 'factory_resource_length' if length else 'factory_resource_read',
                           tag=tag, identifier=identifier, handle=handle,
                           value=ALLOWED_FIELDS[tag][index].hex(), **self.machine.context())

    def _getter(self, uc, address, size, data):
        self._check_field(GETTER_PC, length=False)

    def _length(self, uc, address, size, data):
        self._check_field(LENGTH_PC, length=True)

    def _clock_cache(self, index):
        pointer = self.machine.u32(CLOCK_FIELD_GLOBALS[index])
        if not SYNTHETIC_BASE <= pointer < SYNTHETIC_BASE + SYNTHETIC_SIZE:
            return False
        expected, length = self.clock_fields[index]
        if pointer != expected or self.machine.read(expected, length) != ALLOWED_FIELDS[0x19][index]:
            raise Trap(f'OT715 synthetic clock cached field 0x{0x1900 + index:04x} differs from its bounded data')
        return True

    def _clock_context(self, pc):
        self._context_guard(pc)
        for address, expected in self._clock_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 synthetic clock runtime native-code guard failed at {address:#010x}')

    def _clock_apply(self, uc, address, size, data):
        if not self._clock_cache(0):
            return
        self._clock_context(CLOCK_APPLY_PC)
        requested = self.machine.cpu.reg(0)
        current = self.machine.u32(0x0307EB7C)
        current_class = self.machine.u32(0x0307EB78)
        if requested != 0 or current != 0 or current_class != 0:
            raise Trap(f'OT715 synthetic clock selector/transition unsupported: requested={requested:#x}, '
                       f'current={current:#x}, class={current_class}; only baseline class 0 is supplied')
        self.clock_applications += 1
        self.machine.trace('hle', 'factory_clock_baseline', requested=requested, current=current,
                           policy='original unchanged-state path; frequency unknown', **self.machine.context())

    def _clock_client(self, uc, address, size, data):
        if not self._clock_cache(2):
            return
        self._clock_context(address)
        client = self.machine.cpu.reg(0)
        if client >= CLOCK_CLIENT_COUNT:
            raise Trap(f'OT715 synthetic clock client index {client} is unsupported; '
                       f'bounded mapping has {CLOCK_CLIENT_COUNT} entry')
        self.clock_client_lookups += 1
        self.machine.trace('hle', 'factory_clock_client', client=client, clock_class=0,
                           **self.machine.context())

    def _clock_choose(self, uc, address, size, data):
        if not self._clock_cache(3):
            return
        self._clock_context(CLOCK_CHOOSER_PC)
        # Both native reference-count arrays have seven entries. Classes above
        # zero are not backed by this one-row profile, even when a later client
        # updates the counters without using the four known mapping helpers.
        if (any(self.machine.read(0x0307EB65, 6)) or
                any(self.machine.read(0x0307EB6C, 6)) or
                self.machine.u32(0x0307EB7C) != 0):
            raise Trap('OT715 synthetic clock chooser references an unsupported nonbaseline class')
        self.clock_choices += 1

    def _clock_static_selector(self, uc, address, size, data):
        if self._clock_cache(3):
            self._clock_context(address)

    def snapshot(self):
        return dict(active=self.active, confidence='PROVISIONAL',
                    synthetic_base=SYNTHETIC_BASE, synthetic_size=SYNTHETIC_SIZE,
                    redirects=self.redirects, reads=self.reads, length_reads=self.length_reads,
                    read_ids=dict(self.read_ids), records=[dict(record) for record in self.records],
                    clock=dict(profile='baseline class 0 only; frequency unknown',
                               row_stride=CLOCK_ROW_STRIDE, rows=CLOCK_ROW_COUNT,
                               clients=CLOCK_CLIENT_COUNT, applications=self.clock_applications,
                               client_lookups=self.clock_client_lookups, choices=self.clock_choices,
                               fields={f'0x{0x1900 + index:04x}': dict(address=pointer, size=length)
                                       for index, (pointer, length) in self.clock_fields.items()}),
                    unsupported_fields='trap before original resource lookup',
                    original_firmware_modified=False)

    def close(self):
        for hook in self._hooks:
            self.machine.uc.hook_del(hook)
        self._hooks.clear()
        self.active = False
