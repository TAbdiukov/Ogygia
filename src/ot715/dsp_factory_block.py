"""Explicitly invalid missing factory block; original checksum/default path runs.

Resource1401's physical meaning and real contents are UNKNOWN. The provisional
64-byte block has a deliberately bad checksum: original firmware supplies its
own eight default zero words. This adapter neither accepts nor completes the
resulting DSP command; that remains a separate strict peripheral boundary.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


DSP_FACTORY_FIELDS = MappingProxyType({1: bytes(63) + b'\x01'})
STATE, OUTPUT = 0x0309882E, 0x03098808
INDEX_TABLE = 0x03C4807C
INDICES = (27, 40, 13, 4, 19, 8, 47, 34, 53, 26, 16, 37, 3, 51, 31, 44)
PACKET = (0x0B37, 0xF008, 0) + (0,) * 8
PACKET_BYTES = b''.join(word.to_bytes(2, 'little') for word in PACKET)


class DspFactoryBlockGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x14)
        offset = int.from_bytes(self.machine.read(record['index_table'] + 2, 2), 'little')
        end = int.from_bytes(self.machine.read(record['index_table'] + 4, 2), 'little')
        self.pointer = record['node'] + 4 + offset
        if end - offset != 64 or self.pointer + 64 > record['node'] + record['size']:
            raise Trap('OT715 factory block1401 requires its bounded 64-byte layout')
        self.record = (record['node'], self.machine.read(record['node'], record['size']))
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C3A524, 0x15C), (INDEX_TABLE, 16),
        )]
        self.active = False
        self.producer_stack = None
        self.getters = self.checksum_reads = self.invalid_checksums = 0
        self.index_reads = self.default_stores = self.completed = 0
        self.checksum_offset = self.index_count = self.output_count = 0
        self.invalid = False
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.checksum_start, 0x03C3A656), (self.checksum_load, 0x03C3A660),
            (self.checksum_byte, 0x03C3A53E), (self.checksum_result, 0x03C3A54A),
            (self.index_pointer, 0x03C3A650), (self.default_store, 0x03C3A5A6),
            (self.packet_ready, 0x03C3A5C0),
            *((self.unexpected_decode, pc) for pc in (0x03C3A58C, 0x03C3A590, 0x03C3A592)),
        )]

    def validate(self):
        if self.machine.read(self.pointer, 64) != DSP_FACTORY_FIELDS[1]:
            raise Trap('OT715 factory block1401 requires its explicitly invalid provisional data')
        address, expected = self.record
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 factory block1401 synthetic record changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 factory block1401 original code or indices changed at {address:#010x}')

    def _state(self):
        cpu = self.machine.cpu
        return (cpu.cpsr & 31 == 0x13 and bool(cpu.cpsr & 0x20)
                and self.machine.read(STATE, 1) == b'\x01')

    def field(self, index, *, length):
        self.validate()
        if index != 1:
            raise Trap('OT715 factory block has no other typed field')
        if length:
            return
        cpu = self.machine.cpu
        stack, caller = cpu.reg(13), cpu.reg(14)
        saved = self.machine.u32(stack + 12)
        if (not self._state() or cpu.reg(2) != stack
                or cpu.reg(0) != int.from_bytes(self.machine.read(STATE + 2, 2), 'little')
                or self.machine.u32(stack + 52) != 0x00016D13):
            raise Trap('OT715 factory block1401 requires its exact native producer')
        if caller == 0x03C3A609:
            if (self.active or saved != 0x03C3A531
                    or cpu.reg(4) != stack + 24 or cpu.reg(5) != stack + 20):
                raise Trap('OT715 factory block1401 requires its exact native initial getter')
            self.active, self.producer_stack = True, stack + 16
            self.checksum_offset = self.index_count = self.output_count = 0
            self.invalid = False
        elif caller == 0x03C3A643:
            number = cpu.reg(5)
            expected_caller = 0x03C3A56F if number % 2 == 0 else 0x03C3A57B
            if (not self.active or not self.invalid or stack + 16 != self.producer_stack
                    or saved != expected_caller or cpu.reg(4) != 0
                    or number != self.index_count or not 0 <= number < 16):
                raise Trap('OT715 factory block1401 requires its exact native indexed getter')
        else:
            raise Trap('OT715 factory block1401 requires its exact native getter')
        self.getters += 1

    def _context(self, address, *, stack_delta=0):
        self.fallback._context_guard(address)
        self.validate()
        if (not self._state() or self.machine.cpu.reg(13) != self.producer_stack - stack_delta
                or self.machine.u32(self.producer_stack + 36) != 0x00016D13):
            raise Trap('OT715 factory block1401 original producer context changed')

    def checksum_start(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != self.pointer or cpu.reg(14) != 0x03C3A537 or self.checksum_offset:
            raise Trap('OT715 factory block1401 checksum pointer changed')

    def checksum_load(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if (cpu.reg(3) != self.pointer or cpu.reg(1) != self.checksum_offset
                or not 0 <= self.checksum_offset < 63):
            raise Trap('OT715 factory block1401 checksum read exceeds its original byte range')
        self.checksum_offset += 1
        self.checksum_reads += 1

    def checksum_byte(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if self.checksum_offset != 63 or cpu.reg(0) != self.pointer + 63 or cpu.reg(4) != 0:
            raise Trap('OT715 factory block1401 checksum byte pointer or result changed')

    def checksum_result(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if (self.checksum_offset != 63 or self.invalid
                or (cpu.reg(1), cpu.reg(3), cpu.reg(4)) != (1, 0, 0)):
            raise Trap('OT715 factory block1401 must retain the native bad-checksum branch')
        self.invalid = True
        self.invalid_checksums += 1

    def index_pointer(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address, stack_delta=16)
        cpu = self.machine.cpu
        number = cpu.reg(5)
        if (not self.invalid or number != self.index_count or not 0 <= number < 16
                or cpu.reg(0) != self.pointer or cpu.reg(1) != INDICES[number]):
            raise Trap('OT715 factory block1401 indexed byte pointer changed')
        self.index_count += 1
        self.index_reads += 1

    def default_store(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if (not self.invalid or not 0 <= self.output_count < 8
                or cpu.reg(0) != 0 or cpu.reg(1) != OUTPUT + 2 * self.output_count
                or self.index_count != 2 * (self.output_count + 1)):
            raise Trap('OT715 factory block1401 native default-word store changed')
        self.output_count += 1
        self.default_stores += 1

    def unexpected_decode(self, uc, address, size, data):
        if self.active:
            raise Trap('OT715 factory block1401 invalid calibration must not enter the decoded-data path')

    def packet_ready(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        if (not self.invalid or self.output_count != 8 or self.index_count != 16
                or self.machine.read(OUTPUT, len(PACKET_BYTES)) != PACKET_BYTES):
            raise Trap('OT715 factory block1401 native default packet changed')
        self.active = False
        self.completed += 1
        self.machine.trace('hle', 'invalid_factory_block_default', resource=0x1401,
                           bytes=64, checksum_valid=False, native_default_words=8,
                           confidence='PROVISIONAL missing data; physical meaning UNKNOWN',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x1401, bytes=64, active=self.active, getters=self.getters,
                    checksum_reads=self.checksum_reads, invalid_checksums=self.invalid_checksums,
                    index_reads=self.index_reads, default_stores=self.default_stores,
                    completed=self.completed,
                    limitation='deliberately invalid virtual block; native checksum/default path; DSP command remains separate')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
