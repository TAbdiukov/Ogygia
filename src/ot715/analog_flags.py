"""Bounded flags for the original analog task's startup event.

1107 has one byte per battery type. Zero clears the two observed flags;
it does not supply valid calibration or claim a charging lifecycle.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

ANALOG_FLAG_FIELDS = MappingProxyType({0x07: bytes(4)})
FLAG_LOADS = (0x03C089B0, 0x03C089F6, 0x03C0776C)
BATTERY_TYPE, MODE_CACHE = 0x0307FFA4, 0x0307FFA8
CALIBRATION_VALID = 0x030808E7


class AnalogFlagsGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.pointer, self.length = fallback.analog_fields[0x07]
        self.active = False
        self.indexed_reads = 0
        self.code = [(pc, fallback._original(pc, size)) for pc, size in (
            (0x03C0897C, 0xD8), (0x03C0773A, 0x68),
            (0x03C07898, 4), (0x03C078B8, 4), (0x03C07934, 8),
            (0x03C1C3BA, 0x1A), (0x03C2184A, 0x12), (0x03C218EC, 4),
        )]
        self.hooks = [self.machine._code_hook(self.indexed_load, pc) for pc in FLAG_LOADS]

    def validate(self):
        if self.machine.read(self.pointer, self.length) != ANALOG_FLAG_FIELDS[0x07]:
            raise Trap('OT715 analog startup flags resource 1107 changed')
        metadata, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(metadata, len(expected)) != expected:
            raise Trap('OT715 analog startup flags original resource metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 analog startup flags native code changed at {address:#010x}')

    def field(self):
        self.validate()
        self.active = True

    def indexed_load(self, uc, address, size, data):
        if not self.active:
            return
        self.fallback._context_guard(address)
        self.validate()
        cpu = self.machine.cpu
        if cpu.reg(0) != self.pointer:
            raise Trap('OT715 analog startup flags pointer changed')
        selected = cpu.reg(1)
        if selected >= self.length or selected != self.machine.read(BATTERY_TYPE, 1)[0]:
            raise Trap('OT715 analog startup flags battery type exceeds its four rows')
        self.indexed_reads += 1

    def snapshot(self):
        return dict(profile='PROVISIONAL zero analog startup flags', flags_1107=[0, 0, 0, 0],
                    active=self.active, indexed_reads=self.indexed_reads,
                    calibration='native validity and rejection paths unchanged')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
