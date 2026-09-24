"""Two-level virtual output data; native checks, messages and stores execute."""
from types import MappingProxyType

from phoneemu.errors import Trap

OUTPUT_PROFILE = bytes((0, 1, 0xFF, 0, 0, 1))
OUTPUT_LEVEL_COUNT = 2
OUTPUT_FIELDS = MappingProxyType({3: OUTPUT_PROFILE, 4: bytes((OUTPUT_LEVEL_COUNT,))})
PROFILE_CACHE, DRIVER_CACHE = 0x030806AC, 0x0307DE38
COUNT_LOAD, LEVEL_CHECK, TABLE_INDEX = 0x03C0655E, 0x03C1A00E, 0x03CEF9CE


class OutputResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x13)
        self.fields = {}
        for index, value in OUTPUT_FIELDS.items():
            offset = int.from_bytes(self.machine.read(record['index_table'] + 2 * index, 2), 'little')
            self.fields[index] = (record['node'] + 4 + offset, len(value))
        self.active = set()
        self.count_checks = self.level_checks = self.table_reads = self.output_writes = 0
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C0654E, 0x2E6), (0x03C19FD8, 0x70),
            (0x03CEF954, 0x18C), (0x03C2186E, 0x12), (0x03C218EC, 4),
        )]
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.count_load, COUNT_LOAD), (self.level_check, LEVEL_CHECK),
            (self.profile_input, 0x03C19FD8), (self.profile_input, 0x03CEF954),
            (self.cached_profile, 0x03C19FFC), (self.cached_profile, 0x03CEF982),
            (self.table_index, TABLE_INDEX), (self.output_store, 0x03CEFA34),
        )]

    def validate(self):
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != OUTPUT_FIELDS[index]:
                raise Trap(f'OT715 output resource {0x1300 + index:#06x} changed')
        address, expected = self.fallback._range_record_guard
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 output resource native descriptor changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 output native code changed at {address:#010x}')

    def field(self, index, *, length):
        self.validate()
        if not length:
            self.active.add(index)

    def _context(self, address):
        self.fallback._context_guard(address)
        self.validate()

    def _cache(self, address):
        if self.machine.u32(address) != self.fields[3][0]:
            raise Trap('OT715 output cached profile pointer changed')

    def count_load(self, uc, address, size, data):
        if 4 not in self.active:
            return
        self._context(address)
        if self.machine.cpu.reg(0) != self.fields[4][0]:
            raise Trap('OT715 output count consumer pointer changed')
        # Do not reject high requests here: the original unsigned comparison
        # returns 10004006 for level >= 2, before allocating a message.
        self.count_checks += 1

    def profile_input(self, uc, address, size, data):
        if 3 not in self.active:
            return
        self._context(address)
        if self.machine.cpu.reg(0) != self.fields[3][0]:
            raise Trap('OT715 output initializer profile pointer changed')

    def cached_profile(self, uc, address, size, data):
        if 3 not in self.active:
            return
        self._context(address)
        self._cache(DRIVER_CACHE if address == 0x03CEF982 else PROFILE_CACHE)

    def level_check(self, uc, address, size, data):
        if 3 not in self.active:
            return
        self._context(address)
        self._cache(PROFILE_CACHE)
        # The original inclusive-maximum check rejects level > 1 itself.
        self.level_checks += 1

    def table_index(self, uc, address, size, data):
        if 3 not in self.active:
            return
        self._context(address)
        self._cache(DRIVER_CACHE)
        cpu = self.machine.cpu
        if cpu.reg(1) != self.fields[3][0] or cpu.reg(0) >= OUTPUT_LEVEL_COUNT:
            raise Trap('OT715 output table index exceeds its two supplied levels')
        self.table_reads += 1

    def output_store(self, uc, address, size, data):
        if 3 not in self.active:
            return
        self._context(address)
        self._cache(DRIVER_CACHE)
        cpu = self.machine.cpu
        if (cpu.reg(0) != 0x06008020 or cpu.reg(1) not in (3, 0x8003)
                or cpu.reg(4) not in (0, 1) or cpu.reg(5) != 0
                or cpu.reg(1) != (3 | (cpu.reg(4) << 15))):
            raise Trap('OT715 output store differs from native digital mode zero')
        self.output_writes += 1

    def snapshot(self):
        return dict(profile='PROVISIONAL two-level digital output; physical role UNKNOWN',
                    active=sorted(self.active), count=OUTPUT_LEVEL_COUNT,
                    count_checks=self.count_checks, level_checks=self.level_checks,
                    table_reads=self.table_reads, output_writes=self.output_writes,
                    limitation='mode zero only; no physical frequency, status, IRQ or host output')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
