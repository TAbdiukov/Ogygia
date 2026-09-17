"""Bounded offline policy for the original analog history request initializer.

113A contains four byte counts. Zero selects the native no-allocation branch;
it is a provisional no-history policy, not recovered charging calibration.
1116 is a one-byte timer magnitude; zero selects the native no-schedule branch.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

ANALOG_REQUEST_FIELDS = MappingProxyType({0x16: b'\0', 0x3A: bytes(4)})
HISTORY_COUNT_LOADS = (0x03C09746, 0x03C08FDC, 0x03C09046)
HISTORY_UPDATE_LOAD = 0x03C09046
BATTERY_TYPE = 0x0307FFA4


class AnalogRequestGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.count_reads = 0
        self.fields = {index: fallback.analog_fields[index] for index in ANALOG_REQUEST_FIELDS}
        self.code = [(pc, fallback._original(pc, size)) for pc, size in (
            (0x03C0973C, 0x40), (0x03C0980C, 0x18),
            (0x03C08FD0, 0x1C), (0x03C09030, 0xBA),
            (0x03C09298, 0x18), (0x03C2184A, 0x12), (0x03C218EC, 4),
            (0x03C076FE, 0x3C), (0x03C078B8, 4), (0x03C0792C, 4),
            (0x03C06D0C, 0x30),
        )]
        self.hooks = [self.machine._code_hook(self.count_load, pc) for pc in HISTORY_COUNT_LOADS]

    def validate(self):
        for index, (pointer, size) in self.fields.items():
            if self.machine.read(pointer, size) != ANALOG_REQUEST_FIELDS[index]:
                raise Trap(f'OT715 offline analog request resource {0x1100 + index:#06x} changed')
        metadata, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(metadata, len(expected)) != expected:
            raise Trap('OT715 offline analog request original resource metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 offline analog request native code changed at {address:#010x}')

    def field(self):
        self.validate()

    def count_load(self, uc, address, size, data):
        cpu = self.machine.cpu
        if cpu.reg(0) != self.fields[0x3A][0]:
            return
        self.fallback._context_guard(address)
        self.validate()
        selected = cpu.reg(1)
        if selected >= 4 or selected != self.machine.read(BATTERY_TYPE, 1)[0]:
            raise Trap('OT715 offline analog request battery type exceeds its four count rows')
        if address == HISTORY_UPDATE_LOAD:
            # Native 09030 unconditionally consumes/writes a history buffer.
            # The offline initializer deliberately allocated none. Stop before
            # that path can turn the zero count into an invalid buffer access.
            raise Trap('OT715 offline analog request charging-history update requires '
                       'a nonzero calibrated count and allocated buffer')
        self.count_reads += 1

    def snapshot(self):
        return dict(profile='PROVISIONAL offline native no-history branch',
                    counts_113a=[0, 0, 0, 0], count_reads=self.count_reads,
                    timer_1116=0,
                    charging_history='unsupported; traps before buffer access')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
