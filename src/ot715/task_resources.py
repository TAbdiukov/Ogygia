"""Bounded OT-715 compatibility data; native task/resource code executes.

All values are explicit virtual policy, not recovered factory calibration.
The opaque 3030 byte may be copied by the known constructor but never consumed.
"""
from types import MappingProxyType
from unicorn import UC_HOOK_MEM_READ
from phoneemu.errors import Trap

TASK_RESOURCE_FIELDS = MappingProxyType({
    # Bounded capability encodings and signed neutral ranking thresholds.
    0x01: b'\0', 0x02: b'\0', 0x03: b'\0', 0x04: b'\0',
    0x05: b'\0', 0x06: b'\0', 0x07: b'\0', 0x08: b'\0',
    0x09: b'\0', 0x0A: b'\0', 0x0B: b'\0', 0x0C: b'\0', 0x0D: b'\0',
    # Positive backoff threshold/interval/cap; multiplier is in tenths.
    0x0E: b'\1', 0x0F: b'\1', 0x10: b'\1', 0x11: b'\x0a',
    0x12: b'\1', 0x13: b'\1', 0x14: b'\1', 0x15: b'\1', 0x16: b'\1',
    0x17: b'\1', 0x18: b'\x0a', 0x19: b'\1', 0x1A: b'\1',
    0x1B: b'\1', 0x1C: b'\1', 0x1D: b'\0',
    # Single classification bucket; first zero terminates the native scan.
    0x1E: bytes(10), 0x1F: b'\4',
    0x20: b'\1\0', 0x21: b'\1\0', 0x22: b'\0',
    # Explicit virtual single-group RF profile: native group1 covers1..124.
    # This is a stub capability assumption, not recovered board calibration.
    0x24: b'\1', 0x25: b'\1', 0x26: b'\1', 0x27: b'\1',
    0x28: b'\0', 0x29: b'\0', 0x2A: b'\0', 0x2B: b'\0',
    0x2C: b'\0', 0x2D: b'\0', 0x2E: b'\0', 0x2F: b'\0',
    0x30: b'\0',  # UNKNOWN: exact constructor copy only; guest reads trap.
    0x31: b'\0', 0x32: b'\1',
})
TASK_COPY_PC = 0x000226B2
TASK_COPIED_BASE, TASK_COPIED_END = 0x00022674, 0x00022C50
TASK_RAW_DELTA = 0x00507188
TASK_OPAQUE_CACHE = 0x030B4329
# identifier: (native BL instruction, copy length, destination). Offset is zero.
TASK_COPY_LAYOUT = MappingProxyType({
    0x3001: (0x00022804, 1, 0x030B42EE),
    0x3002: (0x0002281A, 1, 0x030B42EF),
    0x3003: (0x0002282E, 1, 0x030B42F0),
    0x3004: (0x0002285A, 1, 0x030B42F1),
    0x3005: (0x0002286E, 1, 0x030B42F2),
    0x3006: (0x00022884, 1, 0x030B42F3),
    0x3007: (0x0002289A, 1, 0x030B42F4),
    0x3008: (0x000228B0, 1, 0x030B42F5),
    0x3009: (0x000228C6, 1, 0x030B42F6),
    0x300A: (0x000228DC, 1, 0x030B42F7),
    0x300B: (0x000228F2, 1, 0x030B42F8),
    0x300C: (0x00022908, 1, 0x030B42F9),
    0x300D: (0x0002291E, 1, 0x030B42FA),
    0x300E: (0x00022934, 1, 0x030B42FB),
    0x300F: (0x0002294A, 1, 0x030B42FC),
    0x3010: (0x00022960, 1, 0x030B42FD),
    0x3011: (0x00022976, 1, 0x030B42FE),
    0x3012: (0x0002298C, 1, 0x030B42FF),
    0x3013: (0x000229A2, 1, 0x030B4300),
    0x3014: (0x000229B8, 1, 0x030B4301),
    0x3015: (0x000229CE, 1, 0x030B4302),
    0x3016: (0x000229E4, 1, 0x030B4303),
    0x3017: (0x000229FA, 1, 0x030B4304),
    0x3018: (0x00022A10, 1, 0x030B4305),
    0x3019: (0x00022A26, 1, 0x030B4306),
    0x301A: (0x00022A3C, 1, 0x030B4307),
    0x301B: (0x00022A52, 1, 0x030B4308),
    0x301C: (0x00022A68, 1, 0x030B430A),
    0x301D: (0x00022A7E, 1, 0x030B430B),
    0x301E: (0x00022A94, 10, 0x030B430E),
    0x301F: (0x00022AAA, 1, 0x030B4318),
    0x3020: (0x00022AC0, 2, 0x030E33B8),
    0x3021: (0x00022AD4, 2, 0x030E33BC),
    0x3022: (0x00022AEA, 1, 0x030B42ED),
    0x3024: (0x00022B00, 1, 0x030B42EC),
    0x3025: (0x00022B16, 1, 0x030B4309),
    0x3026: (0x00022B2C, 1, 0x030B4319),
    0x3028: (0x00022B42, 1, 0x030B431A),
    0x3029: (0x00022B58, 1, 0x030B431B),
    0x302A: (0x00022B6E, 1, 0x030B431C),
    0x302B: (0x00022B84, 1, 0x030B431D),
    0x302C: (0x00022B9A, 1, 0x030B431E),
    0x302D: (0x00022BB0, 1, 0x030B431F),
    0x302E: (0x00022BC6, 1, 0x030B4320),
    0x302F: (0x00022BDC, 1, 0x030B4328),
    0x3030: (0x00022BF2, 1, 0x030B4329),
    0x3027: (0x00022C08, 1, 0x030B4321),
    0x3031: (0x00022C1C, 1, 0x030B4608),
    0x3032: (0x00022C44, 1, 0x030B4609),
})


class TaskResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.copies = 0
        self.opaque_guard_active = False
        record = next(row for row in fallback.records if row['tag'] == 0x30)
        self.record = record
        self.record_bytes = self.machine.read(record['node'], record['size'])
        self.copied_bytes = fallback.raw[TASK_COPIED_BASE + TASK_RAW_DELTA:
                                         TASK_COPIED_END + TASK_RAW_DELTA]
        self.code_address = 0x03A00000 + TASK_COPIED_BASE + TASK_RAW_DELTA
        self.hooks = [self.machine._code_hook(self.copy, TASK_COPY_PC),
                      self.machine._code_hook(self.threshold, 0x03C8D216),
                      self.machine.uc.hook_add(UC_HOOK_MEM_READ, self.opaque_read,
                          begin=TASK_OPAQUE_CACHE & ~0xFFF,
                          end=(TASK_OPAQUE_CACHE & ~0xFFF) + 0xFFF)]
        # The CPU's earlier alignment hook can stop Unicorn before our later
        # memory hook runs. Cover its corrected host read as well; ordinary
        # host inspection still uses machine.read and remains available.
        self._previous_memory_read = self.machine.cpu.memory_read
        self._corrected_memory_read = self.corrected_read
        self.machine.cpu.memory_read = self._corrected_memory_read

    def validate(self):
        if self.machine.read(self.record['node'], len(self.record_bytes)) != self.record_bytes:
            raise Trap('OT715 synthetic task resource record changed')
        if self.machine.read(self.code_address, len(self.copied_bytes)) != self.copied_bytes:
            raise Trap('OT715 synthetic task original constructor code changed')

    def field(self, identifier, *, length):
        self.validate()
        if identifier == 0x3030 and not length:
            cpu = self.machine.cpu
            if (not self.opaque_guard_active or cpu.reg(14) != 0x226CB or
                    tuple(cpu.reg(i) for i in (4, 5, 6, 7)) !=
                    (TASK_OPAQUE_CACHE, 0, 1, 0x3030)):
                raise Trap('OT715 opaque resource 0x3030 permits only its exact native constructor copy')

    def copy(self, uc, address, size, data):
        cpu = self.machine.cpu
        identifier, handle = cpu.reg(0), cpu.reg(1)
        if handle >= 50:
            return
        if self.machine.u32(0x0308432C + 16 * handle + 4) != self.record['node'] + 4:
            return
        self.validate()
        self.fallback._context_guard(TASK_COPY_PC)
        if self.machine.read(TASK_COPIED_BASE, len(self.copied_bytes)) != self.copied_bytes:
            raise Trap('OT715 synthetic task copied constructor code changed')
        expected = TASK_COPY_LAYOUT.get(identifier)
        actual = (cpu.reg(14) - 5, cpu.reg(2), self.machine.u32(cpu.reg(13)))
        if expected != actual or cpu.reg(3) != 0:
            raise Trap(f'OT715 synthetic task copy context differs for {identifier:#06x}: {actual}')
        self.copies += 1
        if identifier == 0x3030:
            self.opaque_guard_active = True

    def opaque_read(self, uc, access, address, size, value, data):
        # ARM7 LDR reads an aligned word and rotates it. Its corrected host
        # read does not invoke this Unicorn hook again, so guard both spans.
        # Odd halfwords stay at their requested address: OT715 rejects them;
        # the generic scoped alternative is bytewise, never aligned down.
        actual = address & ~3 if size == 4 and self.machine.cpu.arm7_unaligned else address
        requested_overlap = address <= TASK_OPAQUE_CACHE < address + size
        actual_overlap = actual <= TASK_OPAQUE_CACHE < actual + size
        if self.opaque_guard_active and (requested_overlap or actual_overlap):
            self.machine.pending = ('trap', 'OT715 opaque resource 0x3030 cached guest read '
                f'at {address:#010x}/{size}, actual={actual:#010x}/{size}, '
                f'PC={self.machine.cpu.reg(15):#010x}; semantics UNKNOWN')
            uc.emu_stop()

    def corrected_read(self, address, size):
        if self.opaque_guard_active and address <= TASK_OPAQUE_CACHE < address + size:
            raise Trap('OT715 opaque resource 0x3030 cached guest read '
                f'at corrected {address:#010x}/{size}, '
                f'PC={self.machine.cpu.reg(15):#010x}; semantics UNKNOWN')
        return self._previous_memory_read(address, size)

    def threshold(self, uc, address, size, data):
        if self.copies and self.machine.read(0x030B430E, 10) != TASK_RESOURCE_FIELDS[0x1E]:
            raise Trap('OT715 synthetic task threshold table changed; native unbounded scan stopped')

    def snapshot(self):
        return dict(profile='PROVISIONAL bounded task configuration', copies=self.copies,
                    opaque_3030='copy only; guest cached reads trap',
                    opaque_guard_active=self.opaque_guard_active)

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
        self.opaque_guard_active = False
        if self.machine.cpu.memory_read is self._corrected_memory_read:
            self.machine.cpu.memory_read = self._previous_memory_read
