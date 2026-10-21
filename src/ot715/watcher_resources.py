"""Offline policy for the optional 116C/116D analog watcher.

The native zero-period branch remains responsible for disabling scheduling.
The unknown threshold is pointer-cache only: guest value reads are rejected.
"""
from types import MappingProxyType
from unicorn import UC_HOOK_MEM_READ
from phoneemu.errors import Trap
from phoneemu.memory import MAX_ACCESS_BYTES

WATCHER_FIELDS = MappingProxyType({0x6C: b'\0\0', 0x6D: b'\0\0'})
WATCHER_INIT_PC, WATCHER_REQUEST_PC = 0x03C1BCA4, 0x03C095A0
WATCHER_THRESHOLD_CACHE, WATCHER_PERIOD_CACHE = 0x030808A8, 0x030808AC
WATCHER_REQUEST, WATCHER_PERIOD_DESCRIPTOR = 0x030808C4, 0x030808DC


class AnalogWatcherGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.disabled_requests = 0
        self.fields = {index: fallback.analog_fields[index] for index in WATCHER_FIELDS}
        self.code = [(WATCHER_INIT_PC, fallback._original(WATCHER_INIT_PC, 0x492)),
                     (WATCHER_REQUEST_PC, fallback._original(WATCHER_REQUEST_PC, 0x2E))]
        pointer, length = self.fields[0x6C]
        self.hooks = [self.machine._code_hook(self.request, WATCHER_REQUEST_PC),
                      self.machine.uc.hook_add(UC_HOOK_MEM_READ, self.threshold_read,
                          # A backend memory hook matches the access start.
                          # Include every supported overlapping transfer, but
                          # do not observe unrelated reads of this NOR page.
                          begin=max(0, pointer-MAX_ACCESS_BYTES+1),
                          end=pointer+length-1)]
        # ARM7 alignment repair reads through this CPU callback after Unicorn
        # stops, bypassing UC_HOOK_MEM_READ. The callback receives the actual
        # aligned word or bytewise scoped halfword span, not the aborted span.
        self._previous_memory_read = self.machine.cpu.memory_read
        self._memory_read_guard = self.corrected_read
        self.machine.cpu.memory_read = self._memory_read_guard

    def validate(self):
        for index, (pointer, size) in self.fields.items():
            if self.machine.read(pointer, size) != WATCHER_FIELDS[index]:
                raise Trap(f'OT715 offline analog watcher resource {0x1100 + index:#06x} changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 offline analog watcher native code changed at {address:#010x}')

    def field(self):
        self.validate()

    def threshold_read(self, uc, access, address, size, value, data):
        pointer, length = self.fields[0x6C]
        if address < pointer + length and pointer < address + size:
            try:
                if self.fallback.checksum_read_allowed(address, size):
                    return
            except Trap as error:
                self.machine.pending = ('trap', str(error))
                uc.emu_stop()
                return
            self.machine.pending = ('trap', 'OT715 opaque resource 0x116c threshold guest read '
                f'at {address:#010x}/{size}, PC={self.machine.cpu.reg(15):#010x}; calibration UNKNOWN')
            uc.emu_stop()

    def corrected_read(self, address, size):
        pointer, length = self.fields[0x6C]
        if address < pointer + length and pointer < address + size:
            raise Trap('OT715 opaque resource 0x116c threshold guest read '
                f'at corrected {address:#010x}/{size}, '
                f'PC={self.machine.cpu.reg(15):#010x}; calibration UNKNOWN')
        return self._previous_memory_read(address, size)

    def request(self, uc, address, size, data):
        if self.machine.cpu.reg(0) != WATCHER_REQUEST:
            return
        self.validate()
        for cache, index in ((WATCHER_THRESHOLD_CACHE, 0x6C), (WATCHER_PERIOD_CACHE, 0x6D)):
            if self.machine.u32(cache) != self.fields[index][0]:
                raise Trap('OT715 offline analog watcher cached resource pointer changed')
        descriptor = self.machine.u32(WATCHER_REQUEST + 8)
        if descriptor == WATCHER_PERIOD_DESCRIPTOR:
            if self.machine.u32(descriptor) != 0:
                raise Trap('OT715 offline analog watcher period must remain zero; no calibrated sampling profile')
            self.disabled_requests += 1
            self.machine.trace('hle', 'factory_analog_watcher_disabled', resource=0x116D,
                policy='native zero-period branch; no scheduling or ADC return replacement',
                **self.machine.context())
        elif descriptor != 0:
            raise Trap('OT715 offline analog watcher has an unknown period descriptor')
        # A native one-shot request (descriptor null) remains executable. Any
        # unmodeled ADC channel or later threshold consumption still stops.

    def snapshot(self):
        return dict(profile='offline optional watcher; native zero-period disable',
                    threshold_116c='opaque pointer only; guest value reads trap',
                    period_116d=0, disabled_requests=self.disabled_requests)

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
        if self.machine.cpu.memory_read is self._memory_read_guard:
            self.machine.cpu.memory_read = self._previous_memory_read
