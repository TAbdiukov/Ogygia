"""Bounded configuration for the original post-command SIM idle timer."""
from types import MappingProxyType

from phoneemu.errors import Trap

# Physical units and factory values are unknown. Unit 3 is used by nearby
# native serial timers; five is an explicit positive provisional idle delay.
SIM_IDLE_DELAY, SIM_IDLE_UNIT = 5, 3
SIM_IDLE_FIELDS = MappingProxyType({0x09: b'\x05\x00', 0x0A: b'\x03'})
UNIT_LOAD, DELAY_LOAD, TIMER_CALL = 0x03C22F40, 0x03C22F4A, 0x03C22F58
MESSAGE_GLOBAL, TIMER_HANDLE, ENDPOINT_HANDLE = 0x03084D0C, 0x03084D10, 0x030848B8
EVENT_ID = 0x12B7


class SimIdleResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x13)
        self.record = record['node'], self.machine.read(record['node'], record['size'])
        self.fields = {}
        for index, value in SIM_IDLE_FIELDS.items():
            offset = int.from_bytes(self.machine.read(record['index_table'] + 2 * index, 2), 'little')
            self.fields[index] = record['node'] + 4 + offset, len(value)
        if self.fields[0x09][0] & 1:
            raise Trap('OT715 SIM idle1309 requires native halfword alignment')
        self.code = [(pc, fallback._original(pc, size)) for pc, size in (
            (0x03C22EEA, 0x9E), (0x03C231B4, 0x30), (0x03C2186E, 0x12),
            (0x03C218EC, 4), (0x03C38DE4, 0x22), (0x03C413C0, 0x10),
        )]
        self.low_code = [(pc, fallback.raw[0x507188 + pc:0x507188 + pc + size])
                         for pc, size in ((0xAF30, 0x8A), (0xB310, 0x28))]
        self.loads = self.timer_requests = 0
        self.stack = None
        self.loaded = set()
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, UNIT_LOAD), (self.load, DELAY_LOAD), (self.timer, TIMER_CALL))]

    def validate(self, *, copied=False):
        address, expected = self.record
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 SIM idle1309/130A owned resource record changed')
        for index, (address, size) in self.fields.items():
            if self.machine.read(address, size) != SIM_IDLE_FIELDS[index]:
                raise Trap('OT715 SIM idle1309/130A typed value changed')
        for address, expected in self.code + (self.low_code if copied else []):
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 SIM idle1309/130A native code changed at {address:#010x}')

    def _caller(self):
        cpu = self.machine.cpu
        if (cpu.reg(4) != 20 or cpu.reg(5) != MESSAGE_GLOBAL or cpu.reg(7) != TIMER_HANDLE
                or self.machine.read(TIMER_HANDLE, 2) != b'\xff\xff'):
            raise Trap('OT715 SIM idle1309/130A requires exact native idle-timer caller')
        packet = self.machine.u32(MESSAGE_GLOBAL)
        endpoint = self.machine.read(ENDPOINT_HANDLE, 2)
        if (packet & 3 or self.machine.read(packet + 6, 2) != b'\x14\x00'
                or self.machine.read(packet + 8, 4) != endpoint * 2
                or self.machine.u32(packet + 12) != EVENT_ID):
            raise Trap('OT715 SIM idle1309/130A original timer packet changed')

    def field(self, index, *, length):
        self.validate()
        if length:
            return
        self._caller()
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        expected_return = {0x09: DELAY_LOAD + 1, 0x0A: UNIT_LOAD + 1}[index]
        if (stack & 3 or cpu.reg(2) != stack or cpu.reg(14) != 0x03C2187D
                or self.machine.u32(stack + 4) != expected_return
                or (self.stack is not None and stack + 8 != self.stack)):
            raise Trap('OT715 SIM idle1309/130A requires exact native getter stack')
        self.validate(copied=True)
        self.stack = stack + 8

    def load(self, uc, address, size, data):
        if self.stack is None:
            return
        self.fallback._context_guard(address)
        self.validate(copied=True)
        self._caller()
        index = 0x0A if address == UNIT_LOAD else 0x09
        cpu = self.machine.cpu
        if (cpu.reg(13) != self.stack or cpu.reg(0) != self.fields[index][0]
                or (index == 0x09 and (self.loaded != {0x0A} or cpu.reg(6) != SIM_IDLE_UNIT))):
            raise Trap('OT715 SIM idle1309/130A original load order or pointer changed')
        self.loaded.add(index)
        self.loads += 1

    def timer(self, uc, address, size, data):
        if self.stack is None:
            return
        self.fallback._context_guard(address)
        self.validate(copied=True)
        self._caller()
        cpu = self.machine.cpu
        if (cpu.reg(13) != self.stack or self.loaded != set(SIM_IDLE_FIELDS)
                or tuple(cpu.reg(i) for i in range(4)) != (
                    TIMER_HANDLE, self.machine.u32(MESSAGE_GLOBAL), SIM_IDLE_DELAY, SIM_IDLE_UNIT)
                or self.machine.u32(self.stack) != 0):
            raise Trap('OT715 SIM idle1309/130A original timer arguments changed')
        self.timer_requests += 1
        self.stack = None
        self.loaded.clear()
        self.machine.trace('hle', 'sim_idle_timer_request', event_id=EVENT_ID,
                           delay=SIM_IDLE_DELAY, unit=SIM_IDLE_UNIT,
                           confidence='PROVISIONAL positive idle delay; physical units unknown',
                           **self.machine.context())

    def snapshot(self):
        return dict(delay=SIM_IDLE_DELAY, unit=SIM_IDLE_UNIT, event_id=EVENT_ID,
                    loads=self.loads, timer_requests=self.timer_requests,
                    fields={f'0x{0x1300 + index:04x}': dict(address=address, size=size)
                            for index, (address, size) in self.fields.items()},
                    limitation='provisional idle timer configuration; native scheduling/completion unchanged')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
